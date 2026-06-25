import { useEffect, useState } from "react";
import { useSearchParams, Link, createSearchParams } from "react-router-dom";
import { patientApi } from "../../api/patient";

interface Doctor { id: number; title: string; specialty?: string; tags?: string[]; user: { name: string; gender: string }; department_id: number; }

export default function DoctorList() {
  const [search] = useSearchParams();
  const deptId = Number(search.get("dept"));
  const deptName = search.get("name") || "";
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [noSchedule, setNoSchedule] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      setLoading(true);
      const r = await patientApi.getDoctors({ department_id: deptId });
      const docs: Doctor[] = r.data;
      setDoctors(docs);
      // Fetch schedules for each doctor (7-day window)
      const results = await Promise.allSettled(
        docs.map(d => patientApi.getSchedules(d.id, { days: 7 }))
      );
      const empty = new Set<number>();
      results.forEach((res, i) => {
        if (res.status === "fulfilled" && res.value.data.length === 0) {
          empty.add(docs[i].id);
        }
      });
      setNoSchedule(empty);
      setLoading(false);
    })();
  }, [deptId]);

  return (
    <div>
      <h2 className="text-xl font-bold mb-4">{deptName} — 医生列表</h2>
      {loading && <p className="text-gray-400">加载中...</p>}
      {!loading && doctors.length === 0 && <p className="text-gray-400">暂无医生</p>}
      <div className="grid gap-4">
        {doctors.map(d => {
          const hasNoSchedule = noSchedule.has(d.id);
          return (
            <div key={d.id} className="border rounded-lg p-4 flex justify-between items-center">
              <div>
                <h3 className="font-semibold">
                  {d.user.name} <span className="text-xs text-gray-400">{d.title}</span>
                  {hasNoSchedule && <span className="text-xs text-orange-500 ml-2">暂无排班</span>}
                </h3>
                <p className="text-sm text-gray-500">{d.specialty}</p>
                {d.tags && <div className="flex gap-1 mt-1">{d.tags.map(t => <span key={t} className="text-xs bg-blue-50 text-blue-600 px-2 py-0.5 rounded">{t}</span>)}</div>}
              </div>
              {hasNoSchedule ? (
                <span className="text-gray-400 text-sm">暂不可约</span>
              ) : (
                <Link
                  to={{
                    pathname: "/patient/appointments",
                    search: createSearchParams({ doctor: String(d.id), name: d.user.name, dept: String(deptId) }).toString(),
                  }}
                  className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm hover:bg-blue-700"
                >
                  预约
                </Link>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
