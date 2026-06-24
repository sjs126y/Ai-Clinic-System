import { useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { doctorApi } from "../../api/doctor";

interface DrugItem { drug_name: string; dosage: string; frequency: string; duration: string; }

export default function PrescriptionForm() {
  const { apptId } = useParams();
  const nav = useNavigate();
  const [items, setItems] = useState<DrugItem[]>([{ drug_name: "", dosage: "", frequency: "", duration: "" }]);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);

  const add = () => setItems([...items, { drug_name: "", dosage: "", frequency: "", duration: "" }]);
  const update = (i: number, f: keyof DrugItem, v: string) => {
    const next = [...items];
    next[i] = { ...next[i], [f]: v };
    setItems(next);
  };

  const submit = async () => {
    setLoading(true);
    try {
      const r = await doctorApi.createPrescription({ appointment_id: Number(apptId), items });
      setResult(r.data);
    } catch { setResult({ error: "提交失败" }); }
    setLoading(false);
  };

  if (result && !result.error) {
    return (
      <div className="space-y-4">
        <h2 className="text-xl font-bold">处方已提交</h2>
        <div className={`p-4 rounded-lg ${result.review_outcome === "NORMAL" ? "bg-green-50 text-green-700" : result.review_outcome === "WARNING" ? "bg-yellow-50 text-yellow-700" : "bg-red-50 text-red-700"}`}>
          <p className="font-bold text-lg">AI 审核: {result.review_outcome}</p>
          <p>安全评分: {result.review_score}</p>
        </div>
        <button onClick={() => nav(`/doctor/review/${result.id}`)} className="text-blue-600 underline">查看详情</button>
      </div>
    );
  }

  return (
    <div>
      <h2 className="text-xl font-bold mb-4">开处方</h2>
      {items.map((item, i) => (
        <div key={i} className="grid grid-cols-4 gap-2 mb-3">
          <input className="border rounded px-3 py-2 text-sm" placeholder="药品名" value={item.drug_name} onChange={e => update(i, "drug_name", e.target.value)} />
          <input className="border rounded px-3 py-2 text-sm" placeholder="剂量" value={item.dosage} onChange={e => update(i, "dosage", e.target.value)} />
          <input className="border rounded px-3 py-2 text-sm" placeholder="频次" value={item.frequency} onChange={e => update(i, "frequency", e.target.value)} />
          <input className="border rounded px-3 py-2 text-sm" placeholder="天数" value={item.duration} onChange={e => update(i, "duration", e.target.value)} />
        </div>
      ))}
      <div className="flex gap-3">
        <button onClick={add} className="border px-4 py-2 rounded-lg text-sm">+ 加药</button>
        <button onClick={submit} disabled={loading} className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm hover:bg-blue-700 disabled:opacity-50">
          {loading ? "提交中..." : "提交处方"}
        </button>
      </div>
      {result?.error && <p className="text-red-500 mt-2">{result.error}</p>}
    </div>
  );
}
