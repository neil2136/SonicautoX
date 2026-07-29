import { useState, useEffect, useCallback, useRef } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import { testbedsApi, lookupsApi, nodesApi, vmHostsApi, envVarTemplatesApi, usersApi } from "../api/client";
import type { Testbed, TestbedCreate, Lookup, Node as AppNode, VMHost, EnvVarTemplate, User } from "../types";

const STATUS_BADGE: Record<string, string> = {
  available: "bg-green-100 text-green-700 border border-green-300",
  reserved: "bg-yellow-100 text-yellow-700 border border-yellow-300",
  "in-use": "bg-blue-100 text-blue-700 border border-blue-300",
};

const STATUS_DOT: Record<string, string> = {
  available: "bg-green-500",
  reserved: "bg-yellow-500",
  "in-use": "bg-blue-500",
};

// ─── Status dropdown (inline status change) ─────────────────────────
function StatusDropdown({ testbed, onRefresh }: { testbed: Testbed; onRefresh: () => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const handleChange = async (action: string) => {
    setBusy(true);
    setOpen(false);
    try {
      if (action === "reserve") await testbedsApi.reserve(testbed.id);
      else if (action === "release") await testbedsApi.release(testbed.id);
      else await testbedsApi.patchStatus(testbed.id, action);
      onRefresh();
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : "操作失败");
    } finally {
      setBusy(false);
    }
  };

  const options =
    testbed.status === "available"
      ? [{ label: "Reserve", action: "reserve" }]
      : testbed.status === "reserved"
      ? [
          { label: "Mark In-Use", action: "in-use" },
          { label: "Release", action: "release" },
        ]
      : [{ label: "Release", action: "release" }];

  return (
    <div className="relative">
      <button
        onClick={() => setOpen(!open)}
        disabled={busy}
        className={`flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full font-medium transition disabled:opacity-50 ${STATUS_BADGE[testbed.status] ?? "bg-gray-100 text-gray-600"}`}
      >
        <span className={`w-1.5 h-1.5 rounded-full ${STATUS_DOT[testbed.status] ?? "bg-gray-400"}`} />
        {testbed.status}
        <span className="opacity-50 text-[10px]">▾</span>
      </button>
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="absolute left-0 top-full mt-1 bg-white border border-gray-200 rounded shadow-lg z-20 min-w-[140px]">
            {options.map((o) => (
              <button
                key={o.action}
                onClick={() => handleChange(o.action)}
                className="block w-full text-left px-3 py-2 text-xs text-gray-700 hover:bg-gray-50 transition"
              >
                {o.label}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

// ─── Actions ⋮ dropdown ──────────────────────────────────────────────
type ActionType = "addFirewall" | "addHost" | "applyEnv" | "edit" | "reserve" | "release" | "delete";

function ActionsMenu({ testbed, onAction }: { testbed: Testbed; onAction: (a: ActionType, tb: Testbed) => void }) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState({ top: 0, right: 0 });
  const btnRef = useRef<HTMLButtonElement>(null);

  const toggle = () => {
    if (!open && btnRef.current) {
      const r = btnRef.current.getBoundingClientRect();
      setPos({ top: r.bottom + window.scrollY + 4, right: window.innerWidth - r.right });
    }
    setOpen((v) => !v);
  };

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (btnRef.current && !btnRef.current.contains(e.target as globalThis.Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const items: { label: string; action: ActionType; danger?: boolean }[] = [
    { label: "Add Firewall", action: "addFirewall" },
    { label: "Add Host", action: "addHost" },
    { label: "Apply Env Template", action: "applyEnv" },
    { label: "Edit", action: "edit" },
    { label: "Reserve", action: "reserve" },
    { label: "Release", action: "release" },
    { label: "Delete", action: "delete", danger: true },
  ];

  const menu = open
    ? createPortal(
        <div
          className="fixed z-[9999] bg-white border border-gray-200 rounded-lg shadow-xl min-w-[180px] py-1"
          style={{ top: pos.top, right: pos.right }}
        >
          {items.map((item) => (
            <button
              key={item.action}
              onMouseDown={(e) => {
                e.stopPropagation();
                setOpen(false);
                onAction(item.action, testbed);
              }}
              className={`block w-full text-left px-4 py-2 text-sm transition ${item.danger ? "text-red-500 hover:bg-red-50" : "text-gray-700 hover:bg-gray-50"}`}
            >
              {item.label}
            </button>
          ))}
        </div>,
        document.body
      )
    : null;

  return (
    <>
      <button
        ref={btnRef}
        onClick={toggle}
        className="w-8 h-8 flex items-center justify-center rounded border border-gray-300 hover:bg-gray-100 text-gray-600 transition"
        title="Actions"
      >
        ⋮
      </button>
      {menu}
    </>
  );
}

// ─── Modal shell ─────────────────────────────────────────────────────
function Modal({ children }: { children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl p-6 w-full max-w-md shadow-2xl" onClick={(e) => e.stopPropagation()}>
        {children}
      </div>
    </div>
  );
}

// ─── Add Firewall modal ───────────────────────────────────────────────
function AddFirewallModal({ testbed, onClose, onDone }: { testbed: Testbed; onClose: () => void; onDone: () => void }) {
  const [nodes, setNodes] = useState<AppNode[]>([]);
  const [loadErr, setLoadErr] = useState("");
  const [selected, setSelected] = useState<number | "">("");
  const [busy, setBusy] = useState(false);
  const [submitErr, setSubmitErr] = useState("");
  const hasFirewall = testbed.nodes.some((n) => ["firewall", "fw"].includes(n.node_type.toLowerCase()));

  useEffect(() => {
    nodesApi.list()
      .then((all) => setNodes(all.filter((n) => ["firewall", "fw"].includes(n.node_type.toLowerCase()))))
      .catch((e: unknown) => setLoadErr(e instanceof Error ? e.message : "加载失败"));
  }, []);

  const handleAdd = async () => {
    if (!selected) return;
    setBusy(true); setSubmitErr("");
    try {
      await testbedsApi.addNode(testbed.id, selected as number);
      onDone();
      onClose();
    } catch (e: unknown) {
      setSubmitErr(e instanceof Error ? e.message : "添加失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal>
      <h2 className="text-lg font-semibold text-gray-900 mb-1">Add Firewall</h2>
      <p className="text-sm text-gray-500 mb-4">Add a firewall to <strong>{testbed.name}</strong></p>
      {hasFirewall && (
        <div className="bg-yellow-50 border border-yellow-200 text-yellow-800 text-xs rounded p-3 mb-4">
          A firewall is already in this testbed. Multi-firewall routing is not yet supported — only the first firewall will receive <code className="font-mono bg-yellow-100 px-1">TESTBED_FIREWALL_IP</code>.
        </div>
      )}
      <label className="block text-sm font-medium text-gray-700 mb-1">Firewall *</label>
      {loadErr ? (
        <p className="text-xs text-red-500 mb-4">{loadErr}</p>
      ) : (
        <select
          value={selected}
          onChange={(e) => setSelected(e.target.value ? Number(e.target.value) : "")}
          className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 mb-1"
        >
          <option value="">— Select firewall —</option>
          {nodes.map((n) => (
            <option key={n.id} value={n.id}>{n.name}{n.ip_address ? ` (${n.ip_address})` : ""}</option>
          ))}
        </select>
      )}
      {nodes.length === 0 && !loadErr && (
        <p className="text-xs text-gray-400 mb-4">No firewall nodes found. Add nodes of type "firewall" in Devices first.</p>
      )}
      {submitErr && <p className="text-xs text-red-500 mt-1 mb-3">{submitErr}</p>}
      <div className="flex gap-2 mt-4">
        <button onClick={handleAdd} disabled={!selected || busy} className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-5 py-2 rounded font-medium disabled:opacity-50 transition">
          {busy ? "Adding…" : "Add Firewall"}
        </button>
        <button onClick={onClose} className="text-sm text-gray-600 hover:text-gray-900 px-4 py-2 rounded transition">Cancel</button>
      </div>
    </Modal>
  );
}

// ─── Add Host modal ───────────────────────────────────────────────────
function AddHostModal({ testbed, onClose, onDone }: { testbed: Testbed; onClose: () => void; onDone: () => void }) {
  const [hosts, setHosts] = useState<VMHost[]>([]);
  const [loadErr, setLoadErr] = useState("");
  const [selected, setSelected] = useState<number | "">("");
  const [busy, setBusy] = useState(false);
  const [submitErr, setSubmitErr] = useState("");

  useEffect(() => {
    vmHostsApi.list()
      .then(setHosts)
      .catch((e: unknown) => setLoadErr(e instanceof Error ? e.message : "加载失败"));
  }, []);

  const handleAdd = async () => {
    if (!selected) return;
    setBusy(true); setSubmitErr("");
    try {
      await testbedsApi.addVMHost(testbed.id, selected as number);
      onDone();
      onClose();
    } catch (e: unknown) {
      setSubmitErr(e instanceof Error ? e.message : "添加失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal>
      <h2 className="text-lg font-semibold text-gray-900 mb-1">Add Host</h2>
      <p className="text-sm text-gray-500 mb-4">Add a VM host to <strong>{testbed.name}</strong></p>
      <label className="block text-sm font-medium text-gray-700 mb-1">VM Host *</label>
      {loadErr ? (
        <p className="text-xs text-red-500 mb-4">{loadErr}</p>
      ) : (
        <select
          value={selected}
          onChange={(e) => setSelected(e.target.value ? Number(e.target.value) : "")}
          className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 mb-1"
        >
          <option value="">— Select host —</option>
          {hosts.map((h) => (
            <option key={h.id} value={h.id}>
              {h.name}{h.ip ? ` (${h.ip})` : ""}{h.zone ? ` · zone: ${h.zone}` : ""}
            </option>
          ))}
        </select>
      )}
      {hosts.length === 0 && !loadErr && (
        <p className="text-xs text-gray-400 mb-4">No VM hosts found. Add hosts in Host Management first.</p>
      )}
      {submitErr && <p className="text-xs text-red-500 mt-1 mb-3">{submitErr}</p>}
      <div className="flex gap-2 mt-4">
        <button onClick={handleAdd} disabled={!selected || busy} className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-5 py-2 rounded font-medium disabled:opacity-50 transition">
          {busy ? "Adding…" : "Add Host"}
        </button>
        <button onClick={onClose} className="text-sm text-gray-600 hover:text-gray-900 px-4 py-2 rounded transition">Cancel</button>
      </div>
    </Modal>
  );
}

// ─── Apply Env Template modal ─────────────────────────────────────────
function ApplyEnvTemplateModal({ testbed, onClose, onDone }: { testbed: Testbed; onClose: () => void; onDone: () => void }) {
  const [templates, setTemplates] = useState<EnvVarTemplate[]>([]);
  const [selected, setSelected] = useState<number | "">("");
  const [overrides, setOverrides] = useState<{ key: string; value: string }[]>([]);
  const [newKey, setNewKey] = useState("");
  const [newVal, setNewVal] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    envVarTemplatesApi.list().then((tpls) => {
      setTemplates(tpls);
      const def = tpls.find((t) => t.is_default);
      if (def) setSelected(def.id);
    }).catch(() => {});
  }, []);

  const selectedTpl = templates.find((t) => t.id === selected);
  const previewVars = selectedTpl?.variables ?? [];

  const tbOverrides = testbed.env_vars ?? {};

  const handlePush = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      const overrideMap: Record<string, string> = {};
      overrides.forEach(({ key, value }) => { if (key) overrideMap[key] = value; });
      Object.entries(tbOverrides).forEach(([k, v]) => { overrideMap[k] = v; });
      const result = await testbedsApi.applyEnvTemplate(testbed.id, selected as number, overrideMap);
      alert(`Template "${result.template}" applied to ${result.applied_to_hosts} host(s) (${result.vars_count} vars).`);
      onDone();
      onClose();
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : "应用失败");
    } finally {
      setBusy(false);
    }
  };

  const addOverride = () => {
    if (!newKey.trim()) return;
    setOverrides((prev) => [...prev, { key: newKey.trim(), value: newVal }]);
    setNewKey(""); setNewVal("");
  };

  return (
    <Modal>
      <h2 className="text-lg font-semibold text-gray-900 mb-0.5">Apply Env Template</h2>
      <p className="text-xs text-gray-400 mb-1">— {testbed.name}</p>
      <p className="text-xs text-gray-500 mb-3">Merge order: template → testbed overrides → context</p>

      <label className="block text-sm font-medium text-gray-700 mb-1">Base Template *</label>
      <select
        value={selected}
        onChange={(e) => setSelected(e.target.value ? Number(e.target.value) : "")}
        className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 mb-3"
      >
        <option value="">— Select template —</option>
        {templates.map((t) => (
          <option key={t.id} value={t.id}>{t.name}</option>
        ))}
      </select>

      {previewVars.length > 0 && (
        <div className="bg-gray-50 border border-gray-200 rounded p-2 mb-3 max-h-28 overflow-y-auto text-xs font-mono text-gray-600 space-y-0.5">
          {previewVars.map((v) => (
            <div key={v.key}>{v.key} = {v.value}</div>
          ))}
        </div>
      )}

      <div className="mb-3">
        <div className="flex items-center justify-between mb-1">
          <p className="text-sm font-medium text-gray-700">Testbed Overrides</p>
          <button
            onClick={() => {/* save handled on push */}}
            className="text-xs text-blue-500 hover:text-blue-700"
          >Save overrides</button>
        </div>
        <p className="text-xs text-gray-400 mb-2">These override template vars. Context vars (TESTBED_ID, APPLIANCE_*, ZONE, HOST_*) are always injected last.</p>
        <div className="flex gap-2 mb-2">
          <input value={newKey} onChange={(e) => setNewKey(e.target.value)} placeholder="VAR_NAME"
            className="flex-1 border border-gray-300 rounded px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-blue-400" />
          <input value={newVal} onChange={(e) => setNewVal(e.target.value)} placeholder="value"
            className="flex-1 border border-gray-300 rounded px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-blue-400" />
          <button onClick={addOverride} className="bg-gray-200 hover:bg-gray-300 text-gray-700 text-xs px-3 py-1 rounded transition">Add</button>
        </div>
        {overrides.length === 0 && Object.keys(tbOverrides).length === 0 ? (
          <p className="text-xs text-gray-400 italic">No overrides — template vars used as-is</p>
        ) : (
          <div className="text-xs font-mono text-gray-600 space-y-0.5">
            {overrides.map((o) => <div key={o.key}>{o.key} = {o.value}</div>)}
            {Object.entries(tbOverrides).map(([k, v]) => <div key={k}>{k} = {v}</div>)}
          </div>
        )}
      </div>

      <div className="bg-blue-50 border border-blue-200 rounded p-2 mb-4 text-xs text-blue-700">
        <p className="font-medium mb-1">Auto-injected context (per host, always overrides above):</p>
        <p>TESTBED_ID, TESTBED_NAME → all paths</p>
        <p>APPLIANCE_ID, APPLIANCE_NAME → path 2 (via appliance)</p>
        <p>ZONE → from host or interface zone</p>
        <p>HOST_ID, HOST_NAME → host &amp; container level</p>
      </div>

      <div className="flex justify-end gap-2">
        <button onClick={onClose} className="text-sm text-gray-600 hover:text-gray-900 px-4 py-2 rounded transition">Cancel</button>
        <button onClick={handlePush} disabled={!selected || busy} className="bg-green-600 hover:bg-green-700 text-white text-sm px-5 py-2 rounded font-medium disabled:opacity-50 transition">
          {busy ? "Pushing…" : "Push to All Hosts"}
        </button>
      </div>
    </Modal>
  );
}

// ─── Edit Testbed modal ───────────────────────────────────────────────
function EditTestbedModal({
  testbed, tbTypes, users, onClose, onDone,
}: {
  testbed: Testbed; tbTypes: Lookup[]; users: User[]; onClose: () => void; onDone: () => void;
}) {
  const [form, setForm] = useState({
    name: testbed.name,
    testbed_type: testbed.testbed_type ?? "",
    owner_id: testbed.owner_id ?? "",
    visibility: testbed.visibility ?? "private",
    notes: testbed.notes ?? "",
    env_vars: testbed.env_vars ?? {},
  });
  const [newKey, setNewKey] = useState("");
  const [newVal, setNewVal] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) { setError("名称不能为空"); return; }
    setBusy(true); setError("");
    try {
      await testbedsApi.update(testbed.id, {
        name: form.name,
        testbed_type: form.testbed_type || undefined,
        owner_id: form.owner_id !== "" ? Number(form.owner_id) : undefined,
        visibility: form.visibility,
        notes: form.notes || undefined,
        env_vars: Object.keys(form.env_vars).length ? form.env_vars : undefined,
      } as Parameters<typeof testbedsApi.update>[1]);
      onDone();
      onClose();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "保存失败");
    } finally {
      setBusy(false);
    }
  };

  const addEnvVar = () => {
    if (!newKey.trim()) return;
    setForm((f) => ({ ...f, env_vars: { ...f.env_vars, [newKey.trim()]: newVal } }));
    setNewKey(""); setNewVal("");
  };

  return (
    <Modal>
      <h2 className="text-lg font-semibold text-gray-900 mb-4">Edit Testbed</h2>
      <form onSubmit={handleSave} className="space-y-3">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Name *</label>
          <input value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Testbed Type</label>
          <select value={form.testbed_type} onChange={(e) => setForm((f) => ({ ...f, testbed_type: e.target.value }))}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500">
            <option value="">— Select type —</option>
            {tbTypes.map((t) => <option key={t.id} value={t.value}>{t.label ?? t.value}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Owner</label>
          <select value={form.owner_id} onChange={(e) => setForm((f) => ({ ...f, owner_id: e.target.value }))}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500">
            <option value="">— No owner —</option>
            {users.map((u) => <option key={u.id} value={u.id}>{u.username}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Visibility</label>
          <select value={form.visibility} onChange={(e) => setForm((f) => ({ ...f, visibility: e.target.value }))}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500">
            <option value="private">Private (owner + admin only)</option>
            <option value="public">Public (any user can reserve)</option>
          </select>
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Notes</label>
          <textarea value={form.notes} onChange={(e) => setForm((f) => ({ ...f, notes: e.target.value }))}
            rows={2} className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none" />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Variable Overrides</label>
          <p className="text-xs text-gray-400 mb-2">Override template vars for this testbed specifically</p>
          <div className="flex gap-2 mb-2">
            <input value={newKey} onChange={(e) => setNewKey(e.target.value)} placeholder="VAR_NAME"
              className="flex-1 border border-gray-300 rounded px-2 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-blue-400" />
            <input value={newVal} onChange={(e) => setNewVal(e.target.value)} placeholder="value"
              className="flex-1 border border-gray-300 rounded px-2 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-blue-400" />
            <button type="button" onClick={addEnvVar} className="bg-gray-200 hover:bg-gray-300 text-gray-700 text-xs px-3 py-1.5 rounded transition">Add</button>
          </div>
          {Object.keys(form.env_vars).length === 0 ? (
            <p className="text-xs text-gray-400 italic">No overrides — template vars used as-is</p>
          ) : (
            <div className="text-xs font-mono text-gray-600 space-y-0.5">
              {Object.entries(form.env_vars).map(([k, v]) => (
                <div key={k} className="flex items-center gap-2">
                  <span>{k} = {v}</span>
                  <button type="button" onClick={() => setForm((f) => {
                    const e = { ...f.env_vars }; delete e[k]; return { ...f, env_vars: e };
                  })} className="text-red-400 hover:text-red-600 text-xs">✕</button>
                </div>
              ))}
            </div>
          )}
        </div>
        {error && <div className="text-red-500 text-xs bg-red-50 border border-red-200 rounded px-3 py-2">{error}</div>}
        <div className="flex gap-2 pt-1">
          <button type="submit" disabled={busy} className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-5 py-2 rounded font-medium disabled:opacity-50 transition">
            {busy ? "Saving…" : "Save"}
          </button>
          <button type="button" onClick={onClose} className="text-sm text-gray-600 hover:text-gray-900 px-4 py-2 rounded transition">Cancel</button>
        </div>
      </form>
    </Modal>
  );
}

// ─── Reserve modal ────────────────────────────────────────────────────
function ReserveModal({ testbed, onClose, onDone }: { testbed: Testbed; onClose: () => void; onDone: () => void }) {
  const [expiresAt, setExpiresAt] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);

  const handleReserve = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await testbedsApi.reserve(testbed.id);
      if (expiresAt || notes) {
        await testbedsApi.patchReservation(testbed.id, {
          status: "reserved",
          reserved_until: expiresAt ? new Date(expiresAt).toISOString() : null,
          notes: notes || null,
        });
      }
      onDone();
      onClose();
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : "预约失败");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal>
      <h2 className="text-lg font-semibold text-gray-900 mb-1">Reserve Testbed</h2>
      <p className="text-sm text-gray-500 mb-4">Reserving: <strong>{testbed.name}</strong></p>
      <form onSubmit={handleReserve} className="space-y-3">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Expires at <span className="font-normal text-gray-400">(optional)</span></label>
          <input
            type="datetime-local"
            value={expiresAt}
            onChange={(e) => setExpiresAt(e.target.value)}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Notes <span className="font-normal text-gray-400">(optional)</span></label>
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            rows={3}
            className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
          />
        </div>
        <div className="flex gap-2 pt-1">
          <button type="submit" disabled={busy} className="bg-yellow-600 hover:bg-yellow-700 text-white text-sm px-5 py-2 rounded font-medium disabled:opacity-50 transition">
            {busy ? "Reserving…" : "Reserve"}
          </button>
          <button type="button" onClick={onClose} className="text-sm text-gray-600 hover:text-gray-900 px-4 py-2 rounded transition">Cancel</button>
        </div>
      </form>
    </Modal>
  );
}

// ─── New Testbed modal ────────────────────────────────────────────────
const EMPTY: TestbedCreate = { name: "", testbed_type: "", visibility: "private", description: "" };

// ─── Main page ────────────────────────────────────────────────────────
export default function TestbedsPage() {
  const navigate = useNavigate();
  const [testbeds, setTestbeds] = useState<Testbed[]>([]);
  const [loading, setLoading] = useState(true);
  const [tbTypes, setTbTypes] = useState<Lookup[]>([]);
  const [users, setUsers] = useState<User[]>([]);

  // New testbed modal
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState<TestbedCreate>(EMPTY);
  const [saving, setSaving] = useState(false);
  const [createError, setCreateError] = useState("");

  // Expanded rows
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const toggleExpand = (id: number) =>
    setExpanded((prev) => { const s = new Set(prev); s.has(id) ? s.delete(id) : s.add(id); return s; });

  // Action modals
  const [activeModal, setActiveModal] = useState<ActionType | null>(null);
  const [targetTb, setTargetTb] = useState<Testbed | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [tbs, types, userList] = await Promise.all([
        testbedsApi.list(),
        lookupsApi.listByCategory("testbed_types") as Promise<Lookup[]>,
        usersApi.list().catch(() => [] as User[]),
      ]);
      setTestbeds(tbs);
      setTbTypes(types);
      setUsers(userList);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const available = testbeds.filter((t) => t.status === "available").length;
  const busy = testbeds.filter((t) => t.status !== "available").length;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) { setCreateError("测试床名称不能为空"); return; }
    setSaving(true); setCreateError("");
    try {
      await testbedsApi.create(form);
      setShowCreate(false);
      setForm(EMPTY);
      await load();
    } catch (err: unknown) {
      setCreateError(err instanceof Error ? err.message : "创建失败");
    } finally {
      setSaving(false);
    }
  };

  const handleAction = (action: ActionType, tb: Testbed) => {
    if (action === "delete") {
      if (!confirm(`Delete testbed "${tb.name}"?`)) return;
      testbedsApi.delete(tb.id).then(load).catch((e: unknown) => alert(e instanceof Error ? e.message : "删除失败"));
      return;
    }
    if (action === "release") {
      testbedsApi.release(tb.id).then(load).catch((e: unknown) => alert(e instanceof Error ? e.message : "释放失败"));
      return;
    }
    setTargetTb(tb);
    setActiveModal(action);
  };

  const closeModal = () => { setActiveModal(null); setTargetTb(null); };

  return (
    <div className="p-6 bg-white min-h-screen">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Testbeds</h1>
          <p className="text-gray-500 text-sm mt-0.5">Manage testbed environments, reservations, nodes, and container assignments.</p>
        </div>
        <button
          onClick={() => { setForm(EMPTY); setCreateError(""); setShowCreate(true); }}
          className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-5 py-2 rounded font-medium transition flex items-center gap-1"
        >
          + New Testbed
        </button>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-3 gap-4 mb-6">
        {[
          { label: "Total Testbeds", value: testbeds.length, cls: "text-gray-900" },
          { label: "Available", value: available, cls: "text-green-600" },
          { label: "Reserved / In Use", value: busy, cls: "text-yellow-600" },
        ].map((s) => (
          <div key={s.label} className="border border-gray-200 rounded-lg p-5">
            <p className="text-gray-500 text-sm">{s.label}</p>
            <p className={`text-3xl font-bold mt-1 ${s.cls}`}>{s.value}</p>
          </div>
        ))}
      </div>

      {/* Search bar placeholder */}
      <div className="mb-4">
        <input placeholder="Search by name, status, description..." className="w-full border border-gray-200 rounded-lg px-4 py-2.5 text-sm text-gray-700 focus:outline-none focus:ring-2 focus:ring-blue-400" readOnly />
      </div>

      {/* Table */}
      <div className="border border-gray-200 rounded-lg overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-gray-400 text-sm">Loading…</div>
        ) : testbeds.length === 0 ? (
          <div className="p-10 text-center text-gray-400 text-sm">No testbeds yet — click "+ New Testbed" to create one.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 bg-gray-50 text-xs text-gray-500 uppercase tracking-wide">
                  {["", "Name", "Type", "Status", "Owner", "Devices", "Hosts", "Containers", "Description", "Actions"].map((h) => (
                    <th key={h} className="text-left px-3 py-3 font-semibold whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {testbeds.map((tb) => {
                  const isExpanded = expanded.has(tb.id);
                  const firewalls = tb.nodes.filter((n) => ["firewall", "fw"].includes(n.node_type.toLowerCase()));
                  const ownerName = users.find((u) => u.id === tb.owner_id)?.username ?? (tb.owner_id ? `#${tb.owner_id}` : "—");
                  return (
                    <>
                      <tr key={tb.id} className="border-b border-gray-100 hover:bg-gray-50 transition">
                        <td className="px-3 py-3">
                          <button
                            onClick={() => toggleExpand(tb.id)}
                            className="w-6 h-6 flex items-center justify-center border border-gray-300 rounded text-gray-500 hover:bg-gray-100 transition text-xs"
                          >
                            {isExpanded ? "∨" : "›"}
                          </button>
                        </td>
                        <td className="px-3 py-3">
                          <button
                            onClick={() => navigate(`/testbeds/${tb.id}`)}
                            className="font-medium text-gray-900 hover:text-blue-600 transition text-left"
                          >
                            {tb.name}
                          </button>
                        </td>
                        <td className="px-3 py-3">
                          {tb.testbed_type ? (
                            <span className="text-xs px-2 py-0.5 bg-purple-100 text-purple-700 rounded-full font-mono">{tb.testbed_type}</span>
                          ) : <span className="text-gray-400">—</span>}
                        </td>
                        <td className="px-3 py-3">
                          <StatusDropdown testbed={tb} onRefresh={load} />
                        </td>
                        <td className="px-3 py-3 text-gray-600 text-xs">{ownerName}</td>
                        <td className="px-3 py-3 text-center text-gray-700">{tb.member_count}</td>
                        <td className="px-3 py-3 text-center text-gray-700">{tb.host_count}</td>
                        <td className="px-3 py-3 text-center text-gray-700">{tb.container_count}</td>
                        <td className="px-3 py-3 text-gray-500 text-xs max-w-[200px] truncate">{tb.description ?? "—"}</td>
                        <td className="px-3 py-3">
                          <ActionsMenu testbed={tb} onAction={handleAction} />
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr key={`${tb.id}-expanded`} className="border-b border-gray-100 bg-gray-50">
                          <td />
                          <td colSpan={9} className="px-4 py-4">
                            {/* FIREWALLS */}
                            <div className="mb-4">
                              <div className="flex items-center gap-2 mb-2">
                                <span className="text-[11px] font-semibold tracking-widest text-gray-400 uppercase">Firewalls</span>
                                <button
                                  onMouseDown={() => { setTargetTb(tb); setActiveModal("addFirewall"); }}
                                  className="text-xs text-blue-500 hover:text-blue-700 font-medium"
                                >
                                  + Add Firewall
                                </button>
                              </div>
                              {firewalls.length === 0 ? (
                                <p className="text-xs text-gray-400 italic">No firewalls assigned</p>
                              ) : (
                                <div className="flex flex-wrap gap-2">
                                  {firewalls.map((n, i) => (
                                    <div key={n.id} className="flex items-center gap-1.5 border border-gray-200 rounded-lg px-3 py-1.5 bg-white text-sm">
                                      <span className="font-medium text-gray-800">{n.name}</span>
                                      {i === 0 && (
                                        <span className="text-xs px-1.5 py-0.5 bg-blue-100 text-blue-600 rounded font-medium">primary</span>
                                      )}
                                      {n.serial_number && (
                                        <span className="text-xs text-gray-400">· S/N: {n.serial_number}</span>
                                      )}
                                      <button
                                        onMouseDown={async () => {
                                          try {
                                            await testbedsApi.removeNode(tb.id, n.id);
                                            load();
                                          } catch (e: unknown) {
                                            alert(e instanceof Error ? e.message : "移除失败");
                                          }
                                        }}
                                        className="text-gray-300 hover:text-gray-500 ml-1 text-base leading-none"
                                      >×</button>
                                    </div>
                                  ))}
                                </div>
                              )}
                            </div>

                            {/* HOSTS & CONTAINERS */}
                            <div>
                              <div className="flex items-center gap-2 mb-2">
                                <span className="text-[11px] font-semibold tracking-widest text-gray-400 uppercase">Hosts &amp; Containers</span>
                                <span className="text-[11px] text-green-500">● live · refreshes every 10s</span>
                                <button
                                  onMouseDown={() => { setTargetTb(tb); setActiveModal("addHost"); }}
                                  className="text-xs text-blue-500 hover:text-blue-700 font-medium"
                                >
                                  + Add Host
                                </button>
                              </div>
                              {tb.vm_hosts.length === 0 ? (
                                <p className="text-xs text-gray-400 italic">No hosts assigned</p>
                              ) : (
                                <div className="space-y-2">
                                  {tb.vm_hosts.map((h) => {
                                    const hostContainers = tb.containers.filter((c) => (c as { vm_host_id?: number }).vm_host_id === h.id);
                                    const sshColor = h.ssh_status === "online" ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-500";
                                    return (
                                      <div key={h.id} className="border border-gray-200 rounded-lg bg-white overflow-hidden">
                                        <div className="flex items-center gap-3 px-3 py-2">
                                          <button
                                            onMouseDown={async () => {
                                              try {
                                                await testbedsApi.removeVMHost(tb.id, h.id);
                                                load();
                                              } catch (e: unknown) {
                                                alert(e instanceof Error ? e.message : "移除失败");
                                              }
                                            }}
                                            className="text-gray-300 hover:text-red-400 text-base leading-none"
                                            title="Remove host"
                                          >×</button>
                                          <span className="font-medium text-gray-800 text-sm">{h.name}</span>
                                          {h.ip && <span className="text-xs text-gray-400">{h.ip}</span>}
                                          {h.lan_address && <span className="text-xs text-gray-400">{h.lan_address}</span>}
                                          {h.ssh_status && (
                                            <span className={`text-xs px-2 py-0.5 rounded font-medium ${sshColor}`}>{h.ssh_status}</span>
                                          )}
                                          <button
                                            onMouseDown={() => { setTargetTb(tb); setActiveModal("applyEnv"); }}
                                            className="ml-auto text-xs border border-gray-300 rounded px-2 py-0.5 text-gray-600 hover:bg-gray-100 transition"
                                          >
                                            + Assign
                                          </button>
                                        </div>
                                        {hostContainers.map((c) => (
                                          <div key={c.id} className="flex items-center gap-2 px-4 py-1.5 border-t border-gray-100 bg-gray-50">
                                            <span className="w-1.5 h-1.5 rounded-full bg-gray-300 flex-shrink-0" />
                                            <span className="text-xs text-gray-600 font-mono">{c.name}</span>
                                            {c.image && <span className="text-xs text-gray-400 truncate max-w-[300px]">{c.image}</span>}
                                          </div>
                                        ))}
                                        {tb.web_apps.map((w) => (
                                          <div key={w.id} className="flex items-center gap-2 px-4 py-1.5 border-t border-gray-100 bg-gray-50">
                                            <span className="w-1.5 h-1.5 rounded-full bg-gray-300 flex-shrink-0" />
                                            <span className="text-xs text-gray-600 font-mono">{w.name}</span>
                                            {w.url && <span className="text-xs text-gray-400 truncate max-w-[300px]">{w.url}</span>}
                                          </div>
                                        ))}
                                      </div>
                                    );
                                  })}
                                </div>
                              )}
                            </div>
                          </td>
                        </tr>
                      )}
                    </>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create Modal */}
      {showCreate && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
          <div className="bg-white rounded-xl p-6 w-full max-w-md shadow-2xl">
            <h2 className="text-lg font-semibold text-gray-900 mb-4">New Testbed</h2>
            <form onSubmit={handleCreate} className="space-y-3">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Name *</label>
                <input
                  value={form.name}
                  onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                  placeholder="fw_lan_to_wan_test"
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Testbed Type</label>
                <select
                  value={form.testbed_type ?? ""}
                  onChange={(e) => setForm((f) => ({ ...f, testbed_type: e.target.value }))}
                  className="w-full border border-gray-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <option value="">— Select type —</option>
                  {tbTypes.map((t) => (
                    <option key={t.id} value={t.value}>{t.label ?? t.value}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Variable Overrides</label>
                <p className="text-xs text-gray-400 mb-1">Override template vars for this testbed specifically</p>
                <p className="text-xs text-gray-400 italic">No overrides — template vars used as-is</p>
              </div>
              {createError && (
                <div className="text-red-500 text-xs bg-red-50 border border-red-200 rounded px-3 py-2">{createError}</div>
              )}
              <div className="flex gap-2 pt-1">
                <button type="submit" disabled={saving}
                  className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-5 py-2 rounded font-medium disabled:opacity-50 transition">
                  {saving ? "Creating…" : "Create"}
                </button>
                <button type="button" onClick={() => setShowCreate(false)}
                  className="text-sm text-gray-600 hover:text-gray-900 px-4 py-2 rounded transition">Cancel</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Action Modals */}
      {activeModal === "addFirewall" && targetTb && (
        <AddFirewallModal testbed={targetTb} onClose={closeModal} onDone={load} />
      )}
      {activeModal === "addHost" && targetTb && (
        <AddHostModal testbed={targetTb} onClose={closeModal} onDone={load} />
      )}
      {activeModal === "applyEnv" && targetTb && (
        <ApplyEnvTemplateModal testbed={targetTb} onClose={closeModal} onDone={load} />
      )}
      {activeModal === "edit" && targetTb && (
        <EditTestbedModal testbed={targetTb} tbTypes={tbTypes} users={users} onClose={closeModal} onDone={load} />
      )}
      {activeModal === "reserve" && targetTb && (
        <ReserveModal testbed={targetTb} onClose={closeModal} onDone={load} />
      )}
    </div>
  );
}
