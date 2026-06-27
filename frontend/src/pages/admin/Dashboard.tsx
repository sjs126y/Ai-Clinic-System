import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { adminApi } from "../../api/admin";
import Loading from "../../components/Loading";

interface Stats {
  patients: number;
  doctors: number;
  departments: number;
  appointments: number;
  today_appointments: number;
  status_breakdown: Record<string, number>;
  review_stats: { total: number; normal: number; warning: number; block: number };
}

const STATUS_LABELS: Record<string, { label: string; color: string; bar: string }> = {
  PENDING: { label: "待预约", color: "text-gray-500", bar: "bg-gray-300" },
  TRIAGE: { label: "AI预问诊", color: "text-indigo-500", bar: "bg-indigo-300" },
  CONFIRMED: { label: "已预约", color: "text-blue-500", bar: "bg-blue-400" },
  IN_CONSULTATION: { label: "就诊中", color: "text-amber-500", bar: "bg-amber-400" },
  PRESCRIPTION_REVIEW: { label: "AI审核", color: "text-purple-500", bar: "bg-purple-400" },
  DISPENSING: { label: "开药中", color: "text-cyan-500", bar: "bg-cyan-400" },
  DISPENSED: { label: "已取药", color: "text-green-500", bar: "bg-green-400" },
  RECOVERY: { label: "康复指导", color: "text-teal-500", bar: "bg-teal-400" },
};

export default function Dashboard() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    adminApi.getStats()
      .then(r => setStats(r.data))
      .catch(() => setError("无法加载统计数据"));
  }, []);

  if (error) return <div className="text-center py-20 text-gray-400">{error}</div>;
  if (!stats) return <Loading />;

  const maxStatus = Math.max(1, ...Object.values(stats.status_breakdown));
  const reviewPassRate = stats.review_stats.total > 0
    ? Math.round((stats.review_stats.normal / stats.review_stats.total) * 100)
    : 0;

  return (
    <div>
      <h2 className="text-2xl font-bold text-gray-800 mb-6">系统概览</h2>

      {/* Stat cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        {[
          { key: "today_appointments", label: "今日预约", icon: "📅", cls: "from-blue-50 to-blue-100/30 border-blue-200 text-blue-700", val: stats.today_appointments },
          { key: "patients", label: "患者总数", icon: "👤", cls: "from-green-50 to-green-100/30 border-green-200 text-green-700", val: stats.patients },
          { key: "doctors", label: "医生总数", icon: "🩺", cls: "from-purple-50 to-purple-100/30 border-purple-200 text-purple-700", val: stats.doctors },
          { key: "departments", label: "科室数量", icon: "🏥", cls: "from-orange-50 to-orange-100/30 border-orange-200 text-orange-700", val: stats.departments },
        ].map(s => (
          <div key={s.key} className={`bg-gradient-to-br ${s.cls} rounded-2xl border p-5 shadow-sm`}>
            <div className="text-2xl mb-1">{s.icon}</div>
            <p className="text-3xl font-bold">{s.val ?? 0}</p>
            <p className="text-sm opacity-70 mt-1">{s.label}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
        {/* Status breakdown */}
        <div className="bg-white rounded-2xl border border-gray-100 p-5 shadow-sm">
          <h3 className="font-semibold text-gray-700 mb-4">预约状态分布</h3>
          <div className="space-y-2">
            {Object.entries(STATUS_LABELS).map(([status, sl]) => {
              const count = stats.status_breakdown[status] || 0;
              const pct = Math.round((count / maxStatus) * 100);
              return (
                <div key={status} className="flex items-center gap-3">
                  <span className={`text-xs w-16 ${sl.color} font-medium`}>{sl.label}</span>
                  <div className="flex-1 h-5 bg-gray-100 rounded-full overflow-hidden">
                    <div className={`h-full ${sl.bar} rounded-full transition-all duration-500`} style={{ width: `${pct}%` }} />
                  </div>
                  <span className="text-sm text-gray-500 w-6 text-right">{count}</span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Review stats */}
        <div className="bg-white rounded-2xl border border-gray-100 p-5 shadow-sm">
          <h3 className="font-semibold text-gray-700 mb-4">AI 处方审核</h3>
          <div className="flex items-center gap-6 mb-6">
            <div className="text-center">
              <p className="text-4xl font-bold text-green-600">{reviewPassRate}%</p>
              <p className="text-xs text-gray-400 mt-1">通过率</p>
            </div>
            <div className="flex-1 space-y-1">
              <div className="flex justify-between text-sm">
                <span className="text-green-600">✅ 通过</span>
                <span className="font-medium">{stats.review_stats.normal}</span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-amber-500">⚠️ 警告</span>
                <span className="font-medium">{stats.review_stats.warning}</span>
              </div>
              <div className="flex justify-between text-sm">
                <span className="text-red-500">🚫 驳回</span>
                <span className="font-medium">{stats.review_stats.block}</span>
              </div>
              <div className="flex justify-between text-sm text-gray-400 pt-1 border-t border-gray-100">
                <span>总计</span>
                <span className="font-medium">{stats.review_stats.total}</span>
              </div>
            </div>
          </div>
          {/* Mini progress bar */}
          <div className="h-3 bg-gray-100 rounded-full overflow-hidden flex">
            {stats.review_stats.total > 0 && (
              <>
                <div className="h-full bg-green-400 transition-all" style={{ width: `${Math.round((stats.review_stats.normal / stats.review_stats.total) * 100)}%` }} />
                <div className="h-full bg-amber-400 transition-all" style={{ width: `${Math.round((stats.review_stats.warning / stats.review_stats.total) * 100)}%` }} />
                <div className="h-full bg-red-400 transition-all" style={{ width: `${Math.round((stats.review_stats.block / stats.review_stats.total) * 100)}%` }} />
              </>
            )}
          </div>
        </div>
      </div>

      {/* Quick links */}
      <h3 className="font-semibold text-gray-700 mb-3">快捷入口</h3>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {[
          { to: "/admin/departments", icon: "🏥", label: "科室管理", desc: "新增、编辑、删除科室" },
          { to: "/admin/doctors", icon: "🩺", label: "医生管理", desc: "添加医生、生成排班" },
          { to: "/admin/medicines", icon: "📋", label: "医嘱管理", desc: "管理药品/检查/输液/治疗/转诊项目" },
          { to: "/admin/escalations", icon: "🚨", label: "处方升级", desc: "处理 3 次以上 AI 驳回的处方" },
          { to: "/admin/rag", icon: "🧠", label: "知识库", desc: "查看入库状态、重新索引" },
        ].map(link => (
          <Link
            key={link.to}
            to={link.to}
            className="flex items-center gap-4 p-4 bg-white rounded-2xl border border-gray-100 shadow-sm hover:shadow-md hover:border-blue-100 transition-all"
          >
            <span className="text-2xl">{link.icon}</span>
            <div>
              <p className="font-semibold text-gray-800">{link.label}</p>
              <p className="text-sm text-gray-400">{link.desc}</p>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
