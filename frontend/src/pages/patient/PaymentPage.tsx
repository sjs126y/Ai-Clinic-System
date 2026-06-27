import { useEffect, useState } from "react";
import { useSearchParams, useNavigate, useParams } from "react-router-dom";
import api from "../../api/client";

export default function PaymentPage() {
  const { paymentId } = useParams<{ paymentId: string }>();
  const [search] = useSearchParams();
  const nav = useNavigate();

  const tradeNo = search.get("trade_no") || "";
  const amount = Number(search.get("amount") || "0");
  const subject = search.get("subject") || "";

  const [status, setStatus] = useState<"paying" | "success" | "fail">("paying");
  const [countdown, setCountdown] = useState(3);

  useEffect(() => {
    if (!tradeNo) return;
    // 模拟支付：2 秒后自动成功
    const timer = setTimeout(async () => {
      try {
        await api.post("/payment/callback", { trade_no: tradeNo, status: "success", amount });
        setStatus("success");
      } catch {
        setStatus("fail");
      }
    }, 2000);
    return () => clearTimeout(timer);
  }, [tradeNo, amount]);

  // 成功后 3 秒返回
  useEffect(() => {
    if (status !== "success") return;
    const id = setInterval(() => setCountdown(c => c - 1), 1000);
    if (countdown <= 0) {
      nav("/patient/appointments", { replace: true });
    }
    return () => clearInterval(id);
  }, [status, countdown, nav]);

  return (
    <div className="max-w-md mx-auto py-12">
      <div className="bg-white rounded-2xl border border-gray-100 shadow-lg p-8 text-center">
        {status === "paying" && (
          <>
            <div className="w-16 h-16 mx-auto mb-4 rounded-full bg-blue-50 flex items-center justify-center">
              <div className="w-8 h-8 border-4 border-blue-500 border-t-transparent rounded-full animate-spin" />
            </div>
            <h2 className="text-lg font-bold text-gray-800 mb-2">正在支付</h2>
            <p className="text-sm text-gray-500 mb-4">{subject}</p>
            <p className="text-2xl font-bold text-blue-600 mb-6">
              ¥{(amount / 100).toFixed(2)}
            </p>
            <div className="bg-gray-50 rounded-xl p-4 text-xs text-gray-400">
              <p>模拟支付环境</p>
              <p className="mt-1">单号：{tradeNo}</p>
              <p className="mt-1 text-gray-300">将来对接支付宝沙箱 / 微信支付</p>
            </div>
          </>
        )}

        {status === "success" && (
          <>
            <div className="w-16 h-16 mx-auto mb-4 rounded-full bg-green-50 flex items-center justify-center text-3xl">
              ✅
            </div>
            <h2 className="text-lg font-bold text-green-700 mb-2">支付成功</h2>
            <p className="text-sm text-gray-500 mb-4">
              ¥{(amount / 100).toFixed(2)} 已付
            </p>
            <p className="text-xs text-gray-400">
              {countdown} 秒后返回...
            </p>
          </>
        )}

        {status === "fail" && (
          <>
            <div className="w-16 h-16 mx-auto mb-4 rounded-full bg-red-50 flex items-center justify-center text-3xl">
              ❌
            </div>
            <h2 className="text-lg font-bold text-red-700 mb-2">支付失败</h2>
            <button
              onClick={() => nav(-1)}
              className="mt-4 text-blue-600 text-sm hover:underline"
            >
              返回重试
            </button>
          </>
        )}
      </div>
    </div>
  );
}
