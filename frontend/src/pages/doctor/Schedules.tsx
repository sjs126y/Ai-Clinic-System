import { useEffect, useState, useMemo } from "react";
import { doctorApi } from "../../api/doctor";
import Loading from "../../components/Loading";

interface Sched {
  id: number;
  doctor_id: number;
  date: string;
  period: string;
  max_patients: number;
  booked_count: number;
}

const WEEKDAYS = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];

function fmtDate(dateStr: string): string {
  const d = new Date(dateStr + "T00:00:00");
  return `${d.getMonth() + 1}月${d.getDate()}日 ${WEEKDAYS[d.getDay()]}`;
}

function barColor(ratio: number): string {
  if (ratio >= 1) return "bg-red-400";
  if (ratio >= 0.7) return "bg-amber-400";
  if (ratio >= 0.4) return "bg-blue-400";
  return "bg-green-400";
}

function badgeColor(ratio: number): string {
  if (ratio >= 1) return "bg-red-50 text-red-600";
  if (ratio >= 0.7) return "bg-amber-50 text-amber-600";
  return "bg-green-50 text-green-600";
}

export default function DoctorSchedules() {
  const [schedules, setSchedules] = useState<Sched[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    doctorApi.getSchedules()
      .then(r => setSchedules(r.data))
      .finally(() => setLoading(false));
  }, []);

  // Group by date
  const grouped = useMemo(() => {
    const g: Record<string, Sched[]> = {};
    schedules.forEach(s => {
      if (!g[s.date]) g[s.date] = [];
      g[s.date].push(s);
    });
    return g;
  }, [schedules]);

  // Summary stats
  const stats = useMemo(() => {
    const totalSlots = schedules.reduce((s, sc) => s + sc.max_patients, 0);
    const totalBooked = schedules.reduce((s, sc) => s + sc.booked_count, 0);
    const totalAvailable = totalSlots - totalBooked;
    const fullSlots = schedules.filter(s => s.booked_count >= s.max_patients).length;
    return { totalSlots, totalBooked, totalAvailable, fullSlots, total: schedules.length };
  }, [schedules]);

  if (loading) return <Loading />;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-gray-800">我的排班</h2>
        <p className="text-sm text-gray-400 mt-1">未来排班概览</p>
      </div>

      {/* Summary cards */}
      {stats.total > 0 && (
        <div className="grid grid-cols-4 gap-3">
          <div className="bg-white rounded-xl border border-gray-100 p-4 text-center shadow-sm">
            <p className="text-2xl font-bold text-blue-600">{stats.total}</p>
            <p className="text-xs text-gray-400">总时段</p>
          </div>
          <div className="bg-white rounded-xl border border-gray-100 p-4 text-center shadow-sm">
            <p className="text-2xl font-bold text-green-600">{stats.totalAvailable}</p>
            <p className="text-xs text-gray-400">可用名额</p>
          </div>
          <div className="bg-white rounded-xl border border-gray-100 p-4 text-center shadow-sm">
            <p className="text-2xl font-bold text-amber-600">{stats.totalBooked}</p>
            <p className="text-xs text-gray-400">已预约</p>
          </div>
          <div className="bg-white rounded-xl border border-gray-100 p-4 text-center shadow-sm">
            <p className="text-2xl font-bold text-red-500">{stats.fullSlots}</p>
            <p className="text-xs text-gray-400">已约满</p>
          </div>
        </div>
      )}

      {Object.keys(grouped).length === 0 && (
        <div className="text-center py-16 bg-white rounded-2xl border border-gray-100">
          <p className="text-4xl mb-3">📅</p>
          <p className="text-gray-400">暂无排班</p>
          <p className="text-sm text-gray-300 mt-1">请联系管理员添加排班</p>
        </div>
      )}

      <div className="space-y-3">
        {Object.keys(grouped).sort().map(date => (
          <div key={date} className="bg-white rounded-2xl border border-gray-100 shadow-sm overflow-hidden">
            <div className="px-5 py-3 bg-gray-50/50 border-b border-gray-100">
              <h3 className="font-semibold text-gray-700">{fmtDate(date)}</h3>
            </div>
            <div className="divide-y divide-gray-50">
              {grouped[date].map(s => {
                const available = s.max_patients - s.booked_count;
                const ratio = s.max_patients > 0 ? s.booked_count / s.max_patients : 0;
                return (
                  <div key={s.id} className="flex items-center gap-4 px-5 py-3">
                    <span className="text-sm font-medium text-gray-600 w-10">
                      {s.period === "AM" ? "上午" : "下午"}
                    </span>
                    {/* Progress bar */}
                    <div className="flex-1 flex items-center gap-3">
                      <div className="flex-1 h-2.5 bg-gray-100 rounded-full overflow-hidden">
                        <div
                          className={`h-full ${barColor(ratio)} rounded-full transition-all duration-500`}
                          style={{ width: `${Math.min(ratio * 100, 100)}%` }}
                        />
                      </div>
                    </div>
                    <div className="flex items-center gap-3 text-sm w-52 justify-end">
                      <span className="text-gray-400">
                        限额 <span className="font-medium text-gray-600">{s.max_patients}</span>
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-full text-xs font-medium ${badgeColor(ratio)}`}
                      >
                        {available > 0 ? `余${available}` : "已满"}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
