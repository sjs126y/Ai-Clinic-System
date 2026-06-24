import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { doctorApi } from "../../api/doctor";

interface Appt { id: number; patient: { name: string }; scheduled_date: string; period: string; status: string; block_count?: number; }

export default function Dashboard() {
  const [appts, setAppts] = useState<Appt[]>([]);
  useEffect(() => { doctorApi.getAppointments().then(r => setAppts(r.data)); }, []);

  const start = async (id: number) => {
    await doctorApi.startConsultation(id);
    doctorApi.getAppointments().then(r => setAppts(r.data));
  };

  const dispense = async (id: number) => {
    await doctorApi.dispense(id);
    doctorApi.getAppointments().then(r => setAppts(r.data));
  };

  return (
    <div>
      <h2 className="text-xl font-bold mb-4">患者列表</h2>
      {appts.length === 0 && <p className="text-gray-400">暂无患者</p>}
      <div className="space-y-3">
        {appts.map(a => (
          <div key={a.id} className="border rounded-lg p-4 flex justify-between items-center">
            <div>
              <span className="font-semibold">{a.patient?.name || "未知"}</span>
              <span className="text-sm text-gray-500 ml-4">{a.scheduled_date} {a.period}</span>
              <span className={`ml-3 px-2 py-0.5 rounded text-xs font-medium ${
                a.status === "CONFIRMED" ? "bg-blue-100 text-blue-700" :
                a.status === "IN_CONSULTATION" ? "bg-yellow-100 text-yellow-700" :
                a.status === "DISPENSING" ? "bg-green-100 text-green-700" :
                "bg-gray-100 text-gray-600"}`}>{a.status}</span>
            </div>
            <div className="flex gap-2">
              {a.status === "CONFIRMED" && (
                <button onClick={() => start(a.id)} className="bg-blue-600 text-white px-3 py-1 rounded text-sm">开始看诊</button>
              )}
              {a.status === "IN_CONSULTATION" && (
                <Link to={`/doctor/prescription/${a.id}`} className="bg-green-600 text-white px-3 py-1 rounded text-sm">开处方</Link>
              )}
              {a.status === "DISPENSING" && (
                <button onClick={() => dispense(a.id)} className="bg-orange-500 text-white px-3 py-1 rounded text-sm">确认取药</button>
              )}
              {a.block_count && a.block_count > 0 && (
                <span className="text-red-500 text-xs">驳回{a.block_count}次</span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
