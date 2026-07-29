import { useState, useEffect, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { testbedsApi, nodesApi, vmHostsApi } from "../api/client";
import type { Testbed, Node, VMHost } from "../types";

const STATUS_BADGE: Record<string, string> = {
  available: "bg-green-700/50 text-green-200",
  reserved: "bg-yellow-700/50 text-yellow-200",
  "in-use": "bg-blue-700/50 text-blue-200",
};

type DetailTab = "nodes" | "hosts" | "containers" | "credentials";

export default function TestbedDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const tbId = Number(id);

  const [testbed, setTestbed] = useState<Testbed | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<DetailTab>("nodes");
  const [busy, setBusy] = useState(false);

  // For adding node/host
  const [allNodes, setAllNodes] = useState<Node[]>([]);
  const [allHosts, setAllHosts] = useState<VMHost[]>([]);
  const [selectedNode, setSelectedNode] = useState<number | "">("");
  const [selectedHost, setSelectedHost] = useState<number | "">("");

  // Add container
  const [newContainerName, setNewContainerName] = useState("");
  const [newContainerImage, setNewContainerImage] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [tb, nodes, hosts] = await Promise.all([
        testbedsApi.get(tbId),
        nodesApi.list(),
        vmHostsApi.list(),
      ]);
      setTestbed(tb);
      setAllNodes(nodes);
      setAllHosts(hosts);
    } finally {
      setLoading(false);
    }
  }, [tbId]);

  useEffect(() => { load(); }, [load]);

  const handleReserve = async () => {
    if (!testbed) return;
    setBusy(true);
    try {
      if (testbed.status === "available") await testbedsApi.reserve(tbId);
      else await testbedsApi.release(tbId);
      await load();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "操作失败"); }
    finally { setBusy(false); }
  };

  const handleAddNode = async () => {
    if (!selectedNode) return;
    setBusy(true);
    try { await testbedsApi.addNode(tbId, Number(selectedNode)); setSelectedNode(""); await load(); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "添加失败"); }
    finally { setBusy(false); }
  };

  const handleRemoveNode = async (nodeId: number) => {
    setBusy(true);
    try { await testbedsApi.removeNode(tbId, nodeId); await load(); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "移除失败"); }
    finally { setBusy(false); }
  };

  const handleAddHost = async () => {
    if (!selectedHost) return;
    setBusy(true);
    try { await testbedsApi.addVMHost(tbId, Number(selectedHost)); setSelectedHost(""); await load(); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "添加失败"); }
    finally { setBusy(false); }
  };

  const handleRemoveHost = async (hostId: number) => {
    setBusy(true);
    try { await testbedsApi.removeVMHost(tbId, hostId); await load(); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "移除失败"); }
    finally { setBusy(false); }
  };

  const handleAddContainer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContainerName.trim()) return;
    setBusy(true);
    try {
      await testbedsApi.addContainer(tbId, { name: newContainerName, image: newContainerImage || undefined });
      setNewContainerName(""); setNewContainerImage("");
      await load();
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "添加失败"); }
    finally { setBusy(false); }
  };

  const handleRemoveContainer = async (cid: number) => {
    setBusy(true);
    try { await testbedsApi.removeContainer(tbId, cid); await load(); }
    catch (e: unknown) { alert(e instanceof Error ? e.message : "移除失败"); }
    finally { setBusy(false); }
  };

  if (loading) return <div className="p-6 text-gray-500 text-sm">加载中...</div>;
  if (!testbed) return <div className="p-6 text-red-400 text-sm">测试床不存在</div>;

  const assignedNodeIds = new Set(testbed.nodes.map((n) => n.id));
  const assignedHostIds = new Set(testbed.vm_hosts.map((h) => h.id));
  const availableNodes = allNodes.filter((n) => !assignedNodeIds.has(n.id));
  const availableHosts = allHosts.filter((h) => !assignedHostIds.has(h.id));

  // Firewall credentials form state
  const fwEnv = testbed.env_vars ?? {};
  const [fwIp, setFwIp] = useState(fwEnv["TESTBED_FIREWALL_IP"] ?? "");
  const [fwUser, setFwUser] = useState(fwEnv["TESTBED_FIREWALL_USER"] ?? "admin");
  const [fwPwd, setFwPwd] = useState(fwEnv["TESTBED_FIREWALL_PASSWORD"] ?? "");
  const [fwSaving, setFwSaving] = useState(false);

  const handleSaveCredentials = async () => {
    setFwSaving(true);
    try {
      const merged = { ...(testbed.env_vars ?? {}), TESTBED_FIREWALL_IP: fwIp, TESTBED_FIREWALL_USER: fwUser, TESTBED_FIREWALL_PASSWORD: fwPwd };
      await testbedsApi.update(tbId, { env_vars: merged });
      await load();
      alert("凭据已保存");
    } catch (e: unknown) { alert(e instanceof Error ? e.message : "保存失败"); }
    finally { setFwSaving(false); }
  };

  const tabs: { key: DetailTab; label: string; count?: number }[] = [
    { key: "nodes", label: "Devices", count: testbed.member_count },
    { key: "hosts", label: "Hosts", count: testbed.host_count },
    { key: "containers", label: "Containers", count: testbed.container_count },
    { key: "credentials", label: "🔑 Firewall Creds" },
  ];

  return (
    <div className="p-6">
      {/* Back + Header */}
      <button onClick={() => navigate("/testbeds")} className="text-xs text-gray-500 hover:text-gray-300 mb-4 transition">
        ← 返回测试床列表
      </button>

      <div className="flex items-start justify-between mb-5">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-bold text-white">{testbed.name}</h1>
            <span className={`text-xs px-2 py-0.5 rounded font-medium ${STATUS_BADGE[testbed.status] ?? "bg-gray-700 text-gray-300"}`}>
              {testbed.status}
            </span>
            <span className="text-xs text-gray-500 bg-gray-800 px-2 py-0.5 rounded">
              {testbed.testbed_type ?? "—"}
            </span>
          </div>
          {testbed.description && (
            <p className="text-gray-400 text-sm mt-1">{testbed.description}</p>
          )}
        </div>
        <button
          onClick={handleReserve}
          disabled={busy}
          className={`text-sm px-4 py-1.5 rounded transition disabled:opacity-50 ${
            testbed.status === "available"
              ? "bg-yellow-600 hover:bg-yellow-700 text-white"
              : "bg-gray-600 hover:bg-gray-500 text-white"
          }`}
        >
          {testbed.status === "available" ? "预约" : "释放"}
        </button>
      </div>

      {/* Info row */}
      <div className="grid grid-cols-4 gap-3 mb-5">
        {[
          { label: "可见性", value: testbed.visibility === "private" ? "私有" : "公开" },
          { label: "Devices", value: testbed.member_count },
          { label: "Hosts", value: testbed.host_count },
          { label: "Containers", value: testbed.container_count },
        ].map((item) => (
          <div key={item.label} className="bg-gray-800 rounded-lg p-3">
            <p className="text-gray-400 text-xs">{item.label}</p>
            <p className="text-white font-semibold mt-0.5">{item.value}</p>
          </div>
        ))}
      </div>

      {/* Tabs */}
      <div className="flex gap-1 mb-4 border-b border-gray-700">
        {tabs.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className={`px-4 py-2 text-sm font-medium transition border-b-2 -mb-px ${
              activeTab === tab.key
                ? "border-blue-500 text-white"
                : "border-transparent text-gray-400 hover:text-gray-200"
            }`}
          >
            {tab.label}
            {tab.count !== undefined && (
              <span className="ml-1.5 text-xs bg-gray-700 px-1.5 py-0.5 rounded-full">{tab.count}</span>
            )}
          </button>
        ))}
      </div>

      {/* Tab content */}
      <div className="bg-gray-800 rounded-lg p-4">
        {/* Nodes tab */}
        {activeTab === "nodes" && (
          <div>
            {/* Add node */}
            <div className="flex gap-2 mb-4">
              <select
                value={selectedNode}
                onChange={(e) => setSelectedNode(e.target.value ? Number(e.target.value) : "")}
                className="flex-1 bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
              >
                <option value="">— 选择设备添加 —</option>
                {availableNodes.map((n) => (
                  <option key={n.id} value={n.id}>{n.name} ({n.node_type})</option>
                ))}
              </select>
              <button
                onClick={handleAddNode}
                disabled={!selectedNode || busy}
                className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-1.5 rounded transition disabled:opacity-40"
              >添加</button>
            </div>
            {testbed.nodes.length === 0 ? (
              <p className="text-gray-500 text-sm text-center py-4">暂无关联设备</p>
            ) : (
              <div className="space-y-2">
                {testbed.nodes.map((n) => (
                  <div key={n.id} className="flex items-center justify-between bg-gray-700/50 rounded px-3 py-2">
                    <div>
                      <span className="text-white text-sm font-medium">{n.name}</span>
                      <span className="ml-2 text-xs text-gray-400">{n.node_type}</span>
                      {n.ip_address && <span className="ml-2 text-xs text-gray-500 font-mono">{n.ip_address}</span>}
                    </div>
                    <button onClick={() => handleRemoveNode(n.id)} disabled={busy}
                      className="text-xs text-red-500 hover:text-red-400 transition disabled:opacity-40">移除</button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Hosts tab */}
        {activeTab === "hosts" && (
          <div>
            <div className="flex gap-2 mb-4">
              <select
                value={selectedHost}
                onChange={(e) => setSelectedHost(e.target.value ? Number(e.target.value) : "")}
                className="flex-1 bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
              >
                <option value="">— 选择主机添加 —</option>
                {availableHosts.map((h) => (
                  <option key={h.id} value={h.id}>{h.name} ({h.ip ?? "no-ip"})</option>
                ))}
              </select>
              <button
                onClick={handleAddHost}
                disabled={!selectedHost || busy}
                className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-1.5 rounded transition disabled:opacity-40"
              >添加</button>
            </div>
            {testbed.vm_hosts.length === 0 ? (
              <p className="text-gray-500 text-sm text-center py-4">暂无关联主机</p>
            ) : (
              <div className="space-y-2">
                {testbed.vm_hosts.map((h) => (
                  <div key={h.id} className="flex items-center justify-between bg-gray-700/50 rounded px-3 py-2">
                    <div>
                      <span className="text-white text-sm font-medium">{h.name}</span>
                      {h.ip && <span className="ml-2 text-xs text-gray-500 font-mono">{h.ip}</span>}
                      <span className={`ml-2 text-xs ${h.ssh_status === "online" ? "text-green-400" : "text-gray-500"}`}>
                        ● {h.ssh_status}
                      </span>
                    </div>
                    <button onClick={() => handleRemoveHost(h.id)} disabled={busy}
                      className="text-xs text-red-500 hover:text-red-400 transition disabled:opacity-40">移除</button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Containers tab */}
        {activeTab === "containers" && (
          <div>
            <form onSubmit={handleAddContainer} className="flex gap-2 mb-4">
              <input
                value={newContainerName}
                onChange={(e) => setNewContainerName(e.target.value)}
                placeholder="容器名称"
                className="flex-1 bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
              <input
                value={newContainerImage}
                onChange={(e) => setNewContainerImage(e.target.value)}
                placeholder="镜像（可选）"
                className="flex-1 bg-gray-700 text-white text-sm rounded px-2.5 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
              <button type="submit" disabled={!newContainerName.trim() || busy}
                className="bg-blue-600 hover:bg-blue-700 text-white text-sm px-4 py-1.5 rounded transition disabled:opacity-40">
                添加
              </button>
            </form>
            {testbed.containers.length === 0 ? (
              <p className="text-gray-500 text-sm text-center py-4">暂无容器配置</p>
            ) : (
              <div className="space-y-2">
                {testbed.containers.map((c) => (
                  <div key={c.id} className="flex items-center justify-between bg-gray-700/50 rounded px-3 py-2">
                    <div>
                      <span className="text-white text-sm font-medium">{c.name}</span>
                      {c.image && <span className="ml-2 text-xs text-gray-400 font-mono">{c.image}</span>}
                    </div>
                    <button onClick={() => handleRemoveContainer(c.id)} disabled={busy}
                      className="text-xs text-red-500 hover:text-red-400 transition disabled:opacity-40">移除</button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
        {/* Firewall Credentials tab */}
        {activeTab === "credentials" && (
          <div className="space-y-4 max-w-md">
            <p className="text-gray-400 text-sm">配置防火墙凭据（注入到 pytest 进程环境变量）</p>
            <div>
              <label className="text-xs text-gray-400 mb-1 block">TESTBED_FIREWALL_IP</label>
              <input
                value={fwIp}
                onChange={(e) => setFwIp(e.target.value)}
                placeholder="192.168.168.168"
                className="w-full bg-gray-700 border border-gray-600 text-white text-sm rounded px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
            <div>
              <label className="text-xs text-gray-400 mb-1 block">TESTBED_FIREWALL_USER</label>
              <input
                value={fwUser}
                onChange={(e) => setFwUser(e.target.value)}
                placeholder="admin"
                className="w-full bg-gray-700 border border-gray-600 text-white text-sm rounded px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
            <div>
              <label className="text-xs text-gray-400 mb-1 block">TESTBED_FIREWALL_PASSWORD</label>
              <input
                type="password"
                value={fwPwd}
                onChange={(e) => setFwPwd(e.target.value)}
                placeholder="password"
                className="w-full bg-gray-700 border border-gray-600 text-white text-sm rounded px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-blue-500"
              />
            </div>
            <button
              onClick={handleSaveCredentials}
              disabled={fwSaving}
              className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm px-4 py-1.5 rounded transition"
            >
              {fwSaving ? "保存中..." : "保存凭据"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
