import { useState, useEffect, useRef, useCallback } from "react";
import { automationApi, suitesApi, sendMessageV2 } from "../api/automation";
import { testbedsApi } from "../api/client";
import type { Conversation, Message, Script, Worker, Execution, QualityDashboard, KnowledgeEntry, KnowledgeEntryCreate, KnowledgeEntryPatch, GeneratedSuite, SuiteFile, SuiteVersionMeta, SuiteRunResult, AgentEvent } from "../api/automation";
import type { Testbed } from "../types/index";

// ── helpers ───────────────────────────────────────────────
function timeAgo(iso: string | null): string {
  if (!iso) return "—";
  const s = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

function statusBadge(status: string) {
  const map: Record<string, string> = {
    success: "bg-green-800/60 text-green-300",
    failed: "bg-red-800/60 text-red-300",
    running: "bg-blue-800/60 text-blue-300",
    pending: "bg-yellow-800/60 text-yellow-300",
    cancelled: "bg-gray-700 text-gray-400",
    online: "bg-green-800/60 text-green-300",
    offline: "bg-gray-700 text-gray-400",
    draining: "bg-orange-800/60 text-orange-300",
    open: "bg-red-800/60 text-red-300",
    dismissed: "bg-gray-700 text-gray-400",
    resolved: "bg-green-800/60 text-green-300",
    draft: "bg-yellow-800/60 text-yellow-300",
    validated: "bg-teal-800/60 text-teal-300",
    synced: "bg-indigo-800/60 text-indigo-300",
    passed: "bg-green-800/60 text-green-300",
  };
  return (
    <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${map[status] ?? "bg-gray-700 text-gray-300"}`}>
      {status}
    </span>
  );
}

// ── per-message run state ──────────────────────────────────
interface MsgRunState {
  saving: boolean;
  savedFolder: string | null;
  savedTestFile: string | null;
  execId: number | null;
  execStatus: string | null;
  execOutput: string | null;
  sshExecId: number | null;
  sshStatus: string | null;
  sshOutput: string | null;
}

// ── SaveSuiteModal ─────────────────────────────────────────
function agentEventLine(ev: AgentEvent): string {
  switch (ev.event) {
    case "phase": {
      if (ev.phase === "generate") {
        return "▶ 阶段: generate · 正在生成 YAML/pytest 文件，约需 1 分钟，请稍候";
      }
      if (ev.phase === "research") {
        return "▶ 阶段: research · 检索真实端点与框架样例";
      }
      return `▶ 阶段: ${ev.phase ?? ""}`;
    }
    case "classified":
      return ev.ready === false
        ? `◇ 需澄清${ev.module ? ` · 模块: ${ev.module}` : ""}`
        : `◇ 判定: ${ev.test_type ?? "?"} / ${ev.module ?? "?"}`;
    case "tool_call": {
      const a = ev.args ?? {};
      const keys = Object.keys(a);
      const arg = keys.length ? `${keys[0]}=${String(a[keys[0]]).slice(0, 60)}` : "";
      return `⚙ 工具调用: ${ev.name ?? "tool"}${arg ? ` (${arg})` : ""}`;
    }
    case "validation": {
      const tag = ev.repaired ? " (自愈)" : "";
      return ev.valid
        ? `✓ 静态校验通过${tag}`
        : `✗ 校验失败: ${(ev.errors ?? []).slice(0, 2).join("; ")}`;
    }
    case "clarify":
      return `? ${ev.question ?? ""}`;
    case "warning":
      return `⚠ ${ev.message ?? ""}`;
    case "error":
      return `✗ 生成失败: ${ev.message ?? ""}`;
    case "done":
      return `✓ 生成完成 · 套件 #${ev.suite_id ?? "?"} (${ev.module ?? ""})`;
    default:
      return "· ...";
  }
}

const KNOWN_MODULE_PATHS = ["api/interfaces", "api/zones", "api/access_rules", "api/nat", "api/address_objects", "api/routing", "api/dhcp", "api/vpn", "api/system"];

function SaveSuiteModal({
  onConfirm,
  onCancel,
}: {
  onConfirm: (modulePath: string, baseName: string) => void;
  onCancel: () => void;
}) {
  const [modulePath, setModulePath] = useState("api/interfaces");
  const [baseName, setBaseName] = useState("");
  const [customPath, setCustomPath] = useState(false);

  const safeBase = baseName.replace(/[^a-zA-Z0-9_]/g, "_");
  const sub = modulePath.split("/").slice(1).join("/") || modulePath.split("/").pop() || modulePath;

  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center">
      <div className="bg-gray-800 border border-gray-600 rounded-lg p-6 w-[480px] shadow-xl">
        <h3 className="text-white font-semibold mb-4">保存测试套件</h3>

        <label className="block text-xs text-gray-400 mb-1">模块路径</label>
        {customPath ? (
          <input
            value={modulePath}
            onChange={(e) => setModulePath(e.target.value)}
            placeholder="api/interfaces"
            className="w-full bg-gray-900 border border-gray-600 text-white text-sm rounded px-3 py-1.5 mb-3 outline-none focus:border-blue-500"
          />
        ) : (
          <select
            value={modulePath}
            onChange={(e) => setModulePath(e.target.value)}
            className="w-full bg-gray-900 border border-gray-600 text-white text-sm rounded px-3 py-1.5 mb-1 outline-none focus:border-blue-500"
          >
            {KNOWN_MODULE_PATHS.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        )}
        <button onClick={() => setCustomPath(!customPath)} className="text-xs text-blue-400 hover:text-blue-300 mb-3">
          {customPath ? "← 选择已知路径" : "手动输入路径 →"}
        </button>

        <label className="block text-xs text-gray-400 mb-1">自定义名称</label>
        <input
          value={baseName}
          onChange={(e) => setBaseName(e.target.value)}
          placeholder="x3_interfaces_config"
          className="w-full bg-gray-900 border border-gray-600 text-white text-sm rounded px-3 py-1.5 mb-4 outline-none focus:border-blue-500"
        />

        {safeBase && (
          <div className="bg-gray-900/60 rounded p-3 text-xs text-gray-400 mb-4 space-y-1">
            <p className="text-gray-300 font-medium text-xs mb-1">预览：</p>
            <p>· tests/{modulePath}/test_{safeBase}.py</p>
            <p>· tests/api/data/{sub}/{safeBase}_cases.yaml</p>
          </div>
        )}

        <div className="flex justify-end gap-2">
          <button onClick={onCancel} className="text-sm text-gray-400 hover:text-white px-4 py-1.5 rounded transition">取消</button>
          <button
            disabled={!safeBase}
            onClick={() => onConfirm(modulePath, safeBase)}
            className="text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-40 text-white px-4 py-1.5 rounded transition"
          >确认保存</button>
        </div>
      </div>
    </div>
  );
}

type TestMode = "api" | "cli" | "functional" | "ui";

const TEST_TEMPLATES: Record<TestMode, string> = {
  api: `[测试类型: API]
功能模块: <填写，如"接口配置 X3">
接口路径: <填写，如 PUT /sonicos/interfaces/ipv4/name/X3>
测试目标: <填写，如"配置为 LAN zone，IP 10.0.3.1/24">
验证方式: <填写，如"GET 验证 zone 和 IP">`,
  cli: `[测试类型: CLI]
功能模块: <填写，如"接口 CLI 配置">
CLI 命令序列: <填写，如"configure → interface X3 → ip-assignment ...">
期望输出关键词: <填写，如"10.0.3.1">`,
  functional: `[测试类型: Functional]
功能模块: <填写，如"LAN→WAN 访问规则">
操作序列: <填写，如"创建 ACL，验证 ping 通">
验证方式: <填写，如"SSH 到 LAN host ping WAN host">`,
  ui: `[测试类型: UI]
功能模块: <填写，如"Network Interfaces 页面">
操作步骤: <填写，如"登录 → 导航到接口页面 → 编辑 X3 → 保存">
验证内容: <填写，如"页面显示 X3 zone=LAN">`,
};

// ── Chat window ────────────────────────────────────────────
function ChatPanel({ conv, onBack, onOpenSuite }: { conv: Conversation; onBack: () => void; onOpenSuite: () => void }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [testbeds, setTestbeds] = useState<Testbed[]>([]);
  const [testbedId, setTestbedId] = useState<number | null>(null);
  const [testMode, setTestMode] = useState<TestMode | null>(null);
  const [runState, setRunState] = useState<Record<number, MsgRunState>>({});
  const bottomRef = useRef<HTMLDivElement>(null);
  const pollRefs = useRef<Record<string, ReturnType<typeof setInterval>>>({});

  useEffect(() => {
    setMessages([]);
    setError(null);
    setRunState({});
    automationApi.getMessages(conv.id).then(setMessages).catch(() => {});
    testbedsApi.list?.().then((tb) => setTestbeds(Array.isArray(tb) ? tb : [])).catch(() => {});
  }, [conv.id]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // clean up polls on unmount
  useEffect(() => {
    return () => { Object.values(pollRefs.current).forEach(clearInterval); };
  }, []);

  const [saveSuiteModalMsg, setSaveSuiteModalMsg] = useState<Message | null>(null);
  const [streamEvts, setStreamEvts] = useState<AgentEvent[]>([]);

  const rs = (msgId: number): MsgRunState =>
    runState[msgId] ?? { saving: false, savedFolder: null, savedTestFile: null, execId: null, execStatus: null, execOutput: null, sshExecId: null, sshStatus: null, sshOutput: null };

  const setRs = (msgId: number, patch: Partial<MsgRunState>) =>
    setRunState((prev) => ({ ...prev, [msgId]: { ...rs(msgId), ...patch } }));

  const pollExecution = (msgId: number, execId: number, field: "exec" | "ssh") => {
    const key = `${msgId}-${field}`;
    if (pollRefs.current[key]) clearInterval(pollRefs.current[key]);
    pollRefs.current[key] = setInterval(async () => {
      try {
        const updated = await automationApi.getExecution(execId);
        if (field === "exec") {
          setRs(msgId, { execStatus: updated.status, execOutput: updated.output ?? null });
        } else {
          setRs(msgId, { sshStatus: updated.status, sshOutput: updated.output ?? null });
        }
        if (["success", "failed", "cancelled"].includes(updated.status)) {
          clearInterval(pollRefs.current[key]);
        }
      } catch {
        clearInterval(pollRefs.current[key]);
      }
    }, 3000);
  };

  // Parse manifest.json from message code to get module/framework info
  const parseManifest = (msg: Message): { module?: string; framework?: boolean } | null => {
    if (!msg.code) return null;
    try {
      const files: { name: string; content: string }[] = JSON.parse(msg.code);
      const mf = files.find((f) => f.name === "manifest.json");
      if (mf) return JSON.parse(mf.content);
    } catch { /* ignore */ }
    return null;
  };

  const handleSaveSuite = (msg: Message) => {
    const manifest = parseManifest(msg);
    if (manifest?.framework) {
      // Framework mode — show custom name modal
      setSaveSuiteModalMsg(msg);
    } else {
      // Legacy mode — save directly
      _doSaveSuite(msg, undefined, undefined, undefined);
    }
  };

  const _doSaveSuite = async (msg: Message, modulePath?: string, baseName?: string, customBaseName?: string) => {
    setRs(msg.id, { saving: true });
    setSaveSuiteModalMsg(null);
    try {
      const manifest = parseManifest(msg);
      const resolvedModule = modulePath ?? ((manifest?.framework && manifest?.module) ? manifest.module : (testMode ?? undefined));
      const folder = resolvedModule ? undefined : `conv_${conv.id}`;
      const res = await automationApi.saveSuite(msg.id, folder, resolvedModule, customBaseName ?? baseName);
      setRs(msg.id, { saving: false, savedFolder: res.folder, savedTestFile: res.test_file ?? null });
    } catch (e: unknown) {
      alert(`Save failed: ${e instanceof Error ? e.message : e}`);
      setRs(msg.id, { saving: false });
    }
  };

const handleRunOnTestbed = async (msg: Message) => {
    if (!testbedId) return;
    const folder = rs(msg.id).savedFolder;
    if (!folder) return;
    setRs(msg.id, { execStatus: "queued", execOutput: null });
    try {
      const exec = await automationApi.runOnTestbed(msg.id, testbedId, folder);
      setRs(msg.id, { execId: exec.id, execStatus: exec.status });
      pollExecution(msg.id, exec.id, "exec");
    } catch (e: unknown) {
      alert(`Run failed: ${e instanceof Error ? e.message : e}`);
      setRs(msg.id, { execStatus: "failed" });
    }
  };

  const handleRunSSH = async (msg: Message) => {
    if (!testbedId) return;
    const folder = rs(msg.id).savedFolder;
    if (!folder) return;
    setRs(msg.id, { sshStatus: "running", sshOutput: null });
    try {
      const exec = await automationApi.runSSH(msg.id, testbedId, folder);
      setRs(msg.id, { sshExecId: exec.id, sshStatus: exec.status });
      pollExecution(msg.id, exec.id, "ssh");
    } catch (e: unknown) {
      alert(`SSH run failed: ${e instanceof Error ? e.message : e}`);
      setRs(msg.id, { sshStatus: "failed" });
    }
  };

  const send = async () => {
    if (!input.trim() || sending) return;
    const text = input.trim();
    setInput("");
    setSending(true);
    setError(null);
    setStreamEvts([]);

    const tmpUser: Message = {
      id: -Date.now(), conversation_id: conv.id, role: "user",
      content: text, code: null, code_language: null,
      tokens_used: null, model_used: null, meta: null,
      created_at: new Date().toISOString(),
    };
    setMessages((m) => [...m, tmpUser]);

    const evts: AgentEvent[] = [];
    try {
      const contextHint = testMode ? `GENERATE:${testMode}` : undefined;
      await sendMessageV2(conv.id, text, contextHint, (ev) => {
        evts.push(ev);
        setStreamEvts([...evts]);
      });
      // Server persists user + assistant messages; reload source of truth
      setMessages(await automationApi.getMessages(conv.id));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "发送失败");
      // Best-effort reload from server so the UI shows what was actually
      // persisted (backend commits the user message before streaming).
      // Falls back to keeping tmpUser so the user at least sees their own
      // question instead of a blank dialog.
      try {
        setMessages(await automationApi.getMessages(conv.id));
      } catch {
        // keep tmpUser in place
      }
    } finally {
      setSending(false);
      setStreamEvts([]);
    }
  };

  const renderContent = (msg: Message) => {
    // Try multi-file JSON format (Phase C)
    if (msg.code) {
      try {
        const files: { name: string; language: string; content: string }[] = JSON.parse(msg.code);
        if (Array.isArray(files) && files.length > 0) {
          const textPart = (msg.content || "").split("```")[0].trim();
          return (
            <div>
              {textPart && <p className="text-sm text-gray-200 whitespace-pre-wrap leading-relaxed mb-2">{textPart}</p>}
              {files.filter((f) => f.name !== "manifest.json").map((f, i) => (
                <div key={i} className="mb-2">
                  <div className="text-xs text-gray-400 font-mono mb-0.5 flex items-center gap-1">
                    <span className="text-blue-400">■</span> {f.name}
                  </div>
                  <pre className="bg-gray-900 text-green-300 text-xs rounded p-2 overflow-auto max-h-64 font-mono whitespace-pre-wrap">
                    {f.content}
                  </pre>
                </div>
              ))}
            </div>
          );
        }
      } catch { /* fallback below */ }
    }

    // Original single-code-block rendering
    const parts: JSX.Element[] = [];
    const text = msg.content || "";
    const codeRe = /```(\w+)?\n?([\s\S]*?)```/g;
    let last = 0;
    let m;
    let i = 0;
    while ((m = codeRe.exec(text)) !== null) {
      if (m.index > last) {
        parts.push(<p key={`t${i++}`} className="text-sm text-gray-200 whitespace-pre-wrap leading-relaxed">{text.slice(last, m.index)}</p>);
      }
      parts.push(
        <pre key={`c${i++}`} className="bg-gray-900 text-green-300 text-xs rounded p-3 overflow-x-auto my-2 font-mono">
          {m[2].trim()}
        </pre>
      );
      last = m.index + m[0].length;
    }
    if (last < text.length) {
      parts.push(<p key={`t${i++}`} className="text-sm text-gray-200 whitespace-pre-wrap leading-relaxed">{text.slice(last)}</p>);
    }
    return parts.length > 0 ? parts : <p className="text-sm text-gray-200 whitespace-pre-wrap">{text}</p>;
  };

  const renderRunPanel = (msg: Message) => {
    if (msg.role !== "assistant" || !msg.code) return null;
    const state = rs(msg.id);

    // Agent v2: suite already persisted in DB — link to suite manager
    const meta = (msg.meta ?? {}) as Record<string, unknown>;
    const suiteId = typeof meta.suite_id === "number" ? meta.suite_id : null;
    if (suiteId !== null) {
      return (
        <div className="mt-2 pt-2 border-t border-gray-600 flex items-center gap-2 flex-wrap">
          <span className="text-xs text-gray-400">套件已保存:</span>
          <span className="text-xs px-1.5 py-0.5 rounded bg-indigo-800/60 text-indigo-300">#{suiteId}</span>
          {meta.valid === false && (
            <span className="text-xs px-1.5 py-0.5 rounded bg-yellow-800/60 text-yellow-300">校验未通过</span>
          )}
          <button onClick={onOpenSuite} className="text-xs text-blue-400 hover:text-blue-300 underline transition">
            去套件管理 →
          </button>
        </div>
      );
    }

    // parse file names for display
    let fileNames: string[] = [];
    let manifestModule: string | null = null;
    try {
      const parsed = JSON.parse(msg.code);
      fileNames = parsed.map((f: { name: string }) => f.name);
      const mf = parsed.find((f: { name: string }) => f.name === "manifest.json");
      if (mf) {
        const m = JSON.parse(mf.content);
        if (m.framework && m.module) manifestModule = m.module;
      }
    } catch { /* no op */ }

    const resolvedModule = manifestModule ?? testMode;
    const execDone = state.execStatus && ["success", "failed"].includes(state.execStatus);
    const sshDone = state.sshStatus && ["success", "failed"].includes(state.sshStatus);

    return (
      <div className="mt-2 pt-2 border-t border-gray-600 space-y-2">
        {/* file chips */}
        {fileNames.filter((n) => n !== "manifest.json").length > 0 && (
          <div className="flex flex-wrap gap-1">
            {fileNames.filter((n) => n !== "manifest.json").map((n) => (
              <span key={n} className="text-xs bg-gray-800 text-blue-300 px-1.5 py-0.5 rounded font-mono">{n}</span>
            ))}
            {resolvedModule && (
              <span className="text-xs bg-blue-900/50 text-blue-300 px-1.5 py-0.5 rounded">
                写入: test_framework/{resolvedModule}/
              </span>
            )}
          </div>
        )}

        {/* controls row */}
        <div className="flex items-center gap-2 flex-wrap">
          <select
            value={testbedId ?? ""}
            onChange={(e) => setTestbedId(Number(e.target.value) || null)}
            className="text-xs bg-gray-800 border border-gray-600 text-white rounded px-2 py-1 focus:outline-none"
          >
            <option value="">-- Testbed --</option>
            {testbeds.map((t) => (
              <option key={t.id} value={t.id}>{t.name}</option>
            ))}
          </select>

          <button
            disabled={state.saving}
            onClick={() => handleSaveSuite(msg)}
            className="text-xs bg-gray-600 hover:bg-gray-500 disabled:opacity-50 text-white px-3 py-1 rounded transition"
          >
            {state.saving ? "Saving..." : state.savedFolder ? `✓ ${state.savedFolder}` : "Save Suite"}
          </button>

          <button
            disabled={!testbedId || !state.savedFolder || state.execStatus === "queued" || state.execStatus === "running"}
            onClick={() => handleRunOnTestbed(msg)}
            className="text-xs bg-blue-700 hover:bg-blue-600 disabled:opacity-40 text-white px-3 py-1 rounded transition"
            title={!state.savedFolder ? "请先点击 Save Suite" : "Via RabbitMQ Worker"}
          >
            {state.execStatus === "queued" || state.execStatus === "running" ? "⏳ Running..." : "Run (MQ)"}
          </button>

          <button
            disabled={!testbedId || !state.savedFolder || state.sshStatus === "running"}
            onClick={() => handleRunSSH(msg)}
            className="text-xs bg-purple-700 hover:bg-purple-600 disabled:opacity-40 text-white px-3 py-1 rounded transition"
            title={!state.savedFolder ? "请先点击 Save Suite" : "Direct SSH execution (debug)"}
          >
            {state.sshStatus === "running" ? "⏳ SSH..." : "Run (SSH)"}
          </button>
        </div>

        {/* MQ execution status */}
        {state.execStatus && (
          <div className={`text-xs px-2 py-0.5 rounded inline-block ${
            state.execStatus === "success" ? "bg-green-900/50 text-green-300" :
            state.execStatus === "failed"  ? "bg-red-900/50 text-red-300" :
            "bg-gray-800 text-gray-300"
          }`}>
            MQ: {state.execStatus}
          </div>
        )}
        {execDone && state.execOutput && (
          <details className="text-xs">
            <summary className="cursor-pointer text-gray-400 hover:text-white">MQ Output</summary>
            <pre className="mt-1 bg-gray-900 rounded p-2 overflow-auto max-h-40 text-gray-300 whitespace-pre-wrap font-mono">{state.execOutput}</pre>
          </details>
        )}

        {/* SSH execution status */}
        {state.sshStatus && (
          <div className={`text-xs px-2 py-0.5 rounded inline-block ${
            state.sshStatus === "success" ? "bg-green-900/50 text-green-300" :
            state.sshStatus === "failed"  ? "bg-red-900/50 text-red-300" :
            "bg-purple-900/50 text-purple-300"
          }`}>
            SSH: {state.sshStatus}
          </div>
        )}
        {sshDone && state.sshOutput && (
          <details className="text-xs">
            <summary className="cursor-pointer text-gray-400 hover:text-white">SSH Output</summary>
            <pre className="mt-1 bg-gray-900 rounded p-2 overflow-auto max-h-40 text-gray-300 whitespace-pre-wrap font-mono">{state.sshOutput}</pre>
          </details>
        )}
      </div>
    );
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center gap-3 px-4 py-3 border-b border-gray-700">
        <button onClick={onBack} className="text-gray-400 hover:text-white transition text-lg leading-none">←</button>
        <div className="flex-1 min-w-0">
          <p className="text-white font-medium text-sm truncate">{conv.title || "新对话"}</p>
          <p className="text-gray-500 text-xs">{timeAgo(conv.updated_at || conv.created_at)}</p>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-600 text-sm mt-10">
            <p className="text-2xl mb-2">🤖</p>
            <p>发送消息开始 AI 对话</p>
            <p className="text-xs mt-1 text-gray-700">支持生成 SonicWall firewall pytest 测试套件</p>
          </div>
        )}
        {messages.map((msg) => (
          <div key={msg.id} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
            <div className={`max-w-[85%] rounded-lg px-3 py-2 ${msg.role === "user" ? "bg-blue-700 text-white" : "bg-gray-700"}`}>
              {renderContent(msg)}
              {renderRunPanel(msg)}
              <div className="flex items-center gap-2 mt-1">
                <span className="text-xs text-gray-500">{timeAgo(msg.created_at)}</span>
                {msg.model_used && <span className="text-xs text-gray-600">{msg.model_used}</span>}
                {msg.tokens_used && <span className="text-xs text-gray-600">{msg.tokens_used}t</span>}
              </div>
            </div>
          </div>
        ))}
        {sending && streamEvts.length === 0 && (
          <div className="flex justify-start">
            <div className="bg-gray-700 rounded-lg px-3 py-2 text-sm text-gray-400 animate-pulse">AI 正在思考...</div>
          </div>
        )}
        {sending && streamEvts.length > 0 && (
          <div className="flex justify-start">
            <div className="max-w-[85%] bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 space-y-1">
              <p className="text-xs text-blue-400 font-medium flex items-center gap-1.5">
                <span className="inline-block w-2 h-2 rounded-full bg-blue-500 animate-pulse" />
                Agent 工作中（{streamEvts.length} 个事件）
              </p>
              {streamEvts.slice(-14).map((ev, i) => (
                <div key={i} className="text-xs text-gray-400 font-mono leading-5">{agentEventLine(ev)}</div>
              ))}
            </div>
          </div>
        )}
        {error && <p className="text-xs text-red-400 text-center">{error}</p>}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="px-4 py-3 border-t border-gray-700">
        {/* Test type selector */}
        <div className="flex items-center gap-1.5 mb-2">
          <span className="text-xs text-gray-500 shrink-0">测试类型:</span>
          {(["api", "cli", "functional", "ui"] as TestMode[]).map((m) => (
            <button
              key={m}
              onClick={() => {
                setTestMode(m === testMode ? null : m);
                setInput(m === testMode ? "" : TEST_TEMPLATES[m]);
              }}
              className={`text-xs px-2 py-0.5 rounded transition font-medium ${
                testMode === m
                  ? "bg-blue-600 text-white"
                  : "bg-gray-700 text-gray-400 hover:text-white hover:bg-gray-600"
              }`}
            >
              {m.toUpperCase()}
            </button>
          ))}
          {testMode && (
            <span className="text-xs text-blue-400 ml-1">→ test_framework/{testMode}/</span>
          )}
        </div>

        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
            }}
            placeholder={testMode
              ? `已选择 ${testMode.toUpperCase()} 模式，请填写模板中的<>字段后发送`
              : "例如：Write a pytest test for interface X2 to 192.168.2.200, DMZ zone, enable HTTPS management"
            }
            rows={testMode ? 5 : 2}
            className="flex-1 bg-gray-700 text-white text-sm rounded px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-none font-mono"
          />
          <button
            onClick={send}
            disabled={!input.trim() || sending}
            className="bg-blue-600 hover:bg-blue-700 text-white px-4 rounded transition disabled:opacity-50 self-end py-2 text-sm"
          >发送</button>
        </div>
        {/* Completeness warning */}
        {input.includes("<填写") && (
          <p className="text-xs text-yellow-500 mt-1">⚠ 请补充标有&lt;&gt;的字段后发送</p>
        )}
        <p className="text-xs text-gray-600 mt-1">Enter 发送 · Shift+Enter 换行 · 模型: glm-4.6v-flash</p>
      </div>

      {/* Save Suite Modal */}
      {saveSuiteModalMsg && (
        <SaveSuiteModal
          onConfirm={(modulePath, baseName) => _doSaveSuite(saveSuiteModalMsg, modulePath, baseName, baseName)}
          onCancel={() => setSaveSuiteModalMsg(null)}
        />
      )}
    </div>
  );
}

