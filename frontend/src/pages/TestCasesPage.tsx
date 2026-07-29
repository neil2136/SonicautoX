import { useState, useEffect } from 'react';
import { testCaseApi, TestCase } from '../api/test_cases';

export default function TestCasesPage() {
  const [cases, setCases] = useState<TestCase[]>([]);
  const [filteredCases, setFilteredCases] = useState<TestCase[]>([]);
  const [modules, setModules] = useState<string[]>([]);
  const [selectedModule, setSelectedModule] = useState<string>('all');
  const [searchTerm, setSearchTerm] = useState('');
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    loadCases();
  }, []);

  useEffect(() => {
    let filtered = cases;
    if (selectedModule !== 'all') {
      filtered = filtered.filter(c => c.module === selectedModule);
    }
    if (searchTerm) {
      const term = searchTerm.toLowerCase();
      filtered = filtered.filter(
        c =>
          c.title.toLowerCase().includes(term) ||
          c.test_function.toLowerCase().includes(term) ||
          c.test_file.toLowerCase().includes(term)
      );
    }
    setFilteredCases(filtered);
  }, [cases, selectedModule, searchTerm]);

  const loadCases = async () => {
    try {
      const data = await testCaseApi.getCases();
      setCases(data);
      const uniqueModules = Array.from(new Set(data.map(c => c.module)));
      setModules(['all', ...uniqueModules]);
    } catch (err) {
      console.error('Failed to load test cases:', err);
    }
  };

  const handleSync = async () => {
    setSyncing(true);
    try {
      await testCaseApi.syncCases();
      await loadCases();
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="p-6">
      <div className="flex justify-between items-center mb-6">
        <div>
          <h1 className="text-2xl font-bold text-white">Test Cases</h1>
          <p className="text-gray-400 mt-1">管理所有 pytest 测试用例</p>
        </div>
        <button
          onClick={handleSync}
          disabled={syncing}
          className="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50 text-sm"
        >
          {syncing ? 'Syncing...' : 'Sync from Pytest'}
        </button>
      </div>

      {/* filter bar */}
      <div className="bg-gray-800 rounded-lg p-4 mb-6 flex gap-4">
        <div className="flex-1">
          <label className="block text-xs text-gray-400 mb-1">Search</label>
          <input
            type="text"
            placeholder="Search by title, function, or file..."
            value={searchTerm}
            onChange={e => setSearchTerm(e.target.value)}
            className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded text-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <div>
          <label className="block text-xs text-gray-400 mb-1">Module</label>
          <select
            value={selectedModule}
            onChange={e => setSelectedModule(e.target.value)}
            className="px-3 py-2 bg-gray-700 border border-gray-600 rounded text-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {modules.map(m => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>
        </div>
      </div>

      {/* stats cards */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        <div className="bg-gray-800 rounded-lg p-4">
          <div className="text-2xl font-bold text-blue-400">{cases.length}</div>
          <div className="text-xs text-gray-400">Total Cases</div>
        </div>
        <div className="bg-gray-800 rounded-lg p-4">
          <div className="text-2xl font-bold text-green-400">{cases.filter(c => c.is_active).length}</div>
          <div className="text-xs text-gray-400">Active</div>
        </div>
        <div className="bg-gray-800 rounded-lg p-4">
          <div className="text-2xl font-bold text-gray-400">{cases.filter(c => !c.is_active).length}</div>
          <div className="text-xs text-gray-400">Inactive</div>
        </div>
        <div className="bg-gray-800 rounded-lg p-4">
          <div className="text-2xl font-bold text-purple-400">{modules.length - 1}</div>
          <div className="text-xs text-gray-400">Modules</div>
        </div>
      </div>

      {/* table */}
      <div className="bg-gray-800 rounded-lg overflow-hidden">
        <table className="min-w-full">
          <thead className="bg-gray-700">
            <tr>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">Title</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">Module</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">Function</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">File</th>
              <th className="px-4 py-3 text-left text-xs font-medium text-gray-400 uppercase">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-700">
            {filteredCases.map(c => (
              <tr key={c.id} className="hover:bg-gray-750">
                <td className="px-4 py-3 text-sm text-white">{c.title}</td>
                <td className="px-4 py-3">
                  <span className="px-2 py-0.5 text-xs rounded bg-blue-900 text-blue-300">{c.module}</span>
                </td>
                <td className="px-4 py-3 text-sm text-gray-400">{c.test_function}</td>
                <td className="px-4 py-3 text-sm text-gray-500">{c.test_file}</td>
                <td className="px-4 py-3">
                  <span className={`text-xs px-2 py-0.5 rounded ${c.is_active ? 'bg-green-900 text-green-300' : 'bg-gray-700 text-gray-500'}`}>
                    {c.is_active ? 'Active' : 'Inactive'}
                  </span>
                </td>
              </tr>
            ))}
            {filteredCases.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-8 text-center text-gray-500 text-sm">
                  No test cases found. Click "Sync from Pytest" to scan tests.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
