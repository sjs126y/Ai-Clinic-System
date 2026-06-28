import { useEffect, useState } from "react";
import { patientApi } from "../../api/patient";
import { adminApi } from "../../api/admin";

interface Dept { id: number; name: string; description?: string; }

export default function Departments() {
  const [depts, setDepts] = useState<Dept[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editId, setEditId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [msg, setMsg] = useState("");

  const load = () => {
    patientApi.getDepartments().then(r => { setDepts(r.data); setLoading(false); });
  };
  useEffect(() => { load(); }, []);

  const openAdd = () => {
    setEditId(null); setName(""); setDesc(""); setShowForm(true);
  };
  const openEdit = (d: Dept) => {
    setEditId(d.id); setName(d.name); setDesc(d.description || ""); setShowForm(true);
  };

  const save = async () => {
    if (!name.trim()) { setMsg("科室名称不能为空"); return; }
    setMsg("");
    try {
      if (editId) {
        await adminApi.updateDepartment(editId, { name, description: desc });
        setMsg("科室已更新");
      } else {
        await adminApi.createDepartment({ name, description: desc });
        setMsg("科室已创建");
      }
      setShowForm(false); load();
    } catch (e: any) {
      setMsg(e?.response?.data?.detail || `操作失败 (${e?.response?.status || "网络错误"})`);
    }
  };

  const del = async (d: Dept) => {
    if (!confirm(`确定删除「${d.name}」？有医生的科室无法删除。`)) return;
    try {
      await adminApi.deleteDepartment(d.id);
      setMsg(`已删除「${d.name}」`);
      load();
    } catch (e: any) {
      setMsg(e?.response?.data?.detail || "删除失败");
    }
  };

  return (
    <div className="max-w-3xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-gray-800">科室管理</h2>
          <p className="text-sm text-gray-400 mt-1">共 {depts.length} 个科室</p>
        </div>
        <button onClick={openAdd} className="bg-blue-600 text-white px-4 py-2.5 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors">
          + 新增科室
        </button>
      </div>

      {msg && (
        <div className={`px-4 py-3 rounded-xl text-sm mb-4 ${msg.includes("失败") || msg.includes("不能为空") ? "bg-red-50 text-red-700" : "bg-green-50 text-green-700"}`}>{msg}</div>
      )}

      {/* Form modal */}
      {showForm && (
        <div className="bg-white rounded-2xl border border-gray-200 shadow-lg p-5 mb-4 space-y-3">
          <h3 className="font-semibold text-gray-700">{editId ? "编辑科室" : "新增科室"}</h3>
          <input
            className="w-full border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
            placeholder="科室名称"
            value={name}
            onChange={e => setName(e.target.value)}
            autoFocus
          />
          <input
            className="w-full border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200"
            placeholder="描述（可选）"
            value={desc}
            onChange={e => setDesc(e.target.value)}
          />
          <div className="flex gap-2">
            <button onClick={save} className="bg-blue-600 text-white px-5 py-2 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors">
              保存
            </button>
            <button onClick={() => setShowForm(false)} className="border border-gray-200 text-gray-600 px-5 py-2 rounded-xl text-sm hover:bg-gray-50 transition-colors">
              取消
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <p className="text-center py-12 text-gray-400">加载中...</p>
      ) : depts.length === 0 ? (
        <div className="text-center py-16">
          <p className="text-4xl mb-3">🏥</p>
          <p className="text-gray-400">暂无科室</p>
        </div>
      ) : (
        <div className="space-y-2">
          {depts.map(d => (
            <div key={d.id} className="bg-white rounded-2xl border border-gray-100 p-4 flex items-center justify-between hover:shadow-sm transition-shadow">
              <div className="flex items-center gap-4">
                <div className="w-10 h-10 rounded-xl bg-purple-50 flex items-center justify-center text-purple-500 text-lg flex-shrink-0">
                  🏥
                </div>
                <div>
                  <p className="font-semibold text-gray-800">{d.name}</p>
                  <p className="text-sm text-gray-400">{d.description || "暂无描述"}</p>
                </div>
              </div>
              <div className="flex gap-2 flex-shrink-0">
                <button
                  onClick={() => openEdit(d)}
                  className="text-blue-500 hover:bg-blue-50 px-3 py-1.5 rounded-lg text-sm transition-colors"
                >
                  编辑
                </button>
                <button
                  onClick={() => del(d)}
                  className="text-red-400 hover:bg-red-50 hover:text-red-600 px-3 py-1.5 rounded-lg text-sm transition-colors"
                >
                  删除
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
