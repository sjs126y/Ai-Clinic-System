import { useEffect, useState } from "react";
import { doctorApi } from "../../api/doctor";
import Loading from "../../components/Loading";

interface Review {
  id: number; patient_id: number; appointment_id: number;
  rating: number; comment?: string; created_at: string;
}

export default function Reviews() {
  const [reviews, setReviews] = useState<Review[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    doctorApi.getReviews()
      .then(r => { setReviews(r.data); setLoading(false); })
      .catch(() => setLoading(false));
  }, []);

  const avg = reviews.length > 0
    ? (reviews.reduce((s, r) => s + r.rating, 0) / reviews.length).toFixed(1)
    : "—";

  const stars = (n: number) => "⭐".repeat(n) + "☆".repeat(5 - n);

  return (
    <div className="max-w-3xl mx-auto">
      <h2 className="text-2xl font-bold text-gray-800 mb-2">患者评价</h2>
      <p className="text-sm text-gray-400 mb-6">
        {reviews.length > 0 ? `共 ${reviews.length} 条评价，平均 ${avg} 分` : "暂无评价"}
      </p>

      {loading ? <Loading /> : reviews.length === 0 ? (
        <div className="text-center py-16">
          <p className="text-4xl mb-3">📝</p>
          <p className="text-gray-400">暂无患者评价</p>
        </div>
      ) : (
        <div className="space-y-3">
          {reviews.map(r => (
            <div key={r.id} className="bg-white rounded-2xl border border-gray-100 p-5 shadow-sm">
              <div className="flex items-center justify-between mb-2">
                <span className="text-lg">{stars(r.rating)}</span>
                <span className="text-xs text-gray-400">
                  {r.created_at ? new Date(r.created_at).toLocaleDateString("zh-CN") : ""}
                </span>
              </div>
              {r.comment && <p className="text-sm text-gray-600">{r.comment}</p>}
              {!r.comment && <p className="text-sm text-gray-400 italic">无文字评价</p>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
