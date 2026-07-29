import { useState, useEffect, useCallback, useRef } from "react";
import { fwApiApi, vmHostsApi, type FwEndpoint, type FwNode, type FwTestbed, type FwHost } from "../api/client";
import { automationApi, type KnowledgeEntry, type KnowledgeEntryCreate } from "../api/automation";
import LogStreamPanel from "../components/LogStreamPanel";

const MODULES = [
  "interfaces", "access_rules", "nat", "zones",
  "address_objects", "address_groups", "services",
  "vpn", "routing", "dhcp", "dns", "system", "users",
];

function getToken(): string {
  return localStorage.getItem("access_token") ?? "";
}

const METHOD_BADGE: Record<string, string> = {
  GET:    "bg-blue-900/50 text-blue-300 border border-blue-700/40",
  POST:   "bg-green-900/50 text-green-300 border border-green-700/40",
  PUT:    "bg-yellow-900/50 text-yellow-300 border border-yellow-700/40",
  DELETE: "bg-red-900/50 text-red-300 border border-red-700/40",
};

// ── Edit modal ────────────────────────────────────────────────────────────────

interface EditModalProps {
  ep: Partial<FwEndpoint>;
  onSave: (data: Partial<FwEndpoint>) => void;
  onClose: () => void;
}

function EditModal({ ep, onSave, onClose }: EditModalProps) {
  const [form, setForm] = useState<Partial<FwEndpoint>>(ep);
  const set = (k: keyof FwEndpoint, v: unknown) => setForm((f) => ({ ...f, [k]: v }));

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-gray-900 border border-gray-700 rounded-xl w-[560px] max-h-[90vh] overflow-y-auto p-6 space-y-4">
        <div className="text-sm font-semibold text-gray-200">
          {ep.id ? "编辑端点" : "手动添加端点"}
        </div>

        <div className="grid grid-cols-3 gap-3">
          <div>
            <label className="text-xs text-gray-400 mb-1 block">Platform</label>
            <select
              className="w-full text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
              value={form.platform ?? "Gen7"}
              onChange={(e) => set("platform", e.target.value)}
            >
              <option value="Gen7">Gen7</option>
              <option value="Gen6">Gen6</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-gray-400 mb-1 block">模块</label>
            <input
              className="w-full text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
              value={form.module ?? ""}
              onChange={(e) => set("module", e.target.value)}
              placeholder="如 dns / interfaces"
            />
          </div>
          <div>
            <label className="text-xs text-gray-400 mb-1 block">HTTP 方法</label>
            <select
              className="w-full text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
              value={form.method ?? "GET"}
              onChange={(e) => set("method", e.target.value)}
            >
              {["GET", "POST", "PUT", "DELETE", "PATCH"].map((m) => <option key={m}>{m}</option>)}
            </select>
          </div>
        </div>

        <div>
          <label className="text-xs text-gray-400 mb-1 block">Endpoint 路径</label>
          <input
            className="w-full text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5 font-mono"
            value={form.endpoint ?? ""}
            onChange={(e) => set("endpoint", e.target.value)}
            placeholder="/sonicos/..."
          />
        </div>

        <div>
          <label className="text-xs text-gray-400 mb-1 block">状态码</label>
          <input
            type="number"
            className="w-32 text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
            value={form.status_code ?? ""}
            onChange={(e) => set("status_code", e.target.value ? Number(e.target.value) : undefined)}
          />
        </div>

        <div>
          <label className="text-xs text-gray-400 mb-1 block">备注</label>
          <input
            className="w-full text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
            value={form.notes ?? ""}
            onChange={(e) => set("notes", e.target.value)}
          />
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button onClick={onClose} className="px-4 py-1.5 text-sm rounded bg-gray-700 hover:bg-gray-600 text-gray-200 transition">
            取消
          </button>
          <button
            onClick={() => onSave(form)}
            className="px-4 py-1.5 text-sm rounded bg-blue-700 hover:bg-blue-600 text-white font-medium transition"
          >
            保存
          </button>
        </div>
      </div>
    </div>
  );
}

// ── YAML Preview modal ─────────────────────────────────────────────────────────

interface YamlPreviewModalProps {
  yaml: string;
  module: string;
  onSync: (yaml: string) => void;
  onClose: () => void;
}

