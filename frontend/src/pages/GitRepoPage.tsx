import { useState, useEffect, useCallback } from "react";
import { api } from "../api/client";

interface GitRepo {
  id: number;
  name: string;
  local_path: string;
  remote_url?: string;
  branch?: string;
  auto_pull: boolean;
  status?: string;
  last_sync_at?: string;
  created_at: string;
}

interface GitStatus {
  branch: string;
  status: string;
  recent_commits: string[];
  is_dirty: boolean;
  path: string;
}

interface GitLog {
  commits: string[];
}

interface TreeEntry {
  name: string;
  type: "file" | "dir";
  path: string;
}

function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "—";
  const s = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export default function GitRepoPage() {
  const [repos, setRepos] = useState<GitRepo[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<GitRepo | null>(null);
  const [gitStatus, setGitStatus] = useState<GitStatus | null>(null);
  const [gitLog, setGitLog] = useState<GitLog | null>(null);
  const [tree, setTree] = useState<TreeEntry[]>([]);
  const [treePath, setTreePath] = useState(".");
  const [fileContent, setFileContent] = useState<{ path: string; content: string } | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [newRepo, setNewRepo] = useState({ name: "", local_path: "", remote_url: "", branch: "main", username: "", token: "" });
  const [saving, setSaving] = useState(false);
  const [commitMsg, setCommitMsg] = useState("");
  const [opResult, setOpResult] = useState<{ stdout: string; stderr: string; exit_code: number } | null>(null);

  const loadRepos = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get<GitRepo[]>("/git/repositories");
      setRepos(data);
    } catch { setRepos([]); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { loadRepos(); }, [loadRepos]);

  const selectRepo = async (repo: GitRepo) => {
    setSelected(repo);
    setTreePath(".");
    setFileContent(null);
    setOpResult(null);
    try {
      const [s, l, t] = await Promise.all([
        api.get<GitStatus>(`/git/repositories/${repo.id}/status`),
        api.get<GitLog>(`/git/repositories/${repo.id}/log`),
        api.get<{ entries: TreeEntry[] }>(`/git/repositories/${repo.id}/tree?path=.`),
      ]);
      setGitStatus(s);
      setGitLog(l);
      setTree(t.entries);
    } catch { setGitStatus(null); setGitLog(null); setTree([]); }
  };

  const browseTree = async (path: string) => {
    if (!selected) return;
    setTreePath(path);
    setFileContent(null);
    try {
      const t = await api.get<{ entries: TreeEntry[] }>(`/git/repositories/${selected.id}/tree?path=${encodeURIComponent(path)}`);
      setTree(t.entries);
    } catch { setTree([]); }
  };

  const openFile = async (path: string) => {
    if (!selected) return;
    try {
      const f = await api.get<{ path: string; content: string }>(`/git/repositories/${selected.id}/file?path=${encodeURIComponent(path)}`);
      setFileContent(f);
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "无法读取文件"); }
  };

  const handleAdd = async () => {
    if (!newRepo.name) return;
    setSaving(true);
    try {
      await api.post("/git/repositories", newRepo);
      setShowAdd(false);
      setNewRepo({ name: "", local_path: "", remote_url: "", branch: "main", username: "", token: "" });
      await loadRepos();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "失败"); }
    finally { setSaving(false); }
  };

  const deleteRepo = async (id: number) => {
    if (!confirm("删除该仓库记录？（本地文件不会被删除）")) return;
    try {
      await api.delete(`/git/repositories/${id}`);
      if (selected?.id === id) setSelected(null);
      await loadRepos();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "失败"); }
  };

  const gitOp = async (endpoint: string, body?: object) => {
    if (!selected) return;
    setOpResult(null);
    try {
      const r = await api.post<{ stdout: string; stderr: string; exit_code: number }>(
        `/git/repositories/${selected.id}/${endpoint}`,
        body ?? {}
      );
      setOpResult(r);
      await selectRepo(selected);
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "操作失败"); }
  };

  return (
    <div className="p-6 h-full flex flex-col">
      <div className="flex items-center justify-between mb-5">
        <h1 className="text-xl font-bold text-white">Git Repository</h1>
        <button
          onClick={() => setShowAdd(!showAdd)}
          className="text-sm bg-blue-600 text-white px-4 py-1.5 rounded hover:bg-blue-700 transition"
        >+ 添加仓库</button>
      </div>

      {showAdd && (
        <div className="bg-gray-800 border border-gray-700 rounded-lg p-4 mb-4">
          <h3 className="text-white text-sm font-semibold mb-3">新建仓库</h3>
          <div className="grid grid-cols-2 gap-3">
            {[
              { key: "name", label: "名称 *", placeholder: "my-repo" },
              { key: "local_path", label: "本地路径", placeholder: "/opt/repos/my-repo" },
              { key: "remote_url", label: "远程地址", placeholder: "https://gitlab.example.com/..." },
              { key: "branch", label: "分支", placeholder: "main" },
              { key: "username", label: "用户名", placeholder: "git user" },
              { key: "token", label: "Token", placeholder: "access token" },
            ].map(({ key, label, placeholder }) => (
              <div key={key}>
                <label className="text-gray-400 text-xs mb-1 block">{label}</label>
                <input
                  type={key === "token" ? "password" : "text"}
                  placeholder={placeholder}
                  value={(newRepo as Record<string, string>)[key]}
                  onChange={(e) => setNewRepo((p) => ({ ...p, [key]: e.target.value }))}
                  className="w-full bg-gray-700 border border-gray-600 text-white rounded px-2 py-1.5 text-sm focus:outline-none"
                />
              </div>
            ))}
          </div>
          <div className="flex gap-2 mt-3">
            <button
              onClick={handleAdd}
              disabled={saving || !newRepo.name}
              className="text-sm bg-blue-600 text-white px-4 py-1.5 rounded hover:bg-blue-700 disabled:opacity-50 transition"
            >{saving ? "保存中..." : "创建"}</button>
            <button
              onClick={() => setShowAdd(false)}
              className="text-sm text-gray-400 px-3 hover:text-white transition"
            >取消</button>
          </div>
        </div>
      )}

      <div className="flex-1 flex gap-4 overflow-hidden">
        {/* Repo list */}
        <div className="w-64 flex flex-col overflow-y-auto space-y-1">
          {loading ? (
            <div className="text-gray-500 text-sm py-4 text-center">加载中...</div>
          ) : repos.length === 0 ? (
            <div className="text-gray-500 text-sm py-4 text-center">暂无仓库</div>
          ) : repos.map((r) => (
            <div
              key={r.id}
              onClick={() => selectRepo(r)}
              className={`px-3 py-2.5 rounded cursor-pointer transition ${
                selected?.id === r.id
                  ? "bg-blue-600/20 border border-blue-600/40 text-white"
                  : "hover:bg-gray-800 text-gray-300"
              }`}
            >
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-sm font-medium">📦 {r.name}</div>
                  <div className="text-xs text-gray-500 mt-0.5">{r.branch || "main"} · {timeAgo(r.last_sync_at)}</div>
                </div>
                <button
                  onClick={(e) => { e.stopPropagation(); deleteRepo(r.id); }}
                  className="text-xs text-red-400 hover:text-red-300 px-1"
                >×</button>
              </div>
            </div>
          ))}
        </div>

        {/* Detail panel */}
        {!selected ? (
          <div className="flex-1 flex items-center justify-center text-gray-500 text-sm bg-gray-800 rounded-xl border border-gray-700">
            选择左侧仓库查看详情
          </div>
        ) : (
          <div className="flex-1 flex flex-col overflow-hidden bg-gray-800 rounded-xl border border-gray-700">
            {/* Repo header */}
            <div className="px-4 py-3 border-b border-gray-700 flex items-center justify-between">
              <div>
                <span className="text-white font-semibold">{selected.name}</span>
                <span className="text-gray-400 text-xs ml-2">{selected.local_path}</span>
                {gitStatus && (
                  <span className={`ml-2 text-xs px-1.5 py-0.5 rounded ${gitStatus.is_dirty ? "bg-yellow-800/50 text-yellow-300" : "bg-green-800/50 text-green-300"}`}>
                    {gitStatus.is_dirty ? "dirty" : "clean"} · {gitStatus.branch}
                  </span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => gitOp("pull")}
                  className="text-xs bg-gray-700 text-gray-200 px-2.5 py-1 rounded hover:bg-gray-600 transition"
                >Pull</button>
                <button
                  onClick={() => gitOp("push")}
                  className="text-xs bg-gray-700 text-gray-200 px-2.5 py-1 rounded hover:bg-gray-600 transition"
                >Push</button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-4">
              {/* Commit section */}
              <div className="flex gap-2">
                <input
                  placeholder="Commit message..."
                  value={commitMsg}
                  onChange={(e) => setCommitMsg(e.target.value)}
                  className="flex-1 bg-gray-700 border border-gray-600 text-white rounded px-3 py-1.5 text-sm focus:outline-none"
                />
                <button
                  onClick={() => { gitOp("commit", { message: commitMsg || "Auto-commit by SonicAutoX" }); setCommitMsg(""); }}
                  className="text-xs bg-blue-600 text-white px-3 py-1.5 rounded hover:bg-blue-700 transition"
                >Commit</button>
              </div>

              {/* Op result */}
              {opResult && (
                <div className={`rounded p-2 text-xs font-mono whitespace-pre-wrap ${opResult.exit_code === 0 ? "bg-green-950/30 text-green-300" : "bg-red-950/30 text-red-300"}`}>
                  {opResult.stdout || opResult.stderr || "(no output)"}
                </div>
              )}

              <div className="grid grid-cols-2 gap-4">
                {/* File tree */}
                <div>
                  <div className="text-gray-400 text-xs mb-2 flex items-center gap-2">
                    <span>📂 文件树</span>
                    {treePath !== "." && (
                      <button onClick={() => browseTree(".")} className="text-blue-400 hover:text-blue-300">根目录</button>
                    )}
                    <span className="text-gray-600">{treePath}</span>
                  </div>
                  <div className="space-y-0.5">
                    {tree.map((entry) => (
                      <div
                        key={entry.path}
                        onClick={() => entry.type === "dir" ? browseTree(entry.path) : openFile(entry.path)}
                        className="flex items-center gap-2 px-2 py-1 rounded hover:bg-gray-700/50 cursor-pointer text-sm text-gray-300"
                      >
                        <span>{entry.type === "dir" ? "📁" : "📄"}</span>
                        <span>{entry.name}</span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Recent commits */}
                <div>
                  <div className="text-gray-400 text-xs mb-2">📋 最近提交</div>
                  <div className="space-y-1 font-mono text-xs text-gray-300">
                    {(gitLog?.commits || []).map((c, i) => (
                      <div key={i} className="bg-gray-700/30 px-2 py-1 rounded truncate">{c}</div>
                    ))}
                    {(gitLog?.commits || []).length === 0 && (
                      <div className="text-gray-500">暂无提交记录</div>
                    )}
                  </div>
                </div>
              </div>

              {/* File content */}
              {fileContent && (
                <div>
                  <div className="text-gray-400 text-xs mb-2">📄 {fileContent.path}</div>
                  <pre className="bg-gray-900 rounded p-3 text-xs text-gray-300 font-mono overflow-auto max-h-64 whitespace-pre-wrap">
                    {fileContent.content}
                  </pre>
                </div>
              )}

              {/* Git status */}
              {gitStatus?.status && (
                <div>
                  <div className="text-gray-400 text-xs mb-2">📊 工作区状态</div>
                  <pre className="bg-gray-900 rounded p-2 text-xs text-yellow-300 font-mono whitespace-pre-wrap">{gitStatus.status}</pre>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
