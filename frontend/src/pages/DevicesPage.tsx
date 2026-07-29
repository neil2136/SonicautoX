import { useState, useEffect, useCallback, useRef } from "react";
import { nodesApi } from "../api/client";
import type { Node as DeviceNode, NodeCreate } from "../types";
import SshTerminalModal from "../components/SshTerminalModal";

const TABS = [
  { key: "firewall", label: "Appliances", node_type: "firewall" },
  { key: "switch", label: "Switches", node_type: "switch" },
  { key: "router", label: "Routers", node_type: "router" },
] as const;

const STATUS_BADGE: Record<string, string> = {
  available: "bg-green-700/60 text-green-200",
  pending:   "bg-gray-600/80 text-gray-300",
  reserved:  "bg-yellow-700/60 text-yellow-200",
  "in-use":  "bg-blue-700/60 text-blue-200",
};

type TabKey = (typeof TABS)[number]["key"];

const EMPTY = (node_type: string): NodeCreate => ({
  name: "", node_type, ip_address: "", ssh_username: "",
  location: "", model: "", firmware: "", description: "", physical: false,
});

function FormField({ label, name, type = "text", placeholder = "", form, onChange }: {
  label: string; name: keyof NodeCreate; type?: string; placeholder?: string;
  form: NodeCreate; onChange: (name: keyof NodeCreate, value: string) => void;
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

function ActionsMenu({ node, onEdit, onDelete, onSshConnect }: {
  node: DeviceNode;
  onEdit: () => void;
  onDelete: () => void;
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
      if (
        btnRef.current?.contains(t) ||
        menuRef.current?.contains(t)
      ) return;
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

  const openLoginPage = () => {
    const ip = node.ip_address;
    if (ip) window.open(`https://${ip}`, "_blank");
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
            onClick={() => { setPos(null); openLoginPage(); }}
          >
            Open Login Page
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

export default function DevicesPage() {
  const [activeTab, setActiveTab] = useState<TabKey>("firewall");
  const [nodes, setNodes] = useState<DeviceNode[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [editNode, setEditNode] = useState<DeviceNode | null>(null);
  const [form, setForm] = useState<NodeCreate>(EMPTY("firewall"));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [sshTarget, setSshTarget] = useState<{ id: number; name: string } | null>(null);

  const currentTab = TABS.find((t) => t.key === activeTab)!;
  const filtered = nodes.filter((n) => n.node_type === currentTab.node_type);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setNodes(await nodesApi.list());
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const openAdd = () => {
    setEditNode(null);
    setForm(EMPTY(currentTab.node_type));
    setError("");
    setShowModal(true);
  };

  const openEdit = (n: DeviceNode) => {
    setEditNode(n);
    setForm({
      name: n.name, node_type: n.node_type,
      ip_address: n.ip_address ?? "", ssh_username: n.ssh_username ?? "",
      location: n.location ?? "", model: n.model ?? "",
      firmware: n.firmware ?? "", description: n.description ?? "",
      serial_number: n.serial_number ?? "", asset_tag: n.asset_tag ?? "",
      physical: n.physical ?? false,
    });
    setError("");
    setShowModal(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) { setError("设备名不能为空"); return; }
    setSaving(true); setError("");
    try {
      if (editNode) {
        await nodesApi.update(editNode.id, form);
      } else {
        await nodesApi.create(form);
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
    if (!confirm("确认删除此设备？")) return;
    try {
      await nodesApi.delete(id);
      await load();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "删除失败");
    }
  };

  const openSshTerminal = (n: DeviceNode) => {
    setSshTarget({ id: n.id, name: n.name });
    nodesApi.patchReservation(n.id, "available").then(() => load()).catch(() => {});
  };

  const handleFieldChange = (name: keyof NodeCreate, value: string) => {
    setForm((f) => ({ ...f, [name]: value }));
  };

  const tabCounts = Object.fromEntries(
    TABS.map((t) => [t.key, nodes.filter((n) => n.node_type === t.node_type).length])
  );

  return (
    <div className="p-6">
      {/* Header */}
      <div className="flex items-center justify-between mb-5">
        <div>
          <h1 className="text-xl font-bold text-white">设备管理</h1>
          <p className="text-gray-500 text-xs mt-0.5">防火墙、交换机、路由器</p>
        </div>
        <button
          onClick={openAdd}
          className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-1.5 rounded transition"
        >
          + 添加{currentTab.label}
        </button>
      </div>

      {/* Tabs */}
      <div className="flex gap-1 mb-4 border-b border-gray-700">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className={`px-4 py-2 text-sm font-medium transition border-b-2 -mb-px ${
              activeTab === tab.key
                ? "border-blue-500 text-white"
                : "border-transparent text-gray-400 hover:text-gray-200"
            }`}
          >
            {tab.label}
            <span className="ml-1.5 text-xs bg-gray-700 px-1.5 py-0.5 rounded-full">
              {tabCounts[tab.key] ?? 0}
            </span>
          </button>
        ))}
      </div>

      {/* Table */}
      <div className="bg-gray-800 rounded-lg overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-gray-500 text-sm">加载中...</div>
        ) : filtered.length === 0 ? (
          <div className="p-10 text-center text-gray-500 text-sm">
            暂无{currentTab.label}，点击"添加"新增
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-700 text-xs text-gray-400">
                  {["名称", "管理 IP", "型号", "固件", "位置", "物理", "Status", "描述", "Actions"].map((h) => (
                    <th key={h} className="text-left px-3 py-2.5 font-medium whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filtered.map((n) => (
                  <tr key={n.id} className="border-b border-gray-700/50 hover:bg-gray-750 transition">
                    <td className="px-3 py-2.5 font-medium text-white whitespace-nowrap">{n.name}</td>
                    <td className="px-3 py-2.5 text-gray-300 font-mono text-xs">{n.ip_address ?? "—"}</td>
                    <td className="px-3 py-2.5 text-gray-300">{n.model ?? "—"}</td>
                    <td className="px-3 py-2.5 text-gray-400 text-xs">{n.firmware ?? "—"}</td>
                    <td className="px-3 py-2.5 text-gray-400">{n.location ?? "—"}</td>
                    <td className="px-3 py-2.5 text-center">
                      <span className={`text-xs ${n.physical ? "text-green-400" : "text-gray-600"}`}>
                        {n.physical ? "✓" : "—"}
                      </span>
                    </td>
                    <td className="px-3 py-2.5">
                      <span className={`text-xs px-2 py-0.5 rounded font-medium ${STATUS_BADGE[n.reservation_status ?? "pending"] ?? "bg-gray-600 text-gray-300"}`}>
                        {n.reservation_status ?? "pending"}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-gray-500 text-xs max-w-[160px] truncate">{n.description ?? "—"}</td>
                    <td className="px-3 py-2.5">
                      <ActionsMenu
                        node={n}
                        onEdit={() => openEdit(n)}
                        onDelete={() => handleDelete(n.id)}
                        onSshConnect={() => openSshTerminal(n)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* SSH Terminal */}
      {sshTarget && (
        <SshTerminalModal
          title={sshTarget.name}
          wsUrl={`ws://${window.location.host}/ws/ssh/node/${sshTarget.id}?token=${localStorage.getItem("access_token") ?? ""}`}
          onClose={() => setSshTarget(null)}
        />
      )}

      {/* Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50">
          <div className="bg-gray-800 rounded-lg p-6 w-full max-w-lg shadow-2xl max-h-[90vh] overflow-y-auto">
            <h2 className="text-lg font-semibold text-white mb-4">
              {editNode ? `编辑 ${currentTab.label.slice(0, -1)}` : `添加 ${currentTab.label.slice(0, -1)}`}
            </h2>
            <form onSubmit={handleSave} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <FormField label="设备名 *" name="name" placeholder="fw-core-01" form={form} onChange={handleFieldChange} />
                <FormField label="管理 IP" name="ip_address" placeholder="10.0.0.1" form={form} onChange={handleFieldChange} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="SSH 用户名" name="ssh_username" placeholder="admin" form={form} onChange={handleFieldChange} />
                <FormField label="SSH 密码" name="ssh_password" type="password" placeholder="••••••" form={form} onChange={handleFieldChange} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="型号" name="model" placeholder="ASA 5505" form={form} onChange={handleFieldChange} />
                <FormField label="固件版本" name="firmware" placeholder="9.16.4" form={form} onChange={handleFieldChange} />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <FormField label="位置" name="location" placeholder="rack-A-01" form={form} onChange={handleFieldChange} />
                <FormField label="序列号" name="serial_number" placeholder="FCH1234X0AB" form={form} onChange={handleFieldChange} />
              </div>
              <FormField label="资产标签" name="asset_tag" placeholder="IT-00123" form={form} onChange={handleFieldChange} />
              <div>
                <label className="block text-xs text-gray-400 mb-1">描述</label>
                <textarea
                  value={form.description ?? ""}
                  onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                  rows={2}
                  className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none"
                />
              </div>
              <label className="flex items-center gap-2 text-sm text-gray-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.physical ?? false}
                  onChange={(e) => setForm((f) => ({ ...f, physical: e.target.checked }))}
                  className="accent-blue-500"
                />
                物理设备
              </label>
              {error && (
                <div className="text-red-400 text-xs bg-red-900/30 border border-red-800 rounded px-3 py-2">{error}</div>
              )}
              <div className="flex justify-end gap-2 pt-1">
                <button type="button" onClick={() => setShowModal(false)}
                  className="text-sm text-gray-400 hover:text-white px-4 py-1.5 rounded transition">
                  取消
                </button>
                <button type="submit" disabled={saving}
                  className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-5 py-1.5 rounded transition disabled:opacity-50">
                  {saving ? "保存中..." : "保存"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
