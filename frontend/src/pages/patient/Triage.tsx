import { useState, useRef, useEffect, useCallback } from "react";
import { Link } from "react-router-dom";
import { patientApi } from "../../api/patient";

interface Message { role: "user" | "agent"; content: string; question?: { question: string; header: string; options?: { label: string; description?: string }[]; multi_select?: boolean }; card?: { recommended_department: string; recommended_doctor: string; urgency: string; summary: string } }

export default function Triage() {
  const [msgs, setMsgs] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs]);

  // 加载历史对话
  useEffect(() => {
    (async () => {
      try {
        const r = await patientApi.getTriageHistory();
        const history: Message[] = (r.data.history || []).map((h: { role: string; content: string }) => ({
          role: h.role as "user" | "agent",
          content: h.content,
        }));
        if (history.length > 0) setMsgs(history);
      } catch { /* 无历史或 Redis 不可用 */ }
    })();
  }, []);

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
        setMsgs(prev => [...prev, {
          role: "agent",
          content: d.data.summary || "问诊完成",
          card: {
            recommended_department: d.data.recommended_department,
            recommended_doctor: d.data.recommended_doctor || "",
            urgency: d.data.urgency || "low",
            summary: d.data.summary || "",
          }
        }]);
      } else if (d.type === "appointment_created") {
        setMsgs(prev => [...prev, { role: "agent", content: "预约已创建！" }]);
      }
    } catch {
      setMsgs(prev => [...prev, { role: "agent", content: "预问诊服务暂不可用" }]);
    }
    setLoading(false);
  };

  const selectOption = (opt: string) => send(opt);

  return (
    <div className="max-w-2xl mx-auto">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-xl font-bold">AI 预问诊</h2>
        {msgs.length > 0 && (
          <button onClick={clearHistory}
            className="text-sm text-gray-400 hover:text-red-500 transition-colors">
            清除对话
          </button>
        )}
      </div>
      <div className="bg-white border rounded-xl h-[500px] flex flex-col">
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {msgs.length === 0 && (
            <p className="text-gray-400 text-center mt-20">请描述您的症状，AI 助手将为您推荐科室和医生</p>
          )}
          {msgs.map((m, i) => (
            <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div className={`max-w-[80%] p-3 rounded-xl text-sm ${
                m.role === "user" ? "bg-blue-600 text-white" : "bg-gray-100 text-gray-800"
              }`}>
                {m.content}
                {m.card && (
                  <div className="mt-3 p-3 bg-white rounded-lg border border-blue-200">
                    <div className="flex items-center gap-2 mb-2">
                      <span className={`text-xs px-2 py-0.5 rounded ${m.card.urgency === "emergency" ? "bg-red-100 text-red-600" : m.card.urgency === "high" ? "bg-orange-100 text-orange-600" : "bg-green-100 text-green-600"}`}>
                        {m.card.urgency === "emergency" ? "紧急" : m.card.urgency === "high" ? "需关注" : "普通"}
                      </span>
                      <span className="text-sm font-medium">{m.card.recommended_department}</span>
                      {m.card.recommended_doctor && <span className="text-xs text-gray-400">{m.card.recommended_doctor}</span>}
                    </div>
                    <Link
                      to={`/patient/departments`}
                      className="block w-full text-center bg-blue-600 text-white py-2 rounded-lg text-sm hover:bg-blue-700"
                    >
                      去预约 → 选择「{m.card.recommended_department}」
                    </Link>
                  </div>
                )}
                {m.question?.options && m.question.options.length > 0 && (
                  <div className="mt-2 space-y-1">
                    {m.question.options.map((o, j) => (
                      <button key={j} onClick={() => selectOption(o.label)}
                        className="block w-full text-left px-3 py-2 bg-white border rounded-lg text-sm hover:border-blue-400">
                        <span className="font-medium">{o.label}</span>
                        {o.description && <span className="text-gray-400 ml-2">{o.description}</span>}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
          {loading && <p className="text-gray-400 text-sm">AI 正在思考...</p>}
          <div ref={bottomRef} />
        </div>
        <div className="border-t p-3 flex gap-2">
          <input className="flex-1 border rounded-lg px-3 py-2 text-sm" placeholder="输入您的回答..."
            value={input} onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === "Enter" && send()} disabled={loading} />
          <button onClick={() => send()} disabled={loading} className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm hover:bg-blue-700 disabled:opacity-50">
            发送
          </button>
        </div>
      </div>
    </div>
  );
}
