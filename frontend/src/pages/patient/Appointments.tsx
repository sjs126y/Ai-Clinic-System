import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { patientApi } from "../../api/patient";
import { statusLabel, statusColor } from "../../components/StatusBadge";
import Loading from "../../components/Loading";

interface Schedule { id: number; date: string; period: string; available: number; }
interface MyAppt { id: number; doctor_id: number; department_id: number; scheduled_date: string; period: string; status: string; block_count: number; created_at: string; doctor?: { user?: { name?: string } }; department?: { name?: string }; }

export default function Appointments() {
  const [search] = useSearchParams();
  const doctorId = Number(search.get("doctor"));
  const doctorName = search.get("name") || "";
  const deptId = Number(search.get("dept"));
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [myAppts, setMyAppts] = useState<MyAppt[]>([]);
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    patientApi.getMyAppointments().then(r => { setMyAppts(r.data); setLoading(false); });
    if (doctorId) patientApi.getSchedules(doctorId, { days: 7 }).then(r => setSchedules(r.data));
  }, [doctorId]);

  const book = async (schedId: number, date: string, period: string) => {
    try {
      await patientApi.createAppointment({ doctor_id: doctorId, department_id: deptId, schedule_id: schedId, scheduled_date: date, period });
      setMsg("预约成功！");
      patientApi.getSchedules(doctorId, { days: 7 }).then(r => setSchedules(r.data));
      patientApi.getMyAppointments().then(r => setMyAppts(r.data));
    } catch { setMsg("预约失败，可能已约满"); }
  };

  return (
    <div className="space-y-6">
      {msg && <div className="bg-green-50 text-green-700 px-4 py-2 rounded-lg">{msg}</div>}
      {doctorId ? (
        <>
          <h2 className="text-xl font-bold">选择时段 — {doctorName}</h2>
          <div className="grid grid-cols-3 md:grid-cols-5 gap-3">
            {schedules.map(s => (
              <button key={s.id} onClick={() => book(s.id, s.date, s.period)}
                disabled={s.available <= 0}
                className={`p-3 rounded-lg border text-sm ${s.available > 0 ? "border-blue-200 hover:border-blue-500 hover:bg-blue-50" : "bg-gray-100 text-gray-400 cursor-not-allowed"}`}>
                <div className="font-medium">{s.date}</div>
                <div>{s.period === "AM" ? "上午" : "下午"}</div>
                <div className="text-xs text-gray-400">余{s.available}</div>
              </button>
            ))}
          </div>
        </>
      ) : (
        <>
          <h2 className="text-xl font-bold">我的预约</h2>
          {loading && <Loading />}
          {!loading && myAppts.length === 0 && (
            <div className="text-center py-12 text-gray-400">暂无预约，请先选择科室和医生</div>
          )}
          {myAppts.map(a => (
            <div key={a.id} className="border rounded-lg p-4 flex justify-between items-start">
              <div className="space-y-1">
                <div className="flex items-center gap-3">
                  <span className="font-semibold">{a.scheduled_date} {a.period === "AM" ? "上午" : "下午"}</span>
                  <span className={`px-2 py-0.5 rounded text-xs font-medium ${statusColor(a.status)}`}>{statusLabel(a.status)}</span>
                </div>
                <div className="text-sm text-gray-500">
                  {a.department?.name && <span>科室: {a.department.name}</span>}
                  {a.doctor?.user?.name && <span className="ml-3">医生: {a.doctor.user.name}</span>}
                  {a.block_count > 0 && <span className="ml-3 text-red-500">AI 驳回 {a.block_count} 次</span>}
                </div>
                {a.created_at && <div className="text-xs text-gray-400">创建于 {new Date(a.created_at).toLocaleString()}</div>}
              </div>
              {a.status === "CONFIRMED" && (
                <button
                  onClick={async () => {
                    try { await patientApi.cancelAppointment(a.id); patientApi.getMyAppointments().then(r => setMyAppts(r.data)); } catch { setMsg("取消失败"); }
                  }}
                  className="text-red-500 text-sm hover:text-red-700 flex-shrink-0"
                >
                  取消预约
                </button>
              )}
            </div>
          ))}
        </>
      )}
    </div>
  );
}
