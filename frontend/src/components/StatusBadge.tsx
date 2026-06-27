const STATUS_LABELS: Record<string, { label: string; color: string }> = {
  PENDING: { label: "待支付", color: "bg-orange-100 text-orange-600" },
  CANCELLED: { label: "已取消", color: "bg-gray-100 text-gray-400 line-through" },
  TRIAGE: { label: "AI 预问诊", color: "bg-purple-100 text-purple-600" },
  CONFIRMED: { label: "已预约", color: "bg-blue-100 text-blue-600" },
  IN_CONSULTATION: { label: "就诊中", color: "bg-yellow-100 text-yellow-600" },
  PRESCRIPTION_REVIEW: { label: "AI 审核中", color: "bg-orange-100 text-orange-600" },
  DISPENSING: { label: "开药中", color: "bg-cyan-100 text-cyan-600" },
  DISPENSED: { label: "已取药", color: "bg-green-100 text-green-600" },
  RECOVERY: { label: "康复中", color: "bg-teal-100 text-teal-600" },
};

const OUTCOME_LABELS: Record<string, string> = {
  NORMAL: "通过",
  WARNING: "警告",
  BLOCK: "驳回",
  PENDING: "审核中",
};

export function statusLabel(s: string) {
  return STATUS_LABELS[s]?.label ?? s;
}
export function statusColor(s: string) {
  return STATUS_LABELS[s]?.color ?? "bg-gray-100 text-gray-600";
}
export function outcomeLabel(o: string | null) {
  return o ? OUTCOME_LABELS[o] ?? o : "审核中";
}
