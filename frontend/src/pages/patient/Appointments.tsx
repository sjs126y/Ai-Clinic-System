import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { patientApi } from "../../api/patient";

interface Schedule { id: number; date: string; period: string; available: number; }
interface MyAppt { id: number; doctor_id: number; scheduled_date: string; period: string; status: string; }

export default function Appointments() {
  const [search] = useSearchParams();
  const doctorId = Number(search.get("doctor"));
  const doctorName = search.get("name") || "";
  const deptId = Number(search.get("dept"));

  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [myAppts, setMyAppts] = useState<MyAppt[]>([]);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    patientApi.getMyAppointments().then(r => setMyAppts(r.data));
    if (doctorId) patientApi.getSchedules(doctorId).then(r => setSchedules(r.data));
  }, [doctorId]);

  const book = async (schedId: number, date: string, period: string) => {
    try {
      await patientApi.createAppointment({ doctor_id: doctorId, department_id: deptId, schedule_id: schedId, scheduled_date: date, period });
      setMsg("预约成功!");
      patientApi.getSchedules(doctorId).then(r => setSchedules(r.data));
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
          {myAppts.length === 0 && <p className="text-gray-400">暂无预约。请先选择科室和医生。</p>}
          {myAppts.map(a => (
            <div key={a.id} className="border rounded-lg p-4 flex justify-between items-center">
              <div>
                <span className="font-semibold">{a.scheduled_date} {a.period === "AM" ? "上午" : "下午"}</span>
              </div>
              <span className={`px-2 py-1 rounded text-xs font-medium ${
                a.status === "CONFIRMED" ? "bg-blue-100 text-blue-700" :
                a.status === "DISPENSED" ? "bg-green-100 text-green-700" :
                "bg-gray-100 text-gray-600"
              }`}>{a.status}</span>
            </div>
          ))}
        </>
      )}
    </div>
  );
}
