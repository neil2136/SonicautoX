import type { TokenResponse } from "../types";

export const BASE_URL = "/api/v1";

function getToken(): string | null {
  return localStorage.getItem("access_token");
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string>),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(`${BASE_URL}${path}`, { ...init, headers });

  if (response.status === 401) {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user_info");
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(error.detail || "Request failed");
  }

  if (response.status === 204) return null as T;
  return response.json();
}

export const api = {
  get: <T>(path: string) => request<T>(path, { method: "GET" }),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body) }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body) }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  delete: <T>(path: string) => request<T>(path, { method: "DELETE" }),
};

export async function loginApi(username: string, password: string): Promise<TokenResponse> {
  const form = new URLSearchParams({ username, password });
  const response = await fetch(`${BASE_URL}/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: form.toString(),
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: "Login failed" }));
    throw new Error(err.detail || "Login failed");
  }
  const data: TokenResponse = await response.json();
  localStorage.setItem("access_token", data.access_token);
  localStorage.setItem("user_info", JSON.stringify(data));
  return data;
}

// --- Harbor ---
export const harborApi = {
  getConfig: () => api.get<import("../types").HarborConfig>("/settings/harbor"),
  saveConfig: (body: import("../types").HarborConfig) =>
    api.put<import("../types").HarborConfig>("/settings/harbor", body),
  testConnection: (body?: Partial<import("../types").HarborConfig>) =>
    api.post<{ success: boolean; message: string; version?: string }>("/settings/test-harbor", body ?? {}),
  searchImages: (params: { query?: string; project?: string; page?: number; page_size?: number }) =>
    api.post<import("../types").HarborImageSearchResult>("/containers/harbor/images", params),
  listRegistries: () => api.get<import("../types").HarborRegistry[]>("/automation/harbor/registries"),
  createRegistry: (body: { name: string; url: string; username?: string; password?: string; is_default?: boolean }) =>
    api.post<import("../types").HarborRegistry>("/automation/harbor/registries", body),
  checkRegistryHealth: (id: number) =>
    api.get<{ healthy: boolean; message: string }>(`/automation/harbor/registries/${id}/health`),
  deleteRegistry: (id: number) => api.delete<null>(`/automation/harbor/registries/${id}`),
};

// --- VMHost Docker ---
export const dockerApi = {
  containers: (hostId: number) =>
    api.get<{ containers: import("../types").DockerContainer[]; error?: string }>(`/vmhosts/${hostId}/docker/containers`),
  logs: (hostId: number, cid: string, tail = 100) =>
    api.get<{ logs: string }>(`/vmhosts/${hostId}/docker/containers/${encodeURIComponent(cid)}/logs?tail=${tail}`),
  start: (hostId: number, cid: string) =>
    api.post<{ status: string }>(`/vmhosts/${hostId}/docker/containers/${encodeURIComponent(cid)}/start`),
  stop: (hostId: number, cid: string) =>
    api.post<{ status: string }>(`/vmhosts/${hostId}/docker/containers/${encodeURIComponent(cid)}/stop`),
  removeContainer: (hostId: number, cid: string) =>
    api.delete<null>(`/vmhosts/${hostId}/docker/containers/${encodeURIComponent(cid)}`),
  images: (hostId: number) =>
    api.get<import("../types").DockerImage[]>(`/vmhosts/${hostId}/docker/images`),
  networks: (hostId: number) =>
    api.get<import("../types").DockerNetwork[]>(`/vmhosts/${hostId}/docker/networks`),
  runCommand: (hostId: number, command: string) =>
    api.post<{ stdout: string; stderr: string; exit_code: number }>(`/vmhosts/${hostId}/docker/images/run-command`, { command }),
  swarmStatus: (hostId: number) =>
    api.get<Record<string, unknown>>(`/vmhosts/${hostId}/docker/swarm/status`),
};

export const containerSyntaxApi = {
  list: () =>
    api.get<import("../types").ContainerSyntax[]>("/containers/syntax"),
  create: (body: Partial<import("../types").ContainerSyntax>) =>
    api.post<import("../types").ContainerSyntax>("/containers/syntax", body),
};

// --- Testbeds ---
export const testbedsApi = {
  list: (params?: { status?: string; testbed_type?: string }) => {
    const qs = params
      ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v != null) as [string, string][]).toString()
      : "";
    return api.get<import("../types").Testbed[]>(`/testbeds${qs}`);
  },
  create: (body: import("../types").TestbedCreate) =>
    api.post<import("../types").Testbed>("/testbeds", body),
  get: (id: number) => api.get<import("../types").Testbed>(`/testbeds/${id}`),
  update: (id: number, body: Partial<import("../types").TestbedCreate>) =>
    api.put<import("../types").Testbed>(`/testbeds/${id}`, body),
  delete: (id: number) => api.delete<null>(`/testbeds/${id}`),
  patchStatus: (id: number, status: string) =>
    api.patch<import("../types").Testbed>(`/testbeds/${id}/status`, { status }),
  reserve: (id: number) =>
    api.post<import("../types").Testbed>(`/testbeds/${id}/reserve`),
  patchReservation: (id: number, body: { status: string; reserved_until?: string | null; notes?: string | null }) =>
    api.patch<import("../types").Testbed>(`/testbeds/${id}/reservation`, body),
  release: (id: number) =>
    api.post<import("../types").Testbed>(`/testbeds/${id}/release`),
  applyEnvTemplate: (id: number, template_id: number, overrides?: Record<string, string>) =>
    api.post<{ applied_to_hosts: number; template: string; vars_count: number }>(`/testbeds/${id}/apply-env-template`, { template_id, overrides: overrides ?? {} }),
  addNode: (id: number, node_id: number) =>
    api.post<import("../types").Testbed>(`/testbeds/${id}/add-node`, { node_id }),
  removeNode: (id: number, node_id: number) =>
    api.post<import("../types").Testbed>(`/testbeds/${id}/remove-node`, { node_id }),
  addVMHost: (id: number, vm_host_id: number) =>
    api.post<import("../types").Testbed>(`/testbeds/${id}/add-vmhost`, { vm_host_id }),
  removeVMHost: (id: number, vm_host_id: number) =>
    api.post<import("../types").Testbed>(`/testbeds/${id}/remove-vmhost`, { vm_host_id }),
  addContainer: (id: number, body: { name: string; image?: string }) =>
    api.post<import("../types").TestbedContainer>(`/testbeds/${id}/containers`, body),
  removeContainer: (id: number, cid: number) =>
    api.delete<null>(`/testbeds/${id}/containers/${cid}`),
};

export const lookupsApi = {
  list: (category?: string) => {
    const qs = category ? `?category=${category}` : "";
    return api.get<import("../types").Lookup[] | Record<string, import("../types").Lookup[]>>(`/lookups${qs}`);
  },
  listByCategory: (category: string) =>
    api.get<import("../types").Lookup[]>(`/lookups?category=${category}`),
};

// --- Nodes ---
export const nodesApi = {
  list: (params?: { node_type?: string; reservation_status?: string }) => {
    const qs = params
      ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v != null) as [string, string][]).toString()
      : "";
    return api.get<import("../types").Node[]>(`/nodes${qs}`);
  },
  create: (body: import("../types").NodeCreate) =>
    api.post<import("../types").Node>("/nodes", body),
  get: (id: number) => api.get<import("../types").Node>(`/nodes/${id}`),
  update: (id: number, body: Partial<import("../types").NodeCreate>) =>
    api.put<import("../types").Node>(`/nodes/${id}`, body),
  delete: (id: number) => api.delete<null>(`/nodes/${id}`),
  testSsh: (id: number) => api.post<import("../types").Node>(`/nodes/${id}/test-ssh`),
  patchReservation: (id: number, reservation_status: string) =>
    api.patch<import("../types").Node>(`/nodes/${id}/reservation`, { reservation_status }),
  listTemplates: (node_type?: string) => {
    const qs = node_type ? `?node_type=${node_type}` : "";
    return api.get<import("../types").NodeTemplate[]>(`/node-templates${qs}`);
  },
};

// --- VMHosts ---
export const vmHostsApi = {
  list: (params?: { zone?: string; type?: string }) => {
    const qs = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v != null) as [string, string][]).toString() : "";
    return api.get<import("../types").VMHost[]>(`/vm-hosts${qs}`);
  },
  create: (body: import("../types").VMHostCreate) =>
    api.post<import("../types").VMHost>("/vm-hosts", body),
  get: (id: number) => api.get<import("../types").VMHost>(`/vm-hosts/${id}`),
  update: (id: number, body: Partial<import("../types").VMHostCreate>) =>
    api.put<import("../types").VMHost>(`/vm-hosts/${id}`, body),
  delete: (id: number) => api.delete<null>(`/vm-hosts/${id}`),
  testConnection: (id: number) =>
    api.post<{ ssh_status: string; last_ssh_check: string }>(`/vm-hosts/${id}/test-connection`),
  applyEnvTemplate: (id: number, template_id: number) =>
    api.post<import("../types").VMHost>(`/vm-hosts/${id}/apply-env-template`, { template_id }),
  getEnvVarsFull: (id: number) =>
    api.get<import("../types").HostEnvVarsFull>(`/vm-hosts/${id}/env-vars-full`),
};

export const envVarTemplatesApi = {
  list: () => api.get<import("../types").EnvVarTemplate[]>("/env-var-templates"),
};

export const usersApi = {
  list: () => api.get<import("../types").User[]>("/users"),
};

export async function logoutApi(): Promise<void> {
  const token = getToken();
  if (!token) return;
  await fetch(`${BASE_URL}/token/logout`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  }).catch(() => {});
}

export async function registerApi(username: string, password: string, email?: string): Promise<void> {
  const response = await fetch(`${BASE_URL}/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password, email }),
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: "Registration failed" }));
    throw new Error(err.detail || "Registration failed");
  }
}