function YamlPreviewModal({ yaml, module, onSync, onClose }: YamlPreviewModalProps) {
  const [edited, setEdited] = useState(yaml);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-gray-900 border border-gray-700 rounded-xl w-[720px] max-h-[90vh] flex flex-col p-6 gap-4">
        <div className="flex items-center justify-between">
          <span className="text-sm font-semibold text-gray-200">YAML 预览 — {module}</span>
          <span className="text-xs text-gray-500">可直接编辑后再 Sync</span>
        </div>
        <textarea
          className="flex-1 min-h-[400px] bg-gray-950 text-gray-200 text-xs font-mono rounded border border-gray-700 p-3 resize-none"
          value={edited}
          onChange={(e) => setEdited(e.target.value)}
        />
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="px-4 py-1.5 text-sm rounded bg-gray-700 hover:bg-gray-600 text-gray-200 transition">
            关闭
          </button>
          <button
            onClick={() => onSync(edited)}
            className="px-4 py-1.5 text-sm rounded bg-green-700 hover:bg-green-600 text-white font-medium transition"
          >
            🚀 Sync to Testbed
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Sync modal ─────────────────────────────────────────────────────────────────

interface SyncModalProps {
  module: string;
  yaml: string;
  onClose: () => void;
  onStartSync: (hostId: number, yaml: string) => void;
}

function SyncModal({ module, yaml, onClose, onStartSync }: SyncModalProps) {
  const [testbeds, setTestbeds] = useState<FwTestbed[]>([]);
  const [hosts, setHosts] = useState<FwHost[]>([]);
  const [allHosts, setAllHosts] = useState<FwHost[]>([]);
  const [selectedTestbed, setSelectedTestbed] = useState<number | null>(null);
  const [selectedHost, setSelectedHost] = useState<FwHost | null>(null);
  const [step, setStep] = useState<1 | 2>(1);

  useEffect(() => {
    fwApiApi.listTestbeds().then(setTestbeds).catch(() => {});
    // Pre-load all VMHosts as fallback when testbed has no linked hosts
    vmHostsApi.list().then((vms) =>
      setAllHosts(vms.map((v) => ({ id: v.id, name: v.name, ip_address: v.ip ?? "", status: v.ssh_status })))
    ).catch(() => {});
  }, []);

  const onSelectTestbed = async (id: number) => {
    setSelectedTestbed(id);
    setSelectedHost(null);
    try {
      const h = await fwApiApi.listTestbedHosts(id);
      setHosts(h);
    } catch {
      setHosts([]);
    }
  };

  // Use testbed-linked hosts if available, otherwise fall back to all VMHosts
  const displayHosts = hosts.length > 0 ? hosts : allHosts;

  const remoteDir = `/home/test/sonicauto/test_framework/tests/api/data/${module}`;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-gray-900 border border-gray-700 rounded-xl w-[480px] p-6 space-y-4">
        <div className="text-sm font-semibold text-gray-200">Sync to Testbed — {module}</div>

        {step === 1 && (
          <>
            <div>
              <label className="text-xs text-gray-400 mb-1 block">选择 Testbed</label>
              <select
                className="w-full text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
                value={selectedTestbed ?? ""}
                onChange={(e) => onSelectTestbed(Number(e.target.value))}
              >
                <option value="">-- 选择 Testbed --</option>
                {testbeds.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
            </div>

            <div>
              <label className="text-xs text-gray-400 mb-1 block">
                选择目标主机
                {selectedTestbed && hosts.length === 0 && (
                  <span className="ml-2 text-gray-500">（该 Testbed 未关联主机，显示全部可用主机）</span>
                )}
              </label>
              {displayHosts.length === 0 ? (
                <div className="text-xs text-gray-500 py-2">暂无可用主机</div>
              ) : (
                <div className="space-y-1 max-h-48 overflow-y-auto">
                  {displayHosts.map((h) => (
                    <div
                      key={h.id}
                      onClick={() => setSelectedHost(h)}
                      className={`flex items-center justify-between px-3 py-2 rounded border cursor-pointer transition ${
                        selectedHost?.id === h.id
                          ? "border-blue-500 bg-blue-900/20"
                          : "border-gray-700 bg-gray-800/40 hover:border-gray-500"
                      }`}
                    >
                      <span className="text-sm text-gray-200">{h.name}</span>
                      <span className="text-xs text-gray-400 font-mono">{h.ip_address}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <button onClick={onClose} className="px-4 py-1.5 text-sm rounded bg-gray-700 hover:bg-gray-600 text-gray-200 transition">
                取消
              </button>
              <button
                disabled={!selectedHost}
                onClick={() => setStep(2)}
                className="px-4 py-1.5 text-sm rounded bg-blue-700 hover:bg-blue-600 text-white font-medium transition disabled:opacity-40"
              >
                下一步
              </button>
            </div>
          </>
        )}

        {step === 2 && selectedHost && (
          <>
            <div className="bg-gray-800/60 rounded p-3 space-y-1 text-xs">
              <div><span className="text-gray-500">目标主机：</span><span className="text-gray-200">{selectedHost.name}</span></div>
              <div><span className="text-gray-500">SSH IP：</span><span className="font-mono text-gray-200">{selectedHost.ip_address}</span></div>
              <div><span className="text-gray-500">写入路径：</span><span className="font-mono text-gray-300 break-all">{remoteDir}/ai_cases.yaml</span></div>
              <div><span className="text-gray-500">模块：</span><span className="text-gray-200">{module}</span></div>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setStep(1)} className="px-4 py-1.5 text-sm rounded bg-gray-700 hover:bg-gray-600 text-gray-200 transition">
                返回
              </button>
              <button
                onClick={() => onStartSync(selectedHost.id, yaml)}
                className="px-4 py-1.5 text-sm rounded bg-green-700 hover:bg-green-600 text-white font-medium transition"
              >
                确认同步
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

// ── Knowledge Panel ───────────────────────────────────────────────────────────

type KbSubTab = "rules" | "fewshot" | "systemprompt";

function KnowledgePanel() {
  const [subTab, setSubTab] = useState<KbSubTab>("rules");
  const [entries, setEntries] = useState<KnowledgeEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editContent, setEditContent] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [newForm, setNewForm] = useState<KnowledgeEntryCreate>({
    category: "custom", key: "", title: "", content: "",
    test_module: "api", applies_to: "both", is_active: true, sort_order: 50,
  });

  const isFewShot = subTab === "fewshot";
  const isSystemPrompt = subTab === "systemprompt";

  // System prompt preview state
  const [spPrompt, setSpPrompt] = useState<string | null>(null);
  const [spCount, setSpCount] = useState(0);
  const [spLoading, setSpLoading] = useState(false);
  const spFetched = useRef(false);

  useEffect(() => {
    if (!isSystemPrompt) return;
    if (spFetched.current) return;
    spFetched.current = true;
    setSpLoading(true);
    const token = localStorage.getItem("access_token") ?? "";
    fwApiApi.systemPromptPreview(token)
      .then((res) => { setSpPrompt(res.prompt); setSpCount(res.kb_entry_count); })
      .catch(() => setSpPrompt("（加载失败）"))
      .finally(() => setSpLoading(false));
  }, [isSystemPrompt]);

  const reloadSystemPrompt = () => {
    spFetched.current = false;
    setSpPrompt(null);
    setSpLoading(true);
    const token = localStorage.getItem("access_token") ?? "";
    fwApiApi.systemPromptPreview(token)
      .then((res) => { setSpPrompt(res.prompt); setSpCount(res.kb_entry_count); })
      .catch(() => setSpPrompt("（加载失败）"))
      .finally(() => setSpLoading(false));
  };

  const loadEntries = useCallback(async () => {
    setLoading(true);
    try {
      const data = await automationApi.listKnowledge({
        test_module: "api",
        include_inactive: true,
        category: isFewShot ? "few_shot" : undefined,
      });
      setEntries(isFewShot ? data : data.filter((e) => e.category !== "few_shot"));
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, [isFewShot]);

  useEffect(() => { loadEntries(); }, [loadEntries]);

  const startEdit = (e: KnowledgeEntry) => {
    setEditingId(e.id);
    setEditTitle(e.title);
    setEditContent(e.content);
  };

  const saveEdit = async (id: number) => {
    await automationApi.patchKnowledge(id, { title: editTitle, content: editContent });
    setEditingId(null);
    loadEntries();
  };

  const toggleActive = async (e: KnowledgeEntry) => {
    await automationApi.patchKnowledge(e.id, { is_active: !e.is_active });
    loadEntries();
  };

  const deleteEntry = async (id: number) => {
    if (!confirm("确认删除该条目？")) return;
    await automationApi.deleteKnowledge(id);
    loadEntries();
  };

  const createEntry = async () => {
    await automationApi.createKnowledge(
      isFewShot ? { ...newForm, category: "few_shot", applies_to: "method1" } : newForm
    );
    setShowNew(false);
    setNewForm({ category: "custom", key: "", title: "", content: "", test_module: "api", applies_to: "both", is_active: true, sort_order: 50 });
    loadEntries();
  };

  const resetAll = async () => {
    if (!confirm("将所有知识库条目重置为默认值（包括行为规则和格式示例）？")) return;
    await automationApi.resetKnowledge("api");
    loadEntries();
  };

  const APPLIES_LABELS: Record<string, string> = { both: "通用", method1: "Method1", method2: "Method2" };

  return (
    <div className="space-y-4">
      {/* Sub-tab bar */}
      <div className="flex gap-1 border-b border-gray-700/60 pb-0">
        {([["rules", "行为规则"], ["fewshot", "格式示例"], ["systemprompt", "系统提示"]] as [KbSubTab, string][]).map(([k, label]) => (
          <button
            key={k}
            onClick={() => { setSubTab(k); setShowNew(false); setEditingId(null); setExpandedId(null); }}
            className={`px-4 py-2 text-xs font-medium border-b-2 transition -mb-px ${
              subTab === k
                ? "border-blue-500 text-blue-400"
                : "border-transparent text-gray-400 hover:text-gray-200"
            }`}
          >
            {label}
          </button>
        ))}
        <div className="ml-auto flex items-center gap-2 pb-1">
          {!isSystemPrompt && (
            <button
              onClick={() => { setShowNew(true); setEditingId(null); }}
              className="text-xs px-3 py-1 rounded bg-blue-700 hover:bg-blue-600 text-white transition"
            >
              + 新建条目
            </button>
          )}
          {isSystemPrompt ? (
            <button
              onClick={reloadSystemPrompt}
              className="text-xs px-3 py-1 rounded bg-gray-700 hover:bg-gray-600 text-gray-200 transition"
              title="重新从 DB 渲染系统提示"
            >
              ⟳ 刷新
            </button>
          ) : (
            <button
              onClick={resetAll}
              className="text-xs px-3 py-1 rounded bg-gray-700 hover:bg-gray-600 text-gray-200 transition"
              title="重置全部 api 知识库条目为默认值"
            >
              ⟳ 重置默认
            </button>
          )}
        </div>
      </div>

      {/* Sub-tab description */}
      {!isSystemPrompt && (
        <p className="text-xs text-gray-500">
          {isFewShot
            ? "格式示例（Few-shot）：每条是一个完整 YAML 测试用例，注入到 AI 的 user message 中作为格式参考。修改后下次 Generate Cases 即生效。"
            : "行为规则（Rules）：SonicOS API 实际行为规律，注入到 AI 的 system prompt 中。active 状态的条目才会被 Generate Cases 使用。"}
        </p>
      )}

      {/* System prompt preview */}
      {isSystemPrompt && (
        <div className="space-y-3">
          <p className="text-xs text-gray-500">
            以下是下次点击 <span className="text-purple-400 font-medium">Generate Cases</span> 时实际发给 AI 的完整 system prompt。
            内容由 <span className="text-blue-400">格式规范（硬编码）</span> + <span className="text-green-400">DB 行为规则（{spCount} 条 active）</span> + <span className="text-yellow-400">覆盖要求（硬编码）</span> 拼接而成。
            如需修改行为规则，切换到"行为规则"子 Tab 操作后再刷新此页。
          </p>
          {spLoading ? (
            <div className="text-xs text-gray-500 py-8 text-center">渲染中...</div>
          ) : spPrompt !== null ? (
            <div className="relative">
              <textarea
                readOnly
                className="w-full h-[600px] bg-gray-950 text-gray-200 text-xs font-mono rounded border border-gray-700 p-4 resize-y select-all"
                value={spPrompt}
              />
              <button
                onClick={() => { navigator.clipboard.writeText(spPrompt ?? ""); }}
                className="absolute top-2 right-2 text-xs px-2 py-1 rounded bg-gray-700 hover:bg-gray-600 text-gray-300 transition opacity-80"
                title="复制到剪贴板"
              >
                复制
              </button>
            </div>
          ) : null}
        </div>
      )}

      {/* New entry form + entries list (not shown on system prompt tab) */}
      {!isSystemPrompt && showNew && (
        <div className="border border-blue-700/50 rounded-lg bg-blue-950/20 p-4 space-y-3">
          <div className="text-xs font-semibold text-blue-400">新建{isFewShot ? "格式示例" : "行为规则"}</div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-gray-400 mb-1 block">Key（唯一标识，snake_case）</label>
              <input
                className="w-full text-xs rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5 font-mono"
                value={newForm.key}
                onChange={(e) => setNewForm((f) => ({ ...f, key: e.target.value }))}
                placeholder="my_custom_rule"
              />
            </div>
            <div>
              <label className="text-xs text-gray-400 mb-1 block">标题</label>
              <input
                className="w-full text-xs rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
                value={newForm.title}
                onChange={(e) => setNewForm((f) => ({ ...f, title: e.target.value }))}
                placeholder="简短描述"
              />
            </div>
          </div>
          {!isFewShot && (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-gray-400 mb-1 block">分类</label>
                <select
                  className="w-full text-xs rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
                  value={newForm.category}
                  onChange={(e) => setNewForm((f) => ({ ...f, category: e.target.value }))}
                >
                  <option value="sonicos_rules">sonicos_rules</option>
                  <option value="yaml_format">yaml_format</option>
                  <option value="custom">custom</option>
                </select>
              </div>
              <div>
                <label className="text-xs text-gray-400 mb-1 block">适用范围</label>
                <select
                  className="w-full text-xs rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
                  value={newForm.applies_to}
                  onChange={(e) => setNewForm((f) => ({ ...f, applies_to: e.target.value }))}
                >
                  <option value="both">both（通用）</option>
                  <option value="method1">method1（仅 Firewall API 页面）</option>
                  <option value="method2">method2（仅 Automation 对话）</option>
                </select>
              </div>
            </div>
          )}
          <div>
            <label className="text-xs text-gray-400 mb-1 block">内容{isFewShot ? "（完整 YAML 示例）" : ""}</label>
            <textarea
              className={`w-full text-xs rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5 resize-none ${isFewShot ? "font-mono h-48" : "h-24"}`}
              value={newForm.content}
              onChange={(e) => setNewForm((f) => ({ ...f, content: e.target.value }))}
              placeholder={isFewShot ? "example_case:\n  id: ...\n  method: ..." : "描述规则内容..."}
            />
          </div>
          <div className="flex justify-end gap-2">
            <button onClick={() => setShowNew(false)} className="text-xs px-3 py-1.5 rounded bg-gray-700 hover:bg-gray-600 text-gray-200 transition">取消</button>
            <button
              onClick={createEntry}
              disabled={!newForm.key || !newForm.title || !newForm.content}
              className="text-xs px-3 py-1.5 rounded bg-blue-700 hover:bg-blue-600 text-white transition disabled:opacity-40"
            >
              保存
            </button>
          </div>
        </div>
      )}

      {/* Entries list */}
      {!isSystemPrompt && (loading ? (
        <div className="text-xs text-gray-500 py-4 text-center">加载中...</div>
      ) : entries.length === 0 ? (
        <div className="text-xs text-gray-600 py-6 text-center">暂无条目</div>
      ) : (
        <div className="space-y-2">
          {entries.map((e) => (
            <div
              key={e.id}
              className={`border rounded-lg overflow-hidden transition ${
                e.is_active ? "border-gray-700/60" : "border-gray-700/30 opacity-50"
              }`}
            >
              {/* Header row */}
              <div
                className="flex items-center gap-2 px-3 py-2 bg-gray-800/50 cursor-pointer hover:bg-gray-800/80 transition"
                onClick={() => setExpandedId(expandedId === e.id ? null : e.id)}
              >
                <span className={`w-2 h-2 rounded-full flex-shrink-0 ${e.is_active ? "bg-green-400" : "bg-gray-600"}`} />
                {!isFewShot && (
                  <span className="text-xs px-1.5 py-0.5 rounded bg-gray-700 text-gray-400 font-mono flex-shrink-0">
                    {APPLIES_LABELS[e.applies_to] ?? e.applies_to}
                  </span>
                )}
                <span className="text-xs text-gray-200 flex-1 truncate font-medium">{e.title}</span>
                {!isFewShot && (
                  <span className="text-xs text-gray-600 font-mono flex-shrink-0">{e.key}</span>
                )}
                <span className="text-xs text-gray-500 flex-shrink-0">{expandedId === e.id ? "▲" : "▼"}</span>
              </div>

              {/* Expanded: view or edit */}
              {expandedId === e.id && (
                <div className="px-3 py-3 bg-gray-900/60 border-t border-gray-700/40 space-y-3">
                  {editingId === e.id ? (
                    <>
                      <div>
                        <label className="text-xs text-gray-400 mb-1 block">标题</label>
                        <input
                          className="w-full text-xs rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
                          value={editTitle}
                          onChange={(ev) => setEditTitle(ev.target.value)}
                        />
                      </div>
                      <div>
                        <label className="text-xs text-gray-400 mb-1 block">内容</label>
                        <textarea
                          className={`w-full text-xs rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5 resize-y ${isFewShot ? "font-mono min-h-[200px]" : "min-h-[80px]"}`}
                          value={editContent}
                          onChange={(ev) => setEditContent(ev.target.value)}
                        />
                      </div>
                      <div className="flex justify-end gap-2">
                        <button onClick={() => setEditingId(null)} className="text-xs px-3 py-1.5 rounded bg-gray-700 hover:bg-gray-600 text-gray-200 transition">取消</button>
                        <button onClick={() => saveEdit(e.id)} className="text-xs px-3 py-1.5 rounded bg-blue-700 hover:bg-blue-600 text-white transition">保存</button>
                      </div>
                    </>
                  ) : (
                    <>
                      <pre className={`text-xs text-gray-300 whitespace-pre-wrap break-words ${isFewShot ? "font-mono bg-gray-950/60 p-2 rounded" : ""}`}>
                        {e.content}
                      </pre>
                      <div className="flex items-center justify-end gap-2">
                        <button onClick={() => startEdit(e)} className="text-xs text-blue-400 hover:text-blue-300 transition">编辑</button>
                        <button onClick={() => toggleActive(e)} className={`text-xs transition ${e.is_active ? "text-yellow-400 hover:text-yellow-300" : "text-green-400 hover:text-green-300"}`}>
                          {e.is_active ? "停用" : "启用"}
                        </button>
                        <button onClick={() => deleteEntry(e.id)} className="text-xs text-red-400 hover:text-red-300 transition">删除</button>
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

type PageTab = "endpoints" | "knowledge";

export default function FirewallAPIPage() {
  const [pageTab, setPageTab] = useState<PageTab>("endpoints");
  const [nodes, setNodes] = useState<FwNode[]>([]);
  const [selectedNode, setSelectedNode] = useState<number | null>(null);
  const [selectedModule, setSelectedModule] = useState("interfaces");
  const [endpoints, setEndpoints] = useState<FwEndpoint[]>([]);
  const [filterModule, setFilterModule] = useState<string>("");
  const [filterPlatform, setFilterPlatform] = useState<string>("Gen7");
  const [loading, setLoading] = useState(false);

  // Modals
  const [editEp, setEditEp] = useState<Partial<FwEndpoint> | null>(null);
  const [yamlPreview, setYamlPreview] = useState<{ yaml: string; module: string } | null>(null);
  const [syncModal, setSyncModal] = useState<{ yaml: string; module: string } | null>(null);

  // SSE
  const [streamUrl, setStreamUrl] = useState<string | null>(null);

  const loadEndpoints = useCallback(async () => {
    setLoading(true);
    setEpPage(1);
    try {
      const data = await fwApiApi.listEndpoints(filterModule || undefined, filterPlatform || undefined);
      setEndpoints(data);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  }, [filterModule, filterPlatform]);

  useEffect(() => {
    fwApiApi.listNodes().then((ns) => {
      setNodes(ns);
      if (ns.length > 0) setSelectedNode(ns[0].id);
    }).catch(() => {});
    loadEndpoints();
  }, [loadEndpoints]);

  const handleCapture = () => {
    if (!selectedNode) return;
    const url = fwApiApi.captureStreamUrl(getToken(), selectedNode, selectedModule);
    setStreamUrl(url);
  };

  const handleGenerate = () => {
    const mod = filterModule || selectedModule;
    const url = fwApiApi.generateStreamUrl(getToken(), mod);
    setStreamUrl(url);
  };

  const handleSaveEdit = async (data: Partial<FwEndpoint>) => {
    try {
      if (data.id) {
        await fwApiApi.updateEndpoint(data.id, data);
      } else {
        await fwApiApi.createEndpoint(data);
      }
      setEditEp(null);
      loadEndpoints();
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : String(e));
    }
  };

  const handleDelete = async (id: number) => {
    if (!confirm("确认删除该端点？")) return;
    try {
      await fwApiApi.deleteEndpoint(id);
      loadEndpoints();
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : String(e));
    }
  };

  const handleSyncDone = (hostId: number, yaml: string) => {
    setSyncModal(null);
    const url = fwApiApi.syncStreamUrl(getToken());
    // POST sync/stream requires body — use fetch directly via a one-time POST SSE workaround:
    // We pass yaml_content via a POST body. Since EventSource doesn't support POST,
    // we encode params in the URL and use a GET approach with yaml pre-saved in DB.
    // The backend uses the DB's generated_yaml if no yaml_content is in the body.
    // For custom yaml (edited), we POST once to save it, then stream.
    const syncUrl = `${url}&dummy=1`;
    void syncUrl; // URL not used directly — POST handled below
    startSyncStream(hostId, yaml);
  };

  const startSyncStream = (hostId: number, yaml: string) => {
    // POST to sync/stream via fetch+ReadableStream (non-EventSource)
    const token = getToken();
    const mod = filterModule || selectedModule;

    // We'll use a blob URL trick: POST the body, stream via fetch
    setStreamUrl(null); // reset log panel

    const ctrl = new AbortController();
    (async () => {
      try {
        const res = await fetch(`/api/v1/fw-api/sync/stream?token=${encodeURIComponent(token)}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ module: mod, host_id: hostId, yaml_content: yaml }),
          signal: ctrl.signal,
        });
        const reader = res.body?.getReader();
        if (!reader) return;
        const decoder = new TextDecoder();
        let buf = "";
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const parts = buf.split("\n\n");
          buf = parts.pop() ?? "";
          for (const part of parts) {
            const line = part.replace(/^data:\s*/, "").trim();
            if (!line) continue;
            try {
              const obj = JSON.parse(line);
              if (obj.level === "RESULT") {
                // refresh endpoints after sync
                loadEndpoints();
              }
              // Dispatch a synthetic SSE-like event to LogStreamPanel
              // We do this by temporarily setting a data-url approach — instead,
              // we display in the panel by using an internal event approach.
              // Since LogStreamPanel uses EventSource, we use a different mechanism here:
              // post a synthetic message to a BroadcastChannel or just update state directly.
              setSyncLines((prev) => [...prev, obj]);
            } catch {
              /* ignore */
            }
          }
        }
      } catch {
        /* ignore */
      }
    })();
    setSyncLines([]);
    setSyncing(true);
    setSyncCtrl(ctrl);
  };

  const [syncLines, setSyncLines] = useState<Array<Record<string, unknown>>>([]);
  const [, setSyncing] = useState(false);
  const [, setSyncCtrl] = useState<AbortController | null>(null);
  const [epPage, setEpPage] = useState(1);
  const EP_PAGE_SIZE = 20;

  const filteredEndpoints = endpoints;
  const hasEndpoints = filteredEndpoints.length > 0;
  const displayModule = filterModule || selectedModule;

  const epTotalPages = Math.max(1, Math.ceil(filteredEndpoints.length / EP_PAGE_SIZE));
  const pagedEndpoints = filteredEndpoints.slice((epPage - 1) * EP_PAGE_SIZE, epPage * EP_PAGE_SIZE);

  return (
    <div className="p-6 space-y-5 text-sm text-gray-200 min-h-screen">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-bold text-gray-100">Firewall API</h1>
      </div>

      {/* Top-level tab navigation */}
      <div className="flex gap-1 border-b border-gray-700/60">
        {([["endpoints", "端点管理"], ["knowledge", "知识库"]] as [PageTab, string][]).map(([k, label]) => (
          <button
            key={k}
            onClick={() => setPageTab(k)}
            className={`px-5 py-2.5 text-sm font-medium border-b-2 transition -mb-px ${
              pageTab === k
                ? "border-blue-500 text-blue-400"
                : "border-transparent text-gray-400 hover:text-gray-200"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Knowledge tab */}
      {pageTab === "knowledge" && <KnowledgePanel />}

      {/* Endpoints tab content — hidden when knowledge tab is active */}
      {pageTab === "endpoints" && <>

      {/* ① Config bar */}
      <div className="flex flex-wrap items-end gap-3 bg-gray-800/50 border border-gray-700/60 rounded-lg p-4">
        {/* Firewall node selector */}
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-400">防火墙设备</label>
          <select
            className="text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5 min-w-[200px]"
            value={selectedNode ?? ""}
            onChange={(e) => setSelectedNode(Number(e.target.value))}
          >
            {nodes.length === 0 && <option value="">（无防火墙设备）</option>}
            {nodes.map((n) => (
              <option key={n.id} value={n.id}>
                {n.name}{n.ip_address ? ` (${n.ip_address})` : ""}
              </option>
            ))}
          </select>
        </div>

        {/* Module selector */}
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-400">模块</label>
          <select
            className="text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
            value={selectedModule}
            onChange={(e) => setSelectedModule(e.target.value)}
          >
            {MODULES.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </div>

        {/* Capture button */}
        <button
          onClick={handleCapture}
          disabled={!selectedNode}
          className="px-4 py-1.5 rounded bg-orange-600 hover:bg-orange-500 text-white font-medium transition disabled:opacity-40 self-end"
        >
          ⟳ Capture
        </button>

        {/* Platform filter */}
        <div className="flex flex-col gap-1 ml-auto">
          <label className="text-xs text-gray-400">Platform</label>
          <select
            className="text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
            value={filterPlatform}
            onChange={(e) => setFilterPlatform(e.target.value)}
          >
            <option value="">全部</option>
            <option value="Gen7">Gen7</option>
            <option value="Gen6">Gen6</option>
          </select>
        </div>

        {/* Module filter */}
        <div className="flex flex-col gap-1">
          <label className="text-xs text-gray-400">过滤模块</label>
          <select
            className="text-sm rounded bg-gray-800 border border-gray-600 text-gray-200 px-2 py-1.5"
            value={filterModule}
            onChange={(e) => setFilterModule(e.target.value)}
          >
            <option value="">全部模块</option>
            {MODULES.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </div>
      </div>

      {/* ② Endpoints table */}
      <div className="border border-gray-700/60 rounded-lg overflow-hidden">
        <div className="flex items-center justify-between px-4 py-2.5 bg-gray-800/60 border-b border-gray-700/40">
          <span className="text-xs font-semibold text-gray-300">
            API 端点库 {filteredEndpoints.length > 0 && `(${filteredEndpoints.length})`}
          </span>
          <button
            onClick={() => setEditEp({ module: selectedModule, method: "GET" })}
            className="text-xs px-3 py-1 rounded bg-gray-700 hover:bg-gray-600 text-gray-200 transition"
          >
            + 手动添加
          </button>
        </div>

        {loading ? (
          <div className="px-4 py-6 text-center text-gray-500 text-xs">加载中...</div>
        ) : filteredEndpoints.length === 0 ? (
          <div className="px-4 py-8 text-center text-gray-600 text-xs">
            暂无端点数据
          </div>
        ) : (
          <>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-gray-700/40 text-gray-400 text-left">
                  <th className="px-3 py-2">Platform</th>
                  <th className="px-3 py-2">模块</th>
                  <th className="px-3 py-2">方法</th>
                  <th className="px-3 py-2">Endpoint</th>
                  <th className="px-3 py-2 text-center">状态码</th>
                  <th className="px-3 py-2">备注</th>
                  <th className="px-3 py-2 text-right">操作</th>
                </tr>
              </thead>
              <tbody>
                {pagedEndpoints.map((ep) => (
                  <tr key={ep.id} className="border-b border-gray-700/20 hover:bg-gray-800/30 transition">
                    <td className="px-3 py-2">
                      <span className="px-1.5 py-0.5 rounded text-xs font-medium bg-purple-900/50 text-purple-300 border border-purple-700/40">
                        {ep.platform}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-gray-400">{ep.module}</td>
                    <td className="px-3 py-2">
                      <span className={`px-1.5 py-0.5 rounded text-xs font-mono font-semibold ${METHOD_BADGE[ep.method] ?? "bg-gray-700 text-gray-300"}`}>
                        {ep.method}
                      </span>
                    </td>
                    <td className="px-3 py-2 font-mono text-gray-300 max-w-xs truncate" title={ep.endpoint}>
                      {ep.endpoint}
                    </td>
                    <td className="px-3 py-2 text-center">
                      <span className={`px-1.5 py-0.5 rounded ${ep.status_code && ep.status_code < 300 ? "bg-green-900/40 text-green-300" : "bg-red-900/40 text-red-300"}`}>
                        {ep.status_code ?? "—"}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-gray-500 max-w-[160px] truncate">{ep.notes ?? "—"}</td>
                    <td className="px-3 py-2 text-right space-x-2">
                      <button onClick={() => setEditEp(ep)} className="text-blue-400 hover:text-blue-300 transition">编辑</button>
                      <button onClick={() => handleDelete(ep.id)} className="text-red-400 hover:text-red-300 transition">删除</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {epTotalPages > 1 && (
            <div className="flex items-center justify-between px-4 py-2 border-t border-gray-700/40 bg-gray-800/30">
              <span className="text-xs text-gray-500">
                第 {epPage} / {epTotalPages} 页，共 {filteredEndpoints.length} 条
              </span>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => setEpPage(1)}
                  disabled={epPage === 1}
                  className="px-2 py-1 text-xs rounded bg-gray-700 hover:bg-gray-600 text-gray-300 disabled:opacity-40 transition"
                >«</button>
                <button
                  onClick={() => setEpPage((p) => Math.max(1, p - 1))}
                  disabled={epPage === 1}
                  className="px-2 py-1 text-xs rounded bg-gray-700 hover:bg-gray-600 text-gray-300 disabled:opacity-40 transition"
                >‹</button>
                {(() => {
                  const pages = Array.from({ length: epTotalPages }, (_, i) => i + 1)
                    .filter((p) => p === 1 || p === epTotalPages || Math.abs(p - epPage) <= 2);
                  const withEllipsis: (number | string)[] = [];
                  pages.forEach((p, i) => {
                    if (i > 0 && p - pages[i - 1] > 1) withEllipsis.push("…");
                    withEllipsis.push(p);
                  });
                  return withEllipsis.map((p, i) =>
                    typeof p === "string" ? (
                      <span key={`e${i}`} className="px-1 text-xs text-gray-600">…</span>
                    ) : (
                      <button
                        key={p}
                        onClick={() => setEpPage(p)}
                        className={`px-2 py-1 text-xs rounded transition ${
                          epPage === p ? "bg-blue-600 text-white" : "bg-gray-700 hover:bg-gray-600 text-gray-300"
                        }`}
                      >{p}</button>
                    )
                  );
                })()}
                <button
                  onClick={() => setEpPage((p) => Math.min(epTotalPages, p + 1))}
                  disabled={epPage === epTotalPages}
                  className="px-2 py-1 text-xs rounded bg-gray-700 hover:bg-gray-600 text-gray-300 disabled:opacity-40 transition"
                >›</button>
                <button
                  onClick={() => setEpPage(epTotalPages)}
                  disabled={epPage === epTotalPages}
                  className="px-2 py-1 text-xs rounded bg-gray-700 hover:bg-gray-600 text-gray-300 disabled:opacity-40 transition"
                >»</button>
              </div>
            </div>
          )}
          </>
        )}
      </div>

      {/* ③ Action bar */}
      {hasEndpoints && (
        <div className="flex items-center gap-3">
          <button
            onClick={handleGenerate}
            className="px-4 py-2 rounded bg-purple-700 hover:bg-purple-600 text-white font-medium transition"
          >
            ✨ Generate Cases
          </button>
          <button
            onClick={() => {
              const latestYaml = endpoints.find((e) => e.module === displayModule && e.generated_yaml)?.generated_yaml ?? "";
              setSyncModal({ yaml: latestYaml, module: displayModule });
            }}
            disabled={!endpoints.some((e) => e.module === displayModule && e.generated_yaml)}
            className="px-4 py-2 rounded bg-green-700 hover:bg-green-600 text-white font-medium transition disabled:opacity-40"
            title={!endpoints.some((e) => e.module === displayModule && e.generated_yaml) ? "请先 Generate Cases" : ""}
          >
            🚀 Sync to Testbed
          </button>
          <span className="text-xs text-gray-500 ml-1">模块: {displayModule}</span>
        </div>
      )}

      {/* ④ Log panels */}
      <LogStreamPanel
        streamUrl={streamUrl}
        onResult={(payload) => {
          const p = payload as Record<string, unknown>;
          if (p?.yaml && typeof p.yaml === "string") {
            setYamlPreview({ yaml: p.yaml as string, module: p.module as string ?? displayModule });
            loadEndpoints(); // refresh to show generated_yaml in endpoints
          }
          if (typeof p?.added === "number") {
            // sync result
            loadEndpoints();
          }
        }}
        onDone={() => {
          if (streamUrl?.includes("capture")) loadEndpoints();
        }}
      />

      {/* Sync SSE inline panel */}
      {syncLines.length > 0 && (
        <div className="border border-gray-700 rounded-lg overflow-hidden">
          <div className="flex items-center justify-between px-3 py-2 bg-gray-800 border-b border-gray-700">
            <span className="text-xs font-semibold text-gray-300">同步日志</span>
            <button onClick={() => setSyncLines([])} className="text-xs text-gray-500 hover:text-gray-300 transition">清空</button>
          </div>
          <div className="h-40 overflow-y-auto bg-gray-950 px-3 py-2 font-mono text-xs">
            {syncLines.map((ln, i) => {
              const level = String(ln.level ?? "INFO");
              const msg = ln.msg ? String(ln.msg) : JSON.stringify(ln);
              const colors: Record<string, string> = {
                INFO: "text-gray-300", WARN: "text-yellow-400",
                ERROR: "text-red-400", RESULT: "text-blue-300 font-semibold",
              };
              return (
                <div key={i} className={colors[level] ?? "text-gray-400"}>
                  <span className="text-gray-600 mr-2">[{level}]</span>{msg}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Edit modal */}
      {editEp && (
        <EditModal ep={editEp} onSave={handleSaveEdit} onClose={() => setEditEp(null)} />
      )}

      {/* YAML preview modal */}
      {yamlPreview && (
        <YamlPreviewModal
          yaml={yamlPreview.yaml}
          module={yamlPreview.module}
          onSync={(yaml) => {
            setYamlPreview(null);
            setSyncModal({ yaml, module: yamlPreview.module });
          }}
          onClose={() => setYamlPreview(null)}
        />
      )}

      {/* Sync modal */}
      {syncModal && (
        <SyncModal
          module={syncModal.module}
          yaml={syncModal.yaml}
          onClose={() => setSyncModal(null)}
          onStartSync={handleSyncDone}
        />
      )}
      </>}
    </div>
  );
}
