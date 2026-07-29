import { useState, useEffect, useCallback } from "react";
import { api } from "../api/client";

interface AppSettings { app_name: string; debug: boolean; max_workers: number; }
interface AiApiSettings {
  provider: string;
  model: string;
  api_key_masked: string;
  has_key: boolean;
  base_url: string;
}
interface GitlabSettings { url: string; token: string; default_group: string; }
interface RabbitmqSettings { url: string; queue_prefix: string; }
interface RedisSettings { url: string; }
interface WorkflowSettings { max_parallel: number; timeout_seconds: number; retry_count: number; }
interface Note { id: number; title?: string; content?: string; category?: string; created_at: string; }

const TABS = ["应用", "AI API", "GitLab", "RabbitMQ", "Redis", "工作流", "笔记", "系统日志"] as const;
type Tab = typeof TABS[number];

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-gray-800 border border-gray-700 rounded-xl p-5 mb-4">
      <h3 className="text-white text-sm font-semibold mb-4">{title}</h3>
      {children}
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-4 mb-3">
      <label className="text-gray-400 text-sm w-36 shrink-0">{label}</label>
      <div className="flex-1">{children}</div>
    </div>
  );
}

function Input({ value, onChange, type = "text", placeholder = "" }: {
  value: string; onChange: (v: string) => void; type?: string; placeholder?: string;
}) {
  return (
    <input
      type={type}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-blue-500"
    />
  );
}

