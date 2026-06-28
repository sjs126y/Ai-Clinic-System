import { useEffect, useState } from "react";
import { patientApi } from "../../api/patient";
import { adminApi } from "../../api/admin";

interface Dept { id: number; name: string; }
interface Doctor {
  id: number; title: string; specialty?: string; tags?: string[];
  user: { name: string; email: string; gender?: string };
  department_id: number; department?: { name: string };
}

export default function Doctors() {
  const [depts, setDepts] = useState<Dept[]>([]);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [showSchedule, setShowSchedule] = useState(false);
  const [scheduleDocId, setScheduleDocId] = useState(0);
  const [scheduleDocName, setScheduleDocName] = useState("");
  const [msg, setMsg] = useState("");
  const [editingDoc, setEditingDoc] = useState<Doctor | null>(null);

  // Doctor form
  const [form, setForm] = useState({
    email: "", name: "", department_id: 0, title: "", specialty: "",
  });

  // Schedule form
  const [schedDate, setSchedDate] = useState("");
  const [schedPeriod, setSchedPeriod] = useState("AM");
  const [schedMax, setSchedMax] = useState(20);

  const load = () => {
    patientApi.getDoctors({}).then(r => { setDoctors(r.data); setLoading(false); });
  };
  useEffect(() => {
    patientApi.getDepartments().then(r => setDepts(r.data));
    load();
  }, []);

  const addDoctor = async () => {
    if (!form.email || !form.name || !form.department_id || !form.title) return;
    try {
      if (editingDoc) {
        await adminApi.updateDoctor(editingDoc.id, {
          title: form.title,
          specialty: form.specialty,
          department_id: form.department_id,
        });
        setMsg("医生信息已更新");
      } else {
        await adminApi.createDoctor(form);
        setMsg("医生已添加，默认密码 123456");
      }
      setShowForm(false);
      setEditingDoc(null);
      setForm({ email: "", name: "", department_id: 0, title: "", specialty: "" });
      load();
    } catch (e: any) {
      setMsg(e?.response?.data?.detail || "操作失败");
    }
  };

  const startEdit = (d: Doctor) => {
    setEditingDoc(d);
    setForm({
      email: d.user.email,
      name: d.user.name,
      department_id: d.department_id,
      title: d.title,
      specialty: d.specialty || "",
    });
    setShowForm(true);
    setShowSchedule(false);
  };

  const deleteDoctor = async (d: Doctor) => {
    if (!window.confirm(`确定删除医生「${d.user.name}」？此操作不可撤销。`)) return;
    try {
      await adminApi.deleteDoctor(d.id);
      setMsg(`已删除 ${d.user.name}`);
      load();
    } catch (e: any) {
      setMsg(e?.response?.data?.detail || "删除失败");
    }
  };

  const createSchedule = async () => {
    if (!schedDate) return;
    try {
      await adminApi.createSchedule({
        doctor_id: scheduleDocId,
        date: schedDate,
        period: schedPeriod,
        max_patients: schedMax,
      });
      setMsg(`已为 ${scheduleDocName} 添加排班`);
      setShowSchedule(false);
    } catch (e: any) {
      const detail = e?.response?.data?.detail;
      if (Array.isArray(detail)) {
        setMsg(detail.map((d: any) => d.msg).join("; "));
      } else {
        setMsg(detail || `排班创建失败 (${e?.response?.status || "网络错误"})`);
      }
    }
  };

  const openSchedule = (d: Doctor) => {
    setScheduleDocId(d.id);
    setScheduleDocName(d.user.name);
    setSchedDate(new Date().toISOString().slice(0, 10));
    setShowSchedule(true);
  };

  const deptName = (id: number) => depts.find(d => d.id === id)?.name || `#${id}`;

  return (
    <div className="max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-gray-800">医生管理</h2>
          <p className="text-sm text-gray-400 mt-1">共 {doctors.length} 位医生</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => { setShowForm(!showForm); setShowSchedule(false); }} className="bg-blue-600 text-white px-4 py-2.5 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors">
            + 新增医生
          </button>
        </div>
      </div>

      {msg && (
        <div className={`px-4 py-3 rounded-xl text-sm mb-4 ${msg.includes("失败") ? "bg-red-50 text-red-700" : "bg-green-50 text-green-700"}`}>{msg}</div>
      )}

      {/* Add Doctor Form */}
      {showForm && (
        <div className="bg-white rounded-2xl border border-gray-200 shadow-lg p-5 mb-4 space-y-3">
          <h3 className="font-semibold text-gray-700">{editingDoc ? `编辑 ${editingDoc.user.name}` : "新增医生"}</h3>
          <div className="grid grid-cols-2 gap-3">
            <input className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200" placeholder="姓名" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
            <input className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200" placeholder="邮箱" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} />
            <select className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200" value={form.department_id} onChange={e => setForm({ ...form, department_id: Number(e.target.value) })}>
              <option value={0}>选择科室</option>
              {depts.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
            <input className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200" placeholder="职称（如：主任医师）" value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} />
            <input className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm col-span-2 focus:outline-none focus:ring-2 focus:ring-blue-200" placeholder="擅长领域（可选，逗号分隔）" value={form.specialty} onChange={e => setForm({ ...form, specialty: e.target.value })} />
          </div>
          <div className="flex gap-2">
            <button onClick={addDoctor} className="bg-blue-600 text-white px-5 py-2 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors">保存</button>
            <button onClick={() => setShowForm(false)} className="border border-gray-200 text-gray-600 px-5 py-2 rounded-xl text-sm hover:bg-gray-50 transition-colors">取消</button>
          </div>
        </div>
      )}

      {/* Schedule Modal */}
      {showSchedule && (
        <div className="bg-white rounded-2xl border border-gray-200 shadow-lg p-5 mb-4 space-y-3">
          <h3 className="font-semibold text-gray-700">为 {scheduleDocName} 添加排班</h3>
          <div className="grid grid-cols-3 gap-3">
            <input type="date" className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200" value={schedDate} onChange={e => setSchedDate(e.target.value)} />
            <select className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200" value={schedPeriod} onChange={e => setSchedPeriod(e.target.value)}>
              <option value="AM">上午</option>
              <option value="PM">下午</option>
            </select>
            <input type="number" min={1} max={50} className="border border-gray-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-200" placeholder="最多患者数" value={schedMax} onChange={e => setSchedMax(Number(e.target.value))} />
          </div>
          <div className="flex gap-2">
            <button onClick={createSchedule} className="bg-green-600 text-white px-5 py-2 rounded-xl text-sm font-medium hover:bg-green-700 transition-colors">添加排班</button>
            <button onClick={() => setShowSchedule(false)} className="border border-gray-200 text-gray-600 px-5 py-2 rounded-xl text-sm hover:bg-gray-50 transition-colors">取消</button>
          </div>
        </div>
      )}

      {/* Doctor List */}
      {loading ? (
        <p className="text-center py-12 text-gray-400">加载中...</p>
      ) : doctors.length === 0 ? (
        <div className="text-center py-16">
          <p className="text-4xl mb-3">🩺</p>
          <p className="text-gray-400">暂无医生</p>
        </div>
      ) : (
        <div className="space-y-2">
          {doctors.map(d => (
            <div key={d.id} className="bg-white rounded-2xl border border-gray-100 p-4 flex items-center justify-between hover:shadow-sm transition-shadow">
              <div className="flex items-center gap-4 min-w-0">
                <div className="w-11 h-11 rounded-xl bg-green-50 flex items-center justify-center text-green-500 font-bold text-lg flex-shrink-0">
                  {d.user.name[0]}
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <p className="font-semibold text-gray-800">{d.user.name}</p>
                    <span className="text-xs bg-blue-50 text-blue-600 px-2 py-0.5 rounded-full font-medium">{d.title}</span>
                    <span className="text-xs text-gray-400">{d.user.gender === "M" ? "男" : d.user.gender === "F" ? "女" : ""}</span>
                  </div>
                  <p className="text-sm text-gray-500 mt-0.5">{deptName(d.department_id)} · {d.user.email}</p>
                  {d.specialty && <p className="text-xs text-gray-400 mt-0.5 line-clamp-1">{d.specialty}</p>}
                </div>
              </div>
              <div className="flex gap-1 flex-shrink-0 ml-3">
                <button onClick={() => openSchedule(d)} className="text-blue-500 hover:bg-blue-50 px-2 py-1.5 rounded-lg text-xs transition-colors">排班</button>
                <button onClick={() => startEdit(d)} className="text-gray-400 hover:text-gray-600 hover:bg-gray-50 px-2 py-1.5 rounded-lg text-xs transition-colors">编辑</button>
                <button onClick={() => deleteDoctor(d)} className="text-red-400 hover:text-red-600 hover:bg-red-50 px-2 py-1.5 rounded-lg text-xs transition-colors">删除</button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
