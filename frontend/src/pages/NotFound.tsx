import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="min-h-[60vh] flex items-center justify-center">
      <div className="text-center">
        <p className="text-5xl mb-3">🔍</p>
        <p className="text-2xl font-bold text-gray-700 mb-2">404</p>
        <p className="text-gray-400 mb-6">页面不存在</p>
        <Link
          to="/"
          className="bg-blue-600 text-white px-5 py-2.5 rounded-xl text-sm font-medium hover:bg-blue-700 transition-colors inline-block"
        >
          返回首页
        </Link>
      </div>
    </div>
  );
}
