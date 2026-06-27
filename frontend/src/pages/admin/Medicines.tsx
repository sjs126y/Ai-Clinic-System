import { useEffect, useState } from "react";
import { adminApi } from "../../api/admin";
import Loading from "../../components/Loading";

interface Medicine {
  id: number;
  name: string;
  category: string;
  common_dosage: string;
  common_frequency: string;
  description: string;
}

export default function Medicines() {
  const [medicines, setMedicines] = useState<Medicine[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [msg, setMsg] = useState("");

  // Form state
  const [editing, setEditing] = useState<Medicine | null>(null);
  const [form, setForm] = useState({ name: "", category: "", common_dosage: "", common_frequency: "", description: "" });

  const load = () => {
    setLoading(true);
    adminApi.getMedicines({ search })
      .then(r => { setMedicines(r.data); setLoading(false); })
      .catch(() => setLoading(false));
  };
  useEffect(load, [search]);

  const resetForm = () => {
    setForm({ name: "", category: "", common_dosage: "", common_frequency: "", description: "" });
    setEditing(null);
  };

  const save = async () => {
    try {
      if (editing) {
        await adminApi.updateMedicine(editing.id, form);
        setMsg("药品已更新");
      } else {
        await adminApi.addMedicine(form);
        setMsg("药品已添加");
      }
      resetForm();
      load();
    } catch (e: any) {
      setMsg(e?.response?.data?.detail || "操作失败");
    }
  };

  const del = async (id: number, name: string) => {
    if (!window.confirm(`确定删除「${name}」？`)) return;
    try {
      await adminApi.deleteMedicine(id);
      setMsg("已删除");
      load();
    } catch (e: any) {
      setMsg(e?.response?.data?.detail || "删除失败");
    }
  };

  const edit = (m: Medicine) => {
    setEditing(m);
    setForm({ name: m.name, category: m.category, common_dosage: m.common_dosage, common_frequency: m.common_frequency, description: m.description });
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-2xl font-bold text-gray-800">药品管理</h2>
      </div>

      {msg && (
        <div className={`px-4 py-3 rounded-xl text-sm mb-4 ${msg.includes("失败") ? "bg-red-50 text-red-700" : "bg-green-50 text-green-700"}`}>
          {msg}
        </div>
      )}

      {/* Add/Edit Form */}
      <div className="bg-white rounded-2xl border border-gray-100 p-5 mb-5">
        <h3 className="font-semibold text-gray-700 mb-3">{editing ? "编辑药品" : "添加药品"}</h3>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3 mb-3">
          <input className="border border-gray-200 rounded-xl px-3 py-2 text-sm" placeholder="药品名 *" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
          <input className="border border-gray-200 rounded-xl px-3 py-2 text-sm" placeholder="分类 *" value={form.category} onChange={e => setForm({ ...form, category: e.target.value })} />
          <input className="border border-gray-200 rounded-xl px-3 py-2 text-sm" placeholder="常用剂量" value={form.common_dosage} onChange={e => setForm({ ...form, common_dosage: e.target.value })} />
          <input className="border border-gray-200 rounded-xl px-3 py-2 text-sm" placeholder="用法" value={form.common_frequency} onChange={e => setForm({ ...form, common_frequency: e.target.value })} />
          <input className="border border-gray-200 rounded-xl px-3 py-2 text-sm col-span-2" placeholder="描述" value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} />
        </div>
        <div className="flex gap-2">
          <button onClick={save} disabled={!form.name || !form.category} className="bg-blue-600 text-white px-4 py-2 rounded-xl text-sm font-medium hover:bg-blue-700 disabled:opacity-40 transition-colors">
            {editing ? "保存" : "添加"}
          </button>
          {editing && <button onClick={resetForm} className="border border-gray-200 text-gray-600 px-4 py-2 rounded-xl text-sm hover:bg-gray-50 transition-colors">取消</button>}
        </div>
      </div>

      {/* Search */}
      <input className="w-full border border-gray-200 rounded-xl px-4 py-2.5 text-sm mb-4" placeholder="搜索药品..." value={search} onChange={e => setSearch(e.target.value)} />

      {/* List */}
      {loading ? <Loading /> : (
        <div className="bg-white rounded-2xl border border-gray-100 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-left">
              <tr>
                <th className="px-4 py-3 font-medium text-gray-500">名称</th>
                <th className="px-4 py-3 font-medium text-gray-500">分类</th>
                <th className="px-4 py-3 font-medium text-gray-500">剂量</th>
                <th className="px-4 py-3 font-medium text-gray-500">用法</th>
                <th className="px-4 py-3 font-medium text-gray-500">操作</th>
              </tr>
            </thead>
            <tbody>
              {medicines.map(m => (
                <tr key={m.id} className="border-t border-gray-50 hover:bg-gray-50/50">
                  <td className="px-4 py-3 font-medium text-gray-700">{m.name}</td>
                  <td className="px-4 py-3 text-gray-500">{m.category}</td>
                  <td className="px-4 py-3 text-gray-500">{m.common_dosage}</td>
                  <td className="px-4 py-3 text-gray-500">{m.common_frequency}</td>
                  <td className="px-4 py-3 flex gap-2">
                    <button onClick={() => edit(m)} className="text-blue-500 hover:text-blue-700 text-xs">编辑</button>
                    <button onClick={() => del(m.id, m.name)} className="text-red-400 hover:text-red-600 text-xs">删除</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {medicines.length === 0 && <p className="text-center text-gray-400 py-8">暂无药品数据</p>}
        </div>
      )}
    </div>
  );
}
