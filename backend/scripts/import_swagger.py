"""
Import all SonicOS API endpoints from the built-in Swagger/OpenAPI spec into the DB.

Usage (inside backend container):
  python3 /app/scripts/import_swagger.py --ip 10.8.105.173 --username admin --password password2

The script:
1. Authenticates to the SonicOS REST API to get a bearer token
2. Downloads /api/sonicos/swagger (OpenAPI 3.0 YAML, ~4MB)
3. Parses each path × method into a (platform, module, method, endpoint, notes) record
4. Upserts into firewall_endpoints with platform='Gen7'
   - Existing records (same platform+method+endpoint) are skipped (no overwrite)
   - New records are inserted
"""
import argparse
import sys
import os

# Need DB access — add app to path
sys.path.insert(0, "/app")

import asyncio
import httpx
import yaml
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.dialects.postgresql import insert as pg_insert

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://sonicautox:sonicautox@db:5432/sonicautox",
)

PLATFORM = "Gen7"
API_SONICOS_PREFIX = "/api/sonicos"


def extract_module(path: str, tags: list[str]) -> str:
    """Map tag or path to a coarse module name for grouping in the UI."""
    tag = tags[0].lower().replace("-", "_") if tags else ""

    # Coarse grouping rules — order matters (first match wins)
    _MAP = [
        (["address_object", "address_group"], "address_objects"),
        (["service_object", "service_group"], "services"),
        (["access_rule", "access_rules"], "access_rules"),
        (["nat_policy", "nat_policies", "nat"], "nat"),
        (["route_policy", "route_policies", "routing"], "routing"),
        (["interface", "interfaces", "vlan", "portshield"], "interfaces"),
        (["zone"], "zones"),
        (["vpn", "vpn_policy", "ipsec"], "vpn"),
        (["dhcp", "dhcp_server", "dhcp_relay"], "dhcp"),
        (["dns"], "dns"),
        (["user", "user_local", "user_group", "user_sso", "user_status"], "users"),
        (["content_filter", "cfs"], "content_filter"),
        (["app_rule", "app_control", "app_object"], "app_control"),
        (["geo_ip", "country"], "geo_ip"),
        (["intrusion_prevention", "ips"], "ips"),
        (["gateway_antivirus", "anti_virus", "antivirus"], "antivirus"),
        (["anti_spyware", "botnet_filter"], "anti_spyware"),
        (["decryption", "ssl_decryption"], "decryption"),
        (["bandwidth", "qos", "shaping"], "qos"),
        (["schedule", "scheduler"], "schedules"),
        (["log", "syslog", "logging"], "logging"),
        (["snmp"], "snmp"),
        (["system", "restart", "firmware", "import", "export"], "system"),
        (["auth", "tfa", "start_management"], "auth"),
        (["reporting", "diagnostics", "debug"], "diagnostics"),
        (["dynamic_routing", "ospf", "bgp", "rip"], "dynamic_routing"),
        (["high_availability", "ha"], "high_availability"),
        (["wireless", "sonicpoint", "wlan"], "wireless"),
        (["sdwan", "sd_wan"], "sdwan"),
    ]

    for prefixes, module_name in _MAP:
        for prefix in prefixes:
            if tag.startswith(prefix):
                return module_name

    # Fallback: first meaningful path segment
    parts = [p for p in path.split("/") if p and p not in ("api", "sonicos")]
    return parts[0].replace("-", "_") if parts else "misc"


def fetch_swagger(ip: str, username: str, password: str) -> dict:
    base = f"https://{ip}"
    client = httpx.Client(verify=False, timeout=60)
    resp = client.post(
        f"{base}/api/sonicos/auth",
        json={"override": True, "snwl": True},
        auth=(username, password),
    )
    if resp.status_code not in (200, 201):
        print(f"[ERROR] Auth failed: HTTP {resp.status_code}")
        sys.exit(1)
    info = resp.json().get("status", {}).get("info", [{}])
    token = info[0].get("bearer_token", "") if info else ""
    if not token:
        print("[ERROR] No bearer token in auth response")
        sys.exit(1)
    print(f"[INFO] Authenticated (token={token[:20]}...)")

    r = client.get(f"{base}/api/sonicos/swagger",
                   headers={"Authorization": f"Bearer {token}"})
    if r.status_code != 200:
        print(f"[ERROR] Swagger fetch failed: HTTP {r.status_code}")
        sys.exit(1)
    print(f"[INFO] Downloaded swagger spec ({len(r.content):,} bytes)")

    spec = yaml.safe_load(r.text)
    client.delete(f"{base}/api/sonicos/auth",
                  headers={"Authorization": f"Bearer {token}"})
    client.close()
    return spec


def parse_endpoints(spec: dict) -> list[dict]:
    paths = spec.get("paths", {})
    records = []
    for rel_path, path_item in paths.items():
        full_path = f"{API_SONICOS_PREFIX}{rel_path}"
        for method, operation in path_item.items():
            if method.lower() in ("get", "post", "put", "delete", "patch"):
                tags = operation.get("tags", [])
                module = extract_module(rel_path, tags)
                summary = operation.get("summary", "")
                description = operation.get("description", "")
                notes = summary or description or None
                if notes and len(notes) > 500:
                    notes = notes[:500]
                records.append({
                    "platform": PLATFORM,
                    "module": module,
                    "method": method.upper(),
                    "endpoint": full_path,
                    "notes": notes,
                    "is_active": True,
                })
    return records


async def upsert_records(records: list[dict]):
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    # Use raw psycopg INSERT ... ON CONFLICT DO NOTHING for speed
    from app.models.firewall_api import FirewallEndpoint

    async with async_session() as session:
        inserted = 0
        skipped = 0
        batch_size = 200
        for i in range(0, len(records), batch_size):
            batch = records[i:i + batch_size]
            stmt = pg_insert(FirewallEndpoint).values(batch)
            stmt = stmt.on_conflict_do_nothing(
                constraint="uq_fw_platform_method_endpoint"
            )
            result = await session.execute(stmt)
            inserted += result.rowcount
            skipped += len(batch) - result.rowcount
            await session.commit()
            print(f"[INFO] Batch {i//batch_size + 1}: +{result.rowcount} inserted, {len(batch) - result.rowcount} skipped")

    await engine.dispose()
    return inserted, skipped


async def main():
    parser = argparse.ArgumentParser(description="Import SonicOS Swagger spec into DB")
    parser.add_argument("--ip", required=True, help="Firewall IP")
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--dry-run", action="store_true", help="Print stats without inserting")
    args = parser.parse_args()

    spec = fetch_swagger(args.ip, args.username, args.password)
    records = parse_endpoints(spec)

    # Count by module
    from collections import Counter
    module_counts = Counter(r["module"] for r in records)
    method_counts = Counter(r["method"] for r in records)
    print(f"[INFO] Parsed {len(records)} endpoints across {len(module_counts)} modules")
    print(f"[INFO] Method breakdown: {dict(method_counts)}")
    print(f"[INFO] Top 20 modules: {module_counts.most_common(20)}")

    if args.dry_run:
        print("[DRY RUN] Skipping DB insert")
        return

    inserted, skipped = await upsert_records(records)
    print(f"[DONE] Inserted: {inserted}, Skipped (already existed): {skipped}")


if __name__ == "__main__":
    asyncio.run(main())
