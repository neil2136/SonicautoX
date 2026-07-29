import { useState, useEffect, useCallback, useRef } from "react";
import { vmHostsApi, envVarTemplatesApi } from "../api/client";
import type { VMHost, VMHostCreate, EnvVarTemplate, HostEnvVarsFull } from "../types";
import SshTerminalModal from "../components/SshTerminalModal";

const SETUP_BADGE: Record<string, string> = {
  done: "bg-green-700 text-green-100",
  ready: "bg-green-600 text-green-100",
  running: "bg-blue-700 text-blue-100",
  failed: "bg-red-700 text-red-100",
  pending: "bg-gray-600 text-gray-200",
};

const SSH_DOT: Record<string, string> = {
  online: "bg-green-400",
  offline: "bg-red-500",
  unknown: "bg-gray-500",
};

function SshDot({ status }: { status: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className={`inline-block w-2 h-2 rounded-full ${SSH_DOT[status] ?? "bg-gray-500"}`} />
      <span className="capitalize text-xs text-gray-300">{status}</span>
    </span>
  );
}

const EMPTY: VMHostCreate = {
  name: "", type: "server", ip: "", username: "", os: "", zone: "", application: "", location: "",
};

function FormField({ label, name, type = "text", placeholder = "", form, onChange }: {
  label: string; name: keyof VMHostCreate; type?: string; placeholder?: string;
  form: VMHostCreate; onChange: (name: keyof VMHostCreate, value: string) => void;
}) {
  return (
    <div>
      <label className="block text-xs text-gray-400 mb-1">{label}</label>
      <input
        type={type}
        value={(form[name] as string) ?? ""}
        onChange={(e) => onChange(name, e.target.value)}
        placeholder={placeholder}
        className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
      />
    </div>
  );
}

