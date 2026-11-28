import { api, BASE_URL } from "./client";

export interface Conversation {
  id: number;
  title: string | null;
  user_id: number | null;
  testbed_id: number | null;
  product_id: number | null;
  is_shared: boolean;
  share_token: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface Message {
  id: number;
  conversation_id: number;
  role: string;
  content: string | null;
  code: string | null;
  code_language: string | null;
  tokens_used: number | null;
  model_used: string | null;
  meta: Record<string, unknown> | null;
  created_at: string;
}

export interface Script {
  id: number;
  name: string;
  description: string | null;
  content: string | null;
  script_type: string | null;
  language: string | null;
  file_path: string | null;
  product_id: number | null;
  tags: string[] | null;
  created_at: string;
  updated_at: string | null;
}

export interface Worker {
  id: number;
  worker_id: string;
  hostname: string | null;
  ip_address: string | null;
  os_type: string | null;
  supported_frameworks: string[] | null;
  network_zone: string | null;
  status: string;
  drain_mode: boolean;
  last_heartbeat: string | null;
  registered_at: string;
}

export interface Execution {
  id: number;
  conversation_id: number | null;
  message_id: number | null;
  script_id: number | null;
  testbed_id: number | null;
  worker_id: string | null;
  status: string;
  exit_code: number | null;
  output: string | null;
  error_output: string | null;
  duration_seconds: number | null;
  batch_id: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface SuiteIssue {
  id: number;
  execution_id: number | null;
  title: string;
  description: string | null;
  severity: string;
  status: string;
  conversation_id: number | null;
  created_at: string;
  updated_at: string | null;
}

export interface QualityDashboard {
  total_executions: number;
  success_count: number;
  failed_count: number;
  pass_rate: number;
}

export interface KnowledgeEntry {
  id: number;
  category: string;
  key: string;
  title: string;
  content: string;
  test_module: string;
  applies_to: string;
  is_active: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string | null;
}

export type KnowledgeEntryCreate = Omit<KnowledgeEntry, "id" | "created_at" | "updated_at">;
export type KnowledgeEntryPatch = Partial<Pick<KnowledgeEntry, "title" | "content" | "category" | "test_module" | "applies_to" | "is_active" | "sort_order">>;

export const automationApi = {
  // Conversations
  listConversations: () => api.get<Conversation[]>("/automation/conversations"),
  createConversation: (body: { title?: string; testbed_id?: number; product_id?: number }) =>
    api.post<Conversation>("/automation/conversations", body),
  getConversation: (id: number) => api.get<Conversation>(`/automation/conversations/${id}`),
  patchConversation: (id: number, body: Partial<Conversation>) =>
    api.patch<Conversation>(`/automation/conversations/${id}`, body),
  deleteConversation: (id: number) => api.delete<null>(`/automation/conversations/${id}`),
  getMessages: (id: number) => api.get<Message[]>(`/automation/conversations/${id}/messages`),
  sendMessage: (id: number, content: string, contextHint?: string) =>
    api.post<Message>(`/automation/conversations/${id}/messages`, {
      role: "user",
      content,
      ...(contextHint ? { context_hint: contextHint } : {}),
    }),

  // Scripts
  listScripts: (params?: { product_id?: number; script_type?: string }) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null) as [string, string][]
    ).toString() : "";
    return api.get<Script[]>(`/automation/scripts${qs}`);
  },
  createScript: (body: Partial<Script> & { name: string }) =>
    api.post<Script>("/automation/scripts", body),
  getScript: (id: number) => api.get<Script>(`/automation/scripts/${id}`),
  patchScript: (id: number, body: Partial<Script>) =>
    api.patch<Script>(`/automation/scripts/${id}`, body),
  convertScript: (content: string, from_framework: string, to_framework: string) =>
    api.post<{ content: string }>("/automation/scripts/convert", { content, from_framework, to_framework }),
  generateWorkflow: (description: string, framework = "robot") =>
    api.post<{ content: string; framework: string }>("/automation/workflows/generate", { description, framework }),

  // Workers
  listWorkers: () => api.get<Worker[]>("/automation/workers"),
  drainWorker: (worker_id: string) =>
    api.post<{ ok: boolean }>(`/automation/workers/${worker_id}/drain`),
  removeWorker: (worker_id: string) => api.delete<null>(`/automation/workers/${worker_id}`),

  // Execution history
  listExecutions: (params?: { status?: string; page?: number }) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null) as [string, string][]
    ).toString() : "";
    return api.get<Execution[]>(`/automation/execution-history${qs}`);
  },
  clearHistory: () => api.delete<null>("/automation/execution-history"),

  // Suite issues
  listIssues: (status?: string) => {
    const qs = status ? `?status=${status}` : "";
    return api.get<SuiteIssue[]>(`/automation/suite-issues${qs}`);
  },
  dismissIssue: (id: number) => api.post<{ ok: boolean }>(`/automation/suite-issues/${id}/dismiss`),
  resolveIssue: (id: number) => api.post<{ ok: boolean }>(`/automation/suite-issues/${id}/resolve`),

  // Dashboard
  qualityDashboard: () => api.get<QualityDashboard>("/automation/quality/dashboard"),
  orchestratorHealth: () => api.get<{ status: string; version: string; model: string }>("/automation/orchestrator/health"),

  // Search
  searchAll: (q: string) => api.get<Conversation[]>(`/automation/search/conversations?q=${encodeURIComponent(q)}`),

  // Suite save + run
  saveSuite: (msgId: number, outputFolder?: string, targetModule?: string, customBaseName?: string) =>
    api.post<{ ok: boolean; folder: string; path: string; files: string[]; script_id: number; test_file?: string }>(
      `/automation/messages/${msgId}/save-suite`,
      {
        output_folder: outputFolder ?? null,
        target_module: targetModule ?? null,
        ...(customBaseName ? { custom_base_name: customBaseName } : {}),
      }
    ),
  runOnTestbed: (msgId: number, testbedId: number, outputFolder?: string, workerId?: string) =>
    api.post<Execution>(
      `/automation/messages/${msgId}/run-on-testbed`,
      { testbed_id: testbedId, output_folder: outputFolder ?? null, worker_id: workerId ?? null }
    ),
  runSSH: (msgId: number, testbedId: number, outputFolder?: string, pytestArgs?: string) =>
    api.post<Execution>(
      `/automation/messages/${msgId}/run-ssh`,
      { testbed_id: testbedId, output_folder: outputFolder ?? null, pytest_args: pytestArgs ?? "" }
    ),
  getExecution: (execId: number) =>
    api.get<Execution>(`/automation/executions/${execId}`),
  getMqQueueStats: () =>
    api.get<{ queues: { name: string; messages: number; messages_ready: number; messages_unacknowledged: number; consumers: number; state: string }[]; error?: string }>("/automation/mq-queue-stats"),

  // Knowledge base
  listKnowledge: (params?: { test_module?: string; applies_to?: string; category?: string; include_inactive?: boolean }) => {
    const qs = params ? "?" + new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null).map(([k, v]) => [k, String(v)])
    ).toString() : "";
    return api.get<KnowledgeEntry[]>(`/automation/knowledge${qs}`);
  },
  createKnowledge: (body: KnowledgeEntryCreate) =>
    api.post<KnowledgeEntry>("/automation/knowledge", body),
  patchKnowledge: (id: number, body: KnowledgeEntryPatch) =>
    api.patch<KnowledgeEntry>(`/automation/knowledge/${id}`, body),
  deleteKnowledge: (id: number) =>
    api.delete<null>(`/automation/knowledge/${id}`),
  resetKnowledge: (test_module = "api") =>
    api.post<KnowledgeEntry[]>(`/automation/knowledge/reset?test_module=${test_module}`),
};