// ── Scripts tab ────────────────────────────────────────────
function ScriptsTab() {
  const [scripts, setScripts] = useState<Script[]>([]);
  const [loading, setLoading] = useState(true);
  const [showNew, setShowNew] = useState(false);
  const [form, setForm] = useState({ name: "", content: "", script_type: "python", description: "" });
  const [selected, setSelected] = useState<Script | null>(null);
  const [converting, setConverting] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generatePrompt, setGeneratePrompt] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try { setScripts(await automationApi.listScripts()); }
    catch { setScripts([]); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name) return;
    try { await automationApi.createScript(form); await load(); setShowNew(false); setForm({ name: "", content: "", script_type: "python", description: "" }); }
    catch (err: unknown) { alert(err instanceof Error ? err.message : "创建失败"); }
  };

  const handleGenerate = async () => {
    if (!generatePrompt.trim()) return;
    setGenerating(true);
    try {
      const res = await automationApi.generateWorkflow(generatePrompt, "robot");
      setForm((f) => ({ ...f, content: res.content, script_type: "robot", name: generatePrompt.slice(0, 60) }));
      setShowNew(true);
    } catch (err: unknown) { alert(err instanceof Error ? err.message : "生成失败"); }
    finally { setGenerating(false); }
  };

  const handleConvert = async (from: string, to: string) => {
    if (!selected?.content) return;
    setConverting(true);
    try {
      const res = await automationApi.convertScript(selected.content, from, to);
      setSelected((s) => s ? { ...s, content: res.content, script_type: to } : s);
    } catch (err: unknown) { alert(err instanceof Error ? err.message : "转换失败"); }
    finally { setConverting(false); }
  };

  if (selected) {
    return (
      <div className="flex flex-col h-full">
        <div className="flex items-center gap-3 px-4 py-3 border-b border-gray-700">
          <button onClick={() => setSelected(null)} className="text-gray-400 hover:text-white transition">← 返回</button>
          <span className="text-white font-medium">{selected.name}</span>
          <span className="ml-auto flex gap-2">
            <button onClick={() => handleConvert(selected.script_type || "python", "robot")}
              disabled={converting}
              className="text-xs bg-gray-600 hover:bg-gray-500 text-white px-2 py-1 rounded transition disabled:opacity-50">
              → Robot
            </button>
            <button onClick={() => handleConvert(selected.script_type || "robot", "pytest")}
              disabled={converting}
              className="text-xs bg-gray-600 hover:bg-gray-500 text-white px-2 py-1 rounded transition disabled:opacity-50">
              → pytest
            </button>
          </span>
        </div>
        <div className="flex-1 overflow-auto p-4">
          <div className="flex gap-2 mb-2">
            <span className="text-xs text-gray-400">{selected.script_type}</span>
            {selected.updated_at && <span className="text-xs text-gray-500">{timeAgo(selected.updated_at)}</span>}
          </div>
          <pre className="bg-gray-900 text-green-300 text-xs rounded p-4 overflow-x-auto font-mono whitespace-pre-wrap">
            {converting ? "转换中..." : (selected.content || "（空）")}
          </pre>
          {selected.description && <p className="text-gray-400 text-sm mt-3">{selected.description}</p>}
        </div>
      </div>
    );
  }

  return (
    <div className="p-4">
      {/* AI Generate */}
      <div className="bg-gray-700/30 rounded-lg p-3 mb-4">
        <p className="text-xs text-gray-400 mb-2">🤖 AI 生成脚本</p>
        <div className="flex gap-2">
          <input
            value={generatePrompt}
            onChange={(e) => setGeneratePrompt(e.target.value)}
            placeholder="描述需要的测试脚本，例如：测试 SonicWall 防火墙 REST API 的 Robot Framework 脚本"
            className="flex-1 bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
            onKeyDown={(e) => e.key === "Enter" && handleGenerate()}
          />
          <button onClick={handleGenerate} disabled={generating || !generatePrompt.trim()}
            className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-3 py-1.5 rounded transition disabled:opacity-50">
            {generating ? "生成中..." : "生成"}
          </button>
        </div>
      </div>

      <div className="flex items-center justify-between mb-3">
        <span className="text-sm text-gray-300">脚本列表 ({scripts.length})</span>
        <button onClick={() => setShowNew(!showNew)}
          className="text-xs text-blue-400 hover:text-blue-300 transition">{showNew ? "取消" : "+ 新建"}</button>
      </div>

      {showNew && (
        <form onSubmit={handleCreate} className="bg-gray-700/40 rounded-lg p-3 mb-3 space-y-2">
          <input value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            placeholder="脚本名称" required
            className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500" />
          <select value={form.script_type} onChange={(e) => setForm((f) => ({ ...f, script_type: e.target.value }))}
            className="w-full bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none">
            <option value="python">Python</option>
            <option value="robot">Robot Framework</option>
            <option value="shell">Shell</option>
            <option value="ansible">Ansible</option>
          </select>
          <textarea value={form.content} onChange={(e) => setForm((f) => ({ ...f, content: e.target.value }))}
            placeholder="脚本内容..." rows={6}
            className="w-full bg-gray-700 text-white text-xs font-mono rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-y" />
          <button type="submit"
            className="w-full bg-blue-600 hover:bg-blue-700 text-white text-sm py-1.5 rounded transition">
            创建脚本
          </button>
        </form>
      )}

      {loading ? (
        <p className="text-gray-500 text-sm text-center py-8">加载中...</p>
      ) : scripts.length === 0 ? (
        <p className="text-gray-600 text-sm text-center py-8">暂无脚本</p>
      ) : (
        <div className="space-y-1.5">
          {scripts.map((s) => (
            <div key={s.id} onClick={() => setSelected(s)}
              className="flex items-center gap-3 bg-gray-700/40 hover:bg-gray-700 rounded-lg px-3 py-2.5 cursor-pointer transition">
              <div className="text-lg">
                {s.script_type === "robot" ? "🤖" : s.script_type === "shell" ? "💻" : "🐍"}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-white text-sm font-medium truncate">{s.name}</p>
                <p className="text-gray-500 text-xs">{s.script_type} · {timeAgo(s.updated_at || s.created_at)}</p>
              </div>
              {s.tags && s.tags.length > 0 && (
                <span className="text-xs text-gray-500">{s.tags.slice(0, 2).join(", ")}</span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Workers tab ────────────────────────────────────────────
function WorkersTab() {
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try { setWorkers(await automationApi.listWorkers()); }
    catch { setWorkers([]); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleDrain = async (wid: string) => {
    try { await automationApi.drainWorker(wid); await load(); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "操作失败"); }
  };

  const handleRemove = async (wid: string) => {
    if (!confirm("确认移除此 Worker？")) return;
    try { await automationApi.removeWorker(wid); await load(); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "操作失败"); }
  };

  return (
    <div className="p-4">
      <div className="flex items-center justify-between mb-4">
        <span className="text-sm text-gray-300">Workers ({workers.length})</span>
        <button onClick={load} className="text-xs text-gray-400 hover:text-white transition">⟳ 刷新</button>
      </div>

      {loading ? (
        <p className="text-gray-500 text-sm text-center py-8">加载中...</p>
      ) : workers.length === 0 ? (
        <div className="text-center py-10">
          <p className="text-gray-600 text-sm mb-2">暂无注册的 Worker</p>
          <p className="text-gray-700 text-xs">Workers 通过 POST /automation/workers/register 注册</p>
        </div>
      ) : (
        <div className="space-y-2">
          {workers.map((w) => (
            <div key={w.id} className="bg-gray-700/40 rounded-lg p-3">
              <div className="flex items-start justify-between">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    {statusBadge(w.status)}
                    {w.drain_mode && <span className="text-xs text-orange-400">draining</span>}
                    <span className="text-white text-sm font-medium truncate">{w.worker_id}</span>
                  </div>
                  <div className="text-xs text-gray-400 space-x-3">
                    {w.hostname && <span>{w.hostname}</span>}
                    {w.ip_address && <span>{w.ip_address}</span>}
                    {w.os_type && <span>{w.os_type}</span>}
                    {w.network_zone && <span>zone: {w.network_zone}</span>}
                  </div>
                  {w.supported_frameworks && w.supported_frameworks.length > 0 && (
                    <div className="flex gap-1 mt-1.5">
                      {w.supported_frameworks.map((f) => (
                        <span key={f} className="text-xs bg-blue-900/40 text-blue-300 px-1.5 py-0.5 rounded">{f}</span>
                      ))}
                    </div>
                  )}
                  <p className="text-xs text-gray-600 mt-1">
                    心跳: {timeAgo(w.last_heartbeat)} · 注册: {timeAgo(w.registered_at)}
                  </p>
                </div>
                <div className="flex items-center gap-2 ml-2 shrink-0">
                  {w.status === "online" && (
                    <button onClick={() => handleDrain(w.worker_id)}
                      className="text-xs text-orange-400 hover:text-orange-300 transition">排空</button>
                  )}
                  <button onClick={() => handleRemove(w.worker_id)}
                    className="text-xs text-red-500 hover:text-red-400 transition">移除</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Execution History tab ──────────────────────────────────
function ExecutionHistoryTab() {
  const [executions, setExecutions] = useState<Execution[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try { setExecutions(await automationApi.listExecutions({ status: filter || undefined })); }
    catch { setExecutions([]); }
    finally { setLoading(false); }
  }, [filter]);

  useEffect(() => { load(); }, [load]);

  const handleClear = async () => {
    if (!confirm("确认清空所有执行历史？")) return;
    try { await automationApi.clearHistory(); await load(); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "清空失败"); }
  };

  const statusColors: Record<string, string> = {
    success: "border-l-green-500",
    failed: "border-l-red-500",
    running: "border-l-blue-500",
    pending: "border-l-yellow-500",
    cancelled: "border-l-gray-500",
  };

  return (
    <div className="p-4">
      <div className="flex items-center gap-2 mb-4">
        <select value={filter} onChange={(e) => setFilter(e.target.value)}
          className="bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none">
          <option value="">全部状态</option>
          <option value="success">成功</option>
          <option value="failed">失败</option>
          <option value="running">运行中</option>
          <option value="pending">等待</option>
        </select>
        <span className="flex-1" />
        <button onClick={load} className="text-xs text-gray-400 hover:text-white transition">⟳</button>
        <button onClick={handleClear} className="text-xs text-red-500 hover:text-red-400 transition">清空历史</button>
      </div>

      {loading ? (
        <p className="text-gray-500 text-sm text-center py-8">加载中...</p>
      ) : executions.length === 0 ? (
        <p className="text-gray-600 text-sm text-center py-8">暂无执行记录</p>
      ) : (
        <div className="space-y-1.5">
          {executions.map((ex) => (
            <div key={ex.id}
              className={`border-l-2 ${statusColors[ex.status] ?? "border-l-gray-600"} bg-gray-700/40 rounded-r-lg px-3 py-2.5`}>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  {statusBadge(ex.status)}
                  <span className="text-white text-sm">#{ex.id}</span>
                  {ex.script_id && <span className="text-gray-500 text-xs">script#{ex.script_id}</span>}
                  {ex.conversation_id && <span className="text-gray-500 text-xs">conv#{ex.conversation_id}</span>}
                  {ex.testbed_id && <span className="text-gray-500 text-xs">testbed#{ex.testbed_id}</span>}
                </div>
                <div className="text-xs text-gray-500">
                  {ex.duration_seconds != null && `${ex.duration_seconds.toFixed(1)}s · `}{timeAgo(ex.created_at)}
                </div>
              </div>
              {ex.output && (
                <pre className="text-xs text-gray-400 mt-1.5 font-mono line-clamp-2 overflow-hidden">
                  {ex.output.slice(0, 200)}
                </pre>
              )}
              {ex.error_output && (
                <pre className="text-xs text-red-400 mt-1 font-mono line-clamp-1 overflow-hidden">
                  {ex.error_output.slice(0, 100)}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Dashboard ──────────────────────────────────────────────
function DashboardTab() {
  const [dashboard, setDashboard] = useState<QualityDashboard | null>(null);
  const [health, setHealth] = useState<{ status: string; model: string } | null>(null);

  useEffect(() => {
    automationApi.qualityDashboard().then(setDashboard).catch(() => {});
    automationApi.orchestratorHealth().then(setHealth).catch(() => {});
  }, []);

  return (
    <div className="p-4">
      {/* AI Status */}
      <div className={`rounded-lg p-4 mb-4 border ${health?.status === "healthy" ? "bg-green-900/20 border-green-700" : "bg-gray-700/40 border-gray-600"}`}>
        <div className="flex items-center justify-between">
          <div>
            <p className="text-sm font-medium text-white">AI 引擎状态</p>
            <p className="text-xs text-gray-400 mt-0.5">
              {health ? `${health.status} · 模型: ${health.model}` : "加载中..."}
            </p>
          </div>
          {health?.status === "healthy" && (
            <span className="text-green-400 text-xl">✓</span>
          )}
        </div>
      </div>

      {/* Quality Stats */}
      {dashboard && (
        <div className="grid grid-cols-2 gap-3 mb-4">
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className="text-2xl font-bold text-white">{dashboard.total_executions}</p>
            <p className="text-xs text-gray-400">总执行次数</p>
          </div>
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className={`text-2xl font-bold ${dashboard.pass_rate >= 80 ? "text-green-400" : dashboard.pass_rate >= 50 ? "text-yellow-400" : "text-red-400"}`}>
              {dashboard.pass_rate}%
            </p>
            <p className="text-xs text-gray-400">通过率</p>
          </div>
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className="text-2xl font-bold text-green-400">{dashboard.success_count}</p>
            <p className="text-xs text-gray-400">成功</p>
          </div>
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className="text-2xl font-bold text-red-400">{dashboard.failed_count}</p>
            <p className="text-xs text-gray-400">失败</p>
          </div>
        </div>
      )}

      {/* Quick tips */}
      <div className="bg-gray-700/30 rounded-lg p-3">
        <p className="text-xs text-gray-400 mb-2 font-medium">快速指南</p>
        <ul className="space-y-1.5 text-xs text-gray-500">
          <li>💬 <span className="text-gray-400">对话</span> — 与 GLM AI 对话生成测试脚本</li>
          <li>📝 <span className="text-gray-400">脚本</span> — 管理和 AI 转换测试脚本</li>
          <li>⚙️ <span className="text-gray-400">Workers</span> — 查看执行 Worker 状态</li>
          <li>📊 <span className="text-gray-400">历史</span> — 查看执行结果和日志</li>
        </ul>
      </div>
    </div>
  );
}

// ── MQ Queue Monitor ──────────────────────────────────────
interface QueueStat {
  name: string;
  messages: number;
  messages_ready: number;
  messages_unacknowledged: number;
  consumers: number;
  state: string;
}

function MQMonitorPanel() {
  const [queues, setQueues] = useState<QueueStat[]>([]);
  const [executions, setExecutions] = useState<Execution[]>([]);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [expandedOutput, setExpandedOutput] = useState<Record<number, string | null>>({});
  const pollTimer = useRef<ReturnType<typeof setInterval> | null>(null);

  const refresh = useCallback(async () => {
    try {
      const stats = await automationApi.getMqQueueStats();
      setQueues(stats.queues ?? []);
    } catch { /* ignore */ }
    try {
      const active = await automationApi.listExecutions({ page: 1 });
      const running = active.filter((e) => ["queued", "running"].includes(e.status));
      setExecutions(running);
      // update output for expanded execution
      setExpandedOutput((prev) => {
        const next = { ...prev };
        running.forEach((e) => { if (next[e.id] !== undefined) next[e.id] = e.output ?? null; });
        return next;
      });
    } catch { /* ignore */ }
  }, []);

  useEffect(() => {
    refresh();
    pollTimer.current = setInterval(refresh, 3000);
    return () => { if (pollTimer.current) clearInterval(pollTimer.current); };
  }, [refresh]);

  const toggleExpand = async (exec: Execution) => {
    if (expanded === exec.id) {
      setExpanded(null);
      return;
    }
    setExpanded(exec.id);
    setExpandedOutput((prev) => ({ ...prev, [exec.id]: exec.output ?? null }));
  };

  const mqQueues = queues.filter((q) => q.name.startsWith("linux_pytest") || q.name === "test-results" || q.name.startsWith("worker."));

  return (
    <div className="border-t border-gray-700 flex flex-col" style={{ maxHeight: "280px" }}>
      <div className="px-3 py-2 border-b border-gray-700/50 flex items-center justify-between bg-gray-800/40">
        <span className="text-xs font-medium text-gray-300">MQ 队列监控</span>
        <button onClick={refresh} className="text-xs text-gray-500 hover:text-gray-300 transition">↻</button>
      </div>

      <div className="overflow-y-auto flex-1 text-xs">
        {/* Queue stats */}
        {mqQueues.length > 0 && (
          <div className="px-3 py-2 space-y-1">
            {mqQueues.map((q) => (
              <div key={q.name} className="flex items-center justify-between">
                <span className="text-gray-400 truncate max-w-[150px]" title={q.name}>{q.name}</span>
                <div className="flex items-center gap-1.5 shrink-0">
                  <span className={`px-1 rounded ${q.messages > 0 ? "bg-yellow-900/60 text-yellow-300" : "bg-gray-700/60 text-gray-500"}`}>
                    {q.messages}
                  </span>
                  <span className="text-gray-600">|</span>
                  <span className={`${q.consumers > 0 ? "text-green-400" : "text-gray-600"}`}>{q.consumers}c</span>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Active executions */}
        {executions.length > 0 && (
          <div className="border-t border-gray-700/50">
            <p className="px-3 py-1 text-gray-500 text-xs bg-gray-800/20">运行中任务 ({executions.length})</p>
            {executions.map((e) => (
              <div key={e.id} className="border-b border-gray-700/30">
                <div
                  className="px-3 py-1.5 cursor-pointer hover:bg-gray-700/30 flex items-center gap-2"
                  onClick={() => toggleExpand(e)}
                >
                  <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${e.status === "running" ? "bg-blue-400 animate-pulse" : "bg-yellow-400"}`} />
                  <span className="text-gray-300 truncate flex-1">
                    #{e.id} {e.worker_id ? `[${e.worker_id.slice(0, 8)}]` : ""}
                  </span>
                  <span className={`shrink-0 ${e.status === "running" ? "text-blue-400" : "text-yellow-400"}`}>{e.status}</span>
                  <span className="text-gray-600 shrink-0">{expanded === e.id ? "▲" : "▼"}</span>
                </div>
                {expanded === e.id && (
                  <div className="px-2 pb-2">
                    <pre className="bg-gray-900 text-green-300 rounded p-1.5 overflow-auto max-h-28 font-mono text-[10px] whitespace-pre-wrap">
                      {expandedOutput[e.id] ?? "(等待输出...)"}
                    </pre>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {executions.length === 0 && mqQueues.length === 0 && (
          <p className="text-gray-600 text-center py-4">无活跃任务</p>
        )}
        {executions.length === 0 && mqQueues.length > 0 && (
          <p className="text-gray-600 text-center py-2 text-[10px]">无运行中任务</p>
        )}
      </div>
    </div>
  );
}

// ── Knowledge Tab ──────────────────────────────────────────

const KB_MODULES = [
  { key: "api", label: "API" },
  { key: "cli", label: "CLI" },
  { key: "ui", label: "UI" },
  { key: "functional", label: "Functional" },
] as const;
type KBModule = (typeof KB_MODULES)[number]["key"];

function ComingSoon({ module: mod }: { module: string }) {
  return (
    <div className="flex items-center justify-center h-64">
      <div className="text-center">
        <p className="text-3xl mb-3">🚧</p>
        <p className="text-gray-400 text-sm font-medium">{mod} 模块知识库</p>
        <p className="text-gray-600 text-xs mt-1">待后续开发，敬请期待</p>
      </div>
    </div>
  );
}

function ApiKnowledgePanel() {
  const [entries, setEntries] = useState<KnowledgeEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editContent, setEditContent] = useState("");
  const [editTitle, setEditTitle] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [newForm, setNewForm] = useState<Partial<KnowledgeEntryCreate>>({ category: "sonicos_rules", applies_to: "both", test_module: "api", is_active: true, sort_order: 0 });

  const load = useCallback(async () => {
    setLoading(true);
    try { setEntries(await automationApi.listKnowledge({ test_module: "api", include_inactive: true })); }
    catch { setEntries([]); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const startEdit = (e: KnowledgeEntry) => {
    setEditingId(e.id);
    setEditContent(e.content);
    setEditTitle(e.title);
    setExpandedId(e.id);
  };

  const saveEdit = async (id: number) => {
    const patch: KnowledgeEntryPatch = { title: editTitle, content: editContent };
    await automationApi.patchKnowledge(id, patch);
    setEntries((prev) => prev.map((e) => e.id === id ? { ...e, ...patch } : e));
    setEditingId(null);
  };

  const toggleActive = async (e: KnowledgeEntry) => {
    await automationApi.patchKnowledge(e.id, { is_active: !e.is_active });
    setEntries((prev) => prev.map((x) => x.id === e.id ? { ...x, is_active: !e.is_active } : x));
  };

  const deleteEntry = async (id: number) => {
    if (!confirm("删除此条目？")) return;
    await automationApi.deleteKnowledge(id);
    setEntries((prev) => prev.filter((e) => e.id !== id));
  };

  const handleReset = async () => {
    if (!confirm("将重置为内置默认知识库，当前修改将丢失，确认？")) return;
    const fresh = await automationApi.resetKnowledge("api");
    setEntries(fresh);
  };

  const handleCreate = async () => {
    if (!newForm.key || !newForm.title || !newForm.content) { alert("key / title / content 必填"); return; }
    const created = await automationApi.createKnowledge(newForm as KnowledgeEntryCreate);
    setEntries((prev) => [...prev, created]);
    setShowNew(false);
    setNewForm({ category: "sonicos_rules", applies_to: "both", test_module: "api", is_active: true, sort_order: 0 });
  };

  return (
    <div className="p-4">
      <div className="flex items-center justify-between mb-4">
        <span className="text-sm text-gray-300">{entries.length} 条知识条目</span>
        <div className="flex gap-2">
          <button onClick={() => setShowNew(!showNew)} className="text-xs bg-blue-700 hover:bg-blue-600 text-white px-3 py-1 rounded transition">
            {showNew ? "✕ 取消" : "+ 新建条目"}
          </button>
          <button onClick={handleReset} className="text-xs bg-gray-600 hover:bg-gray-500 text-white px-3 py-1 rounded transition">
            ⟳ 重置默认
          </button>
        </div>
      </div>

      {showNew && (
        <div className="bg-gray-700/50 border border-gray-600 rounded p-3 mb-4 space-y-2">
          <div className="flex gap-2">
            <input placeholder="key (slug)" value={newForm.key || ""} onChange={(e) => setNewForm((f) => ({ ...f, key: e.target.value }))}
              className="flex-1 bg-gray-900 border border-gray-600 text-sm text-white rounded px-2 py-1 outline-none" />
            <select value={newForm.applies_to} onChange={(e) => setNewForm((f) => ({ ...f, applies_to: e.target.value }))}
              className="bg-gray-900 border border-gray-600 text-sm text-white rounded px-2 py-1 outline-none">
              <option value="both">both</option>
              <option value="method1">method1</option>
              <option value="method2">method2</option>
            </select>
          </div>
          <input placeholder="title（标题）" value={newForm.title || ""} onChange={(e) => setNewForm((f) => ({ ...f, title: e.target.value }))}
            className="w-full bg-gray-900 border border-gray-600 text-sm text-white rounded px-2 py-1 outline-none" />
          <textarea placeholder="content（知识内容）" value={newForm.content || ""} onChange={(e) => setNewForm((f) => ({ ...f, content: e.target.value }))}
            rows={3} className="w-full bg-gray-900 border border-gray-600 text-sm text-white rounded px-2 py-1 outline-none resize-y font-mono" />
          <button onClick={handleCreate} className="text-xs bg-green-700 hover:bg-green-600 text-white px-3 py-1 rounded transition">保存</button>
        </div>
      )}

      {loading ? (
        <p className="text-gray-500 text-sm text-center py-8">加载中...</p>
      ) : entries.length === 0 ? (
        <p className="text-gray-600 text-sm text-center py-8">暂无条目，点击"重置默认"初始化</p>
      ) : (
        <div className="space-y-2">
          {entries.map((e) => (
            <div key={e.id} className={`border rounded ${e.is_active ? "border-gray-600 bg-gray-700/30" : "border-gray-700 bg-gray-800/20 opacity-60"}`}>
              <div
                className="flex items-center gap-2 px-3 py-2 cursor-pointer"
                onClick={() => setExpandedId(expandedId === e.id ? null : e.id)}
              >
                <span className={`w-2 h-2 rounded-full shrink-0 ${e.is_active ? "bg-green-400" : "bg-gray-500"}`} />
                <span className="text-xs text-gray-500 shrink-0">[{e.applies_to}]</span>
                <span className="text-sm text-white flex-1 truncate">{e.title}</span>
                <div className="flex gap-1 shrink-0" onClick={(ev) => ev.stopPropagation()}>
                  <button onClick={() => startEdit(e)} className="text-xs text-gray-400 hover:text-blue-400 px-1.5 py-0.5 rounded transition">编辑</button>
                  <button onClick={() => toggleActive(e)} className="text-xs text-gray-400 hover:text-yellow-400 px-1.5 py-0.5 rounded transition">
                    {e.is_active ? "停用" : "启用"}
                  </button>
                  <button onClick={() => deleteEntry(e.id)} className="text-xs text-gray-400 hover:text-red-400 px-1.5 py-0.5 rounded transition">删除</button>
                </div>
                <span className="text-gray-600 text-xs">{expandedId === e.id ? "▲" : "▼"}</span>
              </div>
              {expandedId === e.id && (
                <div className="px-3 pb-3">
                  {editingId === e.id ? (
                    <div className="space-y-2">
                      <input value={editTitle} onChange={(ev) => setEditTitle(ev.target.value)}
                        className="w-full bg-gray-900 border border-blue-600 text-sm text-white rounded px-2 py-1 outline-none" />
                      <textarea value={editContent} onChange={(ev) => setEditContent(ev.target.value)}
                        rows={5} className="w-full bg-gray-900 border border-blue-600 text-sm text-white rounded px-2 py-1 outline-none resize-y font-mono" />
                      <div className="flex gap-2">
                        <button onClick={() => saveEdit(e.id)} className="text-xs bg-blue-700 hover:bg-blue-600 text-white px-3 py-1 rounded transition">保存</button>
                        <button onClick={() => setEditingId(null)} className="text-xs text-gray-400 hover:text-white px-2 py-1 rounded transition">取消</button>
                      </div>
                    </div>
                  ) : (
                    <p className="text-xs text-gray-400 whitespace-pre-wrap font-mono">{e.content}</p>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function KnowledgeTab() {
  const [kbModule, setKbModule] = useState<KBModule>("api");
  return (
    <div className="h-full overflow-y-auto">
      {/* Module sub-tabs */}
      <div className="flex items-center gap-1 px-4 pt-4 pb-0 border-b border-gray-700">
        {KB_MODULES.map((m) => (
          <button
            key={m.key}
            onClick={() => setKbModule(m.key)}
            className={`text-sm px-4 py-1.5 rounded-t transition border-b-2 ${kbModule === m.key ? "border-blue-500 text-white bg-gray-700/50" : "border-transparent text-gray-400 hover:text-white hover:bg-gray-700/30"}`}
          >
            {m.label}
          </button>
        ))}
      </div>
      {kbModule === "api" && <ApiKnowledgePanel />}
      {kbModule === "cli" && <ComingSoon module="CLI" />}
      {kbModule === "ui" && <ComingSoon module="UI" />}
      {kbModule === "functional" && <ComingSoon module="Functional" />}
    </div>
  );
}

// ── Main Page ──────────────────────────────────────────────
// ── Suites tab (Phase 3: generated suite management) ───────
function SuitesTab() {
  const [suites, setSuites] = useState<GeneratedSuite[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<GeneratedSuite | null>(null);
  const [versions, setVersions] = useState<SuiteVersionMeta[]>([]);
  const [fileTab, setFileTab] = useState(0);
  const [draftFiles, setDraftFiles] = useState<SuiteFile[]>([]);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [runResult, setRunResult] = useState<SuiteRunResult | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadList = useCallback(async () => {
    setLoading(true);
    try { setSuites(await suitesApi.list()); }
    catch (e: unknown) { setError(e instanceof Error ? e.message : "加载失败"); }
    finally { setLoading(false); }
  }, []);

  const loadDetail = useCallback(async (id: number) => {
    setError(null); setNotice(null); setRunResult(null); setDirty(false);
    try {
      const [s, vs] = await Promise.all([suitesApi.get(id), suitesApi.versions(id)]);
      setDetail(s);
      setVersions(vs);
      setDraftFiles(s.files.map((f) => ({ ...f })));
      setFileTab(0);
    } catch (e: unknown) { setError(e instanceof Error ? e.message : "加载失败"); }
  }, []);

  useEffect(() => { loadList(); }, [loadList]);
  useEffect(() => { if (selectedId !== null) loadDetail(selectedId); }, [selectedId, loadDetail]);

  const act = async (name: string, fn: () => Promise<void>) => {
    setBusy(name); setError(null); setNotice(null);
    try { await fn(); }
    catch (e: unknown) { setError(e instanceof Error ? e.message : "操作失败"); }
    finally { setBusy(null); }
  };

  const patchList = (s: GeneratedSuite) =>
    setSuites((list) => list.map((x) => (x.id === s.id ? { ...x, ...s } : x)));

  const btn = "text-xs px-2.5 py-1 rounded transition disabled:opacity-40";
  const canRun = detail ? ["synced", "running", "passed", "failed"].includes(detail.status) : false;

  return (
    <div className="flex h-full">
      {/* Suite list */}
      <div className="w-80 border-r border-gray-700 flex flex-col shrink-0">
        <div className="px-3 py-2.5 border-b border-gray-700 flex items-center justify-between shrink-0">
          <span className="text-sm text-gray-300">套件 ({suites.length})</span>
          <button onClick={loadList} className="text-xs text-blue-400 hover:text-blue-300 transition">↻ 刷新</button>
        </div>
        <div className="flex-1 overflow-y-auto min-h-0">
          {loading ? (
            <p className="text-gray-500 text-xs text-center py-6">加载中...</p>
          ) : suites.length === 0 ? (
            <p className="text-gray-600 text-xs text-center py-8 px-4">暂无套件，去「对话」tab 让 Agent 生成</p>
          ) : (
            suites.map((s) => (
              <div key={s.id} onClick={() => setSelectedId(s.id)}
                className={`px-3 py-2.5 cursor-pointer border-b border-gray-700/50 transition ${selectedId === s.id ? "bg-blue-900/30" : "hover:bg-gray-700/40"}`}>
                <div className="flex items-center gap-2">
                  <p className="text-white text-sm truncate flex-1">{s.name}</p>
                  {statusBadge(s.status)}
                </div>
                <div className="flex items-center gap-2 mt-1">
                  <span className="text-xs text-gray-500">{s.test_type}</span>
                  <span className="text-xs text-gray-600">v{s.current_version}</span>
                  <span className="text-xs text-gray-600 ml-auto">{timeAgo(s.updated_at || s.created_at)}</span>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Suite detail */}
      <div className="flex-1 overflow-y-auto min-w-0">
        {!detail ? (
          <div className="flex items-center justify-center h-full">
            <p className="text-gray-500 text-sm">选择左侧套件查看详情</p>
          </div>
        ) : (
          <div className="p-4 space-y-4 max-w-4xl">
            {/* Header */}
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-lg font-bold text-white">{detail.name}</h2>
                {statusBadge(detail.status)}
                <span className="text-xs text-gray-500">v{detail.current_version}</span>
                <span className="text-xs text-gray-500">{detail.test_type}</span>
                {detail.framework_commit && (
                  <span className="text-xs text-gray-600 font-mono">fw:{detail.framework_commit.slice(0, 8)}</span>
                )}
              </div>
              {detail.description && <p className="text-gray-400 text-sm mt-1">{detail.description}</p>}
              {detail.worker_path && (
                <p className="text-xs text-gray-600 mt-1 font-mono">worker: {detail.worker_path}</p>
              )}
            </div>

            {/* Action bar */}
            <div className="flex gap-2 flex-wrap items-center">
              <button
                onClick={() => act("validate", async () => {
                  await suitesApi.validate(detail.id);
                  await loadDetail(detail.id); await loadList();
                })}
                disabled={busy !== null}
                className={`${btn} bg-gray-700 hover:bg-gray-600 text-gray-200`}
              >{busy === "validate" ? "校验中..." : "校验"}</button>
              <button
                onClick={() => act("save", async () => {
                  const updated = await suitesApi.saveFiles(detail.id, draftFiles, "manual edit");
                  setDetail(updated); patchList(updated); setDirty(false);
                  setVersions(await suitesApi.versions(detail.id));
                  setNotice(`已保存为 v${updated.current_version}`);
                })}
                disabled={busy !== null || !dirty}
                className={`${btn} bg-blue-600 hover:bg-blue-700 text-white`}
              >{busy === "save" ? "保存中..." : "保存编辑"}</button>
              <button
                onClick={() => act("sync", async () => {
                  const r = await suitesApi.sync(detail.id);
                  setNotice(`已同步到 Worker: ${r.worker_path}（${r.file_count} 个文件）`);
                  await loadDetail(detail.id); await loadList();
                })}
                disabled={busy !== null}
                className={`${btn} bg-indigo-600 hover:bg-indigo-700 text-white`}
              >{busy === "sync" ? "同步中..." : "同步到 Worker"}</button>
              <button
                onClick={() => act("run", async () => {
                  setRunResult(null);
                  const r = await suitesApi.run(detail.id);
                  setRunResult(r); await loadDetail(detail.id); await loadList();
                })}
                disabled={busy !== null || !canRun}
                title={canRun ? "" : "请先同步到 Worker"}
                className={`${btn} ${canRun ? "bg-green-600 hover:bg-green-700 text-white" : "bg-gray-700 text-gray-400 cursor-not-allowed"}`}
              >{busy === "run" ? "运行中..." : "运行测试"}</button>
            </div>

            {error && <p className="text-xs text-red-400">{error}</p>}
            {notice && <p className="text-xs text-green-400">{notice}</p>}

            {/* Validation result */}
            {detail.validation_result && (
              <div className={`rounded p-2.5 text-xs ${detail.validation_result.valid ? "bg-green-900/30 text-green-300" : "bg-red-900/30 text-red-300"}`}>
                <p className="font-medium">{detail.validation_result.valid ? "✓ 静态校验通过" : "✗ 静态校验失败"}</p>
                {detail.validation_result.errors.length > 0 && (
                  <ul className="mt-1 list-disc list-inside space-y-0.5">
                    {detail.validation_result.errors.map((e, i) => <li key={i}>{e}</li>)}
                  </ul>
                )}
                {detail.validation_result.warnings.length > 0 && (
                  <ul className="mt-1 list-disc list-inside text-yellow-400">
                    {detail.validation_result.warnings.map((w, i) => <li key={i}>{w}</li>)}
                  </ul>
                )}
              </div>
            )}

            {/* File tabs + editor */}
            <div>
              <div className="flex gap-1 flex-wrap mb-1">
                {draftFiles.map((f, i) => (
                  <button key={f.name} onClick={() => setFileTab(i)}
                    className={`text-xs px-2 py-1 rounded font-mono transition ${fileTab === i ? "bg-blue-600 text-white" : "bg-gray-700 text-gray-400 hover:text-white"}`}>
                    {f.name}
                  </button>
                ))}
              </div>
              {draftFiles[fileTab] && (
                <textarea
                  value={draftFiles[fileTab].content}
                  onChange={(e) => {
                    const f = [...draftFiles];
                    f[fileTab] = { ...f[fileTab], content: e.target.value };
                    setDraftFiles(f); setDirty(true);
                  }}
                  spellCheck={false}
                  className="w-full h-80 bg-gray-900 text-gray-200 text-xs rounded p-3 font-mono border border-gray-700 focus:outline-none focus:ring-1 focus:ring-blue-500 resize-y"
                />
              )}
              {dirty && <p className="text-xs text-yellow-500 mt-1">有未保存的修改（保存将创建新版本）</p>}
            </div>

            {/* Run output */}
            {runResult && (
              <div>
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-xs text-gray-400">运行结果:</span>
                  <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${runResult.exit_code === 0 ? "bg-green-800/60 text-green-300" : "bg-red-800/60 text-red-300"}`}>
                    exit_code={runResult.exit_code}
                  </span>
                </div>
                <pre className="bg-gray-900 rounded p-2.5 overflow-auto max-h-60 text-xs text-gray-300 whitespace-pre-wrap font-mono">
                  {runResult.stdout}{runResult.stderr ? `\n[stderr]\n${runResult.stderr}` : ""}
                </pre>
              </div>
            )}

            {/* Version history */}
            <div>
              <p className="text-sm text-gray-300 mb-1.5">版本历史</p>
              <div className="space-y-1">
                {versions.map((v) => (
                  <div key={v.version} className="flex items-center gap-2 text-xs bg-gray-800/60 rounded px-2.5 py-1.5">
                    <span className="text-gray-200 font-mono shrink-0">v{v.version}</span>
                    <span className="text-gray-500 flex-1 truncate">{v.change_note || "-"}</span>
                    <span className="text-gray-600 shrink-0">{v.file_count} files</span>
                    <span className="text-gray-600 shrink-0">{v.created_at ? timeAgo(v.created_at) : "—"}</span>
                    {v.version === detail.current_version ? (
                      <span className="text-blue-400 shrink-0">当前</span>
                    ) : (
                      <button
                        onClick={() => { if (confirm(`回滚到 v${v.version}？将生成新版本 v${detail.current_version + 1}`)) act("rollback", async () => {
                          const updated = await suitesApi.rollback(detail.id, v.version);
                          setNotice(`已回滚: v${v.version} 内容恢复为当前 v${updated.current_version}`);
                          await loadDetail(detail.id); await loadList();
                        }); }}
                        disabled={busy !== null}
                        className="text-blue-400 hover:text-blue-300 transition disabled:opacity-40 shrink-0"
                      >回滚</button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

const TABS = [
  { key: "dashboard", label: "概览" },
  { key: "conversations", label: "对话" },
  { key: "suites", label: "套件管理" },
  { key: "scripts", label: "脚本" },
  { key: "workers", label: "Workers" },
  { key: "history", label: "历史" },
  { key: "knowledge", label: "知识库" },
] as const;
type Tab = (typeof TABS)[number]["key"];

export default function AutomationPage() {
  const [tab, setTab] = useState<Tab>("dashboard");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [selectedConv, setSelectedConv] = useState<Conversation | null>(null);
  const [loadingConvs, setLoadingConvs] = useState(false);
  const [creating, setCreating] = useState(false);
  const [renamingId, setRenamingId] = useState<number | null>(null);
  const [renameValue, setRenameValue] = useState("");

  const loadConversations = useCallback(async () => {
    setLoadingConvs(true);
    try { setConversations(await automationApi.listConversations()); }
    catch { setConversations([]); }
    finally { setLoadingConvs(false); }
  }, []);

  useEffect(() => {
    if (tab === "conversations") loadConversations();
  }, [tab, loadConversations]);

  const handleNewConversation = async () => {
    setCreating(true);
    try {
      const conv = await automationApi.createConversation({ title: `新对话 ${new Date().toLocaleTimeString()}` });
      setConversations((c) => [conv, ...c]);
      setSelectedConv(conv);
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : "创建失败");
    } finally { setCreating(false); }
  };

  const deleteConv = async (id: number, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm("删除此对话？")) return;
    try {
      await automationApi.deleteConversation(id);
      setConversations((c) => c.filter((x) => x.id !== id));
      if (selectedConv?.id === id) setSelectedConv(null);
    } catch (err: unknown) { alert(err instanceof Error ? err.message : "删除失败"); }
  };

  const startRename = (c: Conversation, e: React.MouseEvent) => {
    e.stopPropagation();
    setRenamingId(c.id);
    setRenameValue(c.title || "");
  };

  const commitRename = async (id: number) => {
    const title = renameValue.trim();
    setRenamingId(null);
    if (!title) return;
    try {
      const updated = await automationApi.patchConversation(id, { title });
      setConversations((c) => c.map((x) => (x.id === id ? { ...x, title: updated.title } : x)));
      if (selectedConv?.id === id) setSelectedConv((prev) => prev ? { ...prev, title: updated.title } : prev);
    } catch { /* ignore */ }
  };

  return (
    <div className="flex h-screen flex-col">
      {/* Page header */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-700 shrink-0">
        <div>
          <h1 className="text-xl font-bold text-white">自动化 AI</h1>
          <p className="text-gray-500 text-xs mt-0.5">GLM-4-Flash · 脚本生成 · 测试执行</p>
        </div>
        <div className="flex gap-2">
          {TABS.map((t) => (
            <button key={t.key} onClick={() => { setTab(t.key); setSelectedConv(null); }}
              className={`text-sm px-3 py-1.5 rounded transition ${tab === t.key ? "bg-blue-600 text-white" : "text-gray-400 hover:text-white hover:bg-gray-700"}`}>
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-hidden">
        {tab === "dashboard" && (
          <div className="h-full overflow-y-auto">
            <DashboardTab />
          </div>
        )}

        {tab === "conversations" && (
          <div className="flex h-full">
            {/* Conversation list sidebar */}
            <div className="w-72 border-r border-gray-700 flex flex-col">
              <div className="px-3 py-2.5 border-b border-gray-700 flex items-center justify-between shrink-0">
                <span className="text-sm text-gray-300">对话 ({conversations.length})</span>
                <button onClick={handleNewConversation} disabled={creating}
                  className="text-xs text-blue-400 hover:text-blue-300 transition disabled:opacity-50">
                  {creating ? "创建中..." : "+ 新建"}
                </button>
              </div>
              <div className="flex-1 overflow-y-auto min-h-0">
                {loadingConvs ? (
                  <p className="text-gray-500 text-xs text-center py-6">加载中...</p>
                ) : conversations.length === 0 ? (
                  <p className="text-gray-600 text-xs text-center py-8">点击"新建"开始对话</p>
                ) : (
                  conversations.map((c) => (
                    <div key={c.id} onClick={() => renamingId !== c.id && setSelectedConv(c)}
                      className={`group flex items-center gap-2 px-3 py-2.5 cursor-pointer border-b border-gray-700/50 transition ${selectedConv?.id === c.id ? "bg-blue-900/30" : "hover:bg-gray-700/40"}`}>
                      <div className="flex-1 min-w-0">
                        {renamingId === c.id ? (
                          <input
                            autoFocus
                            value={renameValue}
                            onChange={(e) => setRenameValue(e.target.value)}
                            onBlur={() => commitRename(c.id)}
                            onKeyDown={(e) => {
                              if (e.key === "Enter") commitRename(c.id);
                              if (e.key === "Escape") setRenamingId(null);
                            }}
                            onClick={(e) => e.stopPropagation()}
                            className="w-full bg-gray-800 border border-blue-500 rounded px-2 py-0.5 text-sm text-white outline-none"
                          />
                        ) : (
                          <p className="text-white text-sm truncate">{c.title || "未命名对话"}</p>
                        )}
                        <p className="text-gray-500 text-xs mt-0.5">{timeAgo(c.updated_at || c.created_at)}</p>
                      </div>
                      {renamingId !== c.id && (
                        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition shrink-0">
                          <button
                            onClick={(e) => startRename(c, e)}
                            title="重命名"
                            className="text-gray-500 hover:text-blue-400 text-xs px-1 transition"
                          >✎</button>
                          <button
                            onClick={(e) => deleteConv(c.id, e)}
                            title="删除"
                            className="text-gray-500 hover:text-red-400 text-sm px-1 transition"
                          >×</button>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
              {/* MQ Monitor at the bottom of the sidebar */}
              <MQMonitorPanel />
            </div>

            {/* Chat panel */}
            <div className="flex-1 overflow-hidden">
              {selectedConv ? (
                <ChatPanel conv={selectedConv} onBack={() => setSelectedConv(null)} onOpenSuite={() => setTab("suites")} />
              ) : (
                <div className="flex items-center justify-center h-full">
                  <div className="text-center">
                    <p className="text-4xl mb-3">💬</p>
                    <p className="text-gray-400 text-sm">选择左侧对话或新建一个</p>
                    <button onClick={handleNewConversation} disabled={creating}
                      className="mt-3 bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-2 rounded transition disabled:opacity-50">
                      {creating ? "创建中..." : "新建对话"}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {tab === "suites" && (
          <div className="h-full overflow-hidden">
            <SuitesTab />
          </div>
        )}

        {tab === "scripts" && (
          <div className="h-full overflow-y-auto">
            <ScriptsTab />
          </div>
        )}

        {tab === "workers" && (
          <div className="h-full overflow-y-auto">
            <WorkersTab />
          </div>
        )}

        {tab === "history" && (
          <div className="h-full overflow-y-auto">
            <ExecutionHistoryTab />
          </div>
        )}

        {tab === "knowledge" && (
          <div className="h-full overflow-hidden">
            <KnowledgeTab />
          </div>
        )}
      </div>
    </div>
  );
}
