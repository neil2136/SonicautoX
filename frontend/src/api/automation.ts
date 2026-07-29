import { api } from "./client";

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
