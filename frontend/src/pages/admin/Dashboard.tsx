import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { adminApi } from "../../api/admin";
import Loading from "../../components/Loading";

const CARDS = [
  { key: "patients", label: "患者总数", icon: "👤", cls: "from-blue-50 to-blue-100/30 border-blue-200 text-blue-700" },
  { key: "doctors", label: "医生总数", icon: "🩺", cls: "from-green-50 to-green-100/30 border-green-200 text-green-700" },
  { key: "departments", label: "科室数量", icon: "🏥", cls: "from-purple-50 to-purple-100/30 border-purple-200 text-purple-700" },
  { key: "appointments", label: "预约总量", icon: "📅", cls: "from-orange-50 to-orange-100/30 border-orange-200 text-orange-700" },
];

export default function Dashboard() {
  const [stats, setStats] = useState<Record<string, number> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    adminApi.getStats()
      .then(r => setStats(r.data))
      .catch(() => setError("无法加载统计数据"));
  }, []);

  if (error) return <div className="text-center py-20 text-gray-400">{error}</div>;
  if (!stats) return <Loading />;

  return (
    <div>
      <h2 className="text-2xl font-bold text-gray-800 mb-6">系统概览</h2>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {CARDS.map(s => (
          <div key={s.key} className={`bg-gradient-to-br ${s.cls} rounded-2xl border p-5 shadow-sm`}>
            <div className="text-2xl mb-2">{s.icon}</div>
            <p className="text-3xl font-bold">{stats[s.key] ?? 0}</p>
            <p className="text-sm opacity-70 mt-1">{s.label}</p>
          </div>
        ))}
      </div>

      {/* Quick links */}
      <div className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-3">
        {[
          { to: "/admin/departments", icon: "🏥", label: "科室管理", desc: "新增、编辑、删除科室" },
          { to: "/admin/doctors", icon: "🩺", label: "医生管理", desc: "添加医生、生成排班" },
          { to: "/admin/escalations", icon: "🚨", label: "处方升级", desc: "处理 3 次以上 AI 驳回的处方" },
          { to: "/admin/rag", icon: "🧠", label: "知识库管理", desc: "查看入库状态、重新索引" },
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
