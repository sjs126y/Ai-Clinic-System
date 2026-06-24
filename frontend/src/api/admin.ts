import api from "./client";

export const adminApi = {
  getStats: () => api.get("/admin/stats"),
  createDepartment: (data: { name: string; description?: string }) =>
    api.post("/admin/departments", data),
  updateDepartment: (id: number, data: { name?: string; description?: string }) =>
    api.put(`/admin/departments/${id}`, data),
  createDoctor: (data: {
    email: string;
    name: string;
    department_id: number;
    title: string;
    specialty?: string;
  }) => api.post("/admin/doctors", data),
  createSchedule: (data: {
    doctor_id: number;
    date: string;
    period: string;
    max_patients?: number;
  }) => api.post("/admin/schedules", data),
  getEscalations: () => api.get("/admin/escalations"),
  resolveEscalation: (apptId: number, decision: string) =>
    api.post(`/admin/escalations/${apptId}/resolve`, null, {
      params: { decision },
    }),
};
