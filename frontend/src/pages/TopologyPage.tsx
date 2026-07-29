import { useState, useEffect, useCallback, useRef } from "react";
import { api } from "../api/client";

// ─── Types ────────────────────────────────────────────────────────────────────

interface VMHost {
  id: number;
  name: string;
  ip: string;
  lan_address?: string;
  ssh_status?: string;
}

interface TestbedNode {
  id: number;
  name: string;
  node_type: string;
  ip_address?: string;
  model?: string;
}

interface TestbedContainer {
  id: number;
  name: string;
  image?: string;
  status?: string;
  container_id?: string;
}

interface Testbed {
  id: number;
  name: string;
  description?: string;
  status: string;
  testbed_type?: string;
  nodes: TestbedNode[];
  vm_hosts: VMHost[];
  containers: TestbedContainer[];
}

// ─── Diagram types ────────────────────────────────────────────────────────────

type NodeKind = "vmhost" | "container" | "firewall" | "router" | "switch" | "server";

interface DiagramNode {
  key: string;
  label: string;
  sublabel: string;
  kind: NodeKind;
  x: number;
  y: number;
}

interface DiagramEdge {
  from: string;
  to: string;
  active: boolean;
}

// ─── Colors / styles ──────────────────────────────────────────────────────────

const KIND_COLORS: Record<NodeKind, { fill: string; stroke: string }> = {
  vmhost:    { fill: "#6d28d9", stroke: "#7c3aed" },
  container: { fill: "#0e7490", stroke: "#0891b2" },
  firewall:  { fill: "#b45309", stroke: "#d97706" },
  router:    { fill: "#b45309", stroke: "#d97706" },
  switch:    { fill: "#1d4ed8", stroke: "#2563eb" },
  server:    { fill: "#065f46", stroke: "#059669" },
};

const KIND_LABEL: Record<NodeKind, string> = {
  vmhost: "Vmhost",
  container: "Container",
  firewall: "Firewall",
  router: "Router",
  switch: "Switch",
  server: "Server",
};

const BOX_W = 200;
const BOX_H = 56;
const BOX_RX = 8;

function statusToDisplay(s: string): { label: string; cls: string } {
  if (s === "available" || s === "free") return { label: "Available", cls: "bg-green-100 text-green-700 border border-green-300" };
  if (s === "in-use" || s === "reserved") return { label: "In Use", cls: "bg-blue-100 text-blue-700 border border-blue-300" };
  if (s === "offline" || s === "down") return { label: "Offline", cls: "bg-gray-100 text-gray-500 border border-gray-300" };
  if (s === "maintenance") return { label: "Maintenance", cls: "bg-yellow-100 text-yellow-700 border border-yellow-300" };
  return { label: s, cls: "bg-gray-100 text-gray-500 border border-gray-300" };
}

