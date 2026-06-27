import { useEffect, useState } from "react";
import { Outlet, Link, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { adminApi } from "../api/admin";

const NAV = {
  patient: [
    { to: "/patient/departments", label: "科室浏览" },
    { to: "/patient/appointments", label: "我的预约" },
    { to: "/patient/triage", label: "AI 预问诊" },
  ],
  doctor: [
    { to: "/doctor/dashboard", label: "今日患者" },
    { to: "/doctor/schedules", label: "我的排班" },
    { to: "/doctor/reviews", label: "患者评价" },
  ],
  admin: [
    { to: "/admin/dashboard", label: "统计" },
    { to: "/admin/departments", label: "科室管理" },
    { to: "/admin/doctors", label: "医生管理" },
    { to: "/admin/medicines", label: "医嘱管理" },
    { to: "/admin/escalations", label: "升级处理" },
    { to: "/admin/rag", label: "知识库" },
  ],
};

export default function Layout() {
  const { user, logout } = useAuth();
  const loc = useLocation();
  const [blockedCount, setBlockedCount] = useState(0);

  // Poll admin notifications
  useEffect(() => {
    if (user?.role !== "admin") return;
    const poll = () => {
      adminApi.getNotifications().then(r => setBlockedCount(r.data.blocked_count || 0)).catch(() => {});
    };
    poll();
    const id = setInterval(poll, 30000);
    return () => clearInterval(id);
  }, [user?.role]);

  if (!user) return <Outlet />; // login page, no layout

  const links = NAV[user.role as keyof typeof NAV] || [];
  const clearNotifications = () => {
    if (blockedCount > 0) adminApi.ackNotifications().then(() => setBlockedCount(0));
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <nav className="bg-white shadow-sm border-b border-gray-200 sticky top-0 z-50">
        <div className="max-w-6xl mx-auto px-4 h-14 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <Link to="/" className="font-bold text-lg text-blue-600">
              AI 诊所
            </Link>
            {links.map((l) => (
              <Link
                key={l.to}
                to={l.to}
                onClick={l.label === "升级处理" ? clearNotifications : undefined}
                className={`text-sm px-2 py-1 rounded relative ${
                  loc.pathname.startsWith(l.to)
                    ? "bg-blue-50 text-blue-700"
                    : "text-gray-600 hover:text-gray-900"
                }`}
              >
                {l.label}
                {l.label === "升级处理" && blockedCount > 0 && (
                  <span className="absolute -top-1 -right-1 w-4 h-4 bg-red-500 text-white text-[10px] font-bold rounded-full flex items-center justify-center">
                    {blockedCount > 9 ? "!" : blockedCount}
                  </span>
                )}
              </Link>
            ))}
          </div>
          <div className="flex items-center gap-3 text-sm text-gray-600">
            <span className="px-2 py-0.5 bg-gray-100 rounded text-xs">
              {user.role === "patient" ? "患者" : user.role === "doctor" ? "医生" : "管理员"}
            </span>
            <span>{user.name}</span>
            <button onClick={logout} className="text-red-500 hover:underline">
              退出
            </button>
          </div>
        </div>
      </nav>
      <main className="max-w-6xl mx-auto p-4">
        <Outlet />
      </main>
    </div>
  );
}
