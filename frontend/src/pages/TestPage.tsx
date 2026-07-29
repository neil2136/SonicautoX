import { useState, useEffect, useCallback, useRef } from "react";
import { api, autoDebugStreamUrl } from "../api/client";
import type { Execution, Worker } from "../api/automation";

// ─── helpers ──────────────────────────────────────────────────────────────────

interface Testbed {
  id: number;
  name: string;
  testbed_type: string | null;
  status: string;
}

function statusBadge(s: string) {
  const map: Record<string, string> = {
    success: "bg-green-100 text-green-700 border border-green-300",
    failed: "bg-red-100 text-red-700 border border-red-300",
    running: "bg-blue-100 text-blue-700 border border-blue-300",
    queued: "bg-yellow-100 text-yellow-700 border border-yellow-300",
    pending: "bg-yellow-100 text-yellow-700 border border-yellow-300",
    cancelled: "bg-gray-100 text-gray-600",
  };
  return (
    <span className={`text-xs px-2 py-0.5 rounded font-medium ${map[s] ?? "bg-gray-100 text-gray-600"}`}>
      {s}
    </span>
  );
}

function workerStatusDot(s: string) {
  const map: Record<string, string> = {
    online: "bg-green-500",
    offline: "bg-gray-400",
    draining: "bg-orange-400",
  };
  return <span className={`inline-block w-2 h-2 rounded-full ${map[s] ?? "bg-gray-400"}`} />;
}

function durationStr(started: string | null, finished: string | null): string {
  if (!started) return "—";
  const end = finished ? new Date(finished) : new Date();
  const ms = end.getTime() - new Date(started).getTime();
  if (ms < 1000) return `${ms}ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.floor(ms / 60000)}m ${Math.floor((ms % 60000) / 1000)}s`;
}

