import { useState, useEffect, useCallback, useRef } from "react";
import { dockerApi, containerSyntaxApi, vmHostsApi } from "../api/client";
import type { DockerContainer, DockerImage, DockerNetwork, ContainerSyntax, VMHost } from "../types";

type Tab = "containers" | "images" | "deploy" | "syntax" | "logs" | "networks" | "command";

const TABS: { key: Tab; label: string }[] = [
  { key: "containers", label: "Containers" },
  { key: "images", label: "Running Images" },
  { key: "networks", label: "Networks" },
  { key: "deploy", label: "Deploy Docker Image" },
  { key: "logs", label: "Logs" },
  { key: "command", label: "Run Command" },
  { key: "syntax", label: "Container Syntax" },
];

function StatusBadge({ status }: { status?: string }) {
  const s = (status ?? "").toLowerCase();
  const cls = s.includes("up")
    ? "text-green-400"
    : s.includes("exited") || s.includes("dead")
    ? "text-red-400"
    : "text-gray-400";
  return <span className={`text-xs font-mono ${cls}`}>{status ?? "—"}</span>;
}

// ── Host selector ──────────────────────────────────────────
function HostSelector({
  hosts, selectedId, onChange,
}: { hosts: VMHost[]; selectedId: number | null; onChange: (id: number) => void }) {
  return (
    <select
      value={selectedId ?? ""}
      onChange={(e) => onChange(Number(e.target.value))}
      className="bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
    >
      <option value="">— 选择主机 —</option>
      {hosts.map((h) => (
        <option key={h.id} value={h.id}>{h.name} ({h.ip ?? "no-ip"})</option>
      ))}
    </select>
  );
}

