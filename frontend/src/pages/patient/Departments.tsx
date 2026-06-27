import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { patientApi } from "../../api/patient";
import Loading from "../../components/Loading";

interface Dept { id: number; name: string; description?: string; }

const DEPT_ICONS: Record<string, string> = {
  "心内科": "🫀", "神经内科": "🧠", "消化内科": "🫄", "呼吸内科": "🫁",
  "骨科": "🦴", "儿科": "👶", "皮肤科": "✨", "眼科": "👁️",
};

export default function Departments() {
  const [depts, setDepts] = useState<Dept[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    patientApi.getDepartments()
      .then(r => setDepts(r.data))
      .catch(() => setError("无法加载科室列表"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Loading />;
  if (error) return <div className="text-center py-20 text-gray-400">{error}</div>;

  return (
    <div className="max-w-4xl mx-auto">
      <div className="mb-6">
        <h2 className="text-2xl font-bold text-gray-800">选择科室</h2>
        <p className="text-gray-400 text-sm mt-1">根据症状选择合适的科室就诊</p>
      </div>

      {depts.length === 0 ? (
        <div className="text-center py-16">
          <p className="text-4xl mb-3">🏥</p>
          <p className="text-gray-400">暂无科室</p>
        </div>
      ) : (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {depts.map(d => (
          <Link
            key={d.id}
            to={`/patient/doctors?dept=${d.id}&name=${encodeURIComponent(d.name)}`}
            className="group bg-white rounded-2xl border border-gray-100 p-5 hover:border-blue-200 hover:shadow-lg hover:-translate-y-0.5 transition-all duration-200"
          >
            <div className="flex items-start gap-4">
              <span className="text-3xl">{DEPT_ICONS[d.name] || "🏥"}</span>
              <div className="min-w-0">
                <h3 className="font-semibold text-gray-800 group-hover:text-blue-600 transition-colors">
                  {d.name}
                </h3>
                <p className="text-xs text-gray-400 mt-1 line-clamp-2">{d.description}</p>
              </div>
            </div>
          </Link>
        ))}
      </div>
      )}
    </div>
  );
}
