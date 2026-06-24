import { useEffect, useState } from "react";
import { adminApi } from "../../api/admin";

export default function Dashboard() {
  const [stats, setStats] = useState<any>(null);
  useEffect(() => { adminApi.getStats().then(r => setStats(r.data)); }, []);

  if (!stats) return <p>加载中...</p>;
  return (
    <div>
      <h2 className="text-xl font-bold mb-4">系统统计</h2>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: "患者", v: stats.patients, color: "blue" },
          { label: "医生", v: stats.doctors, color: "green" },
          { label: "科室", v: stats.departments, color: "purple" },
          { label: "预约", v: stats.appointments, color: "orange" },
        ].map(s => (
          <div key={s.label} className={`p-4 bg-${s.color}-50 border border-${s.color}-200 rounded-xl`}>
            <p className="text-3xl font-bold">{s.v}</p>
            <p className="text-sm text-gray-500">{s.label}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
