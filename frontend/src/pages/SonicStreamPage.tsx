import { useState, useEffect, useCallback } from "react";
import { harborApi } from "../api/client";
import type { HarborConfig, HarborRepository, HarborRegistry } from "../types";

// ── Column config ──────────────────────────────────────────
const ALL_COLUMNS = [
  { key: "name", label: "REPOSITORY" },
  { key: "project", label: "PROJECT" },
  { key: "pull_count", label: "PULL COUNT" },
  { key: "artifact_count", label: "ARTIFACTS" },
  { key: "update_time", label: "UPDATED" },
  { key: "description", label: "DESCRIPTION" },
] as const;
type ColKey = (typeof ALL_COLUMNS)[number]["key"];

const DEFAULT_COLS: ColKey[] = ["name", "project", "pull_count", "artifact_count", "update_time"];

// ── Helpers ────────────────────────────────────────────────
function relativeTime(iso: string | null): string {
  if (!iso) return "—";
  const diff = Date.now() - new Date(iso).getTime();
  const d = Math.floor(diff / 86400000);
  if (d === 0) return "today";
  if (d === 1) return "yesterday";
  if (d < 30) return `${d}d ago`;
  if (d < 365) return `${Math.floor(d / 30)}mo ago`;
  return `${Math.floor(d / 365)}y ago`;
}