// ── Phase 3: Generated suites (Agent v2 lifecycle) ──────────

export interface SuiteFile {
  name: string;
  language: string;
  content: string;
}

export interface SuiteValidation {
  valid: boolean;
  errors: string[];
  warnings: string[];
}

export interface GeneratedSuite {
  id: number;
  user_id: number;
  conversation_id: number | null;
  name: string;
  description: string | null;
  test_type: string;
  files: SuiteFile[];
  manifest: Record<string, unknown> | null;
  status: string;
  validation_result: SuiteValidation | null;
  framework_commit: string | null;
  worker_path: string | null;
  current_version: number;
  created_at: string;
  updated_at: string | null;
}

export interface SuiteVersionMeta {
  id: number;
  version: number;
  change_note: string | null;
  file_count: number;
  created_at: string | null;
}

export interface SuiteRunResult {
  exit_code: number;
  stdout: string;
  stderr: string;
}

export const suitesApi = {
  list: () => api.get<GeneratedSuite[]>("/automation/suites"),
  get: (id: number) => api.get<GeneratedSuite>(`/automation/suites/${id}`),
  versions: (id: number) => api.get<SuiteVersionMeta[]>(`/automation/suites/${id}/versions`),
  validate: (id: number) => api.post<SuiteValidation>(`/automation/suites/${id}/validate`),
  saveFiles: (id: number, files: SuiteFile[], changeNote?: string) =>
    api.patch<GeneratedSuite>(`/automation/suites/${id}`, { files, change_note: changeNote || "manual edit" }),
  rollback: (id: number, version: number) =>
    api.post<GeneratedSuite>(`/automation/suites/${id}/rollback?version=${version}`),
  sync: (id: number) =>
    api.post<{ worker_path: string; file_count: number }>(`/automation/suites/${id}/sync`),
  run: (id: number) => api.post<SuiteRunResult>(`/automation/suites/${id}/run`),
};

