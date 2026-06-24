import { useEffect, useState } from "react";
import { patientApi } from "../../api/patient";
import { adminApi } from "../../api/admin";

interface Dept { id: number; name: string; description?: string; }

export default function Departments() {
  const [depts, setDepts] = useState<Dept[]>([]);
  const [show, setShow] = useState(false);
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  useEffect(() => { patientApi.getDepartments().then(r => setDepts(r.data)); }, []);

  const add = async () => {
    await adminApi.createDepartment({ name, description: desc });
    setShow(false); setName(""); setDesc("");
    patientApi.getDepartments().then(r => setDepts(r.data));
  };

  return (
    <div>
      <div className="flex justify-between items-center mb-4">
        <h2 className="text-xl font-bold">科室管理</h2>
        <button onClick={() => setShow(!show)} className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm">新增科室</button>
      </div>
      {show && (
        <div className="border p-4 rounded-lg mb-4 space-y-3">
          <input className="border rounded px-3 py-2 text-sm w-full" placeholder="科室名称" value={name} onChange={e => setName(e.target.value)} />
          <input className="border rounded px-3 py-2 text-sm w-full" placeholder="描述" value={desc} onChange={e => setDesc(e.target.value)} />
          <button onClick={add} className="bg-green-600 text-white px-4 py-2 rounded-lg text-sm">保存</button>
        </div>
      )}
      {depts.map(d => (
        <div key={d.id} className="border-b py-3 flex justify-between">
          <div><span className="font-semibold">{d.name}</span><span className="text-sm text-gray-500 ml-3">{d.description}</span></div>
        </div>
      ))}
    </div>
  );
}
