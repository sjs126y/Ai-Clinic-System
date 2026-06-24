import { useEffect, useState } from "react";
import { adminApi } from "../../api/admin";

interface Escalation { id: number; patient_id: number; doctor_id: number; block_count: number; prescription?: { id: number; review_outcome: string } }

export default function Escalations() {
  const [list, setList] = useState<Escalation[]>([]);
  useEffect(() => { adminApi.getEscalations().then(r => setList(r.data)); }, []);

  const resolve = async (id: number, decision: string) => {
    await adminApi.resolveEscalation(id, decision);
    adminApi.getEscalations().then(r => setList(r.data));
  };

  return (
    <div>
      <h2 className="text-xl font-bold mb-4">处方升级处理</h2>
      {list.length === 0 && <p className="text-gray-400">无升级请求</p>}
      {list.map(e => (
        <div key={e.id} className="border rounded-lg p-4 mb-3 flex justify-between items-center">
          <div>
            <p className="font-semibold">预约 #{e.id}</p>
            <p className="text-sm text-gray-500">驳回次数: {e.block_count}</p>
          </div>
          <div className="flex gap-2">
            <button onClick={() => resolve(e.id, "approve")} className="bg-green-600 text-white px-4 py-2 rounded-lg text-sm">通过</button>
            <button onClick={() => resolve(e.id, "reject")} className="bg-red-500 text-white px-4 py-2 rounded-lg text-sm">继续驳回</button>
          </div>
        </div>
      ))}
    </div>
  );
}
