import { useState, useEffect, useRef } from "react";

interface LogLine {
  level: string;
  msg?: string;
  raw?: string;
}

interface LogStreamPanelProps {
  streamUrl: string | null;
  onResult?: (payload: unknown) => void;
  onDone?: () => void;
  onError?: (msg: string) => void;
}

type PanelStatus = "idle" | "running" | "done" | "error";

export default function LogStreamPanel({ streamUrl, onResult, onDone, onError }: LogStreamPanelProps) {
  const [lines, setLines] = useState<LogLine[]>([]);
  const [status, setStatus] = useState<PanelStatus>("idle");
  const [collapsed, setCollapsed] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const esRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!streamUrl) return;

    // Clear previous state
    setLines([]);
    setStatus("running");
    setCollapsed(false);

    // Close previous connection
    if (esRef.current) {
      esRef.current.close();
    }

    const es = new EventSource(streamUrl);
    esRef.current = es;

    es.onmessage = (event) => {
      try {
        const obj = JSON.parse(event.data) as Record<string, unknown>;
        const level = (obj.level as string) || "INFO";

        if (level === "PING") return;

        if (level === "RESULT") {
          onResult?.(obj.payload);
          return;
        }

        if (level === "DONE") {
          setStatus("done");
          es.close();
          onDone?.();
          return;
        }

        if (level === "ERROR") {
          setStatus("error");
          onError?.(String(obj.msg ?? ""));
        }

        const msg = String(obj.msg ?? JSON.stringify(obj));
        setLines((prev) => [...prev, { level, msg }]);
      } catch {
        setLines((prev) => [...prev, { level: "WARN", msg: event.data }]);
      }
    };

    es.onerror = () => {
      setStatus("error");
      setLines((prev) => [...prev, { level: "ERROR", msg: "SSE 连接中断" }]);
      es.close();
    };

    return () => {
      es.close();
    };
  }, [streamUrl]);

  // Auto-scroll to bottom
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [lines]);

  const statusDot = {
    idle: <span className="text-gray-500 text-xs">● 空闲</span>,
    running: <span className="text-blue-400 text-xs animate-pulse">● 运行中</span>,
    done: <span className="text-green-400 text-xs">✓ 完成</span>,
    error: <span className="text-red-400 text-xs">✗ 失败</span>,
  }[status];

  const lineColor: Record<string, string> = {
    INFO: "text-gray-300",
    WARN: "text-yellow-400",
    ERROR: "text-red-400",
    RESULT: "text-blue-300 font-semibold",
    DATA: "text-cyan-400",
  };

  // Sub-resource group progress lines get a distinct style
  const isGroupProgress = (msg: string) =>
    /^\[\d+\/\d+\]/.test(msg) || msg.includes("正在生成子资源") || msg.includes("子资源组");

  return (
    <div className="border border-gray-700 rounded-lg overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 bg-gray-800 border-b border-gray-700">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-gray-300">执行日志</span>
          {statusDot}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setLines([])}
            className="text-xs text-gray-500 hover:text-gray-300 transition"
          >
            清空
          </button>
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="text-xs text-gray-500 hover:text-gray-300 transition"
          >
            {collapsed ? "展开▲" : "折叠▼"}
          </button>
        </div>
      </div>

      {/* Log body */}
      {!collapsed && (
        <div className="h-48 overflow-y-auto bg-gray-950 px-3 py-2 font-mono text-xs">
          {lines.length === 0 && status === "idle" && (
            <div className="text-gray-600">等待执行...</div>
          )}
          {lines.map((ln, i) => (
            <div
              key={i}
              className={
                ln.level === "INFO" && isGroupProgress(ln.msg ?? "")
                  ? "text-orange-300 font-semibold border-l-2 border-orange-500/50 pl-1 my-0.5"
                  : (lineColor[ln.level] ?? "text-gray-400")
              }
            >
              <span className="text-gray-600 mr-2">[{ln.level}]</span>
              {ln.msg}
            </div>
          ))}
          <div ref={bottomRef} />
        </div>
      )}
    </div>
  );
}
