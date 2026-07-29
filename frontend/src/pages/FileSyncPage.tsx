import { useState, useEffect, useCallback, useRef } from "react";
import { api } from "../api/client";

interface FileSyncFolder {
  id: number;
  name: string;
  local_path: string;
  description?: string;
  is_active: boolean;
  hosts: Array<{ host: string; user?: string; path?: string }>;
  created_at: string;
}

interface FileEntry {
  name: string;
  size: number;
  is_dir: boolean;
  modified: string;
}

interface LsyncdStatus {
  status: string;
  base_path: string;
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)}MB`;
}

export default function FileSyncPage() {
  const [folders, setFolders] = useState<FileSyncFolder[]>([]);
  const [status, setStatus] = useState<LsyncdStatus | null>(null);
  const [selectedFolder, setSelectedFolder] = useState<FileSyncFolder | null>(null);
  const [files, setFiles] = useState<FileEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [showAddFolder, setShowAddFolder] = useState(false);
  const [newFolder, setNewFolder] = useState({ name: "", local_path: "", description: "" });
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadFolders = useCallback(async () => {
    setLoading(true);
    try {
      const [foldersData, statusData] = await Promise.all([
        api.get<FileSyncFolder[]>("/lsyncd/folders"),
        api.get<LsyncdStatus>("/lsyncd/status"),
      ]);
      setFolders(foldersData);
      setStatus(statusData);
    } catch { setFolders([]); }
    finally { setLoading(false); }
  }, []);

  const loadFiles = useCallback(async (folder: FileSyncFolder) => {
    try {
      const data = await api.get<{ files: FileEntry[] }>(`/lsyncd/files/${folder.name}`);
      setFiles(data.files);
    } catch { setFiles([]); }
  }, []);

  useEffect(() => { loadFolders(); }, [loadFolders]);

  useEffect(() => {
    if (selectedFolder) loadFiles(selectedFolder);
    else setFiles([]);
  }, [selectedFolder, loadFiles]);

  const handleAddFolder = async () => {
    if (!newFolder.name) return;
    setSaving(true);
    try {
      await api.post("/lsyncd/folders", newFolder);
      setNewFolder({ name: "", local_path: "", description: "" });
      setShowAddFolder(false);
      await loadFolders();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "失败"); }
    finally { setSaving(false); }
  };

  const deleteFolder = async (name: string) => {
    if (!confirm(`删除文件夹 "${name}"？`)) return;
    try {
      await api.delete(`/lsyncd/folders/${name}`);
      if (selectedFolder?.name === name) setSelectedFolder(null);
      await loadFolders();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "失败"); }
  };

  const resync = async (name: string) => {
    try {
      await api.post(`/lsyncd/folders/${name}/resync`);
      alert("重新同步任务已触发");
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "失败"); }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!selectedFolder || !e.target.files?.length) return;
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", e.target.files[0]);
      await fetch(`/api/v1/lsyncd/files/${selectedFolder.name}/upload`, {
        method: "POST",
        headers: { Authorization: `Bearer ${localStorage.getItem("access_token") || ""}` },
        body: formData,
      });
      await loadFiles(selectedFolder);
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "上传失败"); }
    finally { setUploading(false); e.target.value = ""; }
  };

  const deleteFile = async (filename: string) => {
    if (!selectedFolder || !confirm(`删除文件 "${filename}"？`)) return;
    try {
      await api.delete(`/lsyncd/files/${selectedFolder.name}/${filename}`);
      await loadFiles(selectedFolder);
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "失败"); }
  };

  const restartLsyncd = async () => {
    try {
      await api.post("/lsyncd/restart");
      await loadFolders();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "失败"); }
  };

  return (
    <div className="p-6 h-full flex flex-col">
      <div className="flex items-center justify-between mb-5">
        <h1 className="text-xl font-bold text-white">File Sync</h1>
        <div className="flex items-center gap-3">
          {status && (
            <div className="flex items-center gap-2 text-sm">
              <span className={`inline-block w-2 h-2 rounded-full ${status.status === "active" ? "bg-green-500" : "bg-red-400"}`} />
              <span className="text-gray-300">lsyncd: {status.status}</span>
              <button
                onClick={restartLsyncd}
                className="text-xs text-blue-400 hover:text-blue-300 transition"
              >重启</button>
            </div>
          )}
        </div>
      </div>

      <div className="flex-1 flex gap-4 overflow-hidden">
        {/* Folders panel */}
        <div className="w-72 flex flex-col overflow-hidden">
          <div className="flex items-center justify-between mb-3">
            <span className="text-gray-300 text-sm font-medium">同步文件夹</span>
            <button
              onClick={() => setShowAddFolder(!showAddFolder)}
              className="text-xs bg-blue-600 text-white px-3 py-1 rounded hover:bg-blue-700 transition"
            >+ 添加</button>
          </div>

          {showAddFolder && (
            <div className="bg-gray-800 border border-gray-700 rounded-lg p-3 mb-3">
              <input
                placeholder="文件夹名称 *"
                value={newFolder.name}
                onChange={(e) => setNewFolder((p) => ({ ...p, name: e.target.value }))}
                className="w-full bg-gray-700 border border-gray-600 text-white rounded px-2 py-1.5 text-sm mb-2 focus:outline-none"
              />
              <input
                placeholder="本地路径（可选）"
                value={newFolder.local_path}
                onChange={(e) => setNewFolder((p) => ({ ...p, local_path: e.target.value }))}
                className="w-full bg-gray-700 border border-gray-600 text-white rounded px-2 py-1.5 text-sm mb-2 focus:outline-none"
              />
              <input
                placeholder="描述（可选）"
                value={newFolder.description}
                onChange={(e) => setNewFolder((p) => ({ ...p, description: e.target.value }))}
                className="w-full bg-gray-700 border border-gray-600 text-white rounded px-2 py-1.5 text-sm mb-2 focus:outline-none"
              />
              <div className="flex gap-2">
                <button
                  onClick={handleAddFolder}
                  disabled={saving || !newFolder.name}
                  className="flex-1 text-sm bg-blue-600 text-white py-1 rounded hover:bg-blue-700 disabled:opacity-50 transition"
                >{saving ? "..." : "保存"}</button>
                <button
                  onClick={() => setShowAddFolder(false)}
                  className="text-sm text-gray-400 px-2 hover:text-white transition"
                >取消</button>
              </div>
            </div>
          )}

          <div className="flex-1 overflow-y-auto space-y-1">
            {loading ? (
              <div className="text-gray-500 text-sm py-4 text-center">加载中...</div>
            ) : folders.map((f) => (
              <div
                key={f.id}
                onClick={() => setSelectedFolder(selectedFolder?.id === f.id ? null : f)}
                className={`px-3 py-2 rounded cursor-pointer transition ${
                  selectedFolder?.id === f.id
                    ? "bg-blue-600/20 border border-blue-600/40 text-white"
                    : "hover:bg-gray-800 text-gray-300"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="text-lg">📁</span>
                    <div>
                      <div className="text-sm font-medium">{f.name}</div>
                      <div className="text-xs text-gray-500">{f.hosts?.length || 0} hosts</div>
                    </div>
                  </div>
                  <div className="flex gap-1">
                    <button
                      onClick={(e) => { e.stopPropagation(); resync(f.name); }}
                      className="text-xs text-blue-400 hover:text-blue-300 px-1"
                      title="重新同步"
                    >↻</button>
                    <button
                      onClick={(e) => { e.stopPropagation(); deleteFolder(f.name); }}
                      className="text-xs text-red-400 hover:text-red-300 px-1"
                    >×</button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Files panel */}
        <div className="flex-1 flex flex-col overflow-hidden bg-gray-800 rounded-xl border border-gray-700">
          {!selectedFolder ? (
            <div className="flex-1 flex items-center justify-center text-gray-500 text-sm">
              选择左侧文件夹查看文件
            </div>
          ) : (
            <>
              <div className="px-4 py-3 border-b border-gray-700 flex items-center justify-between">
                <div>
                  <span className="text-white font-medium">{selectedFolder.name}</span>
                  <span className="text-gray-400 text-xs ml-2">{selectedFolder.local_path}</span>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    ref={fileInputRef}
                    type="file"
                    className="hidden"
                    onChange={handleUpload}
                  />
                  <button
                    onClick={() => fileInputRef.current?.click()}
                    disabled={uploading}
                    className="text-xs bg-blue-600 text-white px-3 py-1 rounded hover:bg-blue-700 disabled:opacity-50 transition"
                  >{uploading ? "上传中..." : "上传文件"}</button>
                </div>
              </div>

              {/* Hosts */}
              {selectedFolder.hosts?.length > 0 && (
                <div className="px-4 py-2 border-b border-gray-700 flex items-center gap-2 flex-wrap">
                  <span className="text-gray-400 text-xs">同步至:</span>
                  {selectedFolder.hosts.map((h, i) => (
                    <span key={i} className="bg-gray-700 text-gray-300 text-xs px-2 py-0.5 rounded">
                      {h.user ? `${h.user}@${h.host}` : h.host}
                    </span>
                  ))}
                </div>
              )}

              <div className="flex-1 overflow-y-auto">
                {files.length === 0 ? (
                  <div className="flex items-center justify-center h-32 text-gray-500 text-sm">暂无文件</div>
                ) : (
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-gray-400 text-xs border-b border-gray-700">
                        <th className="text-left px-4 py-2">名称</th>
                        <th className="text-left px-4 py-2">大小</th>
                        <th className="text-left px-4 py-2">修改时间</th>
                        <th className="px-4 py-2"></th>
                      </tr>
                    </thead>
                    <tbody>
                      {files.map((f) => (
                        <tr key={f.name} className="border-b border-gray-700/50 hover:bg-gray-700/30 transition">
                          <td className="px-4 py-2 text-gray-200 flex items-center gap-2">
                            <span>{f.is_dir ? "📁" : "📄"}</span>
                            <span>{f.name}</span>
                          </td>
                          <td className="px-4 py-2 text-gray-400">{f.is_dir ? "—" : formatSize(f.size)}</td>
                          <td className="px-4 py-2 text-gray-400 text-xs">
                            {new Date(f.modified).toLocaleString()}
                          </td>
                          <td className="px-4 py-2 text-right">
                            {!f.is_dir && (
                              <div className="flex items-center justify-end gap-2">
                                <a
                                  href={`/api/v1/lsyncd/files/${selectedFolder.name}/download/${f.name}`}
                                  className="text-xs text-blue-400 hover:text-blue-300"
                                  target="_blank" rel="noopener noreferrer"
                                >下载</a>
                                <button
                                  onClick={() => deleteFile(f.name)}
                                  className="text-xs text-red-400 hover:text-red-300"
                                >删除</button>
                              </div>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
