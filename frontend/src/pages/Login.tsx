import { useState } from "react";
import { useAuth } from "../context/AuthContext";

export default function Login() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [form, setForm] = useState({ email: "", password: "", name: "", role: "patient" });
  const [err, setErr] = useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    if (!form.email.includes("@")) { setErr("请输入有效的邮箱地址"); return; }
    if (form.password.length < 4) { setErr("密码至少 4 位"); return; }
    if (mode === "register" && !form.name.trim()) { setErr("请输入姓名"); return; }
    try {
      if (mode === "login") {
        await login(form.email, form.password);
      } else {
        await register({ email: form.email, password: form.password, name: form.name, role: form.role });
      }
    } catch {
      setErr(mode === "login" ? "登录失败，请检查邮箱和密码" : "注册失败，请重试");
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-blue-50 to-indigo-100">
      <div className="bg-white rounded-2xl shadow-xl p-8 w-full max-w-md">
        <h1 className="text-2xl font-bold text-center mb-6">AI 诊所</h1>
        <div className="flex mb-6 bg-gray-100 rounded-lg p-1">
          {["login", "register"].map((m) => (
            <button
              key={m}
              onClick={() => setMode(m as "login" | "register")}
              className={`flex-1 py-2 rounded-md text-sm font-medium ${
                mode === m ? "bg-white shadow text-blue-600" : "text-gray-500"
              }`}
            >
              {m === "login" ? "登录" : "注册"}
            </button>
          ))}
        </div>
        <form onSubmit={submit} className="space-y-4">
          <input className="w-full border rounded-lg px-3 py-2 text-sm" placeholder="邮箱" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} required />
          <input className="w-full border rounded-lg px-3 py-2 text-sm" type="password" placeholder="密码" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} required />
          {mode === "register" && (
            <>
              <input className="w-full border rounded-lg px-3 py-2 text-sm" placeholder="姓名" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} required />
              <select className="w-full border rounded-lg px-3 py-2 text-sm" value={form.role} onChange={e => setForm({ ...form, role: e.target.value })}>
                <option value="patient">患者</option>
                <option value="doctor">医生</option>
              </select>
            </>
          )}
          {err && <p className="text-red-500 text-xs">{err}</p>}
          <button type="submit" className="w-full bg-blue-600 text-white rounded-lg py-2 text-sm font-medium hover:bg-blue-700">
            {mode === "login" ? "登录" : "注册"}
          </button>
        </form>
      </div>
    </div>
  );
}
