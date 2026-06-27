import { useEffect, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import { patientApi } from "../../api/patient";

interface Doctor { id: number; title: string; specialty?: string; tags?: string[]; user: { name: string; email: string; gender: string; phone?: string }; department_id: number; }

const TITLE_COLORS: Record<string, string> = {
  "主任医师": "bg-blue-100 text-blue-700",
  "副主任医师": "bg-indigo-100 text-indigo-700",
  "主治医师": "bg-green-100 text-green-700",
};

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
    <div className="max-w-3xl mx-auto">
      <div className="mb-6">
        <Link to="/patient/departments" className="text-sm text-blue-500 hover:text-blue-700 mb-2 inline-block">← 返回科室列表</Link>
        <h2 className="text-2xl font-bold text-gray-800">{deptName}</h2>
        <p className="text-gray-400 text-sm mt-1">{loading ? "加载中..." : `${doctors.length} 位医生`}</p>
      </div>

      <div className="space-y-4">
        {doctors.map(d => {
          const noSched = noSchedule.has(d.id);
          return (
            <div key={d.id} className="bg-white rounded-2xl border border-gray-100 p-5 flex items-center justify-between hover:shadow-md transition-shadow">
              <div className="flex items-center gap-4 min-w-0">
                <div className="w-11 h-11 rounded-full bg-blue-50 flex items-center justify-center text-blue-500 font-bold text-lg flex-shrink-0">
                  {d.user.name[0]}
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <Link to={`/patient/doctors/${d.id}`} className="font-semibold text-gray-800 hover:text-blue-600 transition-colors">{d.user.name}</Link>
                    <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${TITLE_COLORS[d.title] || "bg-gray-100 text-gray-600"}`}>
                      {d.title}
                    </span>
                    {d.user.gender && (
                      <span className="text-xs text-gray-400">{d.user.gender === "M" ? "男" : "女"}</span>
                    )}
                  </div>
                  <p className="text-sm text-gray-500 mt-1 truncate">{d.specialty}</p>
                  <p className="text-xs text-gray-400 mt-0.5">{d.user.email}{d.user.phone ? ` · ${d.user.phone}` : ""}</p>
                  {d.tags && d.tags.length > 0 && (
                    <div className="flex gap-1 mt-1.5 flex-wrap">
                      {d.tags.map(t => <span key={t} className="text-xs bg-gray-50 text-gray-500 px-2 py-0.5 rounded-full border border-gray-100">{t}</span>)}
                    </div>
                  )}
                </div>
              </div>

              {noSched ? (
                <span className="text-gray-400 text-sm flex-shrink-0 ml-4">暂不可约</span>
              ) : (
                <Link
                  to={`/patient/appointments?doctor=${d.id}&name=${encodeURIComponent(d.user.name)}&dept=${deptId}`}
                  className="flex-shrink-0 ml-4 bg-blue-600 text-white px-5 py-2.5 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors"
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
