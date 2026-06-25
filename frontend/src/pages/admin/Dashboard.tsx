import { useEffect, useState } from "react";
import { adminApi } from "../../api/admin";
import Loading from "../../components/Loading";

const CARDS = [
  { key: "patients", label: "患者", icon: "👤", c: "bg-blue-50 border-blue-200 text-blue-700" },
  { key: "doctors", label: "医生", icon: "🩺", c: "bg-green-50 border-green-200 text-green-700" },
  { key: "departments", label: "科室", icon: "🏥", c: "bg-purple-50 border-purple-200 text-purple-700" },
  { key: "appointments", label: "预约", icon: "📅", c: "bg-orange-50 border-orange-200 text-orange-700" },
];

export default function Dashboard() {
  const [stats, setStats] = useState<any>(null);
  useEffect(() => { adminApi.getStats().then(r => setStats(r.data)); }, []);

  if (!stats) return <Loading />;

  return (
    <div>
      <h2 className="text-xl font-bold mb-4">系统统计</h2>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {CARDS.map(s => (
          <div key={s.key} className={`p-5 rounded-xl border ${s.c}`}>
            <div className="text-2xl mb-1">{s.icon}</div>
            <p className="text-3xl font-bold">{stats[s.key] ?? 0}</p>
            <p className="text-sm opacity-70">{s.label}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