function buildDiagram(tb: Testbed): { nodes: DiagramNode[]; edges: DiagramEdge[] } {
  const nodes: DiagramNode[] = [];

  // Collect all node entries
  const vmhosts: DiagramNode[] = tb.vm_hosts.map((h) => ({
    key: `vmhost-${h.id}`,
    label: h.name,
    sublabel: `vmhost · ${h.ip}`,
    kind: "vmhost",
    x: 0,
    y: 0,
  }));

  const containers: DiagramNode[] = tb.containers.map((c) => ({
    key: `container-${c.id}`,
    label: c.name,
    sublabel: c.image ? (c.image.length > 40 ? c.image.slice(0, 40) + "…" : c.image) : "container",
    kind: "container",
    x: 0,
    y: 0,
  }));

  const devices: DiagramNode[] = tb.nodes.map((n) => {
    const kind: NodeKind =
      n.node_type === "firewall" ? "firewall"
      : n.node_type === "router" ? "router"
      : n.node_type === "switch" ? "switch"
      : n.node_type === "server" ? "server"
      : "server";
    return {
      key: `node-${n.id}`,
      label: n.name,
      sublabel: `${n.node_type}${n.ip_address ? " · " + n.ip_address : ""}`,
      kind,
      x: 0,
      y: 0,
    };
  });

  const all = [...vmhosts, ...devices, ...containers];

  // Layout: arrange vertically with two items per column if many nodes, else single column
  const CANVAS_W = 760;
  const GAP_Y = 110;
  const START_Y = 80;

  if (all.length <= 4) {
    // Single column centered
    const colX = CANVAS_W / 2 - BOX_W / 2;
    all.forEach((n, i) => {
      n.x = colX;
      n.y = START_Y + i * GAP_Y;
    });
  } else {
    // Two columns
    const col1X = CANVAS_W / 2 - BOX_W - 30;
    const col2X = CANVAS_W / 2 + 30;
    const left = all.filter((_, i) => i % 2 === 0);
    const right = all.filter((_, i) => i % 2 === 1);
    left.forEach((n, i) => { n.x = col1X; n.y = START_Y + i * GAP_Y; });
    right.forEach((n, i) => { n.x = col2X; n.y = START_Y + i * GAP_Y; });
  }

  nodes.push(...all);

  // Edges: vmhost → container (same host), vmhost/container → firewall
  const edges: DiagramEdge[] = [];
  const firewallKeys = devices.filter(d => d.kind === "firewall" || d.kind === "router").map(d => d.key);

  vmhosts.forEach((vh) => {
    containers.forEach((c) => {
      edges.push({ from: vh.key, to: c.key, active: true });
    });
    firewallKeys.forEach((fk) => {
      edges.push({ from: vh.key, to: fk, active: true });
    });
  });

  if (edges.length === 0 && all.length >= 2) {
    // Connect sequentially
    for (let i = 0; i < all.length - 1; i++) {
      edges.push({ from: all[i].key, to: all[i + 1].key, active: true });
    }
  }

  return { nodes, edges };
}

// ─── SVG Diagram ─────────────────────────────────────────────────────────────

