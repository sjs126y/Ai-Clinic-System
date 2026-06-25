import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { doctorApi } from "../../api/doctor";
import { statusLabel, statusColor } from "../../components/StatusBadge";
import Loading from "../../components/Loading";

interface Appt {
  id: number;
  patient: { name: string; gender?: string; id?: number };
  scheduled_date: string;
  period: string;
  status: string;
  block_count?: number;
  triage_result?: { summary?: string; urgency?: string; recommended_department?: string; red_flags_checked?: string[] };
  prescription?: { id: number; review_outcome: string };
}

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
                {a.patient?.gender && <span className="text-xs text-gray-400">{a.patient.gender === "M" ? "男" : "女"}</span>}
                <span className="text-sm text-gray-500">{a.scheduled_date} {a.period === "AM" ? "上午" : "下午"}</span>
                <span className={`px-2 py-0.5 rounded text-xs font-medium ${statusColor(a.status)}`}>{statusLabel(a.status)}</span>
                {a.triage_result?.urgency && a.triage_result.urgency !== "low" && (
                  <span className={`text-xs px-1.5 py-0.5 rounded ${a.triage_result.urgency === "emergency" ? "bg-red-100 text-red-600" : "bg-orange-100 text-orange-600"}`}>
                    {a.triage_result.urgency === "emergency" ? "紧急" : "需关注"}
                  </span>
                )}
              </div>
              {a.triage_result?.summary && (
                <div className="text-xs text-gray-500">AI 预问诊: {a.triage_result.summary.slice(0, 80)}</div>
              )}
              {a.triage_result?.red_flags_checked && a.triage_result.red_flags_checked.length > 0 && (
                <div className="text-xs text-gray-400">红旗筛查: {a.triage_result.red_flags_checked.join("、")}</div>
              )}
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
