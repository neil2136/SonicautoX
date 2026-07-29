export interface Permissions {
  hosts: boolean;
  testbeds: boolean;
  nodes: boolean;
  automation: boolean;
  harbor: boolean;
  settings: boolean;
  test: boolean;
}

export interface User {
  id: number;
  username: string;
  email: string | null;
  is_active: boolean;
  is_superuser: boolean;
  permissions: Permissions | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  username: string;
  user_id: number;
  role: "admin" | "user";
  email: string | null;
  permissions: Permissions;
}

export interface NodeTemplate {
  id: number;
  name: string;
  node_type: string;
  description: string | null;
  schema_definition: Record<string, unknown> | null;
  template_data: Array<{ name: string; label: string; type: string; required?: boolean; default?: string }> | null;
  is_default: boolean;
  created_at: string;
}

export interface Node {
  id: number;
  name: string;
  node_type: string;
  template_id: number | null;
  ip_address: string | null;
  port: number | null;
  username: string | null;
  is_active: boolean;
  description: string | null;
  extra_data: Record<string, unknown> | null;
  created_at: string;
  updated_at: string | null;
  // Phase 3 fields
  platform: string[] | null;
  physical: boolean | null;
  interfaces: Array<{ name: string; ip?: string; description?: string }> | null;
  custom_fields: Record<string, unknown> | null;
  env_vars: Record<string, string> | null;
  model: string | null;
  serial_number: string | null;
  asset_tag: string | null;
  reservation_status: string | null;
  owner_id: number | null;
  reserved_by_id: number | null;
  reserved_until: string | null;
  reservation_notes: string | null;
  port_ip: string | null;
  ssh_username: string | null;
  location: string | null;
  firmware: string | null;
}

export interface NodeCreate {
  name: string;
  node_type: string;
  template_id?: number;
  ip_address?: string;
  port?: number;
  ssh_username?: string;
  ssh_password?: string;
  description?: string;
  location?: string;
  model?: string;
  serial_number?: string;
  asset_tag?: string;
  firmware?: string;
  physical?: boolean;
  platform?: string[];
  interfaces?: Array<{ name: string; ip?: string; description?: string }>;
  is_active?: boolean;
}

export interface VMHost {
  id: number;
  name: string;
  type: string | null;
  ip: string | null;
  lan_address: string | null;
  dmz_address: string | null;
  wlan_address: string | null;
  init_username: string | null;
  username: string | null;
  os: string | null;
  application: string | null;
  location: string | null;
  zone: string | null;
  max_containers: number;
  owner_id: number | null;
  env_vars: Record<string, string> | null;
  setup_status: string;
  ssh_status: string;
  last_ssh_check: string | null;
  description: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface VMHostCreate {
  name: string;
  type?: string;
  ip?: string;
  lan_address?: string;
  username?: string;
  password_encrypted?: string;
  init_username?: string;
  init_password?: string;
  os?: string;
  application?: string;
  location?: string;
  zone?: string;
  max_containers?: number;
  description?: string;
}

export interface TestbedContainer {
  id: number;
  testbed_id: number;
  name: string;
  image: string | null;
  config: Record<string, unknown> | null;
  env_vars: Record<string, string> | null;
}

export interface TestbedWebApp {
  id: number;
  testbed_id: number;
  name: string;
  url: string | null;
  description: string | null;
}

export interface NodeSummary {
  id: number;
  name: string;
  node_type: string;
  ip_address: string | null;
  serial_number: string | null;
  model: string | null;
}

export interface VMHostSummary {
  id: number;
  name: string;
  ip: string | null;
  lan_address: string | null;
  ssh_status: string;
}

export interface Testbed {
  id: number;
  name: string;
  description: string | null;
  status: string;
  testbed_type: string | null;
  visibility: string;
  owner_id: number | null;
  reserved_by_id: number | null;
  reserved_at: string | null;
  reserved_until: string | null;
  notes: string | null;
  env_vars: Record<string, string> | null;
  created_at: string;
  nodes: NodeSummary[];
  vm_hosts: VMHostSummary[];
  containers: TestbedContainer[];
  web_apps: TestbedWebApp[];
  member_count: number;
  host_count: number;
  container_count: number;
}

export interface TestbedCreate {
  name: string;
  description?: string;
  status?: string;
  testbed_type?: string;
  visibility?: string;
  owner_id?: number;
  notes?: string;
  env_vars?: Record<string, string>;
}

export interface Lookup {
  id: number;
  category: string;
  value: string;
  label: string | null;
  sort_order: number;
  is_active: boolean;
}

export interface DockerContainer {
  ID?: string;
  Names?: string;
  Image?: string;
  Command?: string;
  CreatedAt?: string;
  Status?: string;
  Ports?: string;
  State?: string;
  [key: string]: unknown;
}

export interface DockerImage {
  ID?: string;
  Repository?: string;
  Tag?: string;
  Size?: string;
  CreatedAt?: string;
  CreatedSince?: string;
  [key: string]: unknown;
}

export interface DockerNetwork {
  ID?: string;
  Name?: string;
  Driver?: string;
  Scope?: string;
  [key: string]: unknown;
}

export interface ContainerSyntax {
  id: number;
  name: string;
  syntax: string | null;
  created_by: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface HarborConfig {
  harbor_url: string;
  harbor_username: string;
  harbor_password: string;
}

export interface HarborRepository {
  name: string;
  project: string | null;
  pull_count: number | null;
  artifact_count: number | null;
  update_time: string | null;
  description: string | null;
}

export interface HarborImageSearchResult {
  repositories: HarborRepository[];
  total: number;
  page: number;
  page_size: number;
}

export interface HarborRegistry {
  id: number;
  name: string;
  url: string;
  username: string | null;
  is_default: boolean;
  is_active: boolean;
  created_at: string;
}

export interface AutomationScript {
  id: number;
  name: string;
  description: string | null;
  content: string;
  script_type: string;
  created_at: string;
}

export interface EnvVarTemplateVariable {
  key: string;
  value: string;
  description?: string;
}

export interface EnvVarTemplate {
  id: number;
  name: string;
  description: string | null;
  variables: EnvVarTemplateVariable[] | null;
  is_default: boolean;
  created_at: string;
}

export interface HostEnvVarsFull {
  host_id: number;
  host_name: string;
  host_env_vars: Record<string, string>;
  container_envs: Array<{
    name: string;
    env_vars: Array<{ key: string; value: string }>;
  }>;
}

export interface AutomationTask {
  id: number;
  name: string;
  script_id: number | null;
  target_nodes: number[] | null;
  status: "pending" | "running" | "success" | "failed";
  result: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}
