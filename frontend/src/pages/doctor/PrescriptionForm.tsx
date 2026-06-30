import { useState, useEffect, useRef, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { doctorApi } from "../../api/doctor";
import { patientApi } from "../../api/patient";

interface OrdItem {
  type: string;
  drug_name: string; dosage: string; frequency: string; duration: string;
  extra: Record<string, string>;
}
interface Medicine { id: number; name: string; category: string; common_dosage: string; common_frequency: string; description?: string; }

const ITEM_TYPES: Record<string, { label: string; icon: string; color: string; fields: { key: string; placeholder: string }[] }> = {
  drug: {
    label: "药品", icon: "💊", color: "border-blue-200 bg-blue-50",
    fields: [
      { key: "dosage", placeholder: "剂量（如 500mg）" },
      { key: "frequency", placeholder: "频次（如 每日3次）" },
      { key: "duration", placeholder: "天数（如 7天）" },
    ],
  },
  exam: {
    label: "检查", icon: "🔬", color: "border-purple-200 bg-purple-50",
    fields: [
      { key: "body_part", placeholder: "检查部位（如 胸部）" },
      { key: "note", placeholder: "备注（如 急诊）" },
    ],
  },
  infusion: {
    label: "输液", icon: "💧", color: "border-cyan-200 bg-cyan-50",
    fields: [
      { key: "dosage", placeholder: "剂量（如 250ml）" },
      { key: "frequency", placeholder: "频次（如 每日1次）" },
      { key: "rate", placeholder: "滴速（如 40gtt/min）" },
    ],
  },
  therapy: {
    label: "治疗", icon: "🟡", color: "border-amber-200 bg-amber-50",
    fields: [
      { key: "method", placeholder: "方式（如 中频脉冲）" },
      { key: "frequency", placeholder: "频次（如 每日1次）" },
    ],
  },
  referral: {
    label: "转诊", icon: "🔴", color: "border-red-200 bg-red-50",
    fields: [
      { key: "dept", placeholder: "转往科室（如 心内科）" },
      { key: "reason", placeholder: "原因（如 胸痛待查）" },
    ],
  },
};

const CATEGORY_TYPE_MAP: Record<string, string> = {
  "检查项目": "exam",
  "治疗项目": "therapy",
  "输液": "infusion",
  "转诊科室": "referral",
};

const NON_DRUG_CATEGORIES = new Set(["检查项目", "治疗项目", "输液", "转诊科室"]);

const TYPE_SEARCH_CATEGORY: Record<string, string> = {
  infusion: "输液",
  exam: "检查项目",
  therapy: "治疗项目",
  referral: "转诊科室",
};

function OrdItemCard({ index, item, onUpdate, onRemove, canRemove }: {
  index: number; item: OrdItem; onUpdate: (i: number, f: string, v: string) => void;
  onRemove: (i: number) => void; canRemove: boolean;
}) {
  const [results, setResults] = useState<Medicine[]>([]);
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState(0);
  const [searching, setSearching] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) setOpen(false);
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
        const category = TYPE_SEARCH_CATEGORY[item.type] || "";
        const limit = item.type === "drug" ? 40 : 20;
        const r = await patientApi.searchMedicines({ search: q.trim(), category, limit });
        let list: Medicine[] = r.data;
        if (item.type === "drug") {
          list = list.filter((m) => !NON_DRUG_CATEGORIES.has(m.category));
        }
        setResults(list.slice(0, 8));
        setOpen(list.length > 0);
        setSelected(0);
      } catch { setResults([]); }
      setSearching(false);
    }, 300);
  }, [item.type]);

  const selectDrug = (m: Medicine) => {
    const targetType = CATEGORY_TYPE_MAP[m.category] || item.type;
    if (targetType !== item.type) {
      onUpdate(index, "type", targetType);
    }
    onUpdate(index, "drug_name", m.name);
    if ((targetType === "drug" || targetType === "infusion")) {
      if (!item.dosage && m.common_dosage) onUpdate(index, "dosage", m.common_dosage);
      if (!item.frequency && m.common_frequency) onUpdate(index, "frequency", m.common_frequency);
    }
    setOpen(false);
  };

  const handleKey = (e: React.KeyboardEvent) => {
    if (!open) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setSelected(s => Math.min(s + 1, results.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setSelected(s => Math.max(s - 1, 0)); }
    else if (e.key === "Enter" && results[selected]) { e.preventDefault(); selectDrug(results[selected]); }
    else if (e.key === "Escape") { setOpen(false); }
  };

  const t = ITEM_TYPES[item.type] || ITEM_TYPES.drug;

  // 切换类型时清空搜索下拉，避免旧类型结果残留
  useEffect(() => {
    setResults([]);
    setOpen(false);
    setSelected(0);
  }, [item.type]);

  return (
    <div className={`rounded-2xl border p-4 shadow-sm ${t.color}`}>
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <span className="text-lg">{t.icon}</span>
          <span className="text-sm font-medium text-gray-600">{t.label} #{index + 1}</span>
        </div>
        <div className="flex items-center gap-2">
          <select
            className="text-xs border border-gray-200 rounded-lg px-2 py-1.5 bg-white"
            value={item.type}
            onChange={e => onUpdate(index, "type", e.target.value)}
          >
            {Object.entries(ITEM_TYPES).map(([k, v]) => (
              <option key={k} value={k}>{v.label}</option>
            ))}
          </select>
          {canRemove && (
            <button onClick={() => onRemove(index)} className="text-red-400 hover:text-red-600 text-sm">✕</button>
          )}
        </div>
      </div>

      {/* Name field — 统一搜索，按当前类型过滤 */}
      <div ref={containerRef} className="relative mb-3">
        <input
          className="w-full border border-gray-200 rounded-xl px-4 py-2.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-200"
          placeholder={
            item.type === "drug" ? "搜索药品名..." :
            item.type === "infusion" ? "搜索输液名..." :
            item.type === "exam" ? "搜索检查项目..." :
            item.type === "therapy" ? "搜索治疗项目..." :
            item.type === "referral" ? "搜索转诊科室..." : "搜索名称..."
          }
          value={item.drug_name}
          onChange={e => { onUpdate(index, "drug_name", e.target.value); doSearch(e.target.value); }}
          onFocus={() => { if (results.length > 0) setOpen(true); }}
          onKeyDown={handleKey}
        />
        {searching && item.drug_name.trim() && <span className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 text-xs">搜索中...</span>}
        {open && results.length > 0 && (
          <div className="absolute z-10 top-full mt-1 w-full bg-white border border-gray-200 rounded-xl shadow-lg overflow-hidden max-h-64 overflow-y-auto">
            {results.map((m, i) => (
              <button key={m.id} type="button"
                className={`w-full text-left px-4 py-3 hover:bg-blue-50 transition-colors flex items-center gap-3 border-b border-gray-50 last:border-0 ${i === selected ? "bg-blue-50" : ""}`}
                onClick={() => selectDrug(m)} onMouseEnter={() => setSelected(i)}>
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

      {/* Type-specific fields */}
      <div className={`grid gap-3 ${t.fields.length <= 2 ? "grid-cols-2" : "grid-cols-3"}`}>
        {t.fields.map(f => (
          <input
            key={f.key}
            className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-blue-200"
            placeholder={f.placeholder}
            value={item.extra?.[f.key] || (f.key === "dosage" || f.key === "frequency" || f.key === "duration" ? (item as any)[f.key] || "" : "")}
            onChange={e => {
              if (f.key === "dosage" || f.key === "frequency" || f.key === "duration") {
                onUpdate(index, f.key, e.target.value);
              } else {
                onUpdate(index, "extra", JSON.stringify({ ...(item.extra || {}), [f.key]: e.target.value }));
              }
            }}
          />
        ))}
      </div>
    </div>
  );
}

export default function PrescriptionForm() {
  const { apptId } = useParams();
  const nav = useNavigate();
  const [diagnosis, setDiagnosis] = useState("");
  const [chiefComplaint, setChiefComplaint] = useState("");
  const [physicalExam, setPhysicalExam] = useState("");
  const [notes, setNotes] = useState("");
  const [items, setItems] = useState<OrdItem[]>([{ type: "drug", drug_name: "", dosage: "", frequency: "", duration: "", extra: {} }]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);

  const draftKey = `prescription_draft_${apptId}`;

  // 加载已有的就诊记录和处方（驳回重开时恢复数据）；先同步读草稿，再用后端数据补全草稿中未填的字段
  useEffect(() => {
    let cancelled = false;

    // 1) 同步读草稿，减少白屏/空值时间
    let draftLoaded = false;
    let draftItems: OrdItem[] | null = null;
    try {
      const raw = localStorage.getItem(draftKey);
      if (raw) {
        const d = JSON.parse(raw);
        if (d.diagnosis != null) { setDiagnosis(d.diagnosis); draftLoaded = true; }
        if (d.chiefComplaint != null) { setChiefComplaint(d.chiefComplaint); draftLoaded = true; }
        if (d.physicalExam != null) { setPhysicalExam(d.physicalExam); draftLoaded = true; }
        if (d.notes != null) { setNotes(d.notes); draftLoaded = true; }
        if (Array.isArray(d.items) && d.items.length > 0) { setItems(d.items); draftItems = d.items; draftLoaded = true; }
      }
    } catch { /* 草稿损坏忽略 */ }

    // 2) 异步查后端，仅补全草稿里没有的字段，保护用户已修改的内容
    (async () => {
      try {
        const r = await doctorApi.getAppointment(Number(apptId));
        if (cancelled) return;
        const appt = r.data;
        const vr = appt?.visit_record;
        if (!draftLoaded) {
          if (vr?.diagnosis) setDiagnosis(vr.diagnosis);
          if (vr?.chief_complaint) setChiefComplaint(vr.chief_complaint);
          if (vr?.physical_exam) setPhysicalExam(vr.physical_exam);
          if (vr?.notes) setNotes(vr.notes);
        }
        if (!draftItems && appt?.prescription?.items?.length > 0) {
          setItems(appt.prescription.items.map((i: any) => ({
            type: i.type || "drug",
            drug_name: i.drug_name || "",
            dosage: i.dosage || "",
            frequency: i.frequency || "",
            duration: i.duration || "",
            extra: i.extra || {},
          })));
        }
      } catch { /* 加载失败不阻塞，用户手动填写 */ }
      if (!cancelled) setLoaded(true);
    })();
    return () => { cancelled = true; };
  }, [apptId, draftKey]);

  // 草稿持久化
  useEffect(() => {
    if (!loaded) return;
    localStorage.setItem(
      draftKey,
      JSON.stringify({ diagnosis, chiefComplaint, physicalExam, notes, items })
    );
  }, [diagnosis, chiefComplaint, physicalExam, notes, items, loaded, draftKey]);

  const add = () => setItems(prev => [...prev, { type: "drug", drug_name: "", dosage: "", frequency: "", duration: "", extra: {} }]);
  const remove = (i: number) => setItems(prev => prev.length <= 1 ? prev : prev.filter((_, idx) => idx !== i));
  const update = (i: number, f: string, v: string) => {
    setItems(prev => {
      const next = [...prev];
      if (f === "type") {
        next[i] = { type: v, drug_name: "", dosage: "", frequency: "", duration: "", extra: {} };
      } else if (f === "extra") {
        try { next[i] = { ...next[i], extra: JSON.parse(v) }; } catch { next[i] = { ...next[i], extra: next[i].extra }; }
      } else {
        next[i] = { ...next[i], [f]: v };
      }
      return next;
    });
  };

  const submit = async () => {
    if (!diagnosis.trim()) { setError("请填写诊断"); return; }
    const validItems = items.filter(i => i.drug_name.trim());
    if (validItems.length === 0) { setError("请至少添加一条医嘱（药品/检查/治疗等）"); return; }
    setLoading(true); setError("");
    try {
      const body: any = {
        appointment_id: Number(apptId),
        diagnosis, chief_complaint: chiefComplaint, physical_exam: physicalExam, notes,
        items: validItems.map(i => ({
          drug_name: i.drug_name,
          dosage: i.dosage, frequency: i.frequency, duration: i.duration || null,
          type: i.type,
          extra: Object.keys(i.extra || {}).length > 0 ? i.extra : null,
        })),
      };
      const r = await doctorApi.createPrescription(body);
      localStorage.removeItem(draftKey);
      nav(`/doctor/review/${r.data.id}`);
    } catch (e: any) {
      setError(e?.response?.data?.detail || "提交失败");
      setLoading(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto">
      <h2 className="text-2xl font-bold text-gray-800 mb-2">就诊记录 & 处方</h2>
      <p className="text-sm text-gray-400 mb-6">填写诊断后添加医嘱（药品/检查/输液/治疗/转诊），提交后 AI 审核药品相互作用。</p>

      {error && <div className="bg-red-50 text-red-700 px-4 py-3 rounded-xl text-sm mb-4">{error}</div>}

      {/* Visit Record */}
      <div className="bg-white rounded-2xl border border-gray-100 p-5 shadow-sm mb-5">
        <h3 className="font-semibold text-gray-700 mb-3">📋 就诊记录</h3>
        <div className="space-y-3">
          <input
            className="w-full border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
            placeholder="诊断 *（如 急性上呼吸道感染）"
            value={diagnosis} onChange={e => setDiagnosis(e.target.value)}
          />
          <div className="grid grid-cols-2 gap-3">
            <input
              className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
              placeholder="主诉（如 发热咳嗽3天）"
              value={chiefComplaint} onChange={e => setChiefComplaint(e.target.value)}
            />
            <input
              className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
              placeholder="查体（如 咽部充血，双肺呼吸音粗）"
              value={physicalExam} onChange={e => setPhysicalExam(e.target.value)}
            />
          </div>
          <textarea
            className="w-full border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
            placeholder="备注（可选）" rows={2}
            value={notes} onChange={e => setNotes(e.target.value)}
          />
        </div>
      </div>

      {/* Order Items */}
      <div className="space-y-3">
        {items.map((item, i) => (
          <OrdItemCard key={i} index={i} item={item} onUpdate={update} onRemove={remove} canRemove={items.length > 1} />
        ))}
      </div>

      <div className="flex gap-3 mt-4">
        <button onClick={add} className="border-2 border-dashed border-gray-300 text-gray-500 px-5 py-3 rounded-xl text-sm font-medium hover:border-blue-300 hover:text-blue-500 transition-colors">
          + 添加医嘱
        </button>
        <button onClick={submit} disabled={loading}
          className="bg-blue-600 text-white px-6 py-3 rounded-xl text-sm font-medium hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors ml-auto">
          {loading ? <span className="inline-flex items-center gap-2"><span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />提交中</span> : "提交 → AI 审核"}
        </button>
      </div>
    </div>
  );
}