// ---- Actions dropdown ----
function ActionsMenu({ onEdit, onDelete, onApplyTemplate, onViewEnvVars, onSshConnect }: {
  host?: VMHost;
  onEdit: () => void;
  onDelete: () => void;
  onApplyTemplate: () => void;
  onViewEnvVars: () => void;
  onSshConnect: () => void;
}) {
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const open = pos !== null;

  useEffect(() => {
    if (!open) return;
    const handler = (e: MouseEvent) => {
      const t = e.target as globalThis.Node;
      if (btnRef.current?.contains(t) || menuRef.current?.contains(t)) return;
      setPos(null);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [open]);

  const toggle = () => {
    if (open) { setPos(null); return; }
    if (!btnRef.current) return;
    const rect = btnRef.current.getBoundingClientRect();
    setPos({ top: rect.bottom + 4, left: rect.right - 176 });
  };

  return (
    <>
      <button
        ref={btnRef}
        onClick={toggle}
        className="w-7 h-7 flex items-center justify-center rounded border border-gray-600 hover:border-gray-400 text-gray-400 hover:text-white transition text-base leading-none"
        title="操作"
      >
        ⋮
      </button>
      {open && pos && (
        <div
          ref={menuRef}
          style={{ position: "fixed", top: pos.top, left: pos.left, zIndex: 9999, width: 176 }}
          className="bg-gray-800 border border-gray-600 rounded shadow-xl py-1"
        >
          <button
            className="w-full text-left px-4 py-2 text-sm text-gray-200 hover:bg-gray-700 transition"
            onClick={() => { setPos(null); onSshConnect(); }}
          >
            SSH Connect
          </button>
          <button
            className="w-full text-left px-4 py-2 text-sm text-gray-200 hover:bg-gray-700 transition"
            onClick={() => { setPos(null); onApplyTemplate(); }}
          >
            Apply Env Template
          </button>
          <button
            className="w-full text-left px-4 py-2 text-sm text-gray-200 hover:bg-gray-700 transition"
            onClick={() => { setPos(null); onViewEnvVars(); }}
          >
            View Env Vars
          </button>
          <button
            className="w-full text-left px-4 py-2 text-sm text-gray-200 hover:bg-gray-700 transition"
            onClick={() => { setPos(null); onEdit(); }}
          >
            Edit
          </button>
          <button
            className="w-full text-left px-4 py-2 text-sm text-red-400 hover:bg-gray-700 transition"
            onClick={() => { setPos(null); onDelete(); }}
          >
            Delete
          </button>
        </div>
      )}
    </>
  );
}

// ---- Apply Env Template Modal ----
function ApplyEnvTemplateModal({ host, onClose, onSuccess }: {
  host: VMHost;
  onClose: () => void;
  onSuccess: () => void;
}) {
  const [templates, setTemplates] = useState<EnvVarTemplate[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [applying, setApplying] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    envVarTemplatesApi.list().then((list) => {
      setTemplates(list);
      if (list.length > 0) setSelectedId(list[0].id);
    }).catch(() => {});
  }, []);

  const selected = templates.find((t) => t.id === selectedId) ?? null;

  const handleApply = async () => {
    if (!selectedId) return;
    setApplying(true);
    setError("");
    try {
      await vmHostsApi.applyEnvTemplate(host.id, selectedId);
      onSuccess();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "应用失败");
    } finally {
      setApplying(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg p-6 w-full max-w-lg shadow-2xl max-h-[90vh] overflow-y-auto text-gray-900">
        <h2 className="text-lg font-semibold mb-1">Apply Environment Variable Template</h2>
        <p className="text-sm text-gray-500 mb-4">
          Host: <span className="font-medium text-blue-600">{host.name}_{host.ip}</span>
          <br />
          This will push the selected template&apos;s environment variables to this host and its containers.
        </p>

        <div className="mb-3">
          <label className="block text-sm font-medium text-gray-700 mb-1">Select Template</label>
          <select
            value={selectedId ?? ""}
            onChange={(e) => setSelectedId(Number(e.target.value))}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {templates.map((t) => (
              <option key={t.id} value={t.id}>{t.name}</option>
            ))}
            {templates.length === 0 && <option value="">暂无模板</option>}
          </select>
        </div>

        {selected && (selected.variables ?? []).length > 0 && (
          <div className="border border-gray-200 rounded overflow-hidden mb-4">
            <div className="bg-gray-50 px-3 py-2 text-xs text-gray-500 font-medium">
              {selected.variables!.length} variables in this template:
            </div>
            <div className="max-h-44 overflow-y-auto">
              {selected.variables!.map((v, i) => (
                <div key={i} className="flex items-center px-3 py-1.5 border-t border-gray-100 text-sm">
                  <span className="font-mono font-semibold text-gray-800 w-1/2 truncate">{v.key}</span>
                  <span className="text-gray-400 mx-2">→</span>
                  <span className="font-mono text-gray-600 flex-1 truncate">{v.value}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {error && (
          <div className="text-red-600 text-xs bg-red-50 border border-red-200 rounded px-3 py-2 mb-3">{error}</div>
        )}

        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-sm text-gray-600 border border-gray-300 rounded hover:bg-gray-50 transition"
          >
            Cancel
          </button>
          <button
            onClick={handleApply}
            disabled={applying || !selectedId}
            className="px-5 py-2 text-sm bg-green-600 hover:bg-green-700 text-white rounded transition disabled:opacity-50"
          >
            {applying ? "Applying..." : "Apply Template"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ---- View Env Vars Modal ----
function ViewEnvVarsModal({ host, onClose }: { host: VMHost; onClose: () => void }) {
  const [data, setData] = useState<HostEnvVarsFull | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    vmHostsApi.getEnvVarsFull(host.id)
      .then(setData)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "加载失败"))
      .finally(() => setLoading(false));
  }, [host.id]);

  const hostEntries = data ? Object.entries(data.host_env_vars) : [];

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg p-6 w-full max-w-2xl shadow-2xl max-h-[90vh] flex flex-col text-gray-900">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold">Environment Variables — {host.name}_{host.ip}</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 text-xl leading-none">✕</button>
        </div>

        {loading && <div className="text-sm text-gray-500 py-8 text-center">加载中...</div>}
        {error && <div className="text-red-600 text-sm py-4">{error}</div>}

        {data && (
          <div className="overflow-y-auto flex-1 space-y-4">
            {/* Host env vars */}
            <div>
              <h3 className="text-sm font-semibold text-gray-700 mb-2">Host Environment Variables</h3>
              {hostEntries.length === 0 ? (
                <p className="text-xs text-gray-400">暂无环境变量</p>
              ) : (
                <div className="border border-gray-200 rounded overflow-hidden">
                  <div className="grid grid-cols-2 bg-gray-50 px-3 py-1.5 text-xs font-medium text-gray-500">
                    <span>Variable</span><span>Value</span>
                  </div>
                  <div className="max-h-48 overflow-y-auto">
                    {hostEntries.map(([k, v]) => (
                      <div key={k} className="grid grid-cols-2 px-3 py-1.5 border-t border-gray-100 text-sm">
                        <span className="font-mono font-semibold text-blue-700 truncate">{k}</span>
                        <span className="font-mono text-gray-700 truncate">{v}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Container env vars */}
            {data.container_envs.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-gray-700 mb-2">
                  Container Environment Variables ({data.container_envs.length})
                </h3>
                <div className="space-y-3">
                  {data.container_envs.map((c) => (
                    <div key={c.name} className="border border-gray-200 rounded overflow-hidden">
                      <div className="bg-gray-50 px-3 py-1.5 text-xs font-semibold text-gray-700">{c.name}</div>
                      <div className="max-h-36 overflow-y-auto">
                        {c.env_vars.map((ev) => (
                          <div key={ev.key} className="grid grid-cols-2 px-3 py-1 border-t border-gray-100 text-xs">
                            <span className="font-mono font-semibold text-blue-700 truncate">{ev.key}</span>
                            <span className="font-mono text-gray-600 truncate">{ev.value}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        <div className="flex justify-end mt-4 pt-3 border-t border-gray-100">
          <button
            onClick={onClose}
            className="px-5 py-2 text-sm border border-gray-300 rounded text-gray-600 hover:bg-gray-50 transition"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

export default function HostsPage() {
  const [hosts, setHosts] = useState<VMHost[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [form, setForm] = useState<VMHostCreate>(EMPTY);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [editHost, setEditHost] = useState<VMHost | null>(null);
  const [applyTemplateHost, setApplyTemplateHost] = useState<VMHost | null>(null);
  const [viewEnvVarsHost, setViewEnvVarsHost] = useState<VMHost | null>(null);
  const [sshTarget, setSshTarget] = useState<VMHost | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setHosts(await vmHostsApi.list());
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const online = hosts.filter((h) => h.ssh_status === "online").length;
  const offline = hosts.filter((h) => h.ssh_status === "offline").length;

  const openAdd = () => { setEditHost(null); setForm(EMPTY); setError(""); setShowModal(true); };
  const openEdit = (h: VMHost) => {
    setEditHost(h);
    setForm({
      name: h.name, type: h.type ?? "server", ip: h.ip ?? "", username: h.username ?? "",
      os: h.os ?? "", zone: h.zone ?? "", application: h.application ?? "",
      location: h.location ?? "", description: h.description ?? "",
      lan_address: h.lan_address ?? "",
    });
    setError("");
    setShowModal(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) { setError("主机名不能为空"); return; }
    setSaving(true);
    setError("");
    try {
      if (editHost) {
        await vmHostsApi.update(editHost.id, form);
      } else {
        await vmHostsApi.create(form);
      }
      setShowModal(false);
      await load();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number) => {
    if (!confirm("确认删除此主机？")) return;
    try {
      await vmHostsApi.delete(id);
      await load();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "删除失败");
    }
  };



  const openSshTerminal = (h: VMHost) => {
    setSshTarget(h);
    vmHostsApi.testConnection(h.id).then(() => load()).catch(() => {});
  };

  const handleFieldChange = (name: keyof VMHostCreate, value: string) => {
    setForm((f) => ({ ...f, [name]: value }));
  };

  return (
    <div className="p-6">
      {/* Header */}
      <div className="flex items-center justify-between mb-5">
        <div>
          <h1 className="text-xl font-bold text-white">主机管理</h1>
          <p className="text-gray-500 text-xs mt-0.5">VMHosts — 物理/虚拟主机</p>
        </div>
        <button
          onClick={openAdd}
          className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-1.5 rounded transition"
        >
          + 添加主机
        </button>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-3 gap-4 mb-5">
        {[
          { label: "Total Hosts", value: hosts.length, cls: "text-white" },
          { label: "Online", value: online, cls: "text-green-400" },
          { label: "Offline", value: offline, cls: "text-red-400" },
        ].map((s) => (
          <div key={s.label} className="bg-gray-800 rounded-lg p-4">
            <p className="text-gray-400 text-xs">{s.label}</p>
            <p className={`text-2xl font-bold mt-1 ${s.cls}`}>{s.value}</p>
          </div>
        ))}
      </div>

      {/* Table */}
      <div className="bg-gray-800 rounded-lg overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-gray-500 text-sm">加载中...</div>
        ) : hosts.length === 0 ? (
          <div className="p-10 text-center text-gray-500 text-sm">暂无主机，点击"添加主机"新增</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-700 text-xs text-gray-400">
                  {["名称", "类型", "SSH IP", "LAN IP", "OS", "应用", "Zone", "位置", "Setup", "SSH状态", "Actions"].map((h) => (
                    <th key={h} className="text-left px-3 py-2.5 font-medium whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {hosts.map((h) => (
                  <tr key={h.id} className="border-b border-gray-700/50 hover:bg-gray-750 transition">
                    <td className="px-3 py-2.5 font-medium text-white whitespace-nowrap">{h.name}</td>
                    <td className="px-3 py-2.5 text-gray-300 capitalize">{h.type ?? "—"}</td>
                    <td className="px-3 py-2.5 text-gray-300 font-mono text-xs">{h.ip ?? "—"}</td>
                    <td className="px-3 py-2.5 text-gray-400 font-mono text-xs">{h.lan_address ?? "—"}</td>
                    <td className="px-3 py-2.5 text-gray-300">{h.os ?? "—"}</td>
                    <td className="px-3 py-2.5 text-gray-300">{h.application ?? "—"}</td>
                    <td className="px-3 py-2.5 text-gray-300">{h.zone ?? "—"}</td>
                    <td className="px-3 py-2.5 text-gray-400">{h.location ?? "—"}</td>
                    <td className="px-3 py-2.5">
                      <span className={`text-xs px-2 py-0.5 rounded font-medium ${SETUP_BADGE[h.setup_status] ?? "bg-gray-600 text-gray-200"}`}>
                        {h.setup_status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5">
                      <SshDot status={h.ssh_status} />
                    </td>
                    <td className="px-3 py-2.5">
                      <ActionsMenu
                        host={h}
                        onEdit={() => openEdit(h)}
                        onDelete={() => handleDelete(h.id)}
                        onApplyTemplate={() => setApplyTemplateHost(h)}
                        onViewEnvVars={() => setViewEnvVarsHost(h)}
                        onSshConnect={() => openSshTerminal(h)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Add/Edit Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
          <div className="bg-gray-800 rounded-lg p-6 w-full max-w-lg shadow-2xl max-h-[90vh] overflow-y-auto">
            <h2 className="text-lg font-semibold text-white mb-4">
              {editHost ? "编辑主机" : "添加主机"}
            </h2>
            <form onSubmit={handleSave} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <FormField label="主机名 *" name="name" placeholder="server-01" form={form} onChange={handleFieldChange} />
                <div>
                  <label className="block text-xs text-gray-400 mb-1">类型</label>
                  <select
                    value={form.type ?? "server"}
                    onChange={(e) => setForm((f) => ({ ...f, type: e.target.value }))}
                    className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
                  >
                    {["server", "vm", "baremetal", "container-host"].map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="SSH IP" name="ip" placeholder="10.0.0.1" form={form} onChange={handleFieldChange} />
                <FormField label="LAN 地址" name="lan_address" placeholder="192.168.1.1" form={form} onChange={handleFieldChange} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="SSH 用户名" name="username" placeholder="root" form={form} onChange={handleFieldChange} />
                <FormField label="SSH 密码" name="password_encrypted" type="password" placeholder="••••••" form={form} onChange={handleFieldChange} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="OS" name="os" placeholder="Ubuntu 22.04" form={form} onChange={handleFieldChange} />
                <FormField label="应用" name="application" placeholder="k8s-worker" form={form} onChange={handleFieldChange} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Zone" name="zone" placeholder="dc1" form={form} onChange={handleFieldChange} />
                <FormField label="位置" name="location" placeholder="rack-A-01" form={form} onChange={handleFieldChange} />
              </div>
              <div>
                <label className="block text-xs text-gray-400 mb-1">描述</label>
                <textarea
                  value={form.description ?? ""}
                  onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                  rows={2}
                  className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"
                />
              </div>
              {error && (
                <div className="text-red-400 text-xs bg-red-900/30 border border-red-800 rounded px-3 py-2">
                  {error}
                </div>
              )}
              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="text-sm text-gray-400 hover:text-white px-4 py-1.5 rounded transition"
                >
                  取消
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-5 py-1.5 rounded transition disabled:opacity-50"
                >
                  {saving ? "保存中..." : "保存"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Apply Env Template Modal */}
      {applyTemplateHost && (
        <ApplyEnvTemplateModal
          host={applyTemplateHost}
          onClose={() => setApplyTemplateHost(null)}
          onSuccess={async () => {
            setApplyTemplateHost(null);
            await load();
          }}
        />
      )}

      {/* View Env Vars Modal */}
      {viewEnvVarsHost && (
        <ViewEnvVarsModal
          host={viewEnvVarsHost}
          onClose={() => setViewEnvVarsHost(null)}
        />
      )}

      {/* SSH Terminal */}
      {sshTarget && (
        <SshTerminalModal
          title={`${sshTarget.name}_${sshTarget.ip ?? ""}`}
          wsUrl={`ws://${window.location.host}/ws/ssh/vmhost/${sshTarget.id}?token=${localStorage.getItem("access_token") ?? ""}`}
          onClose={() => setSshTarget(null)}
        />
      )}
    </div>
  );
}
