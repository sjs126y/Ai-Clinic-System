import { useEffect, useState } from "react";
import { adminApi } from "../../api/admin";
import Loading from "../../components/Loading";

interface Medicine {
  id: number;
  name: string;
  category: string;
  common_dosage: string;
  common_frequency: string;
  price: number;
  description: string;
}

const ITEM_TYPES: Record<string, { label: string; icon: string; color: string; badge: string; fields: { key: string; placeholder: string; category: string }[] }> = {
  drug: {
    label: "药品", icon: "💊", color: "border-blue-200 bg-blue-50", badge: "bg-blue-100 text-blue-700",
    fields: [
      { key: "common_dosage", placeholder: "常用剂量（如 500mg）", category: "" },
      { key: "common_frequency", placeholder: "用法（如 每日3次）", category: "" },
    ],
  },
  exam: {
    label: "检查", icon: "🔬", color: "border-purple-200 bg-purple-50", badge: "bg-purple-100 text-purple-700",
    fields: [
      { key: "common_dosage", placeholder: "检查部位（如 胸部）", category: "检查项目" },
      { key: "common_frequency", placeholder: "备注（如 需空腹）", category: "检查项目" },
    ],
  },
  infusion: {
    label: "输液", icon: "💧", color: "border-cyan-200 bg-cyan-50", badge: "bg-cyan-100 text-cyan-700",
    fields: [
      { key: "common_dosage", placeholder: "剂量（如 250ml）", category: "" },
      { key: "common_frequency", placeholder: "频次（如 每日1次）", category: "" },
    ],
  },
  therapy: {
    label: "治疗", icon: "🟡", color: "border-amber-200 bg-amber-50", badge: "bg-amber-100 text-amber-700",
    fields: [
      { key: "common_dosage", placeholder: "方式（如 中频脉冲）", category: "治疗项目" },
      { key: "common_frequency", placeholder: "频次（如 每日1次）", category: "治疗项目" },
    ],
  },
  referral: {
    label: "转诊", icon: "🔴", color: "border-red-200 bg-red-50", badge: "bg-red-100 text-red-700",
    fields: [
      { key: "common_dosage", placeholder: "转往科室（如 心内科）", category: "转诊科室" },
      { key: "common_frequency", placeholder: "原因（如 胸痛待查）", category: "转诊科室" },
    ],
  },
};

const TYPE_ORDER = ["drug", "exam", "infusion", "therapy", "referral"];

function inferItemType(m: Medicine): string {
  if (m.category === "检查项目") return "exam";
  if (m.category === "治疗项目") return "therapy";
  if (m.category === "转诊科室") return "referral";
  // infusion and drug both use drug categories — check name/description
  if (m.name.includes("输液") || m.name.includes("注射液") || m.name.includes("葡萄糖") || m.name.includes("氯化钠")) return "infusion";
  return "drug";
}

