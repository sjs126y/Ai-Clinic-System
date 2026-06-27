import { useEffect, useState } from "react";
import { adminApi } from "../../api/admin";

interface Esc {
  id: number; patient_id: number; doctor_id: number; block_count: number;
  scheduled_date: string;
  prescription?: {
    id: number; review_detail?: any; review_outcome?: string;
    diagnosis?: string;
    items?: { drug_name: string; dosage: string; frequency: string; type: string }[];
  };
}

export default function Escalations() {
  const [list, setList] = useState<Esc[]>([]);
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const load = () => { adminApi.getEscalations().then(r => setList(r.data)); };
  useEffect(load, []);

  const resolve = async (id: number, decision: string, e: React.MouseEvent) => {
    e.preventDefault();
    await adminApi.resolveEscalation(id, decision);
    load();
  };

  const toggle = (id: number) => {
    const next = new Set(expanded);
    next.has(id) ? next.delete(id) : next.add(id);
    setExpanded(next);
  };

  return (
    <div>
      <h2 className="text-2xl font-bold text-gray-800 mb-2">处方升级处理</h2>
      <p className="text-sm text-gray-400 mb-6">AI 连续 3 次驳回的处方，需管理员介入裁决</p>

      {list.length === 0 && (
        <div className="text-center py-16 bg-white rounded-2xl border border-gray-100">
          <p className="text-4xl mb-3">✅</p>
          <p className="text-gray-400">暂无升级请求</p>
        </div>
      )}

      <div className="space-y-4">
        {list.map(e => {
          const rd = e.prescription?.review_detail;
          const issues = rd?.c_conclusion?.confirmed_issues || rd?.confirmed_issues || [];
          const isOpen = expanded.has(e.id);

          return (
            <div key={e.id} className="bg-white rounded-2xl border border-red-100 shadow-sm overflow-hidden">
              {/* Header */}
              <div className="p-5 flex items-start justify-between">
                <div className="flex-1">
                  <div className="flex items-center gap-3 mb-2">
                    <span className="text-lg font-bold text-gray-800">预约 #{e.id}</span>
                    <span className="text-xs bg-red-100 text-red-600 px-2 py-0.5 rounded-full font-medium">
                      ⚠️ 驳回 {e.block_count} 次
                    </span>
                    <span className="text-xs text-gray-400">{e.scheduled_date}</span>
                  </div>
                  {e.prescription?.diagnosis && (
                    <p className="text-sm text-gray-600 mb-1">诊断：{e.prescription.diagnosis}</p>
                  )}
                  {e.prescription?.items && (
                    <div className="flex flex-wrap gap-1 mt-1">
                      {e.prescription.items.map((it, i) => (
                        <span key={i} className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded">
                          {it.drug_name}{it.dosage ? ` · ${it.dosage}` : ""}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Issue summary */}
                  {issues.length > 0 && (
                    <div className="mt-3 space-y-1">
                      {issues.slice(0, isOpen ? issues.length : 2).map((ci: any, i: number) => (
                        <div key={i} className="flex items-start gap-2 text-sm">
                          <span className="text-red-500 mt-0.5">•</span>
                          <span className="text-gray-700">{ci.description || ci.issue || ci.drug_pair}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="flex gap-2 flex-shrink-0 ml-4">
                  <button onClick={(ev) => resolve(e.id, "approve", ev)}
                    className="bg-green-600 text-white px-4 py-2 rounded-xl text-sm font-medium hover:bg-green-700 transition-colors">
                    强制通过
                  </button>
                  <button onClick={(ev) => resolve(e.id, "reject", ev)}
                    className="bg-red-500 text-white px-4 py-2 rounded-xl text-sm font-medium hover:bg-red-600 transition-colors">
                    继续驳回
                  </button>
                </div>
              </div>

              {/* Expandable detail */}
              {issues.length > 2 && (
                <div className="px-5 pb-3">
                  <button onClick={() => toggle(e.id)} className="text-blue-500 text-xs hover:underline">
                    {isOpen ? "收起详情 ▲" : `查看全部 ${issues.length} 个问题 ▼`}
                  </button>
                </div>
              )}

              {isOpen && rd && (
                <div className="border-t border-gray-100 bg-gray-50/50 p-5 space-y-3">
                  {issues.map((ci: any, i: number) => (
                    <div key={i} className="bg-white border border-red-100 rounded-xl p-3">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-xs font-bold text-red-600 bg-red-50 px-2 py-0.5 rounded">
                          {ci.severity || "严重"}
                        </span>
                        <span className="text-sm font-semibold text-gray-700">
                          {ci.issue || ci.drug_pair || `问题 #${i + 1}`}
                        </span>
                      </div>
                      <p className="text-sm text-gray-600">{ci.description || ci.reason}</p>
                      {(ci.action_required || ci.suggestion) && (
                        <p className="text-xs text-red-500 mt-1">💡 {ci.action_required || ci.suggestion}</p>
                      )}
                    </div>
                  ))}
                  {/* Agent opinions — extract key info, no raw JSON */}
                  {(rd.a_conclusion || rd.b_conclusion) && (
                    <details className="text-sm">
                      <summary className="text-gray-500 cursor-pointer">Agent 辩论记录</summary>
                      <div className="mt-2 space-y-2">
                        {rd.a_conclusion && (
                          <p className="text-xs text-gray-600 bg-blue-50 rounded-lg p-2">
                            <strong>A（审核官）：</strong>
                            {typeof rd.a_conclusion === 'string' ? rd.a_conclusion.slice(0, 250) : (
                              rd.a_conclusion.summary || rd.a_conclusion.conclusion ||
                              (rd.a_conclusion.issues?.map((i: any) => i.description || i).join("；")) ||
                              "已记录"
                            )}
                          </p>
                        )}
                        {rd.b_conclusion && (
                          <p className="text-xs text-gray-600 bg-amber-50 rounded-lg p-2">
                            <strong>B（反驳官）：</strong>
                            {typeof rd.b_conclusion === 'string' ? rd.b_conclusion.slice(0, 250) : (
                              rd.b_conclusion.summary || rd.b_conclusion.conclusion ||
                              (rd.b_conclusion.issues?.map((i: any) => i.description || i).join("；")) ||
                              "已记录"
                            )}
                          </p>
                        )}
                        <p className="text-xs text-gray-500">
                          <strong>C（裁判官）：</strong> 裁决 = {rd.outcome || "BLOCK"}，安全评分 = {rd.safety_score || "—"}
                        </p>
                      </div>
                    </details>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
