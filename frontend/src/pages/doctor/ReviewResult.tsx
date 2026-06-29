import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { doctorApi } from "../../api/doctor";
import Loading from "../../components/Loading";

function formatAgentConclusion(conclusion: any): React.ReactNode {
  if (!conclusion) return null;
  if (typeof conclusion === "string") {
    // Try parse as JSON, fallback to plain text
    try {
      const obj = JSON.parse(conclusion);
      return formatAgentConclusion(obj);
    } catch {
      return <p className="text-sm text-gray-700 whitespace-pre-wrap">{conclusion}</p>;
    }
  }
  if (typeof conclusion !== "object") return String(conclusion);

  // Extract structured fields
  const issues = conclusion.issues || conclusion.findings || [];
  const summary = conclusion.summary || conclusion.conclusion || "";
  const riskLevel = conclusion.risk_level || conclusion.risk || conclusion.severity || "";

  return (
    <div className="space-y-2">
      {riskLevel && (
        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
          String(riskLevel).includes("高") || String(riskLevel).includes("high") ? "bg-red-100 text-red-600" : "bg-yellow-100 text-yellow-700"
        }`}>
          {riskLevel}
        </span>
      )}
      {Array.isArray(issues) && issues.length > 0 && (
        <ul className="space-y-1">
          {issues.map((iss: any, i: number) => (
            <li key={i} className="text-sm text-gray-700 flex items-start gap-1.5">
              <span className="text-red-400 mt-1">•</span>
              <span>{typeof iss === "string" ? iss : (iss.description || iss.issue || iss.drug_pair || JSON.stringify(iss))}</span>
            </li>
          ))}
        </ul>
      )}
      {!Array.isArray(issues) && issues && (
        <p className="text-sm text-gray-700 whitespace-pre-wrap">{String(issues)}</p>
      )}
      {summary && <p className="text-sm text-gray-600 italic mt-1">{summary}</p>}
      {/* Fallback: show non-standard fields */}
      {!riskLevel && !summary && !Array.isArray(issues) && (
        <p className="text-sm text-gray-700 whitespace-pre-wrap">
          {Object.entries(conclusion).map(([k, v]) => `${k}: ${typeof v === 'string' ? v : JSON.stringify(v)}`).join("\n")}
        </p>
      )}
    </div>
  );
}

export default function ReviewResult() {
  const { prescriptionId } = useParams();
  const [data, setData] = useState<any>(null);
  const [polling, setPolling] = useState(true);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let cancelled = false;
    const fetch = () => {
      doctorApi.getReview(Number(prescriptionId)).then(r => {
        if (cancelled) return;  // 组件已卸载，跳过 setState
        setData(r.data);
        if (r.data.review_outcome === "PENDING" && !r.data.review_detail?.error) {
          timer = setTimeout(fetch, 3000);
        } else {
          setPolling(false);
        }
      });
    };
    fetch();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [prescriptionId]);

  if (!data) return <Loading text="加载审核结果..." />;

  const detail = data.review_detail;
  const oc = data.review_outcome;

  // PENDING state
  if (oc === "PENDING" && !detail?.error) {
    return (
      <div className="max-w-3xl mx-auto text-center py-16">
        <div className="inline-flex gap-1 mb-4">
          <span className="w-2.5 h-2.5 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
          <span className="w-2.5 h-2.5 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
          <span className="w-2.5 h-2.5 bg-blue-500 rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
        </div>
        <p className="text-gray-500">AI 正在审核处方...</p>
        <p className="text-gray-400 text-sm mt-2">审核过程包含三 Agent 辩论，约需 15-30 秒</p>
      </div>
    );
  }

  // Error state
  if (detail?.error) {
    return (
      <div className="max-w-3xl mx-auto text-center py-16">
        <p className="text-red-500 mb-2">审核失败</p>
        <p className="text-gray-400 text-sm">{detail.error}</p>
        <Link to="/doctor/dashboard" className="text-blue-500 mt-4 inline-block">← 返回看诊列表</Link>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-3xl mx-auto">
      <Link to="/doctor/dashboard" className="text-sm text-blue-500 hover:text-blue-700 inline-block">
        ← 返回看诊列表
      </Link>
      <h2 className="text-2xl font-bold text-gray-800">AI 审核结果</h2>

      {/* Outcome banner */}
      <div className={`p-6 rounded-2xl border-2 ${
        oc === "NORMAL" ? "bg-green-50 border-green-300" :
        oc === "WARNING" ? "bg-yellow-50 border-yellow-300" :
        "bg-red-50 border-red-300"
      }`}>
        <p className={`text-2xl font-bold ${
          oc === "NORMAL" ? "text-green-700" :
          oc === "WARNING" ? "text-yellow-700" :
          "text-red-700"
        }`}>
          {oc === "NORMAL" ? "✅ 通过" : oc === "WARNING" ? "⚠️ 警告" : "❌ 驳回"} — {oc}
        </p>
        <p className="text-sm opacity-70 mt-1">安全评分: {data.review_score ?? "—"}/10</p>
      </div>

      {/* BLOCK — show rejection details prominently */}
      {oc === "BLOCK" && (
        <div className="bg-red-50 rounded-2xl border-2 border-red-300 shadow-sm p-5">
          <h3 className="font-semibold text-red-800 mb-2">🚫 处方被驳回</h3>
          <p className="text-sm text-red-600 mb-3">AI 审核发现严重问题，请修改处方后重新提交</p>
          {detail?.c_conclusion?.confirmed_issues?.length > 0 && (
            <div className="space-y-2 mb-3">
              {detail.c_conclusion.confirmed_issues.map((ci: any, i: number) => (
                <div key={i} className="bg-white border border-red-200 rounded-xl p-3">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-xs font-bold text-red-600 bg-red-100 px-2 py-0.5 rounded">{ci.severity || "严重"}</span>
                    <span className="text-sm font-semibold text-red-700">{ci.issue || ci.drug_pair || ""}</span>
                  </div>
                  <p className="text-sm text-gray-700">{ci.description || ci.reason || ""}</p>
                  {(ci.action_required || ci.suggestion) && (
                    <p className="text-xs text-red-500 mt-1.5">💡 {ci.action_required || ci.suggestion}</p>
                  )}
                </div>
              ))}
            </div>
          )}
          {/* Agent opinions — formatted, no raw JSON */}
          {(detail?.a_conclusion || detail?.b_conclusion) && (
            <details className="text-sm mt-3">
              <summary className="text-red-600 cursor-pointer font-medium">查看审核详情</summary>
              <div className="mt-2 space-y-2 pl-2 border-l-2 border-red-200">
                {detail?.a_conclusion && (
                  <div className="bg-white rounded-lg p-3">
                    <p className="text-xs text-gray-400 mb-1">Agent A（审核官）初审</p>
                    {formatAgentConclusion(detail.a_conclusion)}
                  </div>
                )}
                {detail?.b_conclusion && (
                  <div className="bg-white rounded-lg p-3">
                    <p className="text-xs text-gray-400 mb-1">Agent B（审核官）独立审查</p>
                    {formatAgentConclusion(detail.b_conclusion)}
                  </div>
                )}
              </div>
            </details>
          )}
        </div>
      )}

      {/* Confirmed issues (non-BLOCK: WARNING or NORMAL) */}
      {oc !== "BLOCK" && detail?.c_conclusion?.confirmed_issues?.length > 0 && (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5">
          <h3 className="font-semibold text-gray-700 mb-3">确认的问题</h3>
          <div className="space-y-2">
            {detail.c_conclusion.confirmed_issues.map((ci: any, i: number) => (
              <div key={i} className="border border-red-200 bg-red-50 rounded-xl p-3">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-xs font-medium text-red-600 bg-red-100 px-2 py-0.5 rounded">{ci.severity || "严重"}</span>
                  <span className="text-sm font-medium text-red-700">{ci.drug_pair || ""}</span>
                </div>
                <p className="text-sm text-gray-700">{ci.description}</p>
                {ci.action_required && (
                  <p className="text-xs text-gray-500 mt-1.5">💡 {ci.action_required}</p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Agent scores */}
      {data.agent_scores?.length > 0 && (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5">
          <h3 className="font-semibold text-gray-700 mb-3">AI Agent 互评</h3>
          <div className="grid grid-cols-2 gap-3">
            {data.agent_scores.map((s: any, i: number) => (
              <div key={i} className="border border-gray-200 rounded-xl p-4">
                <p className="font-semibold text-gray-700 mb-2">Agent {s.agent_role} ({s.agent_role === "A" ? "审核官" : "审核官(B)"})</p>
                <div className="space-y-1 text-sm">
                  <div className="flex justify-between">
                    <span className="text-gray-500">命中率</span>
                    <span className="font-mono font-medium">
                      {s.hit_rate != null ? `${(s.hit_rate * 100).toFixed(0)}%` : "—"}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-500">遗漏率</span>
                    <span className="font-mono font-medium">
                      {s.miss_rate != null ? `${(s.miss_rate * 100).toFixed(0)}%` : "—"}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Three-agent debate details — formatted, no raw JSON */}
      {detail && (
        <details open className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5">
          <summary className="font-semibold text-gray-700 cursor-pointer select-none">查看三辩完整过程（默认展开）</summary>
          <div className="mt-4 space-y-4">
            {(["a_conclusion", "b_conclusion", "c_conclusion"] as const).map((key, i) => {
              const label = ["Agent A · 审核官（初审处方）", "Agent B · 审核官（独立审查）", "Agent C · 裁判官（综合裁决）"][i];
              const bg = ["bg-blue-50 border-blue-100", "bg-amber-50 border-amber-100", "bg-purple-50 border-purple-100"][i];
              if (!detail[key]) return null;
              return (
                <div key={key} className={`rounded-xl border p-4 ${bg}`}>
                  <h4 className="font-semibold text-gray-700 mb-2 text-sm">{label}</h4>
                  <div className="text-sm text-gray-700">
                    {formatAgentConclusion(detail[key])}
                  </div>
                </div>
              );
            })}
          </div>
        </details>
      )}

      {/* 历史审核记录（重开方时可见上一轮驳回详情） */}
      {detail?.history_a_conclusion && (
        <details className="bg-red-50 rounded-2xl border-2 border-red-200 shadow-sm p-5">
          <summary className="font-semibold text-red-700 cursor-pointer select-none">
            🕐 查看上一轮被驳回的审核详情
          </summary>
          <p className="text-xs text-red-500 mt-1 mb-3">
            上一轮结果：{detail.previous_outcome || "BLOCK"} · 安全评分 {detail.previous_score ?? "—"}/10
          </p>
          <div className="space-y-3">
            {(["history_a_conclusion", "history_b_conclusion", "history_c_conclusion"] as const).map((key, i) => {
              const label = ["Agent A · 审核官（初审处方）", "Agent B · 审核官（独立审查）", "Agent C · 裁判官（综合裁决）"][i];
              if (!detail[key]) return null;
              return (
                <div key={key} className="bg-white rounded-xl border border-red-100 p-4">
                  <h4 className="font-semibold text-gray-600 mb-2 text-sm">{label}</h4>
                  <div className="text-sm text-gray-700">
                    {formatAgentConclusion(detail[key])}
                  </div>
                </div>
              );
            })}
          </div>
        </details>
      )}
    </div>
  );
}
