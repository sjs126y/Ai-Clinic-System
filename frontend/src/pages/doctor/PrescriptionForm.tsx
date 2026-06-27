import { useState, useEffect, useRef, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { doctorApi } from "../../api/doctor";
import { patientApi } from "../../api/patient";

interface DrugItem { drug_name: string; dosage: string; frequency: string; duration: string; }
interface Medicine { id: number; name: string; category: string; common_dosage: string; common_frequency: string; description?: string; }

function DrugSearchInput({ index, item, onUpdate, onRemove, canRemove }: {
  index: number; item: DrugItem; onUpdate: (i: number, f: keyof DrugItem, v: string) => void;
  onRemove: (i: number) => void; canRemove: boolean;
}) {
  const [query, setQuery] = useState(item.drug_name);
  const [results, setResults] = useState<Medicine[]>([]);
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState(0);
  const [searching, setSearching] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout>>();

  // Close dropdown when clicking outside
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const doSearch = useCallback((q: string) => {
    if (timerRef.current) clearTimeout(timerRef.current);
    if (!q.trim()) { setResults([]); setOpen(false); return; }
    setSearching(true);
    timerRef.current = setTimeout(async () => {
      try {
        const r = await patientApi.searchMedicines({ search: q.trim() });
        setResults(r.data.slice(0, 8));
        setOpen(r.data.length > 0);
        setSelected(0);
      } catch { setResults([]); }
      setSearching(false);
    }, 300);
  }, []);

  const selectDrug = (m: Medicine) => {
    onUpdate(index, "drug_name", m.name);
    if (!item.dosage && m.common_dosage) onUpdate(index, "dosage", m.common_dosage);
    if (!item.frequency && m.common_frequency) onUpdate(index, "frequency", m.common_frequency);
    setQuery(m.name);
    setOpen(false);
  };

  const handleKey = (e: React.KeyboardEvent) => {
    if (!open) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setSelected(s => Math.min(s + 1, results.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setSelected(s => Math.max(s - 1, 0)); }
    else if (e.key === "Enter" && results[selected]) { e.preventDefault(); selectDrug(results[selected]); }
    else if (e.key === "Escape") { setOpen(false); }
  };

  return (
    <div className="bg-white rounded-2xl border border-gray-100 p-4 shadow-sm">
      <div className="flex items-center justify-between mb-3">
        <span className="text-sm font-medium text-gray-500">药品 #{index + 1}</span>
        {canRemove && (
          <button onClick={() => onRemove(index)} className="text-red-400 hover:text-red-600 text-sm transition-colors">移除</button>
        )}
      </div>
      {/* Drug name search */}
      <div ref={containerRef} className="relative mb-3">
        <input
          className="w-full border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
          placeholder="搜索药品名..."
          value={query}
          onChange={e => { setQuery(e.target.value); onUpdate(index, "drug_name", e.target.value); doSearch(e.target.value); }}
          onFocus={() => { if (results.length > 0) setOpen(true); }}
          onKeyDown={handleKey}
        />
        {searching && query.trim() && (
          <span className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 text-xs">搜索中...</span>
        )}
        {open && results.length > 0 && (
          <div className="absolute z-10 top-full mt-1 w-full bg-white border border-gray-200 rounded-xl shadow-lg overflow-hidden max-h-64 overflow-y-auto">
            {results.map((m, i) => (
              <button
                key={m.id}
                type="button"
                className={`w-full text-left px-4 py-3 hover:bg-blue-50 transition-colors flex items-center gap-3 border-b border-gray-50 last:border-0 ${
                  i === selected ? "bg-blue-50" : ""
                }`}
                onClick={() => selectDrug(m)}
                onMouseEnter={() => setSelected(i)}
              >
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-800">{m.name}</p>
                  <p className="text-xs text-gray-400 mt-0.5">{m.description}</p>
                </div>
                <div className="text-right flex-shrink-0">
                  <span className="text-xs bg-gray-100 text-gray-500 px-2 py-0.5 rounded">{m.category}</span>
                  <p className="text-xs text-gray-400 mt-1">{m.common_dosage} · {m.common_frequency}</p>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
      {/* Dosage / Frequency / Duration */}
      <div className="grid grid-cols-3 gap-3">
        <input
          className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
          placeholder="剂量"
          value={item.dosage}
          onChange={e => onUpdate(index, "dosage", e.target.value)}
        />
        <input
          className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
          placeholder="频次"
          value={item.frequency}
          onChange={e => onUpdate(index, "frequency", e.target.value)}
        />
        <input
          className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
          placeholder="天数"
          value={item.duration}
          onChange={e => onUpdate(index, "duration", e.target.value)}
        />
      </div>
    </div>
  );
}

export default function PrescriptionForm() {
  const { apptId } = useParams();
  const nav = useNavigate();
  const [items, setItems] = useState<DrugItem[]>([{ drug_name: "", dosage: "", frequency: "", duration: "" }]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const add = () => setItems([...items, { drug_name: "", dosage: "", frequency: "", duration: "" }]);
  const remove = (i: number) => {
    if (items.length <= 1) return;
    setItems(items.filter((_, idx) => idx !== i));
  };
  const update = (i: number, f: keyof DrugItem, v: string) => {
    const next = [...items];
    next[i] = { ...next[i], [f]: v };
    setItems(next);
  };

  const submit = async () => {
    const valid = items.filter(i => i.drug_name.trim());
    if (valid.length === 0) { setError("请至少选择一种药品"); return; }
    setLoading(true);
    setError("");
    try {
      const r = await doctorApi.createPrescription({ appointment_id: Number(apptId), items: valid });
      nav(`/doctor/review/${r.data.id}`);
    } catch (e: any) {
      setError(e?.response?.data?.detail || "提交失败");
      setLoading(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto">
      <h2 className="text-2xl font-bold text-gray-800 mb-2">开具处方</h2>
      <p className="text-sm text-gray-400 mb-6">
        输入药品名实时搜索，从药品库中点击选择即可自动填入剂量和频次。提交后 AI 将自动审核。
      </p>

      {error && (
        <div className="bg-red-50 text-red-700 px-4 py-3 rounded-xl text-sm mb-4">{error}</div>
      )}

      <div className="space-y-3">
        {items.map((item, i) => (
          <DrugSearchInput
            key={i}
            index={i}
            item={item}
            onUpdate={update}
            onRemove={remove}
            canRemove={items.length > 1}
          />
        ))}
      </div>

      <div className="flex gap-3 mt-4">
        <button
          onClick={add}
          className="border-2 border-dashed border-gray-300 text-gray-500 px-5 py-3 rounded-xl text-sm font-medium hover:border-blue-300 hover:text-blue-500 transition-colors"
        >
          + 添加药品
        </button>
        <button
          onClick={submit}
          disabled={loading}
          className="bg-blue-600 text-white px-6 py-3 rounded-xl text-sm font-medium hover:bg-blue-700 disabled:opacity-50 transition-colors ml-auto"
        >
          {loading ? "提交中..." : "提交处方 → AI 审核"}
        </button>
      </div>
    </div>
  );
}
