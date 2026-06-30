import { useEffect, useState } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { patientApi } from "../../api/patient";
import { statusLabel, statusColor } from "../../components/StatusBadge";
import Loading from "../../components/Loading";

const ITEM_STYLE: Record<string, { icon: string; bg: string; border: string }> = {
  drug: { icon: "💊", bg: "bg-blue-50", border: "border-blue-200" },
  exam: { icon: "🔬", bg: "bg-purple-50", border: "border-purple-200" },
  infusion: { icon: "💧", bg: "bg-cyan-50", border: "border-cyan-200" },
  therapy: { icon: "🟡", bg: "bg-amber-50", border: "border-amber-200" },
  referral: { icon: "🔴", bg: "bg-red-50", border: "border-red-200" },
};

interface DoctorInfo {
  id: number; title: string; specialty?: string;
  user?: { name: string; gender?: string };
  department?: { name: string };
}
interface PrescriptionInfo {
  id: number; review_outcome?: string; review_score?: number; review_detail?: any;
  items?: { drug_name: string; dosage: string; frequency: string; duration?: string; type: string; extra?: any }[];
  created_at: string;
}
interface VisitInfo {
  id: number; diagnosis?: string; chief_complaint?: string; physical_exam?: string; notes?: string; created_at: string;
}
interface ApptDetail {
  id: number; doctor_id: number; department_id: number;
  scheduled_date: string; period: string; status: string;
  block_count: number; created_at: string;
  doctor?: DoctorInfo; department?: { name: string };
  prescription?: PrescriptionInfo;
  visit_record?: VisitInfo;
  triage_result?: { recovery_guidance?: { follow_up?: { suggested_date?: string; reason?: string }; medication_reminders?: any[]; dietary_restrictions?: any[] } };
}

const STATUS_FLOW = [
  { key: "PENDING", label: "待预约", desc: "等待选择医生时段" },
  { key: "TRIAGE", label: "AI预问诊", desc: "AI 正在采集症状信息" },
  { key: "CONFIRMED", label: "已预约", desc: "预约确认，等待就诊" },
  { key: "IN_CONSULTATION", label: "就诊中", desc: "医生正在看诊" },
  { key: "PRESCRIPTION_REVIEW", label: "AI 审核", desc: "处方正在 AI 审核中" },
  { key: "DISPENSING", label: "开药中", desc: "准备药品" },
  { key: "DISPENSED", label: "已取药", desc: "药品已发放" },
  { key: "RECOVERY", label: "康复指导", desc: "AI 康复建议已生成" },
];

