import { useEffect, useState } from "react";
import { useSearchParams, useNavigate, Link } from "react-router-dom";
import { patientApi } from "../../api/patient";
import { statusLabel, statusColor } from "../../components/StatusBadge";
import Loading from "../../components/Loading";

interface Slot { id: number; date: string; period: string; available: number; }
interface MyAppt { id: number; doctor_id: number; department_id: number; scheduled_date: string; period: string; status: string; block_count: number; created_at: string; doctor?: { user?: { name?: string } }; department?: { name?: string }; }

const WEEKDAYS = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];

export default function Appointments() {
  const [search] = useSearchParams();
  const doctorId = Number(search.get("doctor"));
  const doctorName = search.get("name") || "";
  const deptId = Number(search.get("dept"));
  const [slots, setSlots] = useState<Slot[]>([]);
  const [myAppts, setMyAppts] = useState<MyAppt[]>([]);
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    setLoading(true);
    patientApi.getMyAppointments().then(r => { setMyAppts(r.data); setLoading(false); });
    if (doctorId) patientApi.getSchedules(doctorId, { days: 7 }).then(r => setSlots(r.data));
  }, [doctorId]);

  const book = async (schedId: number, date: string, period: string) => {
    try {
      const res = await patientApi.createAppointment({ doctor_id: doctorId, department_id: deptId, schedule_id: schedId, scheduled_date: date, period });
      const newId = res.data.id;
      // 预约后跳转到详情页
      if (newId) {
        navigate(`/patient/appointments/${newId}`);
      } else {
        navigate("/patient/appointments");
      }
    } catch (e: any) {
      const detail = e?.response?.data?.detail;
      setMsg(detail || "预约失败，请重试");
    }
  };

  // Group slots by date
  const slotGroups: Record<string, Slot[]> = {};
  slots.forEach(s => {
    if (!slotGroups[s.date]) slotGroups[s.date] = [];
    slotGroups[s.date].push(s);
  });

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      {msg && <div className={`px-4 py-3 rounded-xl text-sm ${msg.includes("失败") || msg.includes("错误") ? "bg-red-50 text-red-700" : "bg-green-50 text-green-700"}`}>{msg}</div>}

      {doctorId ? (
        <>
          <div className="mb-6">
            <h2 className="text-2xl font-bold text-gray-800">选择时段</h2>
            <p className="text-gray-400 text-sm mt-1">{doctorName} · 未来 7 天</p>
          </div>
          <div className="space-y-4">
            {Object.keys(slotGroups).sort().map(date => {
              const d = new Date(date);
              const label = `${date} ${WEEKDAYS[d.getDay()]}`;
              const slotsForDay = slotGroups[date];
              return (
                <div key={date} className="bg-white rounded-2xl border border-gray-100 p-4">
                  <h3 className="font-medium text-gray-700 mb-3">{label}</h3>
                  <div className="flex gap-3">
                    {slotsForDay.map(s => (
                      <button
                        key={s.id}
                        onClick={() => book(s.id, s.date, s.period)}
                        disabled={s.available <= 0}
                        className={`flex-1 py-3 px-4 rounded-xl text-sm font-medium transition-all ${
                          s.available > 0
                            ? "bg-blue-50 text-blue-700 hover:bg-blue-100 border border-blue-200"
                            : "bg-gray-50 text-gray-300 cursor-not-allowed border border-gray-100"
                        }`}
                      >
                        <div>{s.period === "AM" ? "上午" : "下午"}</div>
                        <div className="text-xs mt-0.5 opacity-70">
                          {s.available > 0 ? `余 ${s.available}` : "已满"}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </>
      ) : (
        <>
          <div className="mb-6">
            <h2 className="text-2xl font-bold text-gray-800">我的预约</h2>
          </div>
          {loading && <Loading />}
          {!loading && myAppts.length === 0 && (
            <div className="text-center py-16">
              <p className="text-4xl mb-3">📋</p>
              <p className="text-gray-400">暂无预约</p>
              <p className="text-gray-300 text-sm mt-1">选择科室和医生开始预约</p>
            </div>
          )}
          <div className="space-y-3">
            {myAppts.filter(a => a.status !== "CANCELLED").map(a => (
              <div
                key={a.id}
                onClick={() => navigate(`/patient/appointments/${a.id}`)}
                className="bg-white rounded-2xl border border-gray-100 p-4 flex items-center justify-between hover:shadow-md hover:border-blue-100 transition-all cursor-pointer"
              >
                <div className="flex items-center gap-4 min-w-0">
                  <div className="w-10 h-10 rounded-xl bg-blue-50 flex items-center justify-center text-blue-500 text-sm font-bold flex-shrink-0">
                    {a.period === "AM" ? "上" : "下"}
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-gray-800">{a.scheduled_date}</span>
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${statusColor(a.status)}`}>
                        {statusLabel(a.status)}
                      </span>
                    </div>
                    <div className="text-sm text-gray-500 mt-0.5">
                      {a.department?.name && <span>{a.department.name}</span>}
                      {a.doctor?.user?.name && <span className="ml-2">· {a.doctor.user.name}</span>}
                    </div>
                    {a.block_count > 0 && <div className="text-xs text-red-500 mt-0.5">AI 驳回 {a.block_count} 次</div>}
                  </div>
                </div>
                {a.status === "PENDING" && (
                  <div className="flex gap-1 flex-shrink-0 ml-3">
                    <button
                      onClick={async (e) => {
                        e.stopPropagation();
                        try {
                          await patientApi.cancelAppointment(a.id);
                          const r = await patientApi.getMyAppointments();
                          setMyAppts(r.data);
                        } catch { setMsg("取消失败"); }
                      }}
                      className="text-gray-400 hover:text-red-500 text-xs px-2 py-1"
                    >
                      取消
                    </button>
                    <button
                      onClick={async (e) => {
                        e.stopPropagation();
                        try {
                          const r = await patientApi.createPayment({ appointment_id: a.id, type: "registration" });
                          const p = r.data;
                          const params = new URLSearchParams({ trade_no: p.trade_no, amount: String(p.amount), subject: "挂号费" });
                          navigate(`/patient/payment/${p.id}?${params.toString()}`);
                        } catch (e: any) { setMsg(e?.response?.data?.detail || "创建支付失败"); }
                      }}
                      className="bg-orange-500 text-white px-3 py-1.5 rounded-lg text-xs font-medium"
                    >
                      💳 支付
                    </button>
                  </div>
                )}
                {a.status === "CONFIRMED" && (
                  <button
                    onClick={async (e) => {
                      e.stopPropagation();
                      try {
                        await patientApi.cancelAppointment(a.id);
                        const r = await patientApi.getMyAppointments();
                        setMyAppts(r.data);
                      } catch { setMsg("取消失败"); }
                    }}
                    className="text-gray-400 hover:text-red-500 text-sm flex-shrink-0 ml-3 transition-colors"
                  >
                    取消
                  </button>
                )}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
