import { useState, useEffect } from 'react';
import { testResultApi, TestResultDetail } from '../api/test_cases';

export default function TestResultsPage() {
  const [results, setResults] = useState<TestResultDetail[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadResults();
  }, [statusFilter]);

  const loadResults = async () => {
    setLoading(true);
    try {
      const passedParam = statusFilter === 'passed' ? true : statusFilter === 'failed' ? false : undefined;
      const data = await testResultApi.getDetails(passedParam);
      let filtered = data;
      if (statusFilter === 'skipped') filtered = data.filter(r => r.skipped);
      setResults(filtered);
    } finally {
      setLoading(false);
    }
  };

  const passedCount = results.filter(r => r.passed).length;
  const failedCount = results.filter(r => !r.passed && !r.skipped).length;
  const skippedCount = results.filter(r => r.skipped).length;

  const fmtTime = (s: string) => new Date(s).toLocaleString();

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-white mb-6">Test Results</h1>

      {/* stats cards — 参照 Automation 仪表盘 */}
      <div className="grid grid-cols-4 gap-3 mb-6">
        <div className="bg-gray-700/40 rounded-lg p-3 text-center">
          <p className="text-2xl font-bold text-blue-400">{results.length}</p>
          <p className="text-xs text-gray-400">总结果数</p>
        </div>
        <div className="bg-gray-700/40 rounded-lg p-3 text-center">
          <p className="text-2xl font-bold text-green-400">{passedCount}</p>
          <p className="text-xs text-gray-400">通过</p>
        </div>
        <div className="bg-gray-700/40 rounded-lg p-3 text-center">
          <p className="text-2xl font-bold text-red-400">{failedCount}</p>
          <p className="text-xs text-gray-400">失败</p>
        </div>
        <div className="bg-gray-700/40 rounded-lg p-3 text-center">
          <p className="text-2xl font-bold text-yellow-400">{skippedCount}</p>
          <p className="text-xs text-gray-400">跳过</p>
        </div>
      </div>

      {/* filter */}
      <div className="bg-gray-800 rounded-lg p-4 mb-6">
        <label className="block text-xs text-gray-400 mb-1">按状态筛选</label>
        <select
          value={statusFilter}
          onChange={e => setStatusFilter(e.target.value)}
          className="px-3 py-2 bg-gray-700 border border-gray-600 rounded text-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value="all">全部</option>
          <option value="passed">已通过</option>
          <option value="failed">已失败</option>
          <option value="skipped">已跳过</option>
        </select>
      </div>

      {/* table */}
      <div className="bg-gray-800 rounded-lg overflow-hidden">
        <table className="min-w-full">
          <thead className="bg-gray-700">
            <tr>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">结果</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">用例名称</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">模块</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">执行状态</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">失败原因</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">执行耗时</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">开始时间</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">结束时间</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-700">
            {results.map(r => (
              <tr key={r.id} className="hover:bg-gray-750">
                <td className="px-4 py-3">{r.passed ? '✅' : r.skipped ? '⏭️' : '❌'}</td>
                <td className="px-4 py-3 text-sm text-white">
                  {r.test_case?.title || `Case #${r.test_run?.test_case_id || '-'}`}
                </td>
                <td className="px-4 py-3">
                  {r.test_case ? (
                    <span className="px-2 py-0.5 text-xs rounded bg-blue-900/60 text-blue-300">{r.test_case.module}</span>
                  ) : '-'}
                </td>
                <td className="px-4 py-3">
                  <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${
                    r.passed ? 'bg-green-900/60 text-green-300' : r.skipped ? 'bg-yellow-900/60 text-yellow-300' : 'bg-red-900/60 text-red-300'
                  }`}>
                    {r.passed ? '通过' : r.skipped ? '跳过' : '失败'}
                  </span>
                </td>
                <td className="px-4 py-3 text-sm text-red-400 max-w-xs truncate">{r.failure_reason || '-'}</td>
                <td className="px-4 py-3 text-sm text-gray-400">
                  {r.test_run?.duration_seconds != null ? `${r.test_run.duration_seconds}s` : '-'}
                </td>
                <td className="px-4 py-3 text-sm text-gray-500">
                  {r.test_run?.started_at ? fmtTime(r.test_run.started_at) : '-'}
                </td>
                <td className="px-4 py-3 text-sm text-gray-500">
                  {r.test_run?.finished_at ? fmtTime(r.test_run.finished_at) : '-'}
                </td>
              </tr>
            ))}
            {results.length === 0 && !loading && (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-gray-500 text-sm">
                  暂无测试结果
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