function TopoDiagram({
  nodes,
  edges,
  selectedKey,
  onSelect,
}: {
  nodes: DiagramNode[];
  edges: DiagramEdge[];
  selectedKey: string | null;
  onSelect: (key: string | null) => void;
}) {
  const nodeMap = new Map(nodes.map((n) => [n.key, n]));
  const maxY = nodes.reduce((m, n) => Math.max(m, n.y + BOX_H), 0);
  const HEIGHT = Math.max(360, maxY + 80);

  return (
    <svg
      viewBox={`0 0 760 ${HEIGHT}`}
      className="w-full"
      style={{ height: HEIGHT }}
      onClick={(e) => { if (e.target === e.currentTarget) onSelect(null); }}
    >
      <defs>
        <marker id="arrow-active" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
          <polygon points="0 0, 8 3, 0 6" fill="#9ca3af" />
        </marker>
        <marker id="arrow-inactive" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
          <polygon points="0 0, 8 3, 0 6" fill="#6b7280" />
        </marker>
      </defs>

      {/* Edges */}
      {edges.map((e, idx) => {
        const src = nodeMap.get(e.from);
        const dst = nodeMap.get(e.to);
        if (!src || !dst) return null;
        const x1 = src.x + BOX_W / 2;
        const y1 = src.y + BOX_H;
        const x2 = dst.x + BOX_W / 2;
        const y2 = dst.y;
        const midY = (y1 + y2) / 2;
        // Only draw arrow endpoint on y2 side
        const isVert = Math.abs(x1 - x2) < 20;
        return (
          <g key={idx}>
            {isVert ? (
              <line
                x1={x1} y1={y1 + 2} x2={x2} y2={y2 - 2}
                stroke="#9ca3af"
                strokeWidth="1.5"
                strokeDasharray={e.active ? "0" : "6 4"}
                markerEnd="url(#arrow-active)"
              />
            ) : (
              <path
                d={`M ${x1} ${y1} C ${x1} ${midY} ${x2} ${midY} ${x2} ${y2}`}
                fill="none"
                stroke="#9ca3af"
                strokeWidth="1.5"
                strokeDasharray={e.active ? "0" : "6 4"}
                markerEnd="url(#arrow-active)"
              />
            )}
          </g>
        );
      })}

      {/* Nodes */}
      {nodes.map((node) => {
        const colors = KIND_COLORS[node.kind];
        const isSelected = selectedKey === node.key;
        return (
          <g
            key={node.key}
            transform={`translate(${node.x}, ${node.y})`}
            style={{ cursor: "pointer" }}
            onClick={(e) => { e.stopPropagation(); onSelect(isSelected ? null : node.key); }}
          >
            <rect
              width={BOX_W}
              height={BOX_H}
              rx={BOX_RX}
              fill={colors.fill}
              stroke={isSelected ? "#f9fafb" : colors.stroke}
              strokeWidth={isSelected ? 2.5 : 1.5}
              opacity={0.95}
            />
            <text
              x={BOX_W / 2}
              y={20}
              fill="white"
              fontSize="13"
              fontWeight="700"
              textAnchor="middle"
              dominantBaseline="middle"
            >
              {node.label}
            </text>
            <text
              x={BOX_W / 2}
              y={40}
              fill="rgba(255,255,255,0.7)"
              fontSize="10"
              textAnchor="middle"
              dominantBaseline="middle"
            >
              {node.sublabel}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

// ─── Node Detail Card ─────────────────────────────────────────────────────────

function NodeDetailCard({ node }: { node: DiagramNode }) {
  const colors = KIND_COLORS[node.kind];
  return (
    <div className="flex items-start gap-3 bg-white rounded-lg shadow border border-gray-200 px-4 py-3 text-sm min-w-[180px]">
      <span
        className="w-3 h-3 rounded-full mt-0.5 shrink-0"
        style={{ backgroundColor: colors.fill }}
      />
      <div>
        <div className="font-semibold text-gray-800">{node.label}</div>
        <div className="text-gray-500 text-xs mt-0.5">Type: {KIND_LABEL[node.kind]}</div>
        {node.sublabel && (
          <div className="text-gray-500 text-xs">{node.sublabel.replace(/^.+ · /, "IP: ")}</div>
        )}
      </div>
    </div>
  );
}

// ─── Legend ───────────────────────────────────────────────────────────────────

function Legend({ nodeKinds }: { nodeKinds: Set<NodeKind> }) {
  const entries = (["vmhost", "container", "firewall", "router", "switch", "server"] as NodeKind[]).filter(k => nodeKinds.has(k));
  return (
    <div className="flex items-center gap-5 text-xs text-gray-500">
      {entries.map((k) => (
        <span key={k} className="flex items-center gap-1.5">
          <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: KIND_COLORS[k].fill }} />
          {KIND_LABEL[k]}
        </span>
      ))}
      <span className="flex items-center gap-1.5">
        <svg width="24" height="8"><line x1="0" y1="4" x2="24" y2="4" stroke="#6b7280" strokeWidth="1.5" /></svg>
        Active
      </span>
      <span className="flex items-center gap-1.5">
        <svg width="24" height="8"><line x1="0" y1="4" x2="24" y2="4" stroke="#9ca3af" strokeWidth="1.5" strokeDasharray="5 3" /></svg>
        Inactive
      </span>
    </div>
  );
}

// ─── List View ────────────────────────────────────────────────────────────────

function TestbedList({
  testbeds,
  onSelect,
}: {
  testbeds: Testbed[];
  onSelect: (tb: Testbed) => void;
}) {
  return (
    <div>
      <h1 className="text-2xl font-bold text-gray-900 mb-1">Network Topology Map</h1>
      <p className="text-gray-500 text-sm mb-6">Select a testbed to view its topology</p>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {testbeds.map((tb) => {
          const { label, cls } = statusToDisplay(tb.status);
          return (
            <div
              key={tb.id}
              onClick={() => onSelect(tb)}
              className="border border-gray-200 rounded-lg px-5 py-4 bg-white cursor-pointer hover:shadow-md hover:border-blue-300 transition"
            >
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="font-bold text-gray-900 text-sm">{tb.name}</span>
                <span className={`text-xs px-2 py-0.5 rounded font-medium shrink-0 ${cls}`}>{label}</span>
              </div>
              {tb.description && (
                <p className="text-gray-500 text-xs mt-1">{tb.description}</p>
              )}
              <div className="mt-2 flex gap-3 text-xs text-gray-400">
                {tb.nodes.length > 0 && <span>{tb.nodes.length} device{tb.nodes.length > 1 ? "s" : ""}</span>}
                {tb.vm_hosts.length > 0 && <span>{tb.vm_hosts.length} host{tb.vm_hosts.length > 1 ? "s" : ""}</span>}
                {tb.containers.length > 0 && <span>{tb.containers.length} container{tb.containers.length > 1 ? "s" : ""}</span>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ─── Detail View ──────────────────────────────────────────────────────────────

function TestbedDetail({
  testbed,
  onBack,
}: {
  testbed: Testbed;
  onBack: () => void;
}) {
  const [tb, setTb] = useState<Testbed>(testbed);
  const [loading, setLoading] = useState(false);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get<Testbed>(`/testbeds/${tb.id}`);
      setTb(data);
    } catch { /* keep old */ }
    finally { setLoading(false); }
  }, [tb.id]);

  const { nodes, edges } = buildDiagram(tb);
  const nodeKinds = new Set(nodes.map((n) => n.kind));
  const selectedNode = nodes.find((n) => n.key === selectedKey) ?? null;
  const { label: statusLabel, cls: statusCls } = statusToDisplay(tb.status);

  const totalConnections = edges.length;

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={onBack}
            className="text-sm text-blue-600 hover:text-blue-800 transition"
          >
            ← All Testbeds
          </button>
          <span className="text-gray-400">/</span>
          <span className="font-bold text-gray-900">{tb.name}</span>
          <span className={`text-xs px-2 py-0.5 rounded font-medium ${statusCls}`}>{statusLabel}</span>
        </div>
        <button
          onClick={refresh}
          disabled={loading}
          className="flex items-center gap-1.5 text-sm bg-blue-600 hover:bg-blue-500 text-white px-3 py-1.5 rounded transition disabled:opacity-60"
        >
          <svg className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} viewBox="0 0 16 16" fill="none">
            <path d="M13.5 2.5A7 7 0 1 0 15 8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"/>
          </svg>
          Refresh
        </button>
      </div>

      {/* Canvas */}
      <div className="flex-1 bg-gray-50 border border-gray-200 rounded-lg overflow-hidden relative min-h-[300px]">
        {nodes.length === 0 ? (
          <div className="h-full flex items-center justify-center text-gray-400 text-sm">
            No topology data — add hosts, devices or containers to this testbed
          </div>
        ) : (
          <div className="overflow-auto p-4">
            <TopoDiagram
              nodes={nodes}
              edges={edges}
              selectedKey={selectedKey}
              onSelect={setSelectedKey}
            />
          </div>
        )}
      </div>

      {/* Footer */}
      <div className="mt-3 flex items-end justify-between gap-4">
        <Legend nodeKinds={nodeKinds} />
        {selectedNode && <NodeDetailCard node={selectedNode} />}
      </div>

      {/* Stats */}
      <div className="mt-2 text-xs text-gray-400">
        {nodes.length} node{nodes.length !== 1 ? "s" : ""}
        {" · "}
        {totalConnections} connection{totalConnections !== 1 ? "s" : ""}
        {" · "}
        Click a node to see details
      </div>
    </div>
  );
}

// ─── Main Page ────────────────────────────────────────────────────────────────

export default function TopologyPage() {
  const [testbeds, setTestbeds] = useState<Testbed[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Testbed | null>(null);
  const loadedRef = useRef(false);

  useEffect(() => {
    if (loadedRef.current) return;
    loadedRef.current = true;
    api.get<Testbed[]>("/testbeds")
      .then(setTestbeds)
      .catch(() => setTestbeds([]))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="p-6 h-full flex flex-col overflow-y-auto bg-white min-h-full">
      {loading ? (
        <div className="flex-1 flex items-center justify-center text-gray-400">加载中...</div>
      ) : selected ? (
        <TestbedDetail testbed={selected} onBack={() => setSelected(null)} />
      ) : (
        <TestbedList testbeds={testbeds} onSelect={setSelected} />
      )}
    </div>
  );
}
