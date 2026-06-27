import api from "./client";

export const adminApi = {
  getStats: () => api.get("/admin/stats"),
  createDepartment: (data: { name: string; description?: string }) => api.post("/admin/departments", data),
  updateDepartment: (id: number, data: { name?: string; description?: string }) => api.put(`/admin/departments/${id}`, data),
  deleteDepartment: (id: number) => api.delete(`/admin/departments/${id}`),
  createDoctor: (data: { email: string; name: string; department_id: number; title: string; specialty?: string }) => api.post("/admin/doctors", data),
  updateDoctor: (id: number, data: { title?: string; specialty?: string; department_id?: number; tags?: string }) => api.put(`/admin/doctors/${id}`, data),
  deleteDoctor: (id: number) => api.delete(`/admin/doctors/${id}`),
  createSchedule: (data: { doctor_id: number; date: string; period: string; max_patients?: number }) => api.post("/admin/schedules", data),
  getEscalations: () => api.get("/admin/escalations"),
  resolveEscalation: (apptId: number, decision: string) => api.post(`/admin/escalations/${apptId}/resolve`, null, { params: { decision } }),
  // RAG
  reingest: () => api.post("/admin/rag/reingest"),
  ingestCrawled: () => api.post("/admin/rag/ingest-crawled"),
  ingestTranslated: () => api.post("/admin/rag/ingest-translated"),
  getRagStats: () => api.get("/admin/rag/stats"),
  uploadDocument: (path: string, drugs: string, severity: string) => api.post("/admin/rag/upload", null, { params: { path, drugs, severity } }),
  // Medicines
  getMedicines: (params?: { search?: string; category?: string }) => api.get("/admin/medicines", { params }),
  addMedicine: (data: { name: string; category: string; common_dosage?: string; common_frequency?: string; price?: number; description?: string }) => api.post("/admin/medicines", data),
  updateMedicine: (id: number, data: { name?: string; category?: string; common_dosage?: string; common_frequency?: string; price?: number; description?: string }) => api.put(`/admin/medicines/${id}`, data),
  deleteMedicine: (id: number) => api.delete(`/admin/medicines/${id}`),
  getNotifications: () => api.get("/admin/notifications"),
  ackNotifications: () => api.post("/admin/notifications/ack"),
};
