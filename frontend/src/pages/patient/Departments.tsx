import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { patientApi } from "../../api/patient";

interface Dept { id: number; name: string; description?: string; }

export default function Departments() {
  const [depts, setDepts] = useState<Dept[]>([]);
  useEffect(() => { patientApi.getDepartments().then(r => setDepts(r.data)); }, []);

  return (
    <div>
      <h2 className="text-xl font-bold mb-4">选择科室</h2>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {depts.map(d => (
          <Link key={d.id} to={`/patient/doctors?dept=${d.id}&name=${encodeURIComponent(d.name)}`}
            className="p-4 border rounded-lg hover:border-blue-400 hover:shadow transition">
            <h3 className="font-semibold">{d.name}</h3>
            <p className="text-sm text-gray-500 mt-1">{d.description}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