export default function OrderItems() {
  const [medicines, setMedicines] = useState<Medicine[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [filterType, setFilterType] = useState("");
  const [msg, setMsg] = useState("");

  // Form
  const [editing, setEditing] = useState<Medicine | null>(null);
  const [itemType, setItemType] = useState("drug");
  const [form, setForm] = useState({ name: "", category: "", common_dosage: "", common_frequency: "", price: 0, description: "" });

  const load = () => {
    setLoading(true);
    adminApi.getMedicines({ search })
      .then(r => { setMedicines(r.data); setLoading(false); })
      .catch(() => setLoading(false));
  };
  useEffect(load, [search]);

  const resetForm = () => {
    setForm({ name: "", category: "", common_dosage: "", common_frequency: "", price: 0, description: "" });
    setItemType("drug");
    setEditing(null);
  };

  const save = async () => {
    if (!form.name.trim()) { setMsg("名称不能为空"); return; }
    const t = ITEM_TYPES[itemType];
    // Auto-set category for non-drug types
    const autoCat = t.fields[0]?.category || form.category;
    const payload = { ...form, category: form.category || autoCat };

    try {
      if (editing) {
        await adminApi.updateMedicine(editing.id, payload);
        setMsg("已更新");
      } else {
        await adminApi.addMedicine(payload);
        setMsg("已添加");
      }
      resetForm();
      load();
    } catch (e: any) {
      setMsg(e?.response?.data?.detail || `操作失败 (${e?.response?.status || "网络错误"})`);
    }
  };

  const del = async (id: number, name: string) => {
    if (!window.confirm(`确定删除「${name}」？`)) return;
    try {
      await adminApi.deleteMedicine(id);
      setMsg("已删除");
      load();
    } catch (e: any) {
      setMsg(e?.response?.data?.detail || `删除失败 (${e?.response?.status || "网络错误"})`);
    }
  };

  const edit = (m: Medicine) => {
    setEditing(m);
    setItemType(inferItemType(m));
    setForm({ name: m.name, category: m.category, common_dosage: m.common_dosage, common_frequency: m.common_frequency, price: m.price || 0, description: m.description });
  };

  const filtered = filterType
    ? medicines.filter(m => inferItemType(m) === filterType)
    : medicines;

  const t = ITEM_TYPES[itemType] || ITEM_TYPES.drug;

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-gray-800">医嘱项目管理</h2>
          <p className="text-sm text-gray-400 mt-1">共 {medicines.length} 条 — 药品 / 检查 / 输液 / 治疗 / 转诊</p>
        </div>
      </div>

      {msg && (
        <div className={`px-4 py-3 rounded-xl text-sm mb-4 ${msg.includes("失败") || msg.includes("不能为空") ? "bg-red-50 text-red-700" : "bg-green-50 text-green-700"}`}>
          {msg}
        </div>
      )}

      {/* Add/Edit Form */}
      <div className={`bg-white rounded-2xl border p-5 mb-5 shadow-sm ${t.color}`}>
        <h3 className="font-semibold text-gray-700 mb-3">
          {editing ? `编辑 ${t.label}项目` : `添加 ${t.label}项目`}
        </h3>

        {/* Type selector */}
        <div className="flex gap-1.5 mb-4">
          {TYPE_ORDER.map(k => {
            const tt = ITEM_TYPES[k];
            return (
              <button
                key={k}
                onClick={() => { setItemType(k); if (!editing) { const autoCat = tt.fields[0]?.category || ""; setForm(f => ({ ...f, category: autoCat })); } }}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${itemType === k ? `${tt.badge} ring-2 ring-offset-1 ring-current/20` : "bg-gray-100 text-gray-500 hover:bg-gray-200"}`}
              >
                {tt.icon} {tt.label}
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-3">
          <input
            className="border border-gray-200 rounded-xl px-3 py-2 text-sm col-span-2"
            placeholder={`${t.label}名称 *`}
            value={form.name}
            onChange={e => setForm({ ...form, name: e.target.value })}
          />
          {(itemType === "drug" || itemType === "infusion") && (
            <input
              className="border border-gray-200 rounded-xl px-3 py-2 text-sm"
              placeholder="分类 *（如 抗生素类）"
              value={form.category}
              onChange={e => setForm({ ...form, category: e.target.value })}
            />
          )}
          {t.fields.map(f => (
            <input
              key={f.key}
              className="border border-gray-200 rounded-xl px-3 py-2 text-sm"
              placeholder={f.placeholder}
              value={(form as any)[f.key] || ""}
              onChange={e => setForm({ ...form, [f.key]: e.target.value })}
            />
          ))}
          <input
            className="border border-gray-200 rounded-xl px-3 py-2 text-sm"
            type="number"
            placeholder="单价（分）"
            value={form.price || 0}
            onChange={e => setForm({ ...form, price: Number(e.target.value) || 0 })}
          />
          <input
            className="border border-gray-200 rounded-xl px-3 py-2 text-sm"
            placeholder="描述（可选）"
            value={form.description}
            onChange={e => setForm({ ...form, description: e.target.value })}
          />
        </div>
        <div className="flex gap-2">
          <button onClick={save} disabled={!form.name.trim()} className="bg-blue-600 text-white px-4 py-2 rounded-xl text-sm font-medium hover:bg-blue-700 disabled:opacity-40 transition-colors">
            {editing ? "保存" : "添加"}
          </button>
          {editing && <button onClick={resetForm} className="border border-gray-200 text-gray-600 px-4 py-2 rounded-xl text-sm hover:bg-gray-50 transition-colors">取消</button>}
        </div>
      </div>

      {/* Filters */}
      <div className="flex gap-4 mb-4">
        <input className="flex-1 border border-gray-200 rounded-xl px-4 py-2.5 text-sm" placeholder="搜索名称..." value={search} onChange={e => setSearch(e.target.value)} />
        <div className="flex gap-1">
          <button onClick={() => setFilterType("")} className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${!filterType ? "bg-gray-700 text-white" : "bg-gray-100 text-gray-500 hover:bg-gray-200"}`}>全部</button>
          {TYPE_ORDER.map(k => {
            const tt = ITEM_TYPES[k];
            return (
              <button key={k} onClick={() => setFilterType(filterType === k ? "" : k)} className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${filterType === k ? tt.badge + " ring-2 ring-offset-1" : "bg-gray-100 text-gray-500 hover:bg-gray-200"}`}>
                {tt.icon}
              </button>
            );
          })}
        </div>
      </div>

      {/* List */}
      {loading ? <Loading /> : (
        <div className="bg-white rounded-2xl border border-gray-100 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-3 font-medium text-gray-500 w-16">类型</th>
                <th className="px-4 py-3 font-medium text-gray-500">名称</th>
                <th className="px-4 py-3 font-medium text-gray-500">分类</th>
                <th className="px-4 py-3 font-medium text-gray-500">价格</th>
                <th className="px-4 py-3 font-medium text-gray-500">字段1</th>
                <th className="px-4 py-3 font-medium text-gray-500">字段2</th>
                <th className="px-4 py-3 font-medium text-gray-500 w-24">操作</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(m => {
                const tt = ITEM_TYPES[inferItemType(m)] || ITEM_TYPES.drug;
                return (
                  <tr key={m.id} className="border-t border-gray-50 hover:bg-gray-50/50">
                    <td className="px-4 py-3"><span className={`text-xs px-2 py-0.5 rounded-full font-medium ${tt.badge}`}>{tt.icon} {tt.label}</span></td>
                    <td className="px-4 py-3 font-medium text-gray-700">{m.name}</td>
                    <td className="px-4 py-3 text-gray-500 text-xs">{m.category || "—"}</td>
                    <td className="px-4 py-3 text-gray-500 text-xs">¥{(m.price / 100).toFixed(2)}</td>
                    <td className="px-4 py-3 text-gray-500 text-xs">{m.common_dosage || "—"}</td>
                    <td className="px-4 py-3 text-gray-500 text-xs">{m.common_frequency || "—"}</td>
                    <td className="px-4 py-3 flex gap-2">
                      <button onClick={() => edit(m)} className="text-blue-500 hover:text-blue-700 text-xs">编辑</button>
                      <button onClick={() => del(m.id, m.name)} className="text-red-400 hover:text-red-600 text-xs">删除</button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {filtered.length === 0 && <p className="text-center text-gray-400 py-8">{search ? "无匹配结果" : "暂无数据"}</p>}
        </div>
      )}
    </div>
  );
}
