import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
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
  triage_result?: { summary?: string; urgency?: string; red_flags_checked?: string[] };
  prescription?: { id: number; review_outcome: string };
}

export default function Dashboard() {
  const [appts, setAppts] = useState<Appt[]>([]);
  const [loading, setLoading] = useState(false);
  const [msg, setMsg] = useState("");
  const [filter, setFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const nav = useNavigate();

  const load = () => {
    setLoading(true);
    doctorApi.getAppointments().then(r => { setAppts(r.data); setLoading(false); });
  };
  useEffect(() => {
    load();
    // 每 30 秒自动刷新，新患者预约后医生无需手动刷新
    const timer = setInterval(load, 30_000);
    return () => clearInterval(timer);
  }, []);

  const act = async (fn: () => Promise<any>, label: string) => {
    try { await fn(); setMsg(`操作成功：${label}`); load(); }
    catch { setMsg(`操作失败：${label}`); }
  };

  const urgencyBadge = (u: string) => {
    if (u === "emergency") return "bg-red-100 text-red-700";
    if (u === "high") return "bg-orange-100 text-orange-700";
    return "bg-gray-100 text-gray-500";
  };

  const filtered = appts.filter(a => {
    if (filter && !(a.patient?.name || "").includes(filter)) return false;
    if (statusFilter && a.status !== statusFilter) return false;
    return true;
  });

  return (
    <div className="max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-gray-800">今日看诊</h2>
          <p className="text-sm text-gray-400 mt-1">共 {appts.length} 位患者{filtered.length !== appts.length ? `（筛选 ${filtered.length} 位）` : ""}</p>
        </div>
        <Link to="/doctor/schedules" className="text-blue-500 hover:text-blue-700 text-sm font-medium transition-colors">
          查看排班 →
        </Link>
      </div>

      {/* Search & Filter */}
      <div className="flex gap-3 mb-4">
        <input
          className="flex-1 border border-gray-200 rounded-xl px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
          placeholder="搜索患者姓名..."
          value={filter}
          onChange={e => setFilter(e.target.value)}
        />
        <select
          className="border border-gray-200 rounded-xl px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
          value={statusFilter}
          onChange={e => setStatusFilter(e.target.value)}
        >
          <option value="">全部状态</option>
          <option value="CONFIRMED">已预约</option>
          <option value="IN_CONSULTATION">就诊中</option>
          <option value="PRESCRIPTION_REVIEW">AI审核中</option>
          <option value="DISPENSING">开药中</option>
          <option value="DISPENSED">已取药</option>
          <option value="RECOVERY">康复指导</option>
        </select>
      </div>

      {msg && (
        <div className={`px-4 py-3 rounded-xl text-sm mb-4 ${msg.includes("失败") ? "bg-red-50 text-red-700" : "bg-green-50 text-green-700"}`}>
          {msg}
        </div>
      )}

      {loading ? <Loading /> : filtered.length === 0 ? (
        <div className="text-center py-20">
          <p className="text-4xl mb-3">📋</p>
          <p className="text-gray-400">暂无患者预约</p>
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map(a => (
            <div key={a.id} className="bg-white rounded-2xl border border-gray-100 p-5 shadow-sm hover:shadow-md transition-shadow">
              {/* Top row: patient info + actions */}
              <div className="flex items-start justify-between">
                <div className="flex items-start gap-4 min-w-0">
                  <div className="w-12 h-12 rounded-xl bg-blue-50 flex items-center justify-center text-blue-500 font-bold text-lg flex-shrink-0">
                    {a.patient?.name?.[0] || "?"}
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-gray-800">{a.patient?.name || "未知"}</span>
                      {a.patient?.gender && (
                        <span className="text-xs text-gray-400">{a.patient.gender === "M" ? "男" : "女"}</span>
                      )}
                      <span className="text-sm text-gray-500">{a.scheduled_date} {a.period === "AM" ? "上午" : "下午"}</span>
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${statusColor(a.status)}`}>
                        {statusLabel(a.status)}
                      </span>
                    </div>
                    {/* AI triage */}
                    {a.triage_result?.urgency && (
                      <span className={`inline-block text-xs px-1.5 py-0.5 rounded mt-1 ${urgencyBadge(a.triage_result.urgency)}`}>
                        {a.triage_result.urgency === "emergency" ? "🚨 紧急" : a.triage_result.urgency === "high" ? "⚠️ 需关注" : "普通"}
                      </span>
                    )}
                    {a.triage_result?.summary && (
                      <p className="text-sm text-gray-500 mt-1 line-clamp-2">AI 预问诊: {a.triage_result.summary}</p>
                    )}
                    {a.triage_result?.red_flags_checked && a.triage_result.red_flags_checked.length > 0 && (
                      <div className="flex flex-wrap gap-1 mt-1">
                        {a.triage_result.red_flags_checked.map(rf => (
                          <span key={rf} className="text-xs bg-green-50 text-green-600 px-1.5 py-0.5 rounded">✅ {rf}</span>
                        ))}
                      </div>
                    )}
                    {/* Review status */}
                    {a.block_count ? <p className="text-xs text-red-500 mt-1">⚠️ AI 已驳回 {a.block_count} 次</p> : null}
                    {a.prescription?.review_outcome && (
                      <p className="text-xs mt-1">
                        AI 审核:{" "}
                        {a.prescription.review_outcome === "NORMAL" ? "✅ 通过" : a.prescription.review_outcome === "WARNING" ? "⚠️ 警告" : "❌ 驳回"}
                      </p>
                    )}
                  </div>
                </div>

                {/* Action buttons */}
                <div className="flex gap-2 flex-shrink-0 ml-3">
                  {a.status === "CONFIRMED" && (
                    <button
                      onClick={async () => {
                        try {
                          await doctorApi.startConsultation(a.id);
                          nav(`/doctor/prescription/${a.id}`);
                        } catch { setMsg("操作失败：开始看诊"); }
                      }}
                      className="bg-blue-600 text-white px-4 py-2 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors"
                    >
                      开始看诊
                    </button>
                  )}
                  {a.status === "IN_CONSULTATION" && (
                    <div className="flex flex-col gap-1">
                      {a.block_count > 0 && a.prescription?.id && (
                        <Link
                          to={`/doctor/review/${a.prescription.id}`}
                          className="border border-red-200 text-red-600 px-4 py-2 rounded-xl text-sm hover:bg-red-50 transition-colors text-center"
                        >
                          查看驳回详情
                        </Link>
                      )}
                      <Link
                        to={`/doctor/prescription/${a.id}`}
                        className="bg-green-600 text-white px-4 py-2 rounded-xl text-sm font-medium hover:bg-green-700 transition-colors text-center"
                      >
                        开处方
                      </Link>
                    </div>
                  )}
                  {a.status === "PRESCRIPTION_REVIEW" && a.prescription?.id && (
                    <Link
                      to={`/doctor/review/${a.prescription.id}`}
                      className="bg-yellow-500 text-white px-4 py-2 rounded-xl text-sm font-medium hover:bg-yellow-600 transition-colors text-center"
                    >
                      AI 审核中...
                    </Link>
                  )}
                  {a.prescription?.id && !["IN_CONSULTATION", "CONFIRMED", "PRESCRIPTION_REVIEW"].includes(a.status) && (
                    <Link
                      to={`/doctor/review/${a.prescription.id}`}
                      className="border border-gray-200 text-gray-600 px-4 py-2 rounded-xl text-sm hover:bg-gray-50 transition-colors text-center"
                    >
                      审核详情
                    </Link>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