// ── Agent v2 SSE: LangChain generation event stream ─────────

export type AgentEvent = {
  event: "phase" | "classified" | "tool_call" | "validation" | "clarify" | "warning" | "error" | "done";
  stage?: string;
  phase?: string;
  name?: string;
  repaired?: boolean;
  detail?: string;
  message?: string;
  question?: string;
  summary?: string;
  test_type?: string;
  module?: string;
  ready?: boolean;
  valid?: boolean;
  errors?: string[];
  warnings?: string[];
  files?: SuiteFile[];
  manifest?: Record<string, unknown>;
  suite_id?: number;
  framework_commit?: string;
  status?: string;
  tool?: string;
  args?: Record<string, unknown>;
  result?: unknown;
  duration_ms?: number;
};

export async function sendMessageV2(
  convId: number,
  content: string,
  contextHint: string | undefined,
  onEvent: (ev: AgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = localStorage.getItem("access_token");
  const res = await fetch(`${BASE_URL}/automation/conversations/${convId}/messages/v2`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      role: "user",
      content,
      ...(contextHint ? { context_hint: contextHint } : {}),
    }),
    signal,
  });
  if (res.status === 401) {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user_info");
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(error.detail || `HTTP ${res.status}`);
  }
  const reader = res.body?.getReader();
  if (!reader) throw new Error("No stream body");
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    const chunks = buf.split("\n\n");
    buf = chunks.pop() || "";
    for (const chunk of chunks) {
      const line = chunk.trim();
      if (!line || line.startsWith(":")) continue; // heartbeat / comment
      if (!line.startsWith("data:")) continue;
      const payload = line.slice(5).trim();
      if (payload === "[DONE]") return;
      // Parse first; only skip on malformed JSON. A real `error` event must
      // reach the caller so ChatPanel can surface it instead of leaving the
      // dialog blank (the SSE stream ends cleanly but with no assistant msg).
      let ev: AgentEvent;
      try {
        ev = JSON.parse(payload) as AgentEvent;
      } catch {
        continue;
      }
      onEvent(ev);
      if (ev.event === "error") {
        throw new Error(`[${ev.stage || "agent"}] ${ev.message || "AI 处理失败"}`);
      }
    }
  }
}