// ── Containers tab ─────────────────────────────────────────
function ContainersTab({ hosts }: { hosts: VMHost[] }) {
  const [hostId, setHostId] = useState<number | null>(null);
  const [items, setItems] = useState<DockerContainer[]>([]);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(async (id: number) => {
    setLoading(true); setErr("");
    const res = await dockerApi.containers(id);
    if (res.error) setErr(res.error);
    setItems(res.containers ?? (Array.isArray(res) ? res as DockerContainer[] : []));
    setLoading(false);
  }, []);

  useEffect(() => {
    if (!hostId) return;
    load(hostId);
    intervalRef.current = setInterval(() => load(hostId), 5000);
    return () => { if (intervalRef.current) clearInterval(intervalRef.current); };
  }, [hostId, load]);

  const action = async (cid: string, act: "start" | "stop" | "remove") => {
    if (!hostId) return;
    setBusyId(cid);
    try {
      if (act === "start") await dockerApi.start(hostId, cid);
      else if (act === "stop") await dockerApi.stop(hostId, cid);
      else await dockerApi.removeContainer(hostId, cid);
      await load(hostId);
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "操作失败"); }
    finally { setBusyId(null); }
  };

  return (
    <div>
      <div className="flex items-center gap-3 mb-4">
        <HostSelector hosts={hosts} selectedId={hostId} onChange={(id) => { setHostId(id); }} />
        {hostId && (
          <button onClick={() => load(hostId)} disabled={loading}
            className="text-xs text-gray-400 hover:text-white transition">⟳ 刷新</button>
        )}
        <span className="text-xs text-gray-600">每 5s 自动刷新</span>
      </div>
      {err && <div className="text-yellow-400 text-xs bg-yellow-900/20 border border-yellow-800 rounded px-3 py-2 mb-3">{err}</div>}
      {!hostId ? (
        <div className="text-center text-gray-500 text-sm py-10">请先选择主机</div>
      ) : loading && items.length === 0 ? (
        <div className="text-center text-gray-500 text-sm py-10">加载中...</div>
      ) : items.length === 0 ? (
        <div className="text-center text-gray-500 text-sm py-10">无容器（SSH 连接失败或主机无容器）</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-gray-700 text-gray-400">
                {["CONTAINER ID", "IMAGE", "COMMAND", "CREATED", "STATUS", "PORTS", "NAMES", "操作"].map((h) => (
                  <th key={h} className="text-left px-2 py-2 font-medium whitespace-nowrap">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {items.map((c, i) => {
                const cid = (c.ID ?? c.Names ?? String(i)).slice(0, 12);
                const isUp = (c.Status ?? "").toLowerCase().includes("up");
                return (
                  <tr key={i} className="border-b border-gray-700/40 hover:bg-gray-700/30">
                    <td className="px-2 py-2 font-mono text-gray-300">{(c.ID ?? "").slice(0, 12)}</td>
                    <td className="px-2 py-2 text-blue-300 max-w-[140px] truncate">{c.Image ?? "—"}</td>
                    <td className="px-2 py-2 text-gray-500 max-w-[100px] truncate font-mono">{c.Command ?? "—"}</td>
                    <td className="px-2 py-2 text-gray-400 whitespace-nowrap">{c.CreatedAt ?? "—"}</td>
                    <td className="px-2 py-2"><StatusBadge status={c.Status} /></td>
                    <td className="px-2 py-2 text-gray-400 max-w-[120px] truncate font-mono">{c.Ports ?? "—"}</td>
                    <td className="px-2 py-2 text-white whitespace-nowrap">{c.Names ?? "—"}</td>
                    <td className="px-2 py-2">
                      <div className="flex gap-1.5">
                        {isUp ? (
                          <button onClick={() => action(c.ID ?? cid, "stop")} disabled={busyId === (c.ID ?? cid)}
                            className="text-yellow-500 hover:text-yellow-400 disabled:opacity-40">停止</button>
                        ) : (
                          <button onClick={() => action(c.ID ?? cid, "start")} disabled={busyId === (c.ID ?? cid)}
                            className="text-green-500 hover:text-green-400 disabled:opacity-40">启动</button>
                        )}
                        <button onClick={() => action(c.ID ?? cid, "remove")} disabled={busyId === (c.ID ?? cid)}
                          className="text-red-500 hover:text-red-400 disabled:opacity-40">删除</button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Images tab ─────────────────────────────────────────────
function ImagesTab({ hosts }: { hosts: VMHost[] }) {
  const [hostId, setHostId] = useState<number | null>(null);
  const [items, setItems] = useState<DockerImage[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (id: number) => {
    setLoading(true);
    try { setItems(await dockerApi.images(id) as DockerImage[]); }
    catch { setItems([]); } finally { setLoading(false); }
  }, []);

  useEffect(() => { if (hostId) load(hostId); }, [hostId, load]);

  return (
    <div>
      <div className="flex items-center gap-3 mb-4">
        <HostSelector hosts={hosts} selectedId={hostId} onChange={(id) => setHostId(id)} />
      </div>
      {!hostId ? (
        <div className="text-center text-gray-500 text-sm py-10">请先选择主机</div>
      ) : loading ? (
        <div className="text-center text-gray-500 text-sm py-10">加载中...</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-gray-700 text-gray-400">
                {["REPOSITORY", "TAG", "IMAGE ID", "CREATED", "SIZE"].map((h) => (
                  <th key={h} className="text-left px-2 py-2 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr><td colSpan={5} className="text-center text-gray-500 py-8">无镜像</td></tr>
              ) : items.map((img, i) => (
                <tr key={i} className="border-b border-gray-700/40 hover:bg-gray-700/30">
                  <td className="px-2 py-2 text-blue-300">{img.Repository ?? "—"}</td>
                  <td className="px-2 py-2 text-gray-300">{img.Tag ?? "—"}</td>
                  <td className="px-2 py-2 font-mono text-gray-400">{(img.ID ?? "").slice(0, 12)}</td>
                  <td className="px-2 py-2 text-gray-400">{img.CreatedSince ?? img.CreatedAt ?? "—"}</td>
                  <td className="px-2 py-2 text-gray-400">{img.Size ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Networks tab ───────────────────────────────────────────
function NetworksTab({ hosts }: { hosts: VMHost[] }) {
  const [hostId, setHostId] = useState<number | null>(null);
  const [items, setItems] = useState<DockerNetwork[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (id: number) => {
    setLoading(true);
    try { setItems(await dockerApi.networks(id) as DockerNetwork[]); }
    catch { setItems([]); } finally { setLoading(false); }
  }, []);

  useEffect(() => { if (hostId) load(hostId); }, [hostId, load]);

  return (
    <div>
      <div className="flex items-center gap-3 mb-4">
        <HostSelector hosts={hosts} selectedId={hostId} onChange={(id) => setHostId(id)} />
      </div>
      {!hostId ? (
        <div className="text-center text-gray-500 text-sm py-10">请先选择主机</div>
      ) : loading ? (
        <div className="text-center text-gray-500 text-sm py-10">加载中...</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-gray-700 text-gray-400">
                {["NETWORK ID", "NAME", "DRIVER", "SCOPE"].map((h) => (
                  <th key={h} className="text-left px-2 py-2 font-medium">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr><td colSpan={4} className="text-center text-gray-500 py-8">无网络</td></tr>
              ) : items.map((n, i) => (
                <tr key={i} className="border-b border-gray-700/40 hover:bg-gray-700/30">
                  <td className="px-2 py-2 font-mono text-gray-400">{(n.ID ?? "").slice(0, 12)}</td>
                  <td className="px-2 py-2 text-white">{n.Name ?? "—"}</td>
                  <td className="px-2 py-2 text-gray-300">{n.Driver ?? "—"}</td>
                  <td className="px-2 py-2 text-gray-400">{n.Scope ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Deploy tab ─────────────────────────────────────────────
function DeployTab({ hosts }: { hosts: VMHost[] }) {
  const [hostId, setHostId] = useState<number | null>(null);
  const [image, setImage] = useState("");
  const [name, setName] = useState("");
  const [ports, setPorts] = useState("");
  const [envs, setEnvs] = useState("");
  const [result, setResult] = useState("");
  const [busy, setBusy] = useState(false);

  const handleDeploy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hostId || !image) return;
    setBusy(true); setResult("");
    try {
      const portList = ports.trim() ? ports.split(",").map((p) => p.trim()) : undefined;
      const envMap: Record<string, string> = {};
      if (envs.trim()) {
        envs.split("\n").forEach((line) => {
          const [k, ...v] = line.split("=");
          if (k) envMap[k.trim()] = v.join("=").trim();
        });
      }
      const cmd = [
        "docker run -d",
        ...(portList ?? []).map((p) => `-p ${p}`),
        ...Object.entries(envMap).map(([k, v]) => `-e ${k}=${v}`),
        name ? `--name ${name}` : "",
        image,
      ].filter(Boolean).join(" ");
      const res = await dockerApi.runCommand(hostId, cmd);
      setResult(JSON.stringify(res, null, 2));
    } catch (e: unknown) {
      setResult(e instanceof Error ? e.message : "执行失败");
    } finally { setBusy(false); }
  };

  return (
    <div className="max-w-lg">
      <form onSubmit={handleDeploy} className="space-y-3">
        <div>
          <label className="block text-xs text-gray-400 mb-1">目标主机</label>
          <HostSelector hosts={hosts} selectedId={hostId} onChange={setHostId} />
        </div>
        <div>
          <label className="block text-xs text-gray-400 mb-1">镜像 *</label>
          <input value={image} onChange={(e) => setImage(e.target.value)}
            placeholder="nginx:latest 或 harbor.local/project/image:tag"
            className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500" />
        </div>
        <div>
          <label className="block text-xs text-gray-400 mb-1">容器名称（可选）</label>
          <input value={name} onChange={(e) => setName(e.target.value)}
            placeholder="my-container"
            className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500" />
        </div>
        <div>
          <label className="block text-xs text-gray-400 mb-1">端口映射（逗号分隔，如 8080:80,443:443）</label>
          <input value={ports} onChange={(e) => setPorts(e.target.value)}
            placeholder="8080:80"
            className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500" />
        </div>
        <div>
          <label className="block text-xs text-gray-400 mb-1">环境变量（每行 KEY=VALUE）</label>
          <textarea value={envs} onChange={(e) => setEnvs(e.target.value)}
            rows={3} placeholder={"TZ=Asia/Shanghai\nDEBUG=false"}
            className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none font-mono" />
        </div>
        <button type="submit" disabled={busy || !hostId || !image}
          className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-5 py-1.5 rounded transition disabled:opacity-50">
          {busy ? "部署中..." : "Deploy"}
        </button>
      </form>
      {result && (
        <pre className="mt-4 bg-gray-900 text-green-300 text-xs rounded p-3 overflow-auto max-h-48 font-mono">
          {result}
        </pre>
      )}
    </div>
  );
}

// ── Logs tab ───────────────────────────────────────────────
function LogsTab({ hosts }: { hosts: VMHost[] }) {
  const [hostId, setHostId] = useState<number | null>(null);
  const [cid, setCid] = useState("");
  const [tail, setTail] = useState("100");
  const [logs, setLogs] = useState("");
  const [loading, setLoading] = useState(false);

  const fetchLogs = async () => {
    if (!hostId || !cid) return;
    setLoading(true);
    try {
      const res = await dockerApi.logs(hostId, cid, Number(tail));
      setLogs(res.logs ?? "");
    } catch (e: unknown) { setLogs(e instanceof Error ? e.message : "获取失败"); }
    finally { setLoading(false); }
  };

  return (
    <div>
      <div className="flex items-center gap-2 mb-4 flex-wrap">
        <HostSelector hosts={hosts} selectedId={hostId} onChange={setHostId} />
        <input value={cid} onChange={(e) => setCid(e.target.value)}
          placeholder="容器 ID 或名称"
          className="bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500 w-48" />
        <input value={tail} onChange={(e) => setTail(e.target.value)}
          placeholder="100"
          className="bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500 w-20" />
        <button onClick={fetchLogs} disabled={!hostId || !cid || loading}
          className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-1.5 rounded transition disabled:opacity-50">
          {loading ? "获取中..." : "获取日志"}
        </button>
      </div>
      <pre className="bg-gray-900 text-green-300 text-xs rounded p-3 overflow-auto max-h-96 font-mono whitespace-pre-wrap">
        {logs || "（日志为空）"}
      </pre>
    </div>
  );
}

// ── Run Command tab ────────────────────────────────────────
function CommandTab({ hosts }: { hosts: VMHost[] }) {
  const [hostId, setHostId] = useState<number | null>(null);
  const [cmd, setCmd] = useState("docker ps -a");
  const [output, setOutput] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hostId || !cmd.startsWith("docker ")) return;
    setBusy(true); setOutput("");
    try {
      const res = await dockerApi.runCommand(hostId, cmd);
      setOutput(`[exit: ${res.exit_code}]\n${res.stdout}${res.stderr ? "\nSTDERR:\n" + res.stderr : ""}`);
    } catch (e: unknown) { setOutput(e instanceof Error ? e.message : "失败"); }
    finally { setBusy(false); }
  };

  return (
    <div className="max-w-2xl">
      <form onSubmit={run} className="space-y-3">
        <div>
          <label className="block text-xs text-gray-400 mb-1">目标主机</label>
          <HostSelector hosts={hosts} selectedId={hostId} onChange={setHostId} />
        </div>
        <div>
          <label className="block text-xs text-gray-400 mb-1">Docker 命令（必须以 "docker " 开头）</label>
          <input value={cmd} onChange={(e) => setCmd(e.target.value)}
            className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500 font-mono" />
        </div>
        <button type="submit" disabled={busy || !hostId || !cmd.startsWith("docker ")}
          className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-5 py-1.5 rounded transition disabled:opacity-50">
          {busy ? "执行中..." : "执行"}
        </button>
      </form>
      {output && (
        <pre className="mt-4 bg-gray-900 text-green-300 text-xs rounded p-3 overflow-auto max-h-64 font-mono whitespace-pre-wrap">
          {output}
        </pre>
      )}
    </div>
  );
}

// ── Syntax tab ─────────────────────────────────────────────
function SyntaxTab() {
  const [items, setItems] = useState<ContainerSyntax[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try { setItems(await containerSyntaxApi.list()); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  return (
    <div>
      <h2 className="text-base font-semibold text-white mb-4">Container Syntax Templates</h2>
      {loading ? (
        <div className="text-center text-gray-500 text-sm py-8">加载中...</div>
      ) : items.length === 0 ? (
        <div className="text-center text-gray-500 text-sm py-8">暂无模板</div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => (
            <div key={item.id} className="bg-white/5 border border-gray-700 rounded-lg p-4">
              <div className="text-white font-medium text-sm mb-2">{item.name}</div>
              {item.syntax && (
                <pre className="bg-gray-900 text-gray-200 text-xs rounded px-3 py-2.5 font-mono overflow-x-auto whitespace-pre">
                  {item.syntax}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Main Page ──────────────────────────────────────────────
export default function ContainersPage() {
  const [activeTab, setActiveTab] = useState<Tab>("containers");
  const [hosts, setHosts] = useState<VMHost[]>([]);

  useEffect(() => {
    vmHostsApi.list().then(setHosts).catch(() => {});
  }, []);

  return (
    <div className="p-6">
      <div className="mb-5">
        <h1 className="text-xl font-bold text-white">容器管理</h1>
        <p className="text-gray-500 text-xs mt-0.5">VMHost Docker 子系统</p>
      </div>

      {/* Tabs */}
      <div className="flex gap-0.5 mb-5 border-b border-gray-700 overflow-x-auto">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className={`px-4 py-2 text-sm font-medium transition border-b-2 -mb-px whitespace-nowrap ${
              activeTab === tab.key
                ? "border-blue-500 text-white"
                : "border-transparent text-gray-400 hover:text-gray-200"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div className="bg-gray-800 rounded-lg p-4">
        {activeTab === "containers" && <ContainersTab hosts={hosts} />}
        {activeTab === "images" && <ImagesTab hosts={hosts} />}
        {activeTab === "networks" && <NetworksTab hosts={hosts} />}
        {activeTab === "deploy" && <DeployTab hosts={hosts} />}
        {activeTab === "logs" && <LogsTab hosts={hosts} />}
        {activeTab === "command" && <CommandTab hosts={hosts} />}
        {activeTab === "syntax" && <SyntaxTab />}
      </div>
    </div>
  );
}
