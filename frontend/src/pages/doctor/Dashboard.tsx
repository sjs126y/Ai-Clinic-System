import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { doctorApi } from "../../api/doctor";
import { statusLabel, statusColor } from "../../components/StatusBadge";
import Loading from "../../components/Loading";

interface Appt { id: number; patient: { name: string }; scheduled_date: string; period: string; status: string; block_count?: number; prescription?: { id: number; review_outcome: string } }

export default function Dashboard() {
  const [appts, setAppts] = useState<Appt[]>([]);
  const [loading, setLoading] = useState(false);

  const load = () => {
    setLoading(true);
    doctorApi.getAppointments().then(r => { setAppts(r.data); setLoading(false); });
  };
  useEffect(load, []);

  const start = async (id: number) => { await doctorApi.startConsultation(id); load(); };
  const dispense = async (id: number) => { await doctorApi.dispense(id); load(); };

  return (
    <div>
      <h2 className="text-xl font-bold mb-4">患者列表</h2>
      {loading && <Loading />}
      {!loading && appts.length === 0 && (
        <div className="text-center py-12 text-gray-400">暂无患者</div>
      )}
      <div className="space-y-3">
        {appts.map(a => (
          <div key={a.id} className="border rounded-lg p-4 flex justify-between items-center">
            <div className="space-y-1">
              <div className="flex items-center gap-3">
                <span className="font-semibold">{a.patient?.name || "未知"}</span>
                <span className="text-sm text-gray-500">{a.scheduled_date} {a.period === "AM" ? "上午" : "下午"}</span>
                <span className={`px-2 py-0.5 rounded text-xs font-medium ${statusColor(a.status)}`}>{statusLabel(a.status)}</span>
              </div>
              {a.block_count ? <div className="text-xs text-red-500">已驳回 {a.block_count} 次</div> : null}
              {a.prescription?.review_outcome && (
                <div className="text-xs text-gray-500">
                  AI 审核: {a.prescription.review_outcome === "NORMAL" ? "✅ 通过" : a.prescription.review_outcome === "WARNING" ? "⚠️ 警告" : "❌ 驳回"}
                </div>
              )}
            </div>
            <div className="flex gap-2 flex-shrink-0">
              {a.status === "CONFIRMED" && (
                <button onClick={() => start(a.id)} className="bg-blue-600 text-white px-3 py-1 rounded text-sm">开始看诊</button>
              )}
              {a.status === "IN_CONSULTATION" && (
                <Link to={`/doctor/prescription/${a.id}`} className="bg-green-600 text-white px-3 py-1 rounded text-sm">开处方</Link>
              )}
              {a.status === "DISPENSING" && (
                <button onClick={() => dispense(a.id)} className="bg-orange-500 text-white px-3 py-1 rounded text-sm">确认取药</button>
              )}
              {a.prescription?.id && a.status !== "IN_CONSULTATION" && a.status !== "CONFIRMED" && (
                <Link to={`/doctor/review/${a.prescription.id}`} className="text-blue-600 underline text-sm">详情</Link>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
