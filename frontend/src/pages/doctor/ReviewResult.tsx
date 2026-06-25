import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { doctorApi } from "../../api/doctor";
import { outcomeLabel } from "../../components/StatusBadge";
import Loading from "../../components/Loading";

export default function ReviewResult() {
  const { prescriptionId } = useParams();
  const [data, setData] = useState<any>(null);
  useEffect(() => { doctorApi.getReview(Number(prescriptionId)).then(r => setData(r.data)); }, [prescriptionId]);

  if (!data) return <Loading text="加载审核结果..." />;

  const detail = data.review_detail;
  const oc = data.review_outcome;

  return (
    <div className="space-y-6 max-w-3xl">
      <h2 className="text-xl font-bold">AI 审核结果</h2>

      <div className={`p-6 rounded-xl border-2 ${oc === "NORMAL" ? "bg-green-50 border-green-300" : oc === "WARNING" ? "bg-yellow-50 border-yellow-300" : "bg-red-50 border-red-300"}`}>
        <p className={`text-2xl font-bold ${oc === "NORMAL" ? "text-green-600" : oc === "WARNING" ? "text-yellow-600" : "text-red-600"}`}>
          {outcomeLabel(oc)} {oc === "NORMAL" ? "✅" : oc === "WARNING" ? "⚠️" : "❌"}
        </p>
        <p className="text-sm text-gray-500 mt-1">安全评分: {data.review_score ?? "—"}</p>
      </div>

      {/* 确认的问题 */}
      {detail?.c_conclusion?.confirmed_issues?.length > 0 && (
        <div>
          <h3 className="font-semibold text-lg mb-2">确认的问题</h3>
          <div className="space-y-2">
            {detail.c_conclusion.confirmed_issues.map((ci: any, i: number) => (
              <div key={i} className="border border-red-200 bg-red-50 rounded-lg p-3">
                <span className="text-xs font-medium text-red-600 bg-red-100 px-2 py-0.5 rounded">{ci.severity}</span>
                <p className="text-sm mt-1">{ci.description}</p>
                {ci.action_required && <p className="text-xs text-gray-500 mt-1">建议: {ci.action_required}</p>}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Agent 互评 */}
      {data.agent_scores?.length > 0 && (
        <div>
          <h3 className="font-semibold text-lg mb-2">AI Agent 互评</h3>
          <div className="grid grid-cols-2 gap-3">
            {data.agent_scores.map((s: any, i: number) => (
              <div key={i} className="border rounded-lg p-3">
                <p className="font-medium">Agent {s.agent_role}</p>
                <div className="text-sm text-gray-500 space-y-1 mt-1">
                  <div>命中率: <span className="font-mono">{s.hit_rate != null ? (s.hit_rate * 100).toFixed(0) + "%" : "—"}</span></div>
                  <div>遗漏率: <span className="font-mono">{s.miss_rate != null ? (s.miss_rate * 100).toFixed(0) + "%" : "—"}</span></div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 三辩展开 */}
      {detail && (
        <details className="border rounded-lg p-4">
          <summary className="font-semibold cursor-pointer">查看三辩完整过程</summary>
          <div className="mt-3 space-y-4 text-sm">
            <div><h4 className="font-medium mb-1">Agent A（审核官）</h4><pre className="bg-gray-50 p-2 rounded text-xs overflow-auto max-h-32">{JSON.stringify(detail.a_conclusion, null, 2)}</pre></div>
            <div><h4 className="font-medium mb-1">Agent B（反驳官）</h4><pre className="bg-gray-50 p-2 rounded text-xs overflow-auto max-h-32">{JSON.stringify(detail.b_conclusion, null, 2)}</pre></div>
            <div><h4 className="font-medium mb-1">Agent C（裁判官）</h4><pre className="bg-gray-50 p-2 rounded text-xs overflow-auto max-h-32">{JSON.stringify(detail.c_conclusion, null, 2)}</pre></div>
          </div>
        </details>
      )}
    </div>
  );
}
