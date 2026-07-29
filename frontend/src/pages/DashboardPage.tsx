import { useAuthStore } from "../store/auth";

export default function DashboardPage() {
  const { username, role, permissions } = useAuthStore();

  const moduleLabels: Record<string, string> = {
    hosts: "主机管理",
    testbeds: "测试床",
    nodes: "节点/防火墙",
    automation: "自动化",
    harbor: "Harbor",
    settings: "系统设置",
  };

  return (
    <div className="p-6">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-white">仪表盘</h1>
        <p className="text-gray-400 text-sm mt-1">欢迎回来，{username}</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-8">
        <div className="bg-gray-800 rounded-lg p-4">
          <p className="text-gray-400 text-sm">当前用户</p>
          <p className="text-white text-lg font-semibold mt-1">{username}</p>
        </div>
        <div className="bg-gray-800 rounded-lg p-4">
          <p className="text-gray-400 text-sm">角色</p>
          <p className="text-white text-lg font-semibold mt-1">
            {role === "admin" ? "管理员" : "普通用户"}
          </p>
        </div>
        <div className="bg-gray-800 rounded-lg p-4">
          <p className="text-gray-400 text-sm">模块权限</p>
          <p className="text-white text-lg font-semibold mt-1">
            {permissions
              ? Object.values(permissions).filter(Boolean).length
              : 0}{" "}
            / {Object.keys(moduleLabels).length}
          </p>
        </div>
      </div>

      {permissions && (
        <div className="bg-gray-800 rounded-lg p-4">
          <h2 className="text-sm font-medium text-gray-400 mb-3">权限详情</h2>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
            {Object.entries(moduleLabels).map(([key, label]) => {
              const granted = permissions[key as keyof typeof permissions];
              return (
                <div key={key} className="flex items-center gap-2">
                  <span className={`w-2 h-2 rounded-full ${granted ? "bg-green-400" : "bg-gray-600"}`} />
                  <span className={`text-sm ${granted ? "text-white" : "text-gray-500"}`}>{label}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
