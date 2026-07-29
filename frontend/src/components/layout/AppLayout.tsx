import { Outlet, NavLink, useNavigate } from "react-router-dom";
import { useAuthStore } from "../../store/auth";

const navItems = [
  { path: "/", label: "仪表盘", module: null },
  { path: "/hosts", label: "主机管理", module: "hosts" },
  { path: "/nodes", label: "设备管理", module: "nodes" },
  { path: "/testbeds", label: "测试床", module: "testbeds" },
  { path: "/containers", label: "容器管理", module: "automation" },
  { path: "/harbor", label: "SonicStream", module: "harbor" },
  { path: "/automation", label: "Automation", module: "automation" },
  { path: "/bugs", label: "Bugs", module: "automation" },
  { path: "/test", label: "Test", module: "automation" },
  { path: "/test-cases", label: "Test Cases", module: "test" },
  { path: "/test-runs", label: "Test Runs", module: "test" },
  { path: "/test-results", label: "Test Results", module: "test" },
  { path: "/topology", label: "Topology", module: "nodes" },
  { path: "/filesync", label: "File Sync", module: "settings" },
  { path: "/gitrepo", label: "Git Repository", module: "settings" },
  { path: "/settings", label: "Settings", module: "settings" },
  { path: "/fw-api", label: "Firewall API", module: "automation" },
];

export default function AppLayout() {
  const { username, role, logout, hasPermission } = useAuthStore();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <div className="flex h-screen bg-gray-900 text-white">
      {/* Sidebar */}
      <aside className="w-56 bg-gray-800 flex flex-col">
        <div className="px-4 py-5 border-b border-gray-700">
          <h1 className="text-lg font-bold text-blue-400">SonicAutoX</h1>
          <p className="text-xs text-gray-500 mt-0.5">网络自动化平台</p>
        </div>
        <nav className="flex-1 min-h-0 overflow-y-auto px-2 py-4 space-y-1">
          {navItems.map((item) => {
            const allowed = item.module === null || hasPermission(item.module as keyof typeof hasPermission);
            if (!allowed) return null;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === "/"}
                className={({ isActive }) =>
                  `block px-3 py-2 rounded text-sm transition ${
                    isActive
                      ? "bg-blue-600 text-white"
                      : "text-gray-300 hover:bg-gray-700"
                  }`
                }
              >
                {item.label}
              </NavLink>
            );
          })}
        </nav>
        <div className="px-4 py-3 border-t border-gray-700">
          <div className="flex items-center gap-2 mb-2">
            <div className="w-7 h-7 rounded-full bg-blue-600 flex items-center justify-center text-xs font-bold">
              {username?.[0]?.toUpperCase()}
            </div>
            <div>
              <p className="text-xs text-white font-medium leading-tight">{username}</p>
              <p className="text-xs text-gray-500 leading-tight">{role === "admin" ? "管理员" : "普通用户"}</p>
            </div>
          </div>
          <button
            onClick={handleLogout}
            className="text-xs text-gray-400 hover:text-white transition"
          >
            退出登录
          </button>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
