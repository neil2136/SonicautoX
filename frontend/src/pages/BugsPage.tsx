import { useState, useEffect, useCallback } from "react";
import { api } from "../api/client";
import type { SuiteIssue } from "../api/automation";

const STATUS_TABS = ["open", "dismissed", "resolved"] as const;
type StatusTab = typeof STATUS_TABS[number];

function statusBadge(s: string) {
  const map: Record<string, string> = {
    open: "bg-red-800/50 text-red-300 border border-red-700",
    dismissed: "bg-gray-700 text-gray-400",
    resolved: "bg-green-800/50 text-green-300 border border-green-700",
  };
  return <span className={`text-xs px-1.5 py-0.5 rounded ${map[s] ?? "bg-gray-700 text-gray-400"}`}>{s}</span>;
}

function severityDot(sev: string) {
  const map: Record<string, string> = {
    critical: "bg-red-500", high: "bg-orange-500", medium: "bg-yellow-500", low: "bg-blue-500",
  };
  return <span className={`inline-block w-2 h-2 rounded-full ${map[sev] ?? "bg-gray-500"}`} title={sev} />;
}

function timeAgo(iso: string) {
  const s = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export default function BugsPage() {
  const [tab, setTab] = useState<StatusTab>("open");
  const [issues, setIssues] = useState<SuiteIssue[]>([]);
  const [loading, setLoading] = useState(true);
  const [suiteFilter, setSuiteFilter] = useState("All Suites");
  const [selected, setSelected] = useState<SuiteIssue | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get<SuiteIssue[]>(`/automation/suite-issues?status=${tab}`);
      setIssues(data);
    } catch { setIssues([]); }
    finally { setLoading(false); }
  }, [tab]);

  useEffect(() => { load(); }, [load]);

  const handleAction = async (id: number, action: "dismiss" | "resolve") => {
    try {
      await api.post(`/automation/suite-issues/${id}/${action}`);
      await load();
      if (selected?.id === id) setSelected(null);
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "操作失败"); }
  };

  const handleDelete = async (id: number) => {
    if (!confirm("删除此 Bug？")) return;
    try {
      await api.delete(`/automation/suite-issues/${id}`);
      await load();
      if (selected?.id === id) setSelected(null);
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "删除失败"); }
  };

  const counts: Record<StatusTab, number> = { open: 0, dismissed: 0, resolved: 0 };
  // We only have the current tab's count; show total for current tab
  counts[tab] = issues.length;

  return (
    <div className="p-6 h-full flex flex-col">
      {/* Header */}
      <div className="flex items-center justify-between mb-5">
        <h1 className="text-xl font-bold text-white">Bugs</h1>
        <div className="flex items-center gap-3">
          {/* Status dropdown */}
          <select
            value={tab}
            onChange={(e) => setTab(e.target.value as StatusTab)}
            className="bg-white border border-gray-300 text-gray-800 text-sm rounded px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
          >
            {STATUS_TABS.map((t) => (
              <option key={t} value={t}>
                {t.charAt(0).toUpperCase() + t.slice(1)}
              </option>
            ))}
          </select>
          {/* Suite filter dropdown */}
          <select
            value={suiteFilter}
            onChange={(e) => setSuiteFilter(e.target.value)}
            className="bg-white border border-gray-300 text-gray-800 text-sm rounded px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
          >
            <option>All Suites</option>
          </select>
        </div>
      </div>

      {/* Content */}
      {loading ? (
        <div className="flex-1 flex items-center justify-center text-gray-500">加载中...</div>
      ) : issues.length === 0 ? (
        <div className="flex-1 flex items-center justify-center">
          <p className="text-gray-500 text-sm">
            No {tab} issues found.
          </p>
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto">
          <div className="bg-white rounded-lg border border-gray-200 divide-y divide-gray-100">
            {issues.map((issue) => (
              <div
                key={issue.id}
                onClick={() => setSelected(issue === selected ? null : issue)}
                className={`px-4 py-3 cursor-pointer hover:bg-gray-50 transition ${selected?.id === issue.id ? "bg-blue-50" : ""}`}
              >
                <div className="flex items-start gap-3">
                  <div className="mt-1">{severityDot(issue.severity)}</div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-gray-900 text-sm font-medium truncate">{issue.title}</span>
                      {statusBadge(issue.status)}
                    </div>
                    {issue.description && (
                      <p className="text-gray-500 text-xs mt-0.5 truncate">{issue.description}</p>
                    )}
                    <div className="flex items-center gap-3 mt-1 text-xs text-gray-400">
                      <span>#{issue.id}</span>
                      <span>{issue.severity}</span>
                      <span>{timeAgo(issue.created_at)}</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {issue.status === "open" && (
                      <>
                        <button
                          onClick={(e) => { e.stopPropagation(); handleAction(issue.id, "dismiss"); }}
                          className="text-xs text-gray-500 hover:text-gray-700 bg-gray-100 hover:bg-gray-200 px-2 py-1 rounded transition"
                        >Dismiss</button>
                        <button
                          onClick={(e) => { e.stopPropagation(); handleAction(issue.id, "resolve"); }}
                          className="text-xs text-green-600 hover:text-green-700 bg-green-50 hover:bg-green-100 px-2 py-1 rounded transition"
                        >Resolve</button>
                      </>
                    )}
                    <button
                      onClick={(e) => { e.stopPropagation(); handleDelete(issue.id); }}
                      className="text-xs text-red-500 hover:text-red-700 px-1 transition"
                    >×</button>
                  </div>
                </div>

                {/* Expanded detail */}
                {selected?.id === issue.id && (
                  <div className="mt-3 pl-5 border-t border-gray-100 pt-3">
                    <div className="grid grid-cols-2 gap-2 text-xs text-gray-600 mb-2">
                      <div><span className="text-gray-400">Severity: </span>{issue.severity}</div>
                      <div><span className="text-gray-400">Status: </span>{issue.status}</div>
                      {issue.execution_id && <div><span className="text-gray-400">Execution: </span>#{issue.execution_id}</div>}
                      {issue.conversation_id && <div><span className="text-gray-400">Conversation: </span>#{issue.conversation_id}</div>}
                    </div>
                    {issue.description && (
                      <p className="text-sm text-gray-700">{issue.description}</p>
                    )}
                    <div className="flex gap-2 mt-3">
                      {issue.status === "open" && (
                        <button
                          onClick={() => handleAction(issue.id, "resolve")}
                          className="text-xs bg-green-600 text-white px-3 py-1 rounded hover:bg-green-700 transition"
                        >Mark Resolved</button>
                      )}
                      <button
                        onClick={() => handleDelete(issue.id)}
                        className="text-xs bg-red-50 text-red-600 px-3 py-1 rounded hover:bg-red-100 transition"
                      >Delete</button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