// --- Firewall API Pipeline ---
export interface FwEndpoint {
  id: number;
  platform: string;
  module: string;
  method: string;
  endpoint: string;
  request_body?: unknown;
  response_body?: unknown;
  status_code?: number;
  captured_at?: string;
  notes?: string;
  is_active: boolean;
  generated_yaml?: string;
}

export interface FwNode {
  id: number;
  name: string;
  ip_address?: string;
  ssh_username?: string;
  model?: string;
}

export interface FwTestbed {
  id: number;
  name: string;
  status: string;
}

export interface FwHost {
  id: number;
  name: string;
  ip_address?: string;
  status?: string;
}

export const fwApiApi = {
  listEndpoints: (module?: string, platform?: string) => {
    const params = new URLSearchParams();
    if (module) params.set("module", module);
    if (platform) params.set("platform", platform);
    const qs = params.toString();
    return api.get<FwEndpoint[]>(`/fw-api/endpoints${qs ? `?${qs}` : ""}`);
  },
  createEndpoint: (body: Partial<FwEndpoint>) =>
    api.post<FwEndpoint>("/fw-api/endpoints", body),
  updateEndpoint: (id: number, body: Partial<FwEndpoint>) =>
    api.put<FwEndpoint>(`/fw-api/endpoints/${id}`, body),
  deleteEndpoint: (id: number) =>
    api.delete<null>(`/fw-api/endpoints/${id}`),

  listNodes: () => api.get<FwNode[]>("/fw-api/nodes"),
  listTestbeds: () => api.get<FwTestbed[]>("/fw-api/testbeds"),
  listTestbedHosts: (testbedId: number) => api.get<FwHost[]>(`/fw-api/testbeds/${testbedId}/hosts`),

  captureStreamUrl: (token: string, nodeId: number, module: string) =>
    `/api/v1/fw-api/capture/stream?token=${encodeURIComponent(token)}&node_id=${nodeId}&module=${encodeURIComponent(module)}`,
  generateStreamUrl: (token: string, module: string) =>
    `/api/v1/fw-api/generate/stream?token=${encodeURIComponent(token)}&module=${encodeURIComponent(module)}`,
  syncStreamUrl: (token: string) =>
    `/api/v1/fw-api/sync/stream?token=${encodeURIComponent(token)}`,
  systemPromptPreview: (token: string) =>
    api.get<{ prompt: string; kb_entry_count: number }>(
      `/fw-api/system-prompt-preview?token=${encodeURIComponent(token)}`
    ),
};

export function autoDebugStreamUrl(
  token: string,
  testFile: string,
  testbedId: number | null,
  maxAttempts = 3,
  tokenBudget = 60000,
  maxAiCalls = 15,
): string {
  const p = new URLSearchParams({
    token,
    test_file: testFile,
    max_attempts: String(maxAttempts),
    token_budget: String(tokenBudget),
    max_ai_calls: String(maxAiCalls),
  });
  if (testbedId !== null) p.set("testbed_id", String(testbedId));
  return `/api/v1/automation/debug/auto-debug/stream?${p.toString()}`;
}
