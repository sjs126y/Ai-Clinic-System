import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { patientApi } from "../../api/patient";
import Loading from "../../components/Loading";

interface DoctorInfo {
  id: number; user_id: number; department_id: number;
  title: string; specialty?: string; tags?: string[];
  user?: { name: string; email: string; gender?: string; phone?: string };
}

export default function DoctorDetail() {
  const { id } = useParams<{ id: string }>();
  const [doctor, setDoctor] = useState<DoctorInfo | null>(null);
  const [slotCount, setSlotCount] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!id) return;
    setLoading(true); setError("");
    Promise.all([
      patientApi.getDoctorDetail(Number(id)),
      patientApi.getSchedules(Number(id), { days: 7 }),
    ])
      .then(([dr, sr]) => { setDoctor(dr.data); setSlotCount(sr.data.length); })
      .catch(() => setError("无法加载医生信息，请稍后重试"))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <Loading />;
  if (error || !doctor) {
    return (
      <div className="max-w-2xl mx-auto text-center py-20">
        <p className="text-gray-400">{error || "医生不存在"}</p>
        <Link to="/patient/departments" className="text-blue-500 mt-3 inline-block">← 返回科室列表</Link>
      </div>
    );
  }

  const d = doctor;

  return (
    <div className="max-w-2xl mx-auto">
      <Link to={`/patient/doctors?dept=${d.department_id}`} className="text-sm text-blue-500 hover:text-blue-700 mb-4 inline-block">
        ← 返回医生列表
      </Link>

      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
        <div className="flex items-start gap-5 mb-6">
          <div className="w-16 h-16 rounded-2xl bg-blue-50 flex items-center justify-center text-blue-500 font-bold text-2xl flex-shrink-0">
            {d.user?.name?.[0]}
          </div>
          <div>
            <h2 className="text-2xl font-bold text-gray-800">{d.user?.name}</h2>
            <p className="text-blue-600 font-medium mt-0.5">{d.title}</p>
            <div className="flex items-center gap-3 mt-1 text-xs text-gray-400">
              {d.user?.gender && <span>{d.user.gender === "M" ? "男" : "女"}</span>}
              {d.user?.email && <span>📧 {d.user.email}</span>}
              {d.user?.phone && <span>📞 {d.user.phone}</span>}
            </div>
          </div>
        </div>

        <div className="space-y-4">
          <div>
            <h3 className="text-sm font-medium text-gray-400 uppercase tracking-wide mb-1">专长领域</h3>
            <p className="text-gray-700">{d.specialty || "暂无"}</p>
          </div>

          {d.tags && d.tags.length > 0 && (
            <div>
              <h3 className="text-sm font-medium text-gray-400 uppercase tracking-wide mb-1">擅长方向</h3>
              <div className="flex gap-2 flex-wrap">
                {d.tags.map(t => (
                  <span key={t} className="bg-blue-50 text-blue-600 px-3 py-1 rounded-full text-sm">{t}</span>
                ))}
              </div>
            </div>
          )}

          <div>
            <h3 className="text-sm font-medium text-gray-400 uppercase tracking-wide mb-1">排班情况</h3>
            {slotCount === null ? (
              <span className="text-gray-400 text-sm">查询中...</span>
            ) : slotCount === 0 ? (
              <span className="text-orange-500 text-sm">未来 7 天暂无排班</span>
            ) : (
              <span className="text-green-600 text-sm">未来 7 天有 {slotCount} 个可约时段</span>
            )}
          </div>

          <div className="pt-2">
            {slotCount !== null && slotCount > 0 ? (
              <Link
                to={`/patient/appointments?doctor=${d.id}&name=${encodeURIComponent(d.user?.name || "")}&dept=${d.department_id}`}
                className="block w-full text-center bg-blue-600 text-white py-3 rounded-xl font-medium hover:bg-blue-700 transition-colors"
              >
                立即预约
              </Link>
            ) : (
              <button disabled className="block w-full text-center bg-gray-100 text-gray-400 py-3 rounded-xl font-medium cursor-not-allowed">
                暂不可约
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
