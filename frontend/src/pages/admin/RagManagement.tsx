import { useEffect, useState } from "react";
import { adminApi } from "../../api/admin";

export default function RagManagement() {
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(false);
  const [path, setPath] = useState("");
  const [drugs, setDrugs] = useState("");
  const [severity, setSeverity] = useState("info");

  const [ragStats, setRagStats] = useState<any>(null);
  useEffect(() => {
    adminApi.getRagStats().then(r => setRagStats(r.data)).catch(() => {});
  }, []);

  const reingest = async () => {
    setLoading(true); setMsg("");
    try {
      const r = await adminApi.reingest();
      setMsg(`重建完成: ${r.data.before} → ${r.data.after}`);
    } catch { setMsg("重建失败"); }
    setLoading(false);
  };

  const ingestCrawled = async () => {
    setLoading(true); setMsg("");
    try {
      const r = await adminApi.ingestCrawled();
      setMsg(`摄入完成: ${r.data.ingested} 条`);
    } catch { setMsg("摄入失败"); }
    setLoading(false);
  };

  const ingestTranslated = async () => {
    setLoading(true); setMsg("");
    try {
      const r = await adminApi.ingestTranslated();
      setMsg(`摄入完成: ${r.data.ingested} 条`);
    } catch { setMsg("摄入失败，请先运行翻译"); }
    setLoading(false);
  };

  const uploadDoc = async () => {
    if (!path) return;
    setLoading(true); setMsg("");
    try {
      const r = await adminApi.uploadDocument(path, drugs, severity);
      setMsg(`上传完成: ${r.data.chunks_ingested} 个 chunks`);
    } catch { setMsg("上传失败"); }
    setLoading(false);
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <h2 className="text-xl font-bold">RAG 知识库管理</h2>

      {msg && <div className={`px-4 py-2 rounded-lg text-sm ${msg.includes("失败") ? "bg-red-50 text-red-600" : "bg-green-50 text-green-600"}`}>{msg}</div>}

      {/* 统计 */}
      <div className="grid grid-cols-2 gap-3">
        <div className="border rounded-lg p-4">
          <p className="text-2xl font-bold">{ragStats?.total_embeddings ?? "—"}</p>
          <p className="text-sm text-gray-500">知识库条目</p>
        </div>
        <div className="border rounded-lg p-4">
          <p className="text-2xl font-bold">{ragStats?.unique_drugs ?? "—"}</p>
          <p className="text-sm text-gray-500">覆盖药品数</p>
        </div>
      </div>

      {/* 操作 */}
      <div className="space-y-3">
        <div className="border rounded-lg p-4">
          <h3 className="font-semibold mb-2">重建知识库（当前 {ragStats?.total_embeddings ?? "—"} 条）</h3>
          <button onClick={reingest} disabled={loading} className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm hover:bg-blue-700 disabled:opacity-50">执行重建</button>
        </div>

        <div className="border rounded-lg p-4">
          <h3 className="font-semibold mb-2">摄入爬虫数据</h3>
          <div className="flex gap-2">
            <button onClick={ingestCrawled} disabled={loading} className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm hover:bg-blue-700 disabled:opacity-50">摄入英文</button>
            <button onClick={ingestTranslated} disabled={loading} className="bg-green-600 text-white px-4 py-2 rounded-lg text-sm hover:bg-green-700 disabled:opacity-50">摄入中文翻译</button>
          </div>
        </div>

        <div className="border rounded-lg p-4">
          <h3 className="font-semibold mb-2">上传文档</h3>
          <div className="grid grid-cols-3 gap-2 mb-2">
            <input className="border rounded px-3 py-2 text-sm" placeholder="文件路径" value={path} onChange={e => setPath(e.target.value)} />
            <input className="border rounded px-3 py-2 text-sm" placeholder="药品名" value={drugs} onChange={e => setDrugs(e.target.value)} />
            <select className="border rounded px-3 py-2 text-sm" value={severity} onChange={e => setSeverity(e.target.value)}>
              <option value="info">信息</option>
              <option value="严重">严重</option>
              <option value="警告">警告</option>
              <option value="轻微">轻微</option>
            </select>
          </div>
          <button onClick={uploadDoc} disabled={loading || !path} className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm hover:bg-blue-700 disabled:opacity-50">上传</button>
        </div>
      </div>
    </div>
  );
}
