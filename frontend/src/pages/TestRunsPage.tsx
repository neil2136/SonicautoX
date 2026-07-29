import { useState, useEffect } from 'react';
import { testRunApi, TestRun, TestRunStats } from '../api/test_cases';

const STATUS_COLORS: Record<string, string> = {
  running: 'bg-blue-900/60 text-blue-300',
  queued: 'bg-yellow-900/60 text-yellow-300',
  success: 'bg-green-900/60 text-green-300',
  failed: 'bg-red-900/60 text-red-300',
  skipped: 'bg-gray-700 text-gray-400',
};

export default function TestRunsPage() {
  const [runs, setRuns] = useState<TestRun[]>([]);
  const [stats, setStats] = useState<TestRunStats | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadAll();
  }, [statusFilter]);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [runsData, statsData] = await Promise.all([
        testRunApi.getRuns(statusFilter !== 'all' ? statusFilter : undefined),
        testRunApi.getStats(),
      ]);
      setRuns(runsData);
      setStats(statsData);
    } finally {
      setLoading(false);
    }
  };

  const fmtTime = (s: string) => new Date(s).toLocaleString();
  const fmtDuration = (sec: number | null) => {
    if (!sec) return '-';
    if (sec < 60) return `${sec}s`;
    return `${Math.floor(sec / 60)}m ${sec % 60}s`;
  };

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-white mb-6">Test Runs</h1>

      {/* Stats cards */}
      {stats && (
        <div className="grid grid-cols-3 gap-3 mb-6">
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className="text-2xl font-bold text-white">{stats.total_executions}</p>
            <p className="text-xs text-gray-400">总执行次数</p>
          </div>
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className={`text-2xl font-bold ${stats.pass_rate >= 80 ? 'text-green-400' : stats.pass_rate >= 50 ? 'text-yellow-400' : 'text-red-400'}`}>
              {stats.pass_rate}%
            </p>
            <p className="text-xs text-gray-400">通过率</p>
          </div>
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className="text-2xl font-bold text-green-400">{stats.success_count}</p>
            <p className="text-xs text-gray-400">成功</p>
          </div>
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className="text-2xl font-bold text-red-400">{stats.failed_count}</p>
            <p className="text-xs text-gray-400">失败</p>
          </div>
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className="text-2xl font-bold text-yellow-400">{stats.skipped_count}</p>
            <p className="text-xs text-gray-400">跳过</p>
          </div>
          <div className="bg-gray-700/40 rounded-lg p-3 text-center">
            <p className="text-2xl font-bold text-blue-400">{stats.queued_count + stats.running_count}</p>
            <p className="text-xs text-gray-400">等待/执行中</p>
          </div>
        </div>
      )}

      {/* filter */}
      <div className="bg-gray-800 rounded-lg p-4 mb-6">
        <label className="block text-xs text-gray-400 mb-1">状态筛选</label>
        <select
          value={statusFilter}
          onChange={e => { setStatusFilter(e.target.value); }}
          className="px-3 py-2 bg-gray-700 border border-gray-600 rounded text-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="all">全部</option>
          <option value="queued">排队中</option>
          <option value="running">执行中</option>
          <option value="success">成功</option>
          <option value="failed">失败</option>
          <option value="skipped">已跳过</option>
        </select>
      </div>

      {/* table */}
      <div className="bg-gray-800 rounded-lg overflow-hidden">
        <table className="min-w-full">
          <thead className="bg-gray-700">
            <tr>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">ID</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">用例 ID</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">测试床</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">用户</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">状态</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">耗时</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">开始时间</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">结束时间</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">输出</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-700">
            {runs.map(run => (
              <tr key={run.id} className="hover:bg-gray-750">
                <td className="px-4 py-3 text-sm text-gray-400">{run.id}</td>
                <td className="px-4 py-3 text-sm text-white">{run.test_case_id ?? '-'}</td>
                <td className="px-4 py-3 text-sm text-gray-400">{run.testbed_id ?? '-'}</td>
                <td className="px-4 py-3 text-sm text-gray-400">{run.user_id ?? '-'}</td>
                <td className="px-4 py-3">
                  <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${STATUS_COLORS[run.status] || 'bg-gray-700 text-gray-300'}`}>
                    {run.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-400">{fmtDuration(run.duration_seconds)}</td>
                <td className="px-4 py-3 text-sm text-gray-500">{fmtTime(run.started_at)}</td>
                <td className="px-4 py-3 text-sm text-gray-500">{run.finished_at ? fmtTime(run.finished_at) : '-'}</td>
                <td className="px-4 py-3 text-sm text-gray-500 max-w-xs truncate">{run.error || run.output || '-'}</td>
              </tr>
            ))}
            {runs.length === 0 && !loading && (
              <tr>
                <td colSpan={9} className="px-4 py-8 text-center text-gray-500 text-sm">
                  暂无执行记录
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
