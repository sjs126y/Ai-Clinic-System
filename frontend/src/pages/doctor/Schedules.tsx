import { useEffect, useState } from "react";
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

export default function DoctorSchedules() {
  const [schedules, setSchedules] = useState<Sched[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    doctorApi.getSchedules()
      .then(r => setSchedules(r.data))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Loading />;

  // Group by date
  const grouped: Record<string, Sched[]> = {};
  schedules.forEach(s => {
    if (!grouped[s.date]) grouped[s.date] = [];
    grouped[s.date].push(s);
  });

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-bold">我的排班</h2>
      {Object.keys(grouped).length === 0 && (
        <div className="text-center py-12 text-gray-400">暂无排班</div>
      )}
      {Object.keys(grouped).sort().map(date => (
        <div key={date} className="border rounded-lg p-4">
          <h3 className="font-semibold mb-2">{date}</h3>
          <div className="space-y-2">
            {grouped[date].map(s => (
              <div key={s.id} className="flex items-center justify-between bg-gray-50 rounded-lg px-4 py-2">
                <span className="font-medium">{s.period === "AM" ? "上午" : "下午"}</span>
                <div className="text-sm text-gray-500">
                  <span className="mr-4">限额: {s.max_patients}</span>
                  <span>已约: {s.booked_count}/{s.max_patients}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