export default function AppointmentDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [detail, setDetail] = useState<ApptDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!id) return;
    patientApi.getAppointmentDetail(Number(id))
      .then(r => { setDetail(r.data); setLoading(false); })
      .catch((e: any) => { setError(e?.response?.data?.detail || "无法加载预约详情"); setLoading(false); });
  }, [id]);

  const cancel = async () => {
    if (!detail) return;
    try {
      await patientApi.cancelAppointment(detail.id);
      setDetail({ ...detail, status: "CANCELLED" });
    } catch (e: any) { setError(e?.response?.data?.detail || "取消失败"); }
  };

  const pickup = async () => {
    if (!detail) return;
    try {
      await patientApi.pickupAppointment(detail.id);
      setDetail({ ...detail, status: "DISPENSED" });
    } catch (e: any) { setError(e?.response?.data?.detail || "取药确认失败"); }
  };

  const pay = async (type: string) => {
    if (!detail) return;
    try {
      const r = await patientApi.createPayment({ appointment_id: detail.id, type });
      const p = r.data;
      const params = new URLSearchParams({
        trade_no: p.trade_no,
        amount: String(p.amount),
        subject: type === "registration" ? "挂号费" : "药费",
      });
      navigate(`/patient/payment/${p.id}?${params.toString()}`);
    } catch (e: any) {
      setError(e?.response?.data?.detail || "创建支付失败");
    }
  };

  if (loading) return <Loading />;
  if (error || !detail) {
    return (
      <div className="max-w-2xl mx-auto text-center py-20">
        <p className="text-gray-400">{error || "预约不存在"}</p>
        <Link to="/patient/appointments" className="text-blue-500 mt-3 inline-block">← 返回</Link>
      </div>
    );
  }

  const d = detail;
  const statusIdx = STATUS_FLOW.findIndex(s => s.key === d.status);

  return (
    <div className="max-w-2xl mx-auto">
      <Link to="/patient/appointments" className="text-sm text-blue-500 hover:text-blue-700 mb-4 inline-block">
        ← 我的预约
      </Link>

      {/* Status Timeline */}
      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 mb-5">
        <h3 className="text-sm font-medium text-gray-400 uppercase tracking-wide mb-4">就诊进度</h3>
        <div className="flex items-center flex-wrap gap-2">
          {STATUS_FLOW.map((s, i) => (
            <div key={s.key} className="flex items-center gap-2">
              <div className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium ${
                i <= statusIdx
                  ? "bg-blue-50 text-blue-700 border border-blue-200"
                  : "bg-gray-50 text-gray-300 border border-gray-100"
              }`}>
                <span className={`w-2 h-2 rounded-full ${i <= statusIdx ? "bg-blue-500" : "bg-gray-300"}`} />
                {s.label}
              </div>
              {i < STATUS_FLOW.length - 1 && (
                <div className={`w-4 h-0.5 ${i < statusIdx ? "bg-blue-300" : "bg-gray-200"}`} />
              )}
            </div>
          ))}
        </div>
        <p className="text-xs text-gray-400 mt-3">
          {STATUS_FLOW[Math.max(0, statusIdx)]?.desc}
        </p>
      </div>

      {/* Core Info */}
      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 mb-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-bold text-gray-800">预约信息</h3>
          <span className={`px-3 py-1 rounded-full text-xs font-medium ${statusColor(d.status)}`}>
            {statusLabel(d.status)}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-4 text-sm">
          <div>
            <span className="text-gray-400">预约日期</span>
            <p className="font-medium text-gray-700">{d.scheduled_date}</p>
          </div>
          <div>
            <span className="text-gray-400">时段</span>
            <p className="font-medium text-gray-700">{d.period === "AM" ? "上午" : "下午"}</p>
          </div>
          <div>
            <span className="text-gray-400">科室</span>
            <p className="font-medium text-gray-700">{d.department?.name || "-"}</p>
          </div>
          <div>
            <span className="text-gray-400">创建时间</span>
            <p className="font-medium text-gray-700">
              {d.created_at ? new Date(d.created_at).toLocaleDateString("zh-CN") : "-"}
            </p>
          </div>
        </div>
      </div>

      {/* Doctor Info */}
      {d.doctor && (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 mb-5">
          <h3 className="text-sm font-medium text-gray-400 uppercase tracking-wide mb-3">主治医生</h3>
          <Link
            to={`/patient/doctors/${d.doctor_id}`}
            className="flex items-center gap-4 hover:bg-gray-50 rounded-xl p-2 -m-2 transition-colors"
          >
            <div className="w-12 h-12 rounded-xl bg-blue-50 flex items-center justify-center text-blue-500 font-bold text-lg flex-shrink-0">
              {d.doctor.user?.name?.[0]}
            </div>
            <div>
              <p className="font-semibold text-gray-800">{d.doctor.user?.name}</p>
              <p className="text-sm text-gray-500">{d.doctor.title}</p>
            </div>
          </Link>
        </div>
      )}

      {/* Visit Record */}
      {d.visit_record && (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 mb-5">
          <h3 className="text-sm font-medium text-gray-400 uppercase tracking-wide mb-3">📋 就诊记录</h3>
          {d.visit_record.diagnosis && (
            <p className="text-gray-700 font-semibold mb-2">诊断：{d.visit_record.diagnosis}</p>
          )}
          <div className="grid grid-cols-2 gap-3 text-sm">
            {d.visit_record.chief_complaint && (
              <div><span className="text-gray-400">主诉</span><p className="text-gray-600">{d.visit_record.chief_complaint}</p></div>
            )}
            {d.visit_record.physical_exam && (
              <div><span className="text-gray-400">查体</span><p className="text-gray-600">{d.visit_record.physical_exam}</p></div>
            )}
          </div>
          {d.visit_record.notes && <p className="text-sm text-gray-500 mt-2 bg-yellow-50 rounded-lg px-3 py-2">📝 {d.visit_record.notes}</p>}
          {d.visit_record.created_at && (
            <p className="text-xs text-gray-400 mt-2">就诊时间：{new Date(d.visit_record.created_at).toLocaleString("zh-CN")}</p>
          )}
        </div>
      )}

      {/* Prescription */}
      {d.prescription && d.prescription.items && d.prescription.items.length > 0 && (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6 mb-5">
          <h3 className="text-sm font-medium text-gray-400 uppercase tracking-wide mb-3">💊 医嘱</h3>
          <div className="space-y-1.5">
            {d.prescription.items.map((m, i) => {
              const t = (m.type || "drug") as keyof typeof ITEM_STYLE;
              const s = ITEM_STYLE[t] || ITEM_STYLE.drug;
              const extra = m.extra || {};
              return (
                <div key={i} className={`text-sm rounded-lg px-3 py-2 ${s.bg} border ${s.border}`}>
                  <span className="inline-flex items-center gap-1.5">
                    <span>{s.icon}</span>
                    <span className="font-medium text-gray-800">{m.drug_name}</span>
                  </span>
                  <span className="text-gray-400 ml-2">
                    {t === "drug" && `${m.dosage} · ${m.frequency}${m.duration ? ` · ${m.duration}` : ""}`}
                    {t === "exam" && (extra.note || extra.body_part ? `${extra.body_part || ""}${extra.note ? ` · ${extra.note}` : ""}` : "")}
                    {t === "infusion" && `${m.dosage} · ${m.frequency}${extra.rate ? ` · ${extra.rate}` : ""}`}
                    {t === "therapy" && `${extra.method || ""}${extra.frequency ? ` · ${extra.frequency}` : ""}`}
                    {t === "referral" && `${extra.dept || ""}${extra.reason ? ` — ${extra.reason}` : ""}`}
                  </span>
                </div>
              );
            })}
          </div>
          {d.prescription && d.prescription.review_outcome && (
            <div>
              <p className={`text-sm mt-3 px-3 py-2 rounded-lg ${d.prescription.review_outcome === "NORMAL" ? "bg-green-50 text-green-700" : d.prescription.review_outcome === "WARNING" ? "bg-yellow-50 text-yellow-700" : "bg-red-50 text-red-700"}`}>
                AI 审核：{d.prescription.review_outcome}{d.prescription.review_score != null ? ` (${d.prescription.review_score}/10)` : ""}
              </p>
              {/* 三辩详情 */}
              {d.prescription.review_detail?.a_conclusion && (
                <details className="mt-2 bg-white rounded-xl border border-gray-100 p-3">
                  <summary className="text-xs text-blue-600 cursor-pointer font-medium">查看 AI 审核详情</summary>
                  <div className="mt-2 space-y-2 text-xs">
                    {(["a_conclusion", "b_conclusion", "c_conclusion"] as const).map((key, i) => {
                      const labels = ["审核官初审", "反驳官挑战", "裁判官裁决"];
                      const pres = d.prescription;
                      if (!pres?.review_detail?.[key]) return null;
                      const data = pres.review_detail[key];
                      const issues = data?.issues || data?.findings || [];
                      const summary = data?.summary || data?.conclusion || "";
                      const risk = data?.risk_level || data?.risk || "";
                      return (
                        <div key={key}>
                          <p className="font-medium text-gray-600 mb-1">{labels[i]}{risk ? ` (${risk})` : ""}</p>
                          {Array.isArray(issues) && issues.length > 0 && (
                            <ul className="list-disc pl-4 space-y-0.5">{issues.map((iss: any, j: number) => (
                              <li key={j} className="text-gray-500">{typeof iss === "string" ? iss : (iss.description || iss.issue || iss.drug_pair || JSON.stringify(iss))}</li>
                            ))}</ul>
                          )}
                          {summary && <p className="text-gray-500 italic mt-1">{summary}</p>}
                        </div>
                      );
                    })}
                  </div>
                </details>
              )}
            </div>
          )}
        </div>
      )}

      {/* AI Review Info */}
      {d.block_count > 0 && (
        <div className="bg-red-50 rounded-2xl border border-red-100 p-4 mb-5">
          <p className="text-sm text-red-700">
            ⚠️ AI 处方审核已驳回 {d.block_count} 次，请等待医生重新开方
          </p>
        </div>
      )}

      {/* Recovery Guidance */}
      {d.status === "RECOVERY" && d.triage_result?.recovery_guidance && (
        <div className="bg-teal-50 rounded-2xl border border-teal-100 p-5 mb-5">
          <h3 className="font-semibold text-teal-800 mb-3">🏥 AI 康复指导</h3>
          {d.triage_result.recovery_guidance.medication_reminders && (
            <div className="mb-3">
              <p className="text-sm font-medium text-teal-700 mb-1">💊 用药提醒</p>
              <div className="space-y-1">
                {(d.triage_result.recovery_guidance.medication_reminders as any[]).map((r: any, i: number) => (
                  <p key={i} className="text-sm text-teal-600 ml-2">
                    · {r.drug}：{r.dosage} — {r.timing}{r.note ? `（${r.note}）` : ""}
                  </p>
                ))}
              </div>
            </div>
          )}
          {d.triage_result.recovery_guidance.dietary_restrictions && (
            <div className="mb-3">
              <p className="text-sm font-medium text-teal-700 mb-1">🍽 饮食禁忌</p>
              {(d.triage_result.recovery_guidance.dietary_restrictions as any[]).map((r: any, i: number) => (
                <p key={i} className="text-sm text-teal-600 ml-2">· {r.restriction} — {r.reason}</p>
              ))}
            </div>
          )}
          {d.triage_result.recovery_guidance.follow_up && (
            <div className="bg-white rounded-xl p-3 border border-teal-200">
              <p className="text-sm font-medium text-teal-700">📅 复诊建议</p>
              <p className="text-sm text-teal-600 mt-1">
                {d.triage_result.recovery_guidance.follow_up.suggested_date && `${d.triage_result.recovery_guidance.follow_up.suggested_date}`}
                {d.triage_result.recovery_guidance.follow_up.reason && ` — ${d.triage_result.recovery_guidance.follow_up.reason}`}
              </p>
            </div>
          )}
        </div>
      )}

      {/* Actions */}
      <div className="flex gap-3 flex-wrap">
        {/* TRIAGE 状态 — 取消预问诊 */}
        {d.status === "TRIAGE" && (
          <button onClick={cancel} className="flex-1 border border-red-200 text-red-600 py-4 rounded-xl text-sm font-medium hover:bg-red-50 transition-colors">
            取消预问诊
          </button>
        )}
        {/* 支付挂号费 — PENDING 状态 */}
        {d.status === "PENDING" && (
          <>
            <button onClick={cancel} className="flex-1 border border-red-200 text-red-600 py-4 rounded-xl text-sm font-medium hover:bg-red-50 transition-colors">
              取消预约
            </button>
            <button onClick={() => pay("registration")} className="flex-1 bg-orange-600 text-white py-4 rounded-xl text-sm font-medium hover:bg-orange-700 transition-colors shadow-sm">
              💳 支付挂号费 ¥10.00
            </button>
          </>
        )}
        {/* 支付药费 — DISPENSING 状态 */}
        {d.status === "DISPENSING" && (
          <>
            <button
              onClick={() => pay("medicine")}
              className="flex-1 bg-orange-600 text-white py-4 rounded-xl text-sm font-medium hover:bg-orange-700 transition-colors shadow-sm"
            >
              💳 支付药费
            </button>
            <button
              onClick={pickup}
              className="flex-1 bg-green-600 text-white py-4 rounded-xl text-sm font-medium hover:bg-green-700 transition-colors shadow-sm"
            >
              ✅ 确认已取药
            </button>
          </>
        )}
        {d.status === "RECOVERY" && (
          <Link
            to={`/patient/triage?message=复诊`}
            className="flex-1 text-center bg-teal-600 text-white py-4 rounded-xl text-sm font-medium hover:bg-teal-700 transition-colors shadow-sm"
          >
            🔄 一键复诊
          </Link>
        )}
        {d.status === "CONFIRMED" && (
          <button
            onClick={cancel}
            className="flex-1 border border-red-200 text-red-600 py-3 rounded-xl text-sm font-medium hover:bg-red-50 transition-colors"
          >
            取消预约
          </button>
        )}
        <Link
          to="/patient/departments"
          className="flex-1 text-center bg-blue-600 text-white py-3 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors"
        >
          继续预约
        </Link>
      </div>
    </div>
  );
}
