import { useEffect, useState } from "react";
import { patientApi } from "../../api/patient";
import { adminApi } from "../../api/admin";

interface Dept { id: number; name: string; }
interface Doctor { id: number; title: string; user: { name: string; email: string }; department_id: number; }

export default function Doctors() {
  const [depts, setDepts] = useState<Dept[]>([]);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [show, setShow] = useState(false);
  const [form, setForm] = useState({ email: "", name: "", department_id: 0, title: "", specialty: "" });
  useEffect(() => {
    patientApi.getDepartments().then(r => setDepts(r.data));
    patientApi.getDoctors({}).then(r => setDoctors(r.data));
  }, []);

  const add = async () => {
    await adminApi.createDoctor(form);
    setShow(false);
    patientApi.getDoctors({}).then(r => setDoctors(r.data));
  };

  return (
    <div>
      <div className="flex justify-between items-center mb-4">
        <h2 className="text-xl font-bold">医生管理</h2>
        <button onClick={() => setShow(!show)} className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm">新增医生</button>
      </div>
      {show && (
        <div className="border p-4 rounded-lg mb-4 space-y-3 grid grid-cols-2 gap-3">
          <input className="border rounded px-3 py-2 text-sm" placeholder="邮箱" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} />
          <input className="border rounded px-3 py-2 text-sm" placeholder="姓名" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
          <select className="border rounded px-3 py-2 text-sm" value={form.department_id} onChange={e => setForm({ ...form, department_id: Number(e.target.value) })}>
            <option value={0}>选择科室</option>
            {depts.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <input className="border rounded px-3 py-2 text-sm" placeholder="职称" value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} />
          <input className="border rounded px-3 py-2 text-sm col-span-2" placeholder="擅长（可选）" value={form.specialty} onChange={e => setForm({ ...form, specialty: e.target.value })} />
          <button onClick={add} className="bg-green-600 text-white px-4 py-2 rounded-lg text-sm col-span-2">保存</button>
        </div>
      )}
      {doctors.map(d => (
        <div key={d.id} className="border-b py-3 flex justify-between">
          <div><span className="font-semibold">{d.user.name}</span><span className="text-sm text-gray-500 ml-3">{d.title}</span></div>
          <span className="text-sm text-gray-400">{d.user.email}</span>
        </div>
      ))}
    </div>
  );
}
