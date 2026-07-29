"""
SonicOS REST API capture script (SonicOS 7.x / TZ series).
Authenticates directly to the SonicOS API, enumerates known endpoints
for the specified module, and records request/response pairs.

Output: JSON Lines to stdout (one JSON object per line).
  {"level": "INFO",  "msg": "..."}
  {"level": "WARN",  "msg": "..."}
  {"level": "ERROR", "msg": "..."}
  {"level": "DATA",  "endpoint": {...}}
  {"level": "DONE",  "count": N}
"""
import argparse
import json
import sys

# Module → SonicOS 7.x API path map (paths confirmed on TZ570p)
# Each entry: (method, full_api_path, body_or_None)
MODULE_ENDPOINTS = {
    "interfaces": [
        ("GET", "/api/sonicos/interfaces/ipv4", None),
    ],
    "access_rules": [
        ("GET", "/api/sonicos/access-rules/ipv4", None),
        ("GET", "/api/sonicos/access-rules/ipv6", None),
    ],
    "nat": [
        ("GET", "/api/sonicos/nat-policies/ipv4", None),
    ],
    "zones": [
        ("GET", "/api/sonicos/zones", None),
    ],
    "address_objects": [
        ("GET", "/api/sonicos/address-objects/ipv4", None),
        ("GET", "/api/sonicos/address-objects/ipv6", None),
    ],
    "address_groups": [
        ("GET", "/api/sonicos/address-groups/ipv4", None),
        ("GET", "/api/sonicos/address-groups/ipv6", None),
    ],
    "services": [
        ("GET", "/api/sonicos/service-objects", None),
        ("GET", "/api/sonicos/service-groups", None),
    ],
    "vpn": [
        ("GET", "/api/sonicos/vpn/policies/ipv4/site-to-site", None),
    ],
    "routing": [
        ("GET", "/api/sonicos/route-policies/ipv4", None),
    ],
    "dns": [
        ("GET", "/api/sonicos/reporting/dns/wan/ipv4", None),
    ],
}


def emit(obj: dict):
    print(json.dumps(obj, ensure_ascii=False), flush=True)


def log(level: str, msg: str):
    emit({"level": level, "msg": msg})


def run(ip: str, username: str, password: str, module: str):
    try:
        import httpx
    except ImportError:
        log("ERROR", "httpx 未安装")
        emit({"level": "DONE", "count": 0})
        sys.exit(1)

    endpoints_for_module = MODULE_ENDPOINTS.get(module)
    if not endpoints_for_module:
        log("ERROR", f"未知模块: {module}，可用: {', '.join(MODULE_ENDPOINTS)}")
        emit({"level": "DONE", "count": 0})
        sys.exit(1)

    base = f"https://{ip}"
    client = httpx.Client(verify=False, timeout=15)

    # Step 1: Authenticate (override=True to preempt existing session)
    log("INFO", f"认证到 {base}/api/sonicos/auth ...")
    try:
        auth_resp = client.post(
            f"{base}/api/sonicos/auth",
            json={"override": True, "snwl": True},
            auth=(username, password),
        )
        if auth_resp.status_code not in (200, 201):
            log("ERROR", f"认证失败: HTTP {auth_resp.status_code} — {auth_resp.text[:200]}")
            emit({"level": "DONE", "count": 0})
            return
        token_data = auth_resp.json()
        status_info = token_data.get("status", {}).get("info", [{}])
        bearer_token = status_info[0].get("bearer_token", "") if status_info else ""
        log("INFO", f"认证成功 (bearer={'有' if bearer_token else '无'})")
    except Exception as e:
        log("ERROR", f"认证请求失败: {e}")
        emit({"level": "DONE", "count": 0})
        return

    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"

    # Step 2: Enumerate module endpoints
    captured = []
    for method, path, body in endpoints_for_module:
        log("INFO", f"探测: {method} {path}")
        try:
            if method == "GET":
                resp = client.get(f"{base}{path}", headers=headers)
            elif method == "POST":
                resp = client.post(f"{base}{path}", headers=headers, json=body or {})
            elif method == "PUT":
                resp = client.put(f"{base}{path}", headers=headers, json=body or {})
            elif method == "DELETE":
                resp = client.delete(f"{base}{path}", headers=headers)
            else:
                continue

            try:
                resp_body = resp.json()
            except Exception:
                resp_body = {"raw": resp.text[:500]} if resp.text else None

            record = {
                "module": module,
                "method": method,
                "endpoint": path,
                "request_body": body,
                "response_body": resp_body,
                "status_code": resp.status_code,
            }
            captured.append(record)
            log("INFO", f"捕获: {method} {path} → {resp.status_code}")
            emit({"level": "DATA", "endpoint": record})

        except Exception as e:
            log("WARN", f"请求失败 {method} {path}: {e}")

    # Logout
    try:
        client.delete(f"{base}/api/sonicos/auth", headers=headers)
    except Exception:
        pass
    client.close()

    emit({"level": "DONE", "count": len(captured)})


if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore")

    parser = argparse.ArgumentParser(description="SonicOS API Capture")
    parser.add_argument("--ip", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--module", required=True)
    args = parser.parse_args()
    run(args.ip, args.username, args.password, args.module)
