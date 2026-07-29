import { useEffect, useRef, useState } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";

interface Props {
  title: string;
  wsUrl: string;
  onClose: () => void;
}

export default function SshTerminalModal({ title, wsUrl, onClose }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const termRef = useRef<Terminal | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const [status, setStatus] = useState<"connecting" | "connected" | "disconnected">("connecting");

  useEffect(() => {
    if (!containerRef.current) return;

    const term = new Terminal({
      theme: {
        background: "#0d1117",
        foreground: "#c9d1d9",
        cursor: "#58a6ff",
        selectionBackground: "#264f78",
        black: "#0d1117",
        red: "#ff7b72",
        green: "#3fb950",
        yellow: "#d29922",
        blue: "#58a6ff",
        magenta: "#bc8cff",
        cyan: "#39c5cf",
        white: "#b1bac4",
      },
      fontFamily: '"Cascadia Code", "Fira Code", "Consolas", monospace',
      fontSize: 13,
      lineHeight: 1.2,
      cursorBlink: true,
      scrollback: 5000,
    });

    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(containerRef.current);
    fit.fit();

    termRef.current = term;
    fitRef.current = fit;

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setStatus("connected");
      // Send initial terminal size
      const { cols, rows } = term;
      ws.send(`\x01${cols},${rows}`);
    };

    ws.onmessage = (e) => {
      if (typeof e.data === "string") {
        term.write(e.data);
      } else if (e.data instanceof ArrayBuffer) {
        term.write(new Uint8Array(e.data));
      } else if (e.data instanceof Blob) {
        e.data.arrayBuffer().then((buf) => term.write(new Uint8Array(buf)));
      }
    };

    ws.onclose = () => {
      setStatus("disconnected");
      term.write("\r\n\x1b[33mConnection closed\x1b[0m\r\n");
    };

    ws.onerror = () => {
      setStatus("disconnected");
      term.write("\r\n\x1b[31mConnection error\x1b[0m\r\n");
    };

    term.onData((data) => {
      if (ws.readyState === WebSocket.OPEN) ws.send(data);
    });

    term.onResize(({ cols, rows }) => {
      if (ws.readyState === WebSocket.OPEN) ws.send(`\x01${cols},${rows}`);
    });

    const handleResize = () => fit.fit();
    window.addEventListener("resize", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
      ws.close();
      term.dispose();
    };
  }, [wsUrl]);

  const statusColor = {
    connecting: "text-yellow-400",
    connected: "text-green-400",
    disconnected: "text-red-400",
  }[status];

  const statusDot = {
    connecting: "bg-yellow-400 animate-pulse",
    connected: "bg-green-400",
    disconnected: "bg-red-500",
  }[status];

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-black/70">
      <div className="flex flex-col rounded-lg overflow-hidden shadow-2xl border border-gray-700"
        style={{ width: "min(1100px, 95vw)", height: "min(680px, 90vh)" }}>

        {/* Title bar */}
        <div className="flex items-center justify-between px-4 py-2.5 bg-gray-800 border-b border-gray-700 shrink-0">
          <div className="flex items-center gap-2.5">
            <span className={`inline-block w-2.5 h-2.5 rounded-full ${statusDot}`} />
            <span className="text-white text-sm font-medium">{title}</span>
            <span className={`text-xs ${statusColor} capitalize`}>{status}</span>
          </div>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-white text-lg leading-none transition px-1"
            title="关闭"
          >
            ✕
          </button>
        </div>

        {/* Terminal */}
        <div className="flex-1 overflow-hidden bg-[#0d1117]">
          <div ref={containerRef} className="w-full h-full p-1" />
        </div>

        {/* Footer */}
        <div className="px-4 py-1.5 bg-gray-900 border-t border-gray-700 text-xs text-gray-500 shrink-0">
          Type &apos;exit&apos; to close SSH session | Ctrl+C to interrupt
        </div>
      </div>
    </div>
  );
}