function timeAgo(iso: string) {
  const s = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

// ─── Publish Tab ──────────────────────────────────────────────────────────────

interface PublishForm {
  os_type: string;
  script_type: string;
  zone: string;
  testbed_id: string;
  test_suite_path: string;
  priority: number;
}

const defaultForm: PublishForm = {
  os_type: "linux",
  script_type: "pytest",
  zone: "lan",
  testbed_id: "",
  test_suite_path: "",
  priority: 5,
};

function PublishTab() {
  const [form, setForm] = useState<PublishForm>(defaultForm);
  const [testbeds, setTestbeds] = useState<Testbed[]>([]);
  const [showTemplate, setShowTemplate] = useState(true);
  const [publishing, setPublishing] = useState(false);
  const [result, setResult] = useState<{ job_id: string; execution_id: number; queue: string; status: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<Testbed[]>("/testbeds").then(setTestbeds).catch(() => {});
  }, []);

  const queueName = `${form.os_type}_${form.script_type}_${form.zone}`;

  const jobTemplate = {
    os_type: form.os_type,
    script_type: form.script_type,
    zone: form.zone,
    testbed_id: form.testbed_id ? Number(form.testbed_id) : null,
    test_suite: form.test_suite_path || "path/to/test_suite.py",
    priority: form.priority,
    queue: queueName,
  };

  const set = (k: keyof PublishForm) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  const handlePublish = async () => {
    if (!form.test_suite_path.trim()) {
      setError("Test Suite Path is required");
      return;
    }
    setPublishing(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.post<typeof result>("/automation/jobs/publish", {
        os_type: form.os_type,
        script_type: form.script_type,
        zone: form.zone,
        testbed_id: form.testbed_id ? Number(form.testbed_id) : null,
        test_suite_path: form.test_suite_path,
        priority: form.priority,
      });
      setResult(res);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setPublishing(false);
    }
  };

  const handleReset = () => {
    setForm(defaultForm);
    setResult(null);
    setError(null);
  };

  const inputCls = "w-full bg-gray-800 border border-gray-600 text-gray-100 text-sm rounded px-3 py-2 focus:outline-none focus:border-blue-500";
  const labelCls = "block text-xs font-medium text-gray-400 mb-1";

  return (
    <div className="max-w-2xl">
      <div className="space-y-4">
        {/* OS + Script Type */}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className={labelCls}>OS</label>
            <select value={form.os_type} onChange={set("os_type")} className={inputCls}>
              <option value="linux">linux</option>
              <option value="windows">windows</option>
            </select>
          </div>
          <div>
            <label className={labelCls}>Script Type</label>
            <select value={form.script_type} onChange={set("script_type")} className={inputCls}>
              <option value="pytest">pytest</option>
              <option value="playwright">playwright</option>
            </select>
          </div>
        </div>

        {/* Queue display */}
        <div className="bg-gray-800/50 rounded px-3 py-2 text-sm">
          <span className="text-gray-400">Queue: </span>
          <span className="text-blue-400 font-mono font-medium">{queueName}</span>
        </div>

        {/* Testbed */}
        <div>
          <label className={labelCls}>
            Testbed <span className="text-red-400">*</span>
          </label>
          <select value={form.testbed_id} onChange={set("testbed_id")} className={inputCls}>
            <option value="">— select testbed —</option>
            {testbeds.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}{t.testbed_type ? ` (${t.testbed_type})` : ""}
              </option>
            ))}
          </select>
        </div>

        {/* Zone */}
        <div>
          <label className={labelCls}>
            Zone
            <span className="text-gray-500 font-normal ml-2">(auto from manifest for folders)</span>
          </label>
          <select value={form.zone} onChange={set("zone")} className={inputCls}>
            <option value="lan">lan</option>
            <option value="wan">wan</option>
            <option value="dmz">dmz</option>
          </select>
        </div>

        {/* Test Suite Path */}
        <div>
          <label className={labelCls}>
            Test Suite Path <span className="text-red-400">*</span>
          </label>
          <input
            type="text"
            value={form.test_suite_path}
            onChange={set("test_suite_path")}
            placeholder="e.g., conv_3/test_suite.py  or  conv_3/"
            className={inputCls}
          />
          <p className="text-xs text-gray-500 mt-1">
            Relative path under <span className="font-mono text-gray-400">/home/test/sonicauto/automation/</span>
          </p>
        </div>

        {/* Priority */}
        <div>
          <label className={labelCls}>Priority (1–10)</label>
          <input
            type="number"
            min={1}
            max={10}
            value={form.priority}
            onChange={(e) => setForm((f) => ({ ...f, priority: Number(e.target.value) }))}
            className={`${inputCls} w-24`}
          />
        </div>

        {/* Job Template toggle */}
        <div>
          <button
            onClick={() => setShowTemplate((v) => !v)}
            className="text-xs text-blue-400 hover:text-blue-300 transition"
          >
            {showTemplate ? "Hide Job Template" : "Show Job Template"}
          </button>
          {showTemplate && (
            <pre className="mt-2 bg-gray-900 border border-gray-700 rounded p-3 text-xs text-gray-300 font-mono overflow-x-auto">
              {JSON.stringify(jobTemplate, null, 2)}
            </pre>
          )}
        </div>

        {/* Error */}
        {error && (
          <div className="bg-red-900/30 border border-red-700 rounded px-3 py-2 text-sm text-red-300">
            {error}
          </div>
        )}

        {/* Success */}
        {result && (
          <div className="bg-green-900/30 border border-green-700 rounded px-3 py-2 text-sm text-green-300 space-y-1">
            <div>Published to <span className="font-mono text-green-200">{result.queue}</span></div>
            <div className="text-xs text-green-400">
              job_id: <span className="font-mono">{result.job_id}</span>
              {" · "}execution #{result.execution_id}
              {" · "}status: {result.status}
            </div>
          </div>
        )}

        {/* Buttons */}
        <div className="flex gap-3 pt-1">
          <button
            onClick={handleReset}
            className="px-4 py-2 text-sm rounded border border-gray-600 text-gray-300 hover:bg-gray-700 transition"
          >
            Reset
          </button>
          <button
            onClick={handlePublish}
            disabled={publishing}
            className="px-5 py-2 text-sm rounded bg-blue-600 hover:bg-blue-500 text-white font-medium transition disabled:opacity-50"
          >
            {publishing ? "Publishing…" : "Publish Job to RabbitMQ"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Jobs Tab ────────────────────────────────────────────────────────────────

function JobsTab() {
  const [executions, setExecutions] = useState<Execution[]>([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<Execution | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = statusFilter !== "all" ? `?status=${statusFilter}` : "";
      const data = await api.get<Execution[]>(`/automation/execution-history${params}`);
      setExecutions(data);
    } catch {
      setExecutions([]);
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    load();
    timerRef.current = setInterval(load, 5000);
    return () => { if (timerRef.current) clearInterval(timerRef.current); };
  }, [load]);

  const clearHistory = async () => {
    if (!confirm("清空所有执行历史？")) return;
    try {
      await api.post("/automation/execution-history/clear");
      setExecutions([]);
      setSelected(null);
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : "失败");
    }
  };

  return (
    <>
      <div className="flex items-center gap-3 mb-4">
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="bg-white border border-gray-300 text-gray-800 text-sm rounded px-3 py-1.5 focus:outline-none"
        >
          <option value="all">All Status</option>
          <option value="success">Success</option>
          <option value="failed">Failed</option>
          <option value="running">Running</option>
          <option value="queued">Queued</option>
          <option value="pending">Pending</option>
          <option value="cancelled">Cancelled</option>
        </select>
        <button
          onClick={load}
          className="text-xs text-blue-400 hover:text-blue-300 bg-blue-900/20 px-2 py-1 rounded transition"
        >
          ↻ Refresh
        </button>
        <button
          onClick={clearHistory}
          className="text-sm text-red-400 hover:text-red-300 transition ml-auto"
        >
          清空历史
        </button>
      </div>

      {loading && executions.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-gray-500">加载中...</div>
      ) : executions.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-gray-500 text-sm">暂无执行记录</div>
      ) : (
        <div className="flex-1 overflow-y-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-gray-400 text-xs border-b border-gray-700">
                <th className="text-left py-2 px-3 font-medium">ID</th>
                <th className="text-left py-2 px-3 font-medium">Suite / Script</th>
                <th className="text-left py-2 px-3 font-medium">Status</th>
                <th className="text-left py-2 px-3 font-medium">Duration</th>
                <th className="text-left py-2 px-3 font-medium">Started</th>
                <th className="text-left py-2 px-3 font-medium">Worker</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-800">
              {executions.map((exec) => (
                <>
                  <tr
                    key={exec.id}
                    onClick={() => setSelected(selected?.id === exec.id ? null : exec)}
                    className="cursor-pointer hover:bg-gray-800/50 transition"
                  >
                    <td className="py-2.5 px-3 text-gray-400">#{exec.id}</td>
                    <td className="py-2.5 px-3 text-gray-200 font-mono text-xs">
                      {exec.batch_id
                        ? <span title={exec.batch_id}>{exec.batch_id.slice(0, 8)}…</span>
                        : exec.script_id ? `Script #${exec.script_id}` : "—"}
                    </td>
                    <td className="py-2.5 px-3">{statusBadge(exec.status)}</td>
                    <td className="py-2.5 px-3 text-gray-400 font-mono text-xs">
                      {durationStr(exec.started_at, exec.finished_at)}
                    </td>
                    <td className="py-2.5 px-3 text-gray-400 text-xs">
                      {exec.started_at ? timeAgo(exec.started_at) : exec.created_at ? timeAgo(exec.created_at) : "—"}
                    </td>
                    <td className="py-2.5 px-3 text-gray-400">
                      {exec.worker_id ?? "—"}
                    </td>
                  </tr>
                  {selected?.id === exec.id && (
                    <tr key={`${exec.id}-detail`} className="bg-gray-800/30">
                      <td colSpan={6} className="px-4 py-3">
                        <div className="text-xs text-gray-400 space-y-1">
                          {exec.exit_code !== undefined && exec.exit_code !== null && (
                            <div>Exit code: <span className={exec.exit_code === 0 ? "text-green-400" : "text-red-400"}>{exec.exit_code}</span></div>
                          )}
                          {exec.batch_id && (
                            <div className="font-mono">job_id: {exec.batch_id}</div>
                          )}
                          {exec.output && (
                            <pre className="bg-gray-900 rounded p-2 max-h-48 overflow-y-auto text-gray-300 font-mono whitespace-pre-wrap">{exec.output}</pre>
                          )}
                          {exec.error_output && (
                            <pre className="bg-red-950/30 rounded p-2 text-red-300 font-mono text-xs whitespace-pre-wrap">{exec.error_output}</pre>
                          )}
                        </div>
                      </td>
                    </tr>
                  )}
                </>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

// ─── Workflow Orchestration Tab ───────────────────────────────────────────────

interface WorkflowExec {
  id: number;
  status: string;
  created_at: string;
  finished_at: string | null;
  context?: Record<string, unknown>;
}

function WorkflowTab() {
  const [workflows, setWorkflows] = useState<WorkflowExec[]>([]);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<WorkflowExec | null>(null);
  const [genDesc, setGenDesc] = useState("");
  const [generating, setGenerating] = useState(false);
  const [genResult, setGenResult] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get<WorkflowExec[]>("/automation/workflows/executions");
      setWorkflows(data);
    } catch {
      setWorkflows([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleGenerate = async () => {
    if (!genDesc.trim()) return;
    setGenerating(true);
    setGenResult(null);
    try {
      const res = await api.post<{ content: string; framework: string }>(
        "/automation/workflows/generate",
        { description: genDesc, framework: "robot" }
      );
      setGenResult(res.content);
    } catch (e: unknown) {
      setGenResult(`Error: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="flex gap-6 h-full">
      {/* Left: generate */}
      <div className="w-80 shrink-0 space-y-4">
        <div>
          <h3 className="text-sm font-semibold text-gray-200 mb-2">Generate Workflow</h3>
          <textarea
            value={genDesc}
            onChange={(e) => setGenDesc(e.target.value)}
            rows={4}
            placeholder="Describe the workflow, e.g. 'Login, configure X2, verify HTTPS access, rollback'"
            className="w-full bg-gray-800 border border-gray-600 text-gray-100 text-sm rounded px-3 py-2 focus:outline-none focus:border-blue-500 resize-none"
          />
          <button
            onClick={handleGenerate}
            disabled={generating || !genDesc.trim()}
            className="mt-2 w-full px-4 py-2 text-sm rounded bg-blue-600 hover:bg-blue-500 text-white font-medium transition disabled:opacity-50"
          >
            {generating ? "Generating…" : "Generate Workflow"}
          </button>
        </div>
        {genResult && (
          <div>
            <div className="text-xs text-gray-400 mb-1">Generated:</div>
            <pre className="bg-gray-900 border border-gray-700 rounded p-2 text-xs text-gray-300 font-mono overflow-x-auto max-h-64 overflow-y-auto whitespace-pre-wrap">
              {genResult}
            </pre>
          </div>
        )}
      </div>

      {/* Right: execution history */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-gray-200">Workflow Executions</h3>
          <button onClick={load} className="text-xs text-blue-400 hover:text-blue-300">↻ Refresh</button>
        </div>
        {loading ? (
          <div className="text-gray-500 text-sm">加载中...</div>
        ) : workflows.length === 0 ? (
          <div className="text-gray-500 text-sm">暂无 Workflow 执行记录</div>
        ) : (
          <div className="space-y-2">
            {workflows.map((wf) => (
              <div
                key={wf.id}
                onClick={() => setSelected(selected?.id === wf.id ? null : wf)}
                className="bg-gray-800/50 border border-gray-700 rounded px-3 py-2 cursor-pointer hover:bg-gray-700/50 transition"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm text-gray-200">Workflow #{wf.id}</span>
                  {statusBadge(wf.status)}
                </div>
                <div className="text-xs text-gray-500 mt-0.5">{timeAgo(wf.created_at)}</div>
                {selected?.id === wf.id && wf.context && (
                  <pre className="mt-2 text-xs text-gray-400 font-mono overflow-x-auto">
                    {JSON.stringify(wf.context, null, 2)}
                  </pre>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// ─── Workers Tab ──────────────────────────────────────────────────────────────

function WorkersTab() {
  const [workers, setWorkers] = useState<Worker[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get<Worker[]>("/automation/workers");
      setWorkers(data);
    } catch {
      setWorkers([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const drainWorker = async (id: string) => {
    try {
      await api.post(`/automation/workers/${id}/drain`);
      await load();
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : "失败");
    }
  };

  const removeWorker = async (id: string) => {
    if (!confirm("移除该 Worker？")) return;
    try {
      await api.delete(`/automation/workers/${id}`);
      await load();
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : "失败");
    }
  };

  return (
    <>
      <div className="flex items-center justify-between mb-4">
        <span className="text-sm text-gray-400">{workers.length} worker(s) registered</span>
        <button onClick={load} className="text-xs text-blue-400 hover:text-blue-300">↻ Refresh</button>
      </div>
      {loading && workers.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-gray-500">加载中...</div>
      ) : workers.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-gray-500 text-sm">暂无 Worker 注册</div>
      ) : (
        <div className="bg-white rounded-lg border border-gray-200 divide-y divide-gray-100">
          {workers.map((w) => (
            <div key={w.id} className="px-4 py-3 flex items-center gap-4">
              <div>{workerStatusDot(w.status)}</div>
              <div className="flex-1">
                <div className="text-gray-900 text-sm font-medium">{w.worker_id}</div>
                <div className="text-gray-500 text-xs">
                  {w.hostname}{w.ip_address ? ` · ${w.ip_address}` : ""} · {w.status}
                  {w.network_zone ? ` · zone:${w.network_zone}` : ""}
                </div>
                {w.supported_frameworks && w.supported_frameworks.length > 0 && (
                  <div className="text-gray-400 text-xs mt-0.5">
                    {w.supported_frameworks.join(", ")}
                  </div>
                )}
              </div>
              <div className="text-gray-400 text-xs">
                {w.last_heartbeat ? timeAgo(w.last_heartbeat) : "—"}
              </div>
              <div className="flex items-center gap-2">
                {w.status === "online" && (
                  <button
                    onClick={() => drainWorker(w.worker_id)}
                    className="text-xs text-orange-500 hover:text-orange-600 bg-orange-50 px-2 py-1 rounded transition"
                  >
                    Drain
                  </button>
                )}
                <button
                  onClick={() => removeWorker(w.worker_id)}
                  className="text-xs text-red-500 hover:text-red-600 px-1 transition"
                >
                  ×
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

// ─── Test Debug Tab ───────────────────────────────────────────────────────────

interface DebugExecution {
  id: number;
  status: string;
  output: string | null;
  exit_code: number | null;
  started_at: string | null;
  finished_at: string | null;
}

interface DiffLine {
  op: " " | "+" | "-";
  text: string;
}

interface DiffHunk {
  start_line: number;
  lines: DiffLine[];
}

interface FileChange {
  file: string;
  abs_path: string;
  hunks: DiffHunk[];
}

interface TroubleshootResult {
  execution_id: number;
  test_file: string;
  mode: "fix" | "refactor";
  analysis: {
    root_cause: string;
    debug_steps: string[];
    firewall_finding: string;
    fix_needed: boolean;
    fix_description: string;
    fixed_code: string | null;
    patches?: { old: string; new: string }[];
    patch_warnings?: string[];
  };
  changes: FileChange[];
  model: string;
}

function TestDebugTab() {
  const [testbeds, setTestbeds] = useState<Testbed[]>([]);
  const [testCases, setTestCases] = useState<string[]>([]);
  const [loadingCases, setLoadingCases] = useState(false);
  const [testbedId, setTestbedId] = useState<string>("");
  const [selectedCase, setSelectedCase] = useState<string>("");
  const [pytestArgs, setPytestArgs] = useState<string>("");
  const [running, setRunning] = useState(false);
  const [execution, setExecution] = useState<DebugExecution | null>(null);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const [aiResult, setAiResult] = useState<TroubleshootResult | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiLoadingMode, setAiLoadingMode] = useState<"fix" | "refactor" | null>(null);
  const [applying, setApplying] = useState(false);
  const [applyOk, setApplyOk] = useState<{
    path: string; verify_ok: boolean; syntax_ok: boolean;
    restart_needed: boolean; restart_done: boolean; restart_error: string | null;
    preview: string;
  } | null>(null);

  // ── Auto-debug state ─────────────────────────────────────────────────────
  const [autoDebugging, setAutoDebugging] = useState(false);
  const [autoDebugLogs, setAutoDebugLogs] = useState<string[]>([]);
  const [autoDebugResult, setAutoDebugResult] = useState<{
    total: number; final_passed: number; final_failed: number;
    cases: Record<string, string>; token_used: number; ai_calls: number;
    exit_reason: string; yaml_updated?: boolean;
  } | null>(null);
  const autoDebugEsRef = useRef<EventSource | null>(null);

  useEffect(() => {
    api.get<Testbed[]>("/testbeds").then(setTestbeds).catch(() => {});
    loadTestCases();
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, []);

  const loadTestCases = async () => {
    setLoadingCases(true);
    try {
      const res = await api.get<{ test_cases: string[]; framework_base: string }>("/automation/debug/test-cases");
      setTestCases(res.test_cases);
      if (res.test_cases.length > 0) setSelectedCase(res.test_cases[0]);
    } catch {
      setTestCases([]);
    } finally {
      setLoadingCases(false);
    }
  };

  const pollExecution = (execId: number) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const ex = await api.get<DebugExecution>(`/automation/executions/${execId}`);
        setExecution(ex);
        if (["success", "failed", "cancelled"].includes(ex.status)) {
          clearInterval(pollRef.current!);
          setRunning(false);
        }
      } catch {
        clearInterval(pollRef.current!);
        setRunning(false);
      }
    }, 2000);
  };

  const handleTroubleshoot = async (mode: "fix" | "refactor" = "fix") => {
    if (!execution) return;
    setAiLoading(true);
    setAiLoadingMode(mode);
    setApplyOk(null);
    try {
      const res = await api.post<TroubleshootResult>("/automation/debug/troubleshoot", {
        execution_id: execution.id,
        test_file: selectedCase,
        testbed_id: testbedId ? Number(testbedId) : null,
        mode,
      });
      setAiResult(res);
    } catch (e: unknown) {
      setAiResult({
        execution_id: execution.id,
        test_file: selectedCase,
        mode,
        analysis: {
          root_cause: e instanceof Error ? e.message : String(e),
          debug_steps: [],
          firewall_finding: "",
          fix_needed: false,
          fix_description: "",
          fixed_code: null,
          patch_warnings: [],
        },
        changes: [],
        model: "",
      });
    } finally {
      setAiLoading(false);
      setAiLoadingMode(null);
    }
  };

  const handleApplyFix = async () => {
    if (!aiResult?.analysis.fixed_code) return;
    setApplying(true);
    try {
      const res = await api.post<{
        ok: boolean; path: string; preview: string;
        verify_ok: boolean; syntax_ok: boolean;
        restart_needed: boolean; restart_done: boolean; restart_error: string | null;
      }>(
        "/automation/debug/apply-fix",
        { test_file: aiResult.test_file, fixed_code: aiResult.analysis.fixed_code }
      );
      setApplyOk(res);
    } catch (e: unknown) {
      alert(e instanceof Error ? e.message : String(e));
    } finally {
      setApplying(false);
    }
  };

  const handleRun = async () => {
    if (!selectedCase) { setError("请选择测试 Case"); return; }
    setError(null);
    setExecution(null);
    setAiResult(null);
    setApplyOk(null);
    setAiLoadingMode(null);
    setRunning(true);
    setAiLoading(false);
    try {
      const ex = await api.post<DebugExecution>("/automation/debug/run-ssh", {
        test_file: selectedCase,
        testbed_id: testbedId ? Number(testbedId) : null,
        pytest_args: pytestArgs,
      });
      setExecution(ex);
      pollExecution(ex.id);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
      setRunning(false);
    }
  };

  const handleAutoDebug = () => {
    if (!selectedCase || autoDebugging) return;
    const token = localStorage.getItem("access_token") ?? "";
    const url = autoDebugStreamUrl(token, selectedCase, testbedId ? Number(testbedId) : null);
    setAutoDebugging(true);
    setAutoDebugLogs([]);
    setAutoDebugResult(null);
    if (autoDebugEsRef.current) autoDebugEsRef.current.close();
    const es = new EventSource(url);
    autoDebugEsRef.current = es;
    es.onmessage = (e) => {
      try {
        const obj = JSON.parse(e.data);
        if (obj.level !== "PING") {
          setAutoDebugLogs((prev) => [...prev, `[${obj.level}] ${obj.msg ?? ""}`]);
        }
        if (obj.level === "DONE") {
          if (obj.result) setAutoDebugResult(obj.result);
          setAutoDebugging(false);
          es.close();
        }
        if (obj.level === "ERROR") {
          setAutoDebugging(false);
          es.close();
        }
      } catch {
        setAutoDebugLogs((prev) => [...prev, e.data]);
      }
    };
    es.onerror = () => {
      setAutoDebugging(false);
      setAutoDebugLogs((prev) => [...prev, "[ERROR] SSE 连接中断"]);
      es.close();
    };
  };

  // derive relative path for display: tests/api/test_xxx.py
  const displayPath = (abs: string) => {
    const m = abs.match(/test_framework\/(tests\/.+)/);
    return m ? m[1] : abs;
  };

  const inputCls = "w-full bg-gray-800 border border-gray-600 text-gray-100 text-sm rounded px-3 py-2 focus:outline-none focus:border-blue-500";
  const labelCls = "block text-xs font-medium text-gray-400 mb-1";

  const statusColor = execution
    ? execution.status === "success" ? "text-green-400"
    : execution.status === "failed" ? "text-red-400"
    : "text-blue-400"
    : "";

  return (
    <div className="max-w-3xl space-y-5">
      <div className="bg-gray-800/40 border border-gray-700 rounded-lg px-4 py-3 text-xs text-gray-400">
        直接通过 SSH 在 Worker 上执行 test_framework 测试 Case，无需 Save Suite，适合快速调试。
      </div>

      {/* Testbed */}
      <div>
        <label className={labelCls}>Testbed</label>
        <select value={testbedId} onChange={(e) => setTestbedId(e.target.value)} className={inputCls}>
          <option value="">— (不注入 testbed 环境变量) —</option>
          {testbeds.map((t) => (
            <option key={t.id} value={t.id}>{t.name}{t.testbed_type ? ` (${t.testbed_type})` : ""}</option>
          ))}
        </select>
      </div>

      {/* Test Case selector */}
      <div>
        <div className="flex items-center justify-between mb-1">
          <label className={labelCls.replace("mb-1", "")}>
            Test Suite Path <span className="text-red-400">*</span>
          </label>
          <button onClick={loadTestCases} className="text-xs text-blue-400 hover:text-blue-300 transition">
            {loadingCases ? "加载中…" : "↻ 刷新"}
          </button>
        </div>
        <select value={selectedCase} onChange={(e) => setSelectedCase(e.target.value)} className={inputCls}>
          <option value="">— 选择测试 Case —</option>
          {testCases.map((tc) => (
            <option key={tc} value={tc}>{tc}</option>
          ))}
        </select>
        {selectedCase && (
          <p className="text-xs text-gray-500 mt-1 font-mono">
            执行路径：<span className="text-gray-400">{selectedCase}</span>
          </p>
        )}
        {testCases.length === 0 && !loadingCases && (
          <p className="text-xs text-yellow-600 mt-1">未能从 Worker SSH 获取 Case 列表，请检查连接</p>
        )}
      </div>

      {/* Extra pytest args */}
      <div>
        <label className={labelCls}>额外 pytest 参数（可选）</label>
        <input
          type="text"
          value={pytestArgs}
          onChange={(e) => setPytestArgs(e.target.value)}
          placeholder='例如：-k test_configure_x2  或  --tb=long'
          className={inputCls}
        />
      </div>

      {/* Error */}
      {error && (
        <div className="bg-red-900/30 border border-red-700 rounded px-3 py-2 text-sm text-red-300">{error}</div>
      )}

      {/* Run button */}
      <div>
        <button
          onClick={handleRun}
          disabled={running || !selectedCase}
          className="px-6 py-2 text-sm rounded bg-purple-600 hover:bg-purple-500 text-white font-medium transition disabled:opacity-50"
        >
          {running ? "⏳ 执行中…" : "Debug (SSH)"}
        </button>
      </div>

      {/* Result */}
      {execution && (
        <div className="border border-gray-700 rounded-lg overflow-hidden">
          {/* Status bar */}
          <div className="flex items-center gap-3 px-4 py-2.5 bg-gray-800/60 border-b border-gray-700">
            <span className="text-xs text-gray-400">执行 #{execution.id}</span>
            <span className={`text-sm font-semibold ${statusColor}`}>
              {execution.status === "success" ? "✓ PASSED" : execution.status === "failed" ? "✗ FAILED" : `⏳ ${execution.status}`}
            </span>
            {execution.exit_code !== null && (
              <span className="text-xs text-gray-500 ml-auto">exit code: {execution.exit_code}</span>
            )}
            {execution.finished_at && execution.started_at && (
              <span className="text-xs text-gray-500">
                {durationStr(execution.started_at, execution.finished_at)}
              </span>
            )}
            <span className="text-xs text-gray-600 font-mono truncate max-w-xs">
              {displayPath(selectedCase)}
            </span>
          </div>
          {/* Log output */}
          <pre className="bg-gray-950 text-gray-200 text-xs font-mono p-4 overflow-auto max-h-[480px] whitespace-pre-wrap leading-relaxed">
            {execution.output ?? "(等待输出…)"}
          </pre>
        </div>
      )}

      {/* AI Troubleshooting */}
      {execution && execution.status === "failed" && (
        <div className="border border-orange-700/50 rounded-lg overflow-hidden">
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-2.5 bg-orange-900/20 border-b border-orange-700/40">
            <span className="text-sm font-semibold text-orange-300">AI Troubleshooting</span>
            <div className="flex items-center gap-2">
              {aiResult && (
                <>
                  {aiResult.mode === "fix" ? (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-orange-800/60 text-orange-300 border border-orange-600/40">最小修复</span>
                  ) : (
                    <span className="text-xs px-1.5 py-0.5 rounded bg-blue-800/60 text-blue-300 border border-blue-600/40">重构优化</span>
                  )}
                  <span className="text-xs text-gray-500">by {aiResult.model || "AI"}</span>
                </>
              )}
            </div>
          </div>

          <div className="px-4 py-3 space-y-3">
            {/* Trigger buttons */}
            <div className="flex gap-2 flex-wrap">
              <button
                onClick={() => handleTroubleshoot("fix")}
                disabled={aiLoading || autoDebugging}
                className="px-4 py-2 text-sm rounded bg-orange-600 hover:bg-orange-500 text-white font-medium transition disabled:opacity-50"
              >
                {aiLoading && aiLoadingMode === "fix" ? "⏳ 分析中…" : "分析失败原因"}
              </button>
              {selectedCase.includes("_ai") && (
                <button
                  onClick={handleAutoDebug}
                  disabled={autoDebugging || aiLoading}
                  className="px-4 py-2 text-sm rounded bg-purple-700 hover:bg-purple-600 text-white font-medium transition disabled:opacity-50"
                  title="自动逐个调试所有 failed cases，写回 debug_log 到 ai_cases.yaml"
                >
                  {autoDebugging ? "⏳ 自动调试中…" : "全自动调试"}
                </button>
              )}
            </div>

            {aiResult && (
              <div className="space-y-3 text-sm">
                {/* Root cause */}
                <div className="bg-gray-900/60 rounded p-3">
                  <div className={`text-xs font-semibold mb-1 ${aiResult.mode === "refactor" ? "text-blue-400" : "text-orange-400"}`}>
                    {aiResult.mode === "refactor" ? "重构目的" : "失败原因"}
                  </div>
                  <div className="text-gray-200">{aiResult.analysis.root_cause}</div>
                </div>

                {/* Firewall finding (fix mode only) */}
                {aiResult.mode === "fix" && aiResult.analysis.firewall_finding && (
                  <div className="bg-gray-900/60 rounded p-3">
                    <div className="text-xs text-yellow-400 font-semibold mb-1">防火墙状态差异</div>
                    <div className="text-gray-300 text-xs">{aiResult.analysis.firewall_finding}</div>
                  </div>
                )}

                {/* Debug steps */}
                {aiResult.analysis.debug_steps.length > 0 && (
                  <div className="bg-gray-900/60 rounded p-3">
                    <div className="text-xs text-blue-400 font-semibold mb-2">
                      {aiResult.mode === "refactor" ? "重构步骤" : "调试步骤"}
                    </div>
                    <ol className="list-decimal list-inside space-y-1">
                      {aiResult.analysis.debug_steps.map((step, i) => (
                        <li key={i} className="text-gray-300 text-xs">{step}</li>
                      ))}
                    </ol>
                  </div>
                )}

                {/* Patch warnings (fix mode — unmatched lines) */}
                {aiResult.mode === "fix" && aiResult.analysis.patch_warnings && aiResult.analysis.patch_warnings.length > 0 && (
                  <div className="bg-yellow-900/20 border border-yellow-700/40 rounded p-3">
                    <div className="text-xs text-yellow-400 font-semibold mb-1">⚠ 部分 patch 未能匹配原始行（已跳过）</div>
                    {aiResult.analysis.patch_warnings.map((w, i) => (
                      <div key={i} className="text-xs text-yellow-300 font-mono mt-1 bg-gray-900/40 px-2 py-0.5 rounded">{w}</div>
                    ))}
                    <div className="text-xs text-gray-400 mt-1">可能原因：原文件已被修改，或 AI 输出的行内容与实际不一致。</div>
                  </div>
                )}

                {/* Fix/refactor panel */}
                {aiResult.analysis.fix_needed && aiResult.analysis.fixed_code && (
                  <div className="bg-gray-900/60 rounded p-3 space-y-3">
                    <div className="text-xs text-green-400 font-semibold">
                      {aiResult.mode === "refactor" ? "重构说明" : "修复说明"}
                    </div>
                    <div className="text-gray-300 text-xs">{aiResult.analysis.fix_description}</div>

                    {/* Diff display — prefer full hunks, fall back to patches, then raw */}
                    {(aiResult.changes && aiResult.changes.length > 0) ? (
                      /* ── Full structured diff from backend ── */
                      <div className="space-y-3">
                        {aiResult.changes.map((fc, fi) => (
                          <div key={fi} className="rounded overflow-hidden border border-gray-700">
                            <div className="bg-gray-800 px-3 py-1.5 text-xs font-mono text-blue-300 border-b border-gray-700">
                              {fc.abs_path}
                            </div>
                            {fc.hunks.map((hunk, hi) => (
                              <div key={hi}>
                                <div className="bg-gray-800/70 px-3 py-0.5 text-xs text-gray-500 font-mono border-b border-gray-700/50">
                                  @@ 第 {hunk.start_line} 行附近
                                </div>
                                <div className="overflow-x-auto">
                                  <table className="w-full text-xs font-mono">
                                    <tbody>
                                      {hunk.lines.map((ln, li) => (
                                        <tr key={li} className={ln.op === "+" ? "bg-green-900/30" : ln.op === "-" ? "bg-red-900/30" : ""}>
                                          <td className={`select-none w-4 px-2 text-center border-r border-gray-700/40 ${ln.op === "+" ? "text-green-400" : ln.op === "-" ? "text-red-400" : "text-gray-600"}`}>{ln.op}</td>
                                          <td className={`px-3 py-0.5 whitespace-pre ${ln.op === "+" ? "text-green-200" : ln.op === "-" ? "text-red-300 line-through decoration-red-600/50" : "text-gray-400"}`}>{ln.text}</td>
                                        </tr>
                                      ))}
                                    </tbody>
                                  </table>
                                </div>
                              </div>
                            ))}
                          </div>
                        ))}
                      </div>
                    ) : (aiResult.analysis.patches && aiResult.analysis.patches.length > 0) ? (
                      /* ── Patches-only diff (backend couldn't apply but AI returned patches) ── */
                      <div className="rounded overflow-hidden border border-gray-700">
                        <div className="bg-gray-800 px-3 py-1.5 text-xs font-mono text-blue-300 border-b border-gray-700">
                          /home/test/sonicauto/test_framework/{aiResult.test_file}
                        </div>
                        <div className="bg-gray-800/70 px-3 py-0.5 text-xs text-gray-500 font-mono border-b border-gray-700/50">
                          @@ AI 建议的变更行
                        </div>
                        <div className="overflow-x-auto">
                          <table className="w-full text-xs font-mono">
                            <tbody>
                              {aiResult.analysis.patches.flatMap((patch, pi) => [
                                <tr key={`${pi}-sep`} className="border-t border-gray-700/40">
                                  <td colSpan={2} className="px-2 py-0.5 text-gray-600 text-xs">— patch {pi + 1} —</td>
                                </tr>,
                                <tr key={`${pi}-old`} className="bg-red-900/30">
                                  <td className="select-none w-4 px-2 text-center border-r border-gray-700/40 text-red-400">-</td>
                                  <td className="px-3 py-0.5 whitespace-pre text-red-300 line-through decoration-red-600/50">{patch.old}</td>
                                </tr>,
                                <tr key={`${pi}-new`} className="bg-green-900/30">
                                  <td className="select-none w-4 px-2 text-center border-r border-gray-700/40 text-green-400">+</td>
                                  <td className="px-3 py-0.5 whitespace-pre text-green-200">{patch.new}</td>
                                </tr>,
                              ])}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    ) : (
                      /* ── Last resort: first 20 lines of fixed_code ── */
                      <div>
                        <div className="text-xs text-gray-500 mb-1 font-mono">/home/test/sonicauto/test_framework/{aiResult.test_file}</div>
                        <pre className="bg-gray-950 text-gray-300 text-xs font-mono p-2 rounded max-h-40 overflow-auto whitespace-pre-wrap">
                          {aiResult.analysis.fixed_code.split("\n").slice(0, 20).join("\n")}
                          {aiResult.analysis.fixed_code.split("\n").length > 20 ? "\n…" : ""}
                        </pre>
                      </div>
                    )}

                    <div className="flex items-center gap-3 pt-1">
                      <button
                        onClick={handleApplyFix}
                        disabled={applying || !!applyOk}
                        className="px-4 py-1.5 text-xs rounded bg-green-700 hover:bg-green-600 text-white font-medium transition disabled:opacity-50"
                      >
                        {applying ? "⏳ 写入 Worker 并验证…" : applyOk ? "✓ 已写入" : "更新代码到 Worker"}
                      </button>
                      <span className="text-xs text-gray-500 font-mono">→ {aiResult.test_file}</span>
                    </div>

                    {applyOk && (
                      <div className="space-y-1.5 pt-1">
                        <div className="text-xs font-mono text-gray-400">{applyOk.path}</div>
                        <div className="flex flex-wrap gap-2 text-xs">
                          <span className={applyOk.verify_ok ? "text-green-400" : "text-red-400"}>
                            {applyOk.verify_ok ? "✓ 文件写入确认" : "✗ 文件写入异常"}
                          </span>
                          <span className={applyOk.syntax_ok ? "text-green-400" : "text-yellow-400"}>
                            {applyOk.syntax_ok ? "✓ 语法检查通过" : "⚠ 语法检查失败"}
                          </span>
                          {applyOk.restart_needed ? (
                            <span className={applyOk.restart_done ? "text-green-400" : "text-red-400"}>
                              {applyOk.restart_done ? "✓ __pycache__ 已清理" : "✗ 缓存清理失败"}
                            </span>
                          ) : (
                            <span className="text-gray-500">无需重启 Worker</span>
                          )}
                        </div>
                        {applyOk.restart_error && (
                          <div className="text-xs text-red-400 font-mono">{applyOk.restart_error}</div>
                        )}
                        {applyOk.verify_ok && applyOk.syntax_ok && (
                          <div className="text-xs text-green-300 font-medium pt-0.5">
                            代码已更新，可重新点击 Debug (SSH) 验证效果
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Auto-debug log stream */}
          {(autoDebugging || autoDebugLogs.length > 0) && (
            <div className="border-t border-orange-700/30 pt-3 space-y-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-purple-300">全自动调试日志</span>
                {autoDebugging && <span className="text-xs text-gray-500 animate-pulse">运行中…</span>}
              </div>
              <pre className="bg-gray-950 text-gray-200 text-xs font-mono p-3 rounded max-h-64 overflow-auto whitespace-pre-wrap leading-relaxed">
                {autoDebugLogs.join("\n") || "(等待输出…)"}
              </pre>

              {/* Result card */}
              {autoDebugResult && (
                <div className="bg-gray-900/70 rounded p-3 space-y-2 text-xs">
                  <div className="flex items-center gap-3 flex-wrap">
                    <span className="font-semibold text-purple-300">调试结果</span>
                    <span className={autoDebugResult.final_failed === 0 ? "text-green-400" : "text-red-400"}>
                      {autoDebugResult.final_failed === 0
                        ? `✓ 全部通过 (${autoDebugResult.final_passed})`
                        : `通过 ${autoDebugResult.final_passed} / 失败 ${autoDebugResult.final_failed}`}
                    </span>
                    <span className="text-gray-500">Token: {autoDebugResult.token_used.toLocaleString()}</span>
                    <span className="text-gray-500">AI调用: {autoDebugResult.ai_calls}</span>
                    <span className="text-gray-500">退出原因: {autoDebugResult.exit_reason}</span>
                    {autoDebugResult.yaml_updated && (
                      <span className="text-green-400">✓ debug_log 已写入 ai_cases.yaml</span>
                    )}
                  </div>
                  {autoDebugResult.cases && Object.keys(autoDebugResult.cases).length > 0 && (
                    <div className="grid grid-cols-1 gap-0.5 pt-1">
                      {Object.entries(autoDebugResult.cases).map(([cid, status]) => (
                        <div key={cid} className="flex items-center gap-2 font-mono">
                          <span className={
                            status === "fixed" ? "text-green-400" :
                            status === "already_passed" ? "text-gray-500" :
                            status === "skipped_budget" ? "text-yellow-400" :
                            "text-red-400"
                          }>
                            {status === "fixed" ? "✓" :
                             status === "already_passed" ? "·" :
                             status === "skipped_budget" ? "⚡" : "✗"}
                          </span>
                          <span className="text-gray-300">{cid}</span>
                          <span className="text-gray-600">({status})</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Main Page ────────────────────────────────────────────────────────────────

type Tab = "publish" | "jobs" | "workflow" | "workers" | "debug";

export default function TestPage() {
  const [tab, setTab] = useState<Tab>("publish");

  const tabs: { id: Tab; label: string }[] = [
    { id: "publish", label: "Publish" },
    { id: "jobs", label: "Jobs" },
    { id: "workflow", label: "Workflow Orchestration" },
    { id: "workers", label: "Workers" },
    { id: "debug", label: "Test Debug" },
  ];

  return (
    <div className="p-6 h-full flex flex-col">
      {/* Header */}
      <div className="flex items-center justify-between mb-5">
        <h1 className="text-xl font-bold text-white">Test Management</h1>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-1 mb-6 border-b border-gray-700">
        {tabs.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`px-4 py-2 text-sm font-medium rounded-t transition -mb-px ${
              tab === t.id
                ? "bg-blue-600 text-white border border-blue-600 border-b-transparent"
                : "text-gray-400 hover:text-gray-200 hover:bg-gray-800"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Tab content */}
      <div className="flex-1 overflow-y-auto flex flex-col">
        {tab === "publish" && <PublishTab />}
        {tab === "jobs" && <JobsTab />}
        {tab === "workflow" && <WorkflowTab />}
        {tab === "workers" && <WorkersTab />}
        {tab === "debug" && <TestDebugTab />}
      </div>
    </div>
  );
}
