import { api } from './client';

export interface TestCase {
  id: number;
  module: string;
  test_file: string;
  test_function: string;
  title: string;
  description: string | null;
  markers: string[] | null;
  file_path: string | null;
  line_number: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string | null;
}

export interface TestRun {
  id: number;
  test_case_id: number | null;
  user_id: number | null;
  testbed_id: number | null;
  worker_id: string | null;
  status: 'running' | 'success' | 'failed' | 'skipped' | 'queued';
  started_at: string;
  finished_at: string | null;
  duration_seconds: number | null;
  output: string | null;
  error: string | null;
  retry_count: number;
  created_at: string;
}

export interface TestResult {
  id: number;
  test_run_id: number;
  passed: boolean;
  skipped: boolean;
  failure_reason: string | null;
  assertion_errors: string[] | null;
  logs: string | null;
  metrics: Record<string, unknown> | null;
  created_at: string;
}

export const testCaseApi = {
  getCases: (module?: string) => {
    const qs = module ? `?module=${encodeURIComponent(module)}` : '';
    return api.get<TestCase[]>(`/test-cases${qs}`);
  },
  syncCases: () =>
    api.post<{ success: boolean; count: number; error?: string }>('/test-cases/sync'),
};

export interface TestRunStats {
  total_executions: number;
  success_count: number;
  failed_count: number;
  skipped_count: number;
  queued_count: number;
  running_count: number;
  pass_rate: number;
}

export interface TestResultDetail extends TestResult {
  test_run: TestRun | null;
  test_case: TestCase | null;
}

export const testRunApi = {
  getRuns: (status?: string, testbedId?: number) => {
    const params = new URLSearchParams();
    if (status) params.set('status', status);
    if (testbedId) params.set('testbed_id', String(testbedId));
    const qs = params.toString();
    return api.get<TestRun[]>(`/test-runs${qs ? `?${qs}` : ''}`);
  },
  runTests: (testCaseIds: number[], testbedId: number) =>
    api.post<{ success: boolean; results: { id?: number; test_case_id: number; status: string }[] }>(
      '/test-runs/run',
      { test_case_ids: testCaseIds, testbed_id: testbedId }
    ),
  getStats: () => api.get<TestRunStats>('/test-runs/stats'),
};

export const testResultApi = {
  getResults: () => api.get<TestResult[]>('/test-results'),
  getDetails: (passed?: boolean) => {
    const qs = passed !== undefined ? `?passed=${passed}` : '';
    return api.get<TestResultDetail[]>(`/test-results/detail${qs}`);
  },
};