export default function SettingsPage() {
  const [tab, setTab] = useState<Tab>("应用");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<string | null>(null);
  const [logs, setLogs] = useState<string[]>([]);

  const [aiKeyInput, setAiKeyInput] = useState("");
  const [aiShowKey, setAiShowKey] = useState(false);

  const [app, setApp] = useState<AppSettings>({ app_name: "SonicAutoX", debug: false, max_workers: 4 });
  const [ai, setAi] = useState<AiApiSettings>({
    provider: "zhipuai", model: "glm-4-flash", api_key_masked: "", has_key: false, base_url: "",
  });
  const [gitlab, setGitlab] = useState<GitlabSettings>({ url: "", token: "", default_group: "" });
  const [rabbitmq, setRabbitmq] = useState<RabbitmqSettings>({ url: "", queue_prefix: "sonicautox" });
  const [redis, setRedis] = useState<RedisSettings>({ url: "" });
  const [workflow, setWorkflow] = useState<WorkflowSettings>({ max_parallel: 4, timeout_seconds: 3600, retry_count: 3 });
  const [notes, setNotes] = useState<Note[]>([]);
  const [newNote, setNewNote] = useState({ title: "", content: "", category: "" });

  const load = useCallback(async () => {
    try {
      const [appData, aiData, gitlabData, rabbitmqData, redisData, workflowData] = await Promise.all([
        api.get<AppSettings>("/settings/app"),
        api.get<AiApiSettings>("/settings/ai-api"),
        api.get<GitlabSettings>("/settings/gitlab"),
        api.get<RabbitmqSettings>("/settings/rabbitmq"),
        api.get<RedisSettings>("/settings/redis"),
        api.get<WorkflowSettings>("/settings/workflow"),
      ]);
      setApp(appData);
      setAi(aiData as AiApiSettings);
      setGitlab(gitlabData);
      setRabbitmq(rabbitmqData);
      setRedis(redisData);
      setWorkflow(workflowData);
    } catch { /* ignore */ }
  }, []);

  const loadNotes = useCallback(async () => {
    try {
      const data = await api.get<Note[]>("/settings/notes");
      setNotes(data);
    } catch { setNotes([]); }
  }, []);

  const loadLogs = useCallback(async () => {
    try {
      const data = await api.get<{ logs: string[] }>("/settings/logs");
      setLogs(data.logs || []);
    } catch { setLogs([]); }
  }, []);

  useEffect(() => {
    load();
    loadNotes();
  }, [load, loadNotes]);

  useEffect(() => {
    if (tab === "系统日志") loadLogs();
  }, [tab, loadLogs]);

  const save = async (section: string, data: object) => {
    setSaving(true);
    setTestResult(null);
    try {
      await api.put(`/settings/${section}`, data);
      setTestResult("✓ 保存成功");
    } catch (e: unknown) {
      setTestResult(`✗ ${e instanceof Error ? e.message : "保存失败"}`);
    } finally { setSaving(false); }
  };

  const testConn = async (section: string) => {
    setTesting(true);
    setTestResult(null);
    try {
      const result = await api.post<{ ok: boolean; message?: string }>(`/settings/${section}/test`);
      setTestResult(result.ok ? `✓ ${result.message || "连接成功"}` : `✗ ${result.message || "连接失败"}`);
    } catch (e: unknown) {
      setTestResult(`✗ ${e instanceof Error ? e.message : "测试失败"}`);
    } finally { setTesting(false); }
  };

  const addNote = async () => {
    if (!newNote.content && !newNote.title) return;
    try {
      await api.post("/settings/notes", newNote);
      setNewNote({ title: "", content: "", category: "" });
      await loadNotes();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "失败"); }
  };

  const deleteNote = async (id: number) => {
    try {
      await api.delete(`/settings/notes/${id}`);
      await loadNotes();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "失败"); }
  };

  return (
    <div className="p-6 h-full flex flex-col">
      <div className="flex items-center justify-between mb-5">
        <h1 className="text-xl font-bold text-white">Settings</h1>
      </div>

      {/* Tab bar */}
      <div className="flex gap-1 mb-5 bg-gray-800/50 rounded-lg p-1 overflow-x-auto">
        {TABS.map((t) => (
          <button
            key={t}
            onClick={() => { setTab(t); setTestResult(null); }}
            className={`px-3 py-1.5 rounded text-sm font-medium whitespace-nowrap transition ${
              tab === t ? "bg-blue-600 text-white" : "text-gray-400 hover:text-white"
            }`}
          >{t}</button>
        ))}
      </div>

      {testResult && (
        <div className={`mb-3 px-3 py-2 rounded text-sm ${testResult.startsWith("✓") ? "bg-green-900/30 text-green-300" : "bg-red-900/30 text-red-300"}`}>
          {testResult}
        </div>
      )}

      <div className="flex-1 overflow-y-auto">
        {tab === "应用" && (
          <Section title="应用设置">
            <Field label="应用名称">
              <Input value={app.app_name} onChange={(v) => setApp((p) => ({ ...p, app_name: v }))} />
            </Field>
            <Field label="最大 Workers">
              <Input value={String(app.max_workers)} onChange={(v) => setApp((p) => ({ ...p, max_workers: parseInt(v) || 4 }))} type="number" />
            </Field>
            <Field label="Debug 模式">
              <input
                type="checkbox"
                checked={app.debug}
                onChange={(e) => setApp((p) => ({ ...p, debug: e.target.checked }))}
                className="w-4 h-4 rounded"
              />
            </Field>
            <button
              onClick={() => save("app", app)}
              disabled={saving}
              className="mt-2 text-sm bg-blue-600 text-white px-4 py-1.5 rounded hover:bg-blue-700 disabled:opacity-50 transition"
            >{saving ? "保存中..." : "保存"}</button>
          </Section>
        )}

        {tab === "AI API" && (
          <Section title="AI 模型配置">
            {/* Provider selector */}
            <Field label="AI 提供商">
              <div className="flex gap-3">
                {[
                  { value: "zhipuai", label: "ZhipuAI (GLM)" },
                  { value: "deepseek", label: "DeepSeek" },
                ].map((p) => (
                  <label key={p.value} className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="radio"
                      name="ai-provider"
                      value={p.value}
                      checked={ai.provider === p.value}
                      onChange={() => {
                        const defaultModel = p.value === "deepseek" ? "deepseek-chat" : "glm-4-flash";
                        setAi((prev) => ({ ...prev, provider: p.value, model: defaultModel }));
                      }}
                      className="accent-blue-500"
                    />
                    <span className="text-sm text-gray-300">{p.label}</span>
                  </label>
                ))}
              </div>
            </Field>

            {/* Model selector */}
            <Field label="模型">
              {ai.provider === "deepseek" ? (
                <select
                  value={ai.model}
                  onChange={(e) => setAi((p) => ({ ...p, model: e.target.value }))}
                  className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-1.5 text-sm focus:outline-none"
                >
                  <option value="deepseek-chat">deepseek-chat</option>
                  <option value="deepseek-reasoner">deepseek-reasoner</option>
                  <option value="deepseek-coder">deepseek-coder</option>
                </select>
              ) : (
                <select
                  value={ai.model}
                  onChange={(e) => setAi((p) => ({ ...p, model: e.target.value }))}
                  className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-1.5 text-sm focus:outline-none"
                >
                  <option value="glm-4-flash">glm-4-flash</option>
                  <option value="glm-4.6v-flash">glm-4.6v-flash</option>
                  <option value="glm-4-air">glm-4-air</option>
                  <option value="glm-4-plus">glm-4-plus</option>
                  <option value="glm-z1-flash">glm-z1-flash</option>
                </select>
              )}
            </Field>

            {/* API Key */}
            <Field label="API Key">
              <div className="flex gap-2">
                <input
                  type={aiShowKey ? "text" : "password"}
                  value={aiKeyInput}
                  onChange={(e) => setAiKeyInput(e.target.value)}
                  placeholder={ai.has_key ? `当前: ${ai.api_key_masked}（留空保持不变）` : "粘贴 API Key"}
                  className="flex-1 bg-gray-700 border border-gray-600 text-white rounded px-3 py-1.5 text-sm focus:outline-none focus:ring-1 focus:ring-blue-500"
                />
                <button
                  onClick={() => setAiShowKey((v) => !v)}
                  className="text-xs text-gray-400 hover:text-gray-200 px-2 border border-gray-600 rounded transition"
                >{aiShowKey ? "隐藏" : "显示"}</button>
              </div>
              {ai.has_key && (
                <div className="text-xs text-gray-500 mt-1">当前已保存: {ai.api_key_masked}</div>
              )}
            </Field>

            {/* Base URL (DeepSeek or custom) */}
            <Field label="Base URL">
              <Input
                value={ai.base_url}
                onChange={(v) => setAi((p) => ({ ...p, base_url: v }))}
                placeholder={ai.provider === "deepseek" ? "https://api.deepseek.com（可留空）" : "留空使用默认"}
              />
            </Field>

            <div className="flex gap-2 mt-3">
              <button
                onClick={async () => {
                  setSaving(true);
                  setTestResult(null);
                  try {
                    const body: Record<string, string> = {
                      provider: ai.provider,
                      model: ai.model,
                      base_url: ai.base_url,
                    };
                    if (aiKeyInput.trim()) body.api_key = aiKeyInput.trim();
                    await api.put("/settings/ai-api", body);
                    setTestResult("✓ 保存成功");
                    setAiKeyInput("");
                    const fresh = await api.get<AiApiSettings>("/settings/ai-api");
                    setAi(fresh as AiApiSettings);
                  } catch (e: unknown) {
                    setTestResult(`✗ ${e instanceof Error ? e.message : "保存失败"}`);
                  } finally { setSaving(false); }
                }}
                disabled={saving}
                className="text-sm bg-blue-600 text-white px-4 py-1.5 rounded hover:bg-blue-700 disabled:opacity-50 transition"
              >{saving ? "保存中..." : "保存"}</button>
              <button
                onClick={async () => {
                  setTesting(true);
                  setTestResult(null);
                  try {
                    const body: Record<string, string> = {
                      provider: ai.provider,
                      model: ai.model,
                      base_url: ai.base_url,
                    };
                    // Include unsaved key if user typed one; otherwise backend uses saved key
                    if (aiKeyInput.trim()) body.api_key = aiKeyInput.trim();
                    const r = await api.post<{ success: boolean; message: string }>("/settings/test-ai", body);
                    setTestResult(r.success ? `✓ ${r.message}` : `✗ ${r.message}`);
                  } catch (e: unknown) {
                    setTestResult(`✗ ${e instanceof Error ? e.message : "测试失败"}`);
                  } finally { setTesting(false); }
                }}
                disabled={testing}
                className="text-sm bg-gray-600 text-white px-4 py-1.5 rounded hover:bg-gray-500 disabled:opacity-50 transition"
              >{testing ? "测试中..." : "测试连接"}</button>
            </div>

            {/* Active provider indicator */}
            <div className="mt-4 pt-3 border-t border-gray-700">
              <div className="text-xs text-gray-500">
                当前配置: <span className="text-gray-300 font-medium">{ai.provider === "deepseek" ? "DeepSeek" : "ZhipuAI"}</span>
                &nbsp;/&nbsp;
                <span className="text-gray-300">{ai.model}</span>
                {ai.base_url && <span className="text-gray-500 ml-2">({ai.base_url})</span>}
              </div>
            </div>
          </Section>
        )}

        {tab === "GitLab" && (
          <Section title="GitLab 配置">
            <Field label="GitLab URL">
              <Input value={gitlab.url} onChange={(v) => setGitlab((p) => ({ ...p, url: v }))} placeholder="https://gitlab.example.com" />
            </Field>
            <Field label="Access Token">
              <Input value={gitlab.token} onChange={(v) => setGitlab((p) => ({ ...p, token: v }))} type="password" />
            </Field>
            <Field label="默认 Group">
              <Input value={gitlab.default_group} onChange={(v) => setGitlab((p) => ({ ...p, default_group: v }))} />
            </Field>
            <div className="flex gap-2 mt-2">
              <button
                onClick={() => save("gitlab", gitlab)}
                disabled={saving}
                className="text-sm bg-blue-600 text-white px-4 py-1.5 rounded hover:bg-blue-700 disabled:opacity-50 transition"
              >{saving ? "保存中..." : "保存"}</button>
              <button
                onClick={() => testConn("gitlab")}
                disabled={testing}
                className="text-sm bg-gray-600 text-white px-4 py-1.5 rounded hover:bg-gray-500 disabled:opacity-50 transition"
              >{testing ? "测试中..." : "测试连接"}</button>
            </div>
          </Section>
        )}

        {tab === "RabbitMQ" && (
          <Section title="RabbitMQ 配置">
            <Field label="AMQP URL">
              <Input value={rabbitmq.url} onChange={(v) => setRabbitmq((p) => ({ ...p, url: v }))} placeholder="amqp://user:pass@localhost:5672/" />
            </Field>
            <Field label="队列前缀">
              <Input value={rabbitmq.queue_prefix} onChange={(v) => setRabbitmq((p) => ({ ...p, queue_prefix: v }))} />
            </Field>
            <div className="flex gap-2 mt-2">
              <button
                onClick={() => save("rabbitmq", rabbitmq)}
                disabled={saving}
                className="text-sm bg-blue-600 text-white px-4 py-1.5 rounded hover:bg-blue-700 disabled:opacity-50 transition"
              >{saving ? "保存中..." : "保存"}</button>
              <button
                onClick={() => testConn("rabbitmq")}
                disabled={testing}
                className="text-sm bg-gray-600 text-white px-4 py-1.5 rounded hover:bg-gray-500 disabled:opacity-50 transition"
              >{testing ? "测试中..." : "测试连接"}</button>
            </div>
          </Section>
        )}

        {tab === "Redis" && (
          <Section title="Redis 配置">
            <Field label="Redis URL">
              <Input value={redis.url} onChange={(v) => setRedis((p) => ({ ...p, url: v }))} placeholder="redis://localhost:6379/0" />
            </Field>
            <div className="flex gap-2 mt-2">
              <button
                onClick={() => save("redis", redis)}
                disabled={saving}
                className="text-sm bg-blue-600 text-white px-4 py-1.5 rounded hover:bg-blue-700 disabled:opacity-50 transition"
              >{saving ? "保存中..." : "保存"}</button>
              <button
                onClick={() => testConn("redis")}
                disabled={testing}
                className="text-sm bg-gray-600 text-white px-4 py-1.5 rounded hover:bg-gray-500 disabled:opacity-50 transition"
              >{testing ? "测试中..." : "测试连接"}</button>
            </div>
          </Section>
        )}

        {tab === "工作流" && (
          <Section title="工作流配置">
            <Field label="最大并发数">
              <Input value={String(workflow.max_parallel)} onChange={(v) => setWorkflow((p) => ({ ...p, max_parallel: parseInt(v) || 4 }))} type="number" />
            </Field>
            <Field label="超时时间 (秒)">
              <Input value={String(workflow.timeout_seconds)} onChange={(v) => setWorkflow((p) => ({ ...p, timeout_seconds: parseInt(v) || 3600 }))} type="number" />
            </Field>
            <Field label="重试次数">
              <Input value={String(workflow.retry_count)} onChange={(v) => setWorkflow((p) => ({ ...p, retry_count: parseInt(v) || 3 }))} type="number" />
            </Field>
            <button
              onClick={() => save("workflow", workflow)}
              disabled={saving}
              className="mt-2 text-sm bg-blue-600 text-white px-4 py-1.5 rounded hover:bg-blue-700 disabled:opacity-50 transition"
            >{saving ? "保存中..." : "保存"}</button>
          </Section>
        )}

        {tab === "笔记" && (
          <div>
            <Section title="添加笔记">
              <Field label="标题">
                <Input value={newNote.title} onChange={(v) => setNewNote((p) => ({ ...p, title: v }))} placeholder="笔记标题（可选）" />
              </Field>
              <Field label="分类">
                <Input value={newNote.category} onChange={(v) => setNewNote((p) => ({ ...p, category: v }))} placeholder="e.g. todo, config, issue" />
              </Field>
              <Field label="内容">
                <textarea
                  value={newNote.content}
                  onChange={(e) => setNewNote((p) => ({ ...p, content: e.target.value }))}
                  rows={3}
                  placeholder="笔记内容..."
                  className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-2 text-sm focus:outline-none resize-none"
                />
              </Field>
              <button
                onClick={addNote}
                className="text-sm bg-blue-600 text-white px-4 py-1.5 rounded hover:bg-blue-700 transition"
              >添加笔记</button>
            </Section>

            <div className="space-y-2">
              {notes.length === 0 ? (
                <div className="text-gray-500 text-sm text-center py-6">暂无笔记</div>
              ) : notes.map((n) => (
                <div key={n.id} className="bg-gray-800 border border-gray-700 rounded-lg px-4 py-3">
                  <div className="flex items-start justify-between">
                    <div className="flex-1">
                      {n.title && <div className="text-white text-sm font-medium mb-1">{n.title}</div>}
                      {n.content && <div className="text-gray-300 text-sm whitespace-pre-wrap">{n.content}</div>}
                      <div className="flex items-center gap-2 mt-2 text-xs text-gray-500">
                        {n.category && <span className="bg-gray-700 px-1.5 py-0.5 rounded">{n.category}</span>}
                        <span>{new Date(n.created_at).toLocaleString()}</span>
                      </div>
                    </div>
                    <button
                      onClick={() => deleteNote(n.id)}
                      className="text-gray-500 hover:text-red-400 transition ml-2 text-sm"
                    >×</button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === "系统日志" && (
          <Section title="系统日志">
            <button
              onClick={loadLogs}
              className="text-xs text-blue-400 hover:text-blue-300 mb-3 transition"
            >↻ 刷新</button>
            <div className="bg-gray-900 rounded p-3 max-h-[500px] overflow-y-auto font-mono text-xs text-gray-300 space-y-0.5">
              {logs.length === 0 ? (
                <div className="text-gray-600">暂无日志</div>
              ) : logs.map((l, i) => (
                <div key={i} className="leading-relaxed">{l}</div>
              ))}
            </div>
          </Section>
        )}
      </div>
    </div>
  );
}
