import { useEffect, useState } from "react";
import { adminApi } from "../../api/admin";

interface Esc { id: number; patient_id: number; doctor_id: number; block_count: number; scheduled_date: string; prescription?: { id: number; review_detail?: any; items?: { drug_name: string }[] } }

export default function Escalations() {
  const [list, setList] = useState<Esc[]>([]);
  useEffect(() => { adminApi.getEscalations().then(r => setList(r.data)); }, []);

  const resolve = async (id: number, decision: string, e: React.MouseEvent) => {
    e.preventDefault();
    await adminApi.resolveEscalation(id, decision);
    adminApi.getEscalations().then(r => setList(r.data));
  };

  return (
    <div>
      <h2 className="text-xl font-bold mb-4">处方升级处理</h2>
      {list.length === 0 && <div className="text-center py-12 text-gray-400">暂无升级请求</div>}
      {list.map(e => (
        <div key={e.id} className="border rounded-lg p-4 mb-3 space-y-3">
          <div className="flex justify-between items-start">
            <div className="space-y-1">
              <p className="font-semibold">预约 #{e.id} — {e.scheduled_date}</p>
              <p className="text-sm text-red-500 font-medium">⚠️ AI 已驳回 {e.block_count} 次</p>
              <p className="text-sm text-gray-500">患者 ID: {e.patient_id} | 医生 ID: {e.doctor_id}</p>
              {e.prescription?.items && (
                <div className="flex flex-wrap gap-1 mt-1">
                  {e.prescription.items.map((it: any, i: number) => (
                    <span key={i} className="text-xs bg-gray-100 px-2 py-0.5 rounded">{it.drug_name}</span>
                  ))}
                </div>
              )}
            </div>
            <div className="flex gap-2 flex-shrink-0">
              <button onClick={(ev) => resolve(e.id, "approve", ev)} className="bg-green-600 text-white px-4 py-2 rounded-lg text-sm hover:bg-green-700">强制通过</button>
              <button onClick={(ev) => resolve(e.id, "reject", ev)} className="bg-red-500 text-white px-4 py-2 rounded-lg text-sm hover:bg-red-600">继续驳回</button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