// ── Settings drawer ────────────────────────────────────────
function SettingsDrawer({
  config, onSave, onClose,
}: { config: HarborConfig; onSave: (c: HarborConfig) => void; onClose: () => void }) {
  const [form, setForm] = useState<HarborConfig>(config);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ success: boolean; message: string; version?: string } | null>(null);
  const [saving, setSaving] = useState(false);

  const handleTest = async () => {
    setTesting(true); setTestResult(null);
    try {
      const res = await harborApi.testConnection(form);
      setTestResult(res);
    } catch (e: unknown) {
      setTestResult({ success: false, message: e instanceof Error ? e.message : "连接失败" });
    } finally { setTesting(false); }
  };

  const handleSave = async () => {
    setSaving(true);
    try { await harborApi.saveConfig(form); onSave(form); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "保存失败"); }
    finally { setSaving(false); }
  };

  return (
    <div className="fixed inset-0 z-50 flex">
      <div className="flex-1 bg-black/50" onClick={onClose} />
      <div className="w-96 bg-gray-800 h-full shadow-2xl flex flex-col">
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-700">
          <h2 className="text-base font-semibold text-white">Harbor 配置</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-white text-xl leading-none">×</button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
          <div>
            <label className="block text-xs text-gray-400 mb-1">Harbor URL</label>
            <input
              value={form.harbor_url}
              onChange={(e) => setForm((f) => ({ ...f, harbor_url: e.target.value }))}
              placeholder="https://harbor.example.com"
              className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs text-gray-400 mb-1">用户名</label>
            <input
              value={form.harbor_username}
              onChange={(e) => setForm((f) => ({ ...f, harbor_username: e.target.value }))}
              placeholder="admin"
              className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>
          <div>
            <label className="block text-xs text-gray-400 mb-1">密码</label>
            <input
              type="password"
              value={form.harbor_password}
              onChange={(e) => setForm((f) => ({ ...f, harbor_password: e.target.value }))}
              placeholder="••••••••"
              className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <button
            onClick={handleTest}
            disabled={testing || !form.harbor_url}
            className="w-full bg-gray-600 hover:bg-gray-500 text-white text-sm py-1.5 rounded transition disabled:opacity-50"
          >
            {testing ? "测试中..." : "Test Connection"}
          </button>

          {testResult && (
            <div className={`text-xs rounded px-3 py-2 ${testResult.success ? "bg-green-900/40 border border-green-700 text-green-300" : "bg-red-900/40 border border-red-700 text-red-300"}`}>
              {testResult.success ? "✓ " : "✗ "}{testResult.message}
              {testResult.version && <span className="ml-2 text-gray-400">v{testResult.version}</span>}
            </div>
          )}
        </div>
        <div className="px-5 py-4 border-t border-gray-700 flex gap-2">
          <button onClick={onClose} className="flex-1 text-sm text-gray-400 hover:text-white py-1.5 rounded transition">取消</button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="flex-1 bg-blue-600 hover:bg-blue-700 text-white text-sm py-1.5 rounded transition disabled:opacity-50"
          >
            {saving ? "保存中..." : "保存配置"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Column picker ──────────────────────────────────────────
function ColumnPicker({
  visible, onChange, onClose,
}: { visible: ColKey[]; onChange: (cols: ColKey[]) => void; onClose: () => void }) {
  const toggle = (key: ColKey) =>
    onChange(visible.includes(key) ? visible.filter((k) => k !== key) : [...visible, key]);

  return (
    <div className="absolute right-0 top-full mt-1 bg-gray-700 border border-gray-600 rounded shadow-xl z-20 p-3 min-w-[180px]">
      <div className="text-xs text-gray-400 mb-2 font-medium">显示列</div>
      {ALL_COLUMNS.map((col) => (
        <label key={col.key} className="flex items-center gap-2 text-sm text-gray-200 py-0.5 cursor-pointer">
          <input
            type="checkbox"
            checked={visible.includes(col.key)}
            onChange={() => toggle(col.key)}
            className="accent-blue-500"
          />
          {col.label}
        </label>
      ))}
      <button onClick={onClose} className="mt-2 text-xs text-gray-500 hover:text-white w-full text-right transition">关闭</button>
    </div>
  );
}

// ── Registries mini-list ───────────────────────────────────
function RegistriesList() {
  const [regs, setRegs] = useState<HarborRegistry[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ name: "", url: "", username: "", password: "" });
  const [healthMap, setHealthMap] = useState<Record<number, boolean | null>>({});

  const load = useCallback(async () => {
    try { setRegs(await harborApi.listRegistries()); } catch { setRegs([]); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const checkHealth = async (id: number) => {
    setHealthMap((m) => ({ ...m, [id]: null }));
    try {
      const res = await harborApi.checkRegistryHealth(id);
      setHealthMap((m) => ({ ...m, [id]: res.healthy }));
    } catch {
      setHealthMap((m) => ({ ...m, [id]: false }));
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name || !form.url) return;
    try {
      await harborApi.createRegistry(form);
      setForm({ name: "", url: "", username: "", password: "" });
      setShowAdd(false);
      await load();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "创建失败"); }
  };

  const handleDelete = async (id: number) => {
    if (!confirm("确认删除此 Registry？")) return;
    try { await harborApi.deleteRegistry(id); await load(); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "删除失败"); }
  };

  return (
    <div className="bg-gray-800 rounded-lg p-4 mb-4">
      <div className="flex items-center justify-between mb-3">
        <span className="text-sm font-medium text-gray-300">Registries</span>
        <button onClick={() => setShowAdd(!showAdd)}
          className="text-xs text-blue-400 hover:text-blue-300 transition">
          {showAdd ? "取消" : "+ 添加"}
        </button>
      </div>

      {showAdd && (
        <form onSubmit={handleAdd} className="grid grid-cols-2 gap-2 mb-3">
          {[
            { ph: "名称", key: "name" as const },
            { ph: "URL (https://...)", key: "url" as const },
            { ph: "用户名", key: "username" as const },
            { ph: "密码", key: "password" as const },
          ].map(({ ph, key }) => (
            <input key={key}
              value={form[key]}
              onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
              placeholder={ph}
              type={key === "password" ? "password" : "text"}
              className="bg-gray-700 text-white text-xs rounded px-2 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          ))}
          <button type="submit" className="col-span-2 bg-blue-600 hover:bg-blue-700 text-white text-xs py-1.5 rounded transition">
            创建
          </button>
        </form>
      )}

      {regs.length === 0 ? (
        <p className="text-gray-500 text-xs">暂无 Registry</p>
      ) : (
        <div className="space-y-1.5">
          {regs.map((r) => (
            <div key={r.id} className="flex items-center justify-between bg-gray-700/50 rounded px-2.5 py-1.5">
              <div className="flex items-center gap-2 min-w-0">
                {r.is_default && <span className="text-xs bg-blue-700/50 text-blue-200 px-1 py-0.5 rounded">default</span>}
                <span className="text-white text-xs font-medium truncate">{r.name}</span>
                <span className="text-gray-500 text-xs truncate">{r.url}</span>
                {healthMap[r.id] === true && <span className="text-green-400 text-xs">✓</span>}
                {healthMap[r.id] === false && <span className="text-red-400 text-xs">✗</span>}
                {healthMap[r.id] === null && <span className="text-gray-400 text-xs">...</span>}
              </div>
              <div className="flex items-center gap-2 shrink-0 ml-2">
                <button onClick={() => checkHealth(r.id)}
                  className="text-xs text-gray-400 hover:text-white transition">检测</button>
                <button onClick={() => handleDelete(r.id)}
                  className="text-xs text-red-500 hover:text-red-400 transition">删除</button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Main Page ──────────────────────────────────────────────
export default function SonicStreamPage() {
  const [repos, setRepos] = useState<HarborRepository[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);
  const [query, setQuery] = useState("");
  const [projectFilter, setProjectFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [connected, setConnected] = useState<boolean | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [config, setConfig] = useState<HarborConfig>({ harbor_url: "", harbor_username: "", harbor_password: "" });
  const [visibleCols, setVisibleCols] = useState<ColKey[]>(DEFAULT_COLS);
  const [showColPicker, setShowColPicker] = useState(false);

  // Load initial config
  useEffect(() => {
    harborApi.getConfig().then(setConfig).catch(() => {});
  }, []);

  const loadImages = useCallback(async (p = 1) => {
    setLoading(true);
    try {
      const res = await harborApi.searchImages({
        query: query || undefined,
        project: projectFilter || undefined,
        page: p,
        page_size: pageSize,
      });
      setRepos(res.repositories);
      setTotal(res.total);
      setPage(p);
      setConnected(true);
    } catch {
      setConnected(false);
      setRepos([]);
    } finally { setLoading(false); }
  }, [query, projectFilter, pageSize]);

  useEffect(() => { loadImages(1); }, [loadImages]);

  const totalPages = Math.ceil(total / pageSize);
  const projects = [...new Set(repos.map((r) => r.project).filter(Boolean) as string[])];

  const cellValue = (repo: HarborRepository, key: ColKey) => {
    switch (key) {
      case "name": return (
        <td key={key} className="px-3 py-2.5">
          <div>
            <span className="text-white font-medium text-sm">{repo.name.split("/").pop()}</span>
            <div className="text-xs text-gray-500 font-mono">{repo.name}</div>
          </div>
        </td>
      );
      case "project": return <td key={key} className="px-3 py-2.5 text-blue-400 text-sm">{repo.project ?? "—"}</td>;
      case "pull_count": return <td key={key} className="px-3 py-2.5 text-gray-300 text-sm text-right">{repo.pull_count?.toLocaleString() ?? "—"}</td>;
      case "artifact_count": return <td key={key} className="px-3 py-2.5 text-gray-300 text-sm text-center">{repo.artifact_count ?? "—"}</td>;
      case "update_time": return <td key={key} className="px-3 py-2.5 text-gray-400 text-xs whitespace-nowrap">{relativeTime(repo.update_time)}</td>;
      case "description": return <td key={key} className="px-3 py-2.5 text-gray-500 text-xs max-w-[200px] truncate">{repo.description ?? "—"}</td>;
    }
  };

  return (
    <div className="p-6">
      {/* Header */}
      <div className="flex items-center justify-between mb-5">
        <div className="flex items-center gap-3">
          <div>
            <h1 className="text-xl font-bold text-white">SonicStream</h1>
            <p className="text-gray-500 text-xs mt-0.5">Harbor 镜像仓库</p>
          </div>
          {connected === true && (
            <span className="text-xs bg-green-800/50 text-green-300 border border-green-700 px-2 py-0.5 rounded">● 已连接</span>
          )}
          {connected === false && (
            <span className="text-xs bg-red-800/50 text-red-300 border border-red-700 px-2 py-0.5 rounded">✗ 未连接</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => loadImages(1)}
            disabled={loading}
            className="text-sm text-gray-300 hover:text-white bg-gray-700 hover:bg-gray-600 px-3 py-1.5 rounded transition disabled:opacity-50"
          >
            {loading ? "加载中..." : "⟳ Reload All"}
          </button>
          <button
            onClick={() => setShowSettings(true)}
            className="text-sm text-gray-300 hover:text-white bg-gray-700 hover:bg-gray-600 px-3 py-1.5 rounded transition"
          >
            ⚙ 配置
          </button>
        </div>
      </div>

      {/* Registries */}
      <RegistriesList />

      {/* Filters */}
      <div className="flex items-center gap-2 mb-4">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && loadImages(1)}
          placeholder="搜索镜像名称..."
          className="bg-gray-700 text-white text-sm rounded px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500 w-56"
        />
        <select
          value={projectFilter}
          onChange={(e) => setProjectFilter(e.target.value)}
          className="bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="">全部项目</option>
          {projects.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
        <button
          onClick={() => loadImages(1)}
          className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-1.5 rounded transition"
        >搜索</button>

        <div className="ml-auto relative">
          <button
            onClick={() => setShowColPicker(!showColPicker)}
            className="text-sm text-gray-400 hover:text-white bg-gray-700 hover:bg-gray-600 px-3 py-1.5 rounded transition flex items-center gap-1"
          >
            Columns ▾
          </button>
          {showColPicker && (
            <ColumnPicker
              visible={visibleCols}
              onChange={setVisibleCols}
              onClose={() => setShowColPicker(false)}
            />
          )}
        </div>
      </div>

      {/* Stats row */}
      <div className="flex items-center gap-4 mb-3 text-xs text-gray-500">
        <span>共 <span className="text-white font-medium">{total}</span> 个仓库</span>
        <span>本页 <span className="text-white font-medium">{repos.length}</span> 条</span>
        {totalPages > 1 && <span>第 {page} / {totalPages} 页</span>}
      </div>

      {/* Table */}
      <div className="bg-gray-800 rounded-lg overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-gray-500 text-sm">加载中...</div>
        ) : connected === false ? (
          <div className="p-10 text-center">
            <p className="text-red-400 text-sm mb-2">无法连接到 Harbor</p>
            <button onClick={() => setShowSettings(true)}
              className="text-blue-400 hover:text-blue-300 text-sm transition">点击配置 Harbor 连接</button>
          </div>
        ) : repos.length === 0 ? (
          <div className="p-10 text-center text-gray-500 text-sm">无匹配仓库</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-700 text-xs text-gray-400">
                  {visibleCols.map((key) => {
                    const col = ALL_COLUMNS.find((c) => c.key === key)!;
                    return (
                      <th key={key} className={`text-left px-3 py-2.5 font-medium whitespace-nowrap ${key === "pull_count" ? "text-right" : ""}`}>
                        {col.label}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {repos.map((repo, i) => (
                  <tr key={i} className="border-b border-gray-700/40 hover:bg-gray-700/30 transition">
                    {visibleCols.map((key) => cellValue(repo, key))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2 mt-4">
          <button
            onClick={() => loadImages(page - 1)}
            disabled={page <= 1 || loading}
            className="px-3 py-1.5 text-sm bg-gray-700 hover:bg-gray-600 text-white rounded transition disabled:opacity-40"
          >← 上一页</button>
          <div className="flex gap-1">
            {Array.from({ length: Math.min(7, totalPages) }, (_, i) => {
              const p = page <= 4 ? i + 1 : page + i - 3;
              if (p < 1 || p > totalPages) return null;
              return (
                <button key={p} onClick={() => loadImages(p)}
                  className={`w-8 h-8 text-sm rounded transition ${p === page ? "bg-blue-600 text-white" : "bg-gray-700 hover:bg-gray-600 text-gray-300"}`}>
                  {p}
                </button>
              );
            })}
          </div>
          <button
            onClick={() => loadImages(page + 1)}
            disabled={page >= totalPages || loading}
            className="px-3 py-1.5 text-sm bg-gray-700 hover:bg-gray-600 text-white rounded transition disabled:opacity-40"
          >下一页 →</button>
        </div>
      )}

      {/* Settings drawer */}
      {showSettings && (
        <SettingsDrawer
          config={config}
          onSave={(c) => { setConfig(c); setShowSettings(false); loadImages(1); }}
          onClose={() => setShowSettings(false)}
        />
      )}
    </div>
  );
}
