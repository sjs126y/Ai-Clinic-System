import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { doctorApi } from "../../api/doctor";

export default function ReviewResult() {
  const { prescriptionId } = useParams();
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    doctorApi.getReview(Number(prescriptionId)).then(r => setData(r.data));
  }, [prescriptionId]);

  if (!data) return <p>加载中...</p>;

  const detail = data.review_detail;
  const outcomeColor = data.review_outcome === "NORMAL" ? "text-green-600" : data.review_outcome === "WARNING" ? "text-yellow-600" : "text-red-600";

  return (
    <div className="space-y-6 max-w-2xl">
      <h2 className="text-xl font-bold">AI 审核结果</h2>
      <div className={`p-6 rounded-xl border ${data.review_outcome === "NORMAL" ? "bg-green-50 border-green-200" : data.review_outcome === "WARNING" ? "bg-yellow-50 border-yellow-200" : "bg-red-50 border-red-200"}`}>
        <p className={`text-2xl font-bold ${outcomeColor}`}>{data.review_outcome}</p>
        <p className="text-gray-500">安全评分: {data.review_score}</p>
      </div>

      {detail && (
        <>
          <div>
            <h3 className="font-semibold mb-2 text-lg">Agent A（审核官）</h3>
            <pre className="bg-gray-50 p-3 rounded text-xs overflow-auto max-h-40">{JSON.stringify(detail.a_conclusion, null, 2)}</pre>
          </div>
          <div>
            <h3 className="font-semibold mb-2 text-lg">Agent B（反驳官）</h3>
            <pre className="bg-gray-50 p-3 rounded text-xs overflow-auto max-h-40">{JSON.stringify(detail.b_conclusion, null, 2)}</pre>
          </div>
          <div>
            <h3 className="font-semibold mb-2 text-lg">Agent C（裁判官）</h3>
            <pre className="bg-gray-50 p-3 rounded text-xs overflow-auto max-h-40">{JSON.stringify(detail.c_conclusion, null, 2)}</pre>
          </div>
        </>
      )}

      {data.agent_scores && (
        <div>
          <h3 className="font-semibold mb-2">互评得分</h3>
          <div className="grid grid-cols-2 gap-3">
            {data.agent_scores.map((s: any, i: number) => (
              <div key={i} className="border rounded-lg p-3">
                <p className="font-medium">Agent {s.agent_role}</p>
                <p className="text-sm text-gray-500">命中率: {s.hit_rate} / 遗漏率: {s.miss_rate}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
