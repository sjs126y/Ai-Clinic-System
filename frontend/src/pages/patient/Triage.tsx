import { useState, useRef, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import { patientApi } from "../../api/patient";

interface Message {
  role: "user" | "agent";
  content: string;
  question?: { question: string; header: string; options?: { label: string; description?: string }[]; multi_select?: boolean };
  card?: { recommended_department: string; recommended_doctor: string; urgency: string; summary: string; red_flags_checked?: string[]; dept_id?: number };
}

function renderAgentText(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\n/g, "<br>");
}

export default function Triage() {
  const [msgs, setMsgs] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [deptMap, setDeptMap] = useState<Record<string, number>>({});
  const [deptReady, setDeptReady] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs]);

  // Load department name→id mapping for card links
  useEffect(() => {
    patientApi.getDepartments().then(r => {
      const m: Record<string, number> = {};
      r.data.forEach((d: { id: number; name: string }) => { m[d.name] = d.id; });
      setDeptMap(m);
      setDeptReady(true);
    });
  }, []);

  // Load conversation history + card from Redis (after deptMap ready)
  useEffect(() => {
    if (!deptReady) return;
    (async () => {
      try {
        const r = await patientApi.getTriageHistory();
        const d = r.data;
        const history: Message[] = (d.history || []).map((h: { role: string; content: string }) => ({
          role: h.role as "user" | "agent",
          content: h.content,
        }));
        // 有卡片就展示，不依赖历史消息（Redis 过期后历史为空但卡片从 DB 兜底）
        if (d.card) {
          const deptName = d.card.recommended_department || "";
          history.push({
            role: "agent",
            content: d.card.summary || "问诊完成",
            card: {
              recommended_department: deptName,
              recommended_doctor: d.card.recommended_doctor || "",
              urgency: d.card.urgency || "low",
              summary: d.card.summary || "",
              red_flags_checked: d.card.red_flags_checked || [],
              dept_id: d.card.dept_id || deptMap[deptName],
            }
          });
        }
        // Redis 过期后保留未答问题卡片，回来可继续作答
        if (d.pending_question) {
          const q = d.pending_question;
          history.push({
            role: "agent",
            content: q.question || q.message || "",
            question: {
              question: q.question || "",
              header: q.header || "",
              options: q.options || [],
              multi_select: q.multi_select || false,
            },
          });
        }
        if (history.length > 0) setMsgs(history);
        } catch { /* no history */ }
    })();
  }, [deptReady, deptMap]);

  const clearHistory = useCallback(async () => {
    setMsgs([]);
    try { await patientApi.clearTriageHistory(); } catch { /* ignore */ }
  }, []);

  const send = async (text?: string) => {
    const msg = text || input;
    if (!msg.trim()) return;
    setMsgs(prev => [...prev, { role: "user", content: msg }]);
    setInput("");
    setLoading(true);
    try {
      const r = await patientApi.startTriage(msg);
      const d = r.data;
      if (d.type === "question") {
        if (d.data.message) {
          setMsgs(prev => [...prev, { role: "agent", content: d.data.message }]);
        } else {
          setMsgs(prev => [...prev, { role: "agent", content: d.data.question, question: d.data }]);
        }
      } else if (d.type === "complete") {
        const deptName = d.data.recommended_department || "";
        // 优先用后端下发的 dept_id，避免 deptMap 异步加载未完成导致链接失效
        const deptId = d.data.dept_id || deptMap[deptName];
        const cardData = {
          recommended_department: deptName,
          recommended_doctor: d.data.recommended_doctor || "",
          urgency: d.data.urgency || "low",
          summary: d.data.summary || "",
          red_flags_checked: d.data.red_flags_checked || [],
          dept_id: deptId,
        };
        setMsgs(prev => [...prev, {
          role: "agent",
          content: d.data.summary || "问诊完成",
          card: cardData,
        }]);
      }
    } catch {
      setMsgs(prev => [...prev, { role: "agent", content: "预问诊服务暂不可用" }]);
    }
    setLoading(false);
  };

  const selectOption = (opt: string) => send(opt);

  const urgencyBadge = (u: string) => {
    if (u === "emergency") return { text: "🚨 紧急", cls: "bg-red-100 text-red-700" };
    if (u === "high") return { text: "⚠️ 需关注", cls: "bg-orange-100 text-orange-700" };
    return { text: "✅ 普通", cls: "bg-green-100 text-green-700" };
  };

  return (
    <div className="max-w-2xl mx-auto">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-2xl font-bold text-gray-800">AI 预问诊</h2>
        {msgs.length > 0 && (
          <button onClick={clearHistory} className="text-sm text-gray-400 hover:text-red-500 transition-colors">
            清除对话
          </button>
        )}
      </div>

      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm h-[520px] flex flex-col">
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {msgs.length === 0 && (
            <div className="text-center mt-24">
              <p className="text-4xl mb-3">🏥</p>
              <p className="text-gray-500">请描述您的症状</p>
              <p className="text-gray-300 text-sm mt-1">AI 助手将为您推荐科室和医生</p>
            </div>
          )}

          {msgs.map((m, i) => (
            <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div className={`max-w-[80%] p-3.5 rounded-2xl text-sm leading-relaxed ${
                m.role === "user"
                  ? "bg-blue-600 text-white rounded-br-md"
                  : "bg-gray-100 text-gray-700 rounded-bl-md"
              }`}>
                {m.role === "user" ? (
                  m.content
                ) : (
                  <span dangerouslySetInnerHTML={{ __html: renderAgentText(m.content) }} />
                )}

                {m.card && (
                  <div className="mt-3 p-4 bg-white rounded-xl border border-blue-200 shadow-sm">
                    <div className="flex items-center gap-2 mb-3">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${urgencyBadge(m.card.urgency).cls}`}>
                        {urgencyBadge(m.card.urgency).text}
                      </span>
                      <span className="font-semibold text-gray-800">{m.card.recommended_department}</span>
                    </div>

                    {m.card.summary && (
                      <p className="text-xs text-gray-600 mb-2 leading-relaxed">{m.card.summary}</p>
                    )}

                    {m.card.red_flags_checked && m.card.red_flags_checked.length > 0 && (
                      <div className="flex flex-wrap gap-1 mb-3">
                        {m.card.red_flags_checked.map((rf: string) => (
                          <span key={rf} className="text-xs bg-green-50 text-green-600 px-1.5 py-0.5 rounded">✅ {rf}</span>
                        ))}
                      </div>
                    )}

                    {m.card.recommended_doctor && (
                      <p className="text-xs text-gray-500 mb-3">👨‍⚕️ 推荐医生：{m.card.recommended_doctor}</p>
                    )}

                    {m.card.dept_id ? (
                      <Link
                        to={`/patient/doctors?dept=${m.card.dept_id}&name=${encodeURIComponent(m.card.recommended_department)}`}
                        className="block w-full text-center bg-blue-600 text-white py-2.5 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors"
                      >
                        进入「{m.card.recommended_department}」选择医生
                      </Link>
                    ) : (
                      <Link
                        to="/patient/departments"
                        className="block w-full text-center bg-blue-600 text-white py-2.5 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors"
                      >
                        去科室列表预约
                      </Link>
                    )}
                  </div>
                )}

                {m.question?.options && m.question.options.length > 0 && (
                  <div className="mt-2.5 space-y-1.5">
                    {m.question.options.map((o, j) => (
                      <button
                        key={j}
                        onClick={() => selectOption(o.label)}
                        className="block w-full text-left px-3.5 py-2.5 bg-white border border-gray-200 rounded-xl text-sm hover:border-blue-400 hover:bg-blue-50 transition-all"
                      >
                        <span className="font-medium text-gray-700">{o.label}</span>
                        {o.description && <span className="text-gray-400 ml-2 text-xs">{o.description}</span>}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex justify-start">
              <div className="bg-gray-100 rounded-2xl rounded-bl-md px-4 py-2.5">
                <span className="text-gray-400 text-sm">AI 正在思考</span>
                <span className="inline-flex gap-0.5 ml-1">
                  <span className="w-1.5 h-1.5 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                  <span className="w-1.5 h-1.5 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                  <span className="w-1.5 h-1.5 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
                </span>
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        <div className="border-t border-gray-100 p-3 flex gap-2">
          <input
            className="flex-1 bg-gray-50 border-0 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
            placeholder="输入您的回答..."
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === "Enter" && send()}
            disabled={loading}
          />
          <button
            onClick={() => send()}
            disabled={loading}
            className="bg-blue-600 text-white px-5 py-2.5 rounded-xl text-sm font-medium hover:bg-blue-700 disabled:opacity-50 transition-colors"
          >
            发送
          </button>
        </div>
      </div>
    </div>
  );
}
