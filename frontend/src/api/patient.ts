import api from "./client";

export const patientApi = {
  getDepartments: () => api.get("/patient/departments"),
  getDoctors: (params: {
    department_id?: number;
    date?: string;
    gender?: string;
  }) => api.get("/patient/doctors", { params }),
  getDoctorDetail: (doctorId: number) => api.get(`/patient/doctors/${doctorId}`),
  getSchedules: (doctorId: number, params?: { date_from?: string; days?: number }) =>
    api.get("/patient/schedules", {
      params: { doctor_id: doctorId, ...params },
    }),
  createAppointment: (data: {
    doctor_id: number;
    department_id: number;
    schedule_id: number;
    scheduled_date: string;
    period: string;
    patient_id?: number;
  }) => api.post("/patient/appointments", data),
  getMyAppointments: () => api.get("/patient/appointments"),
  getAppointmentDetail: (apptId: number) =>
    api.get(`/patient/appointments/${apptId}`),
  cancelAppointment: (apptId: number) =>
    api.patch(`/patient/appointments/${apptId}/cancel`),
  pickupAppointment: (apptId: number) =>
    api.post(`/patient/appointments/${apptId}/pickup`),
  createReview: (apptId: number, data: {
    doctor_id: number;
    rating: number;
    comment?: string;
  }) => api.post(`/patient/appointments/${apptId}/review`, data),
  startTriage: (message: string) =>
    api.post(`/patient/triage/start`, null, { params: { message } }),
  answerTriage: (answer: string) =>
    api.post(`/patient/triage/answer`, null, { params: { answer } }),
  getTriageHistory: () => api.get("/patient/triage/history"),
  clearTriageHistory: () => api.delete("/patient/triage/history"),
  searchMedicines: (params?: { search?: string; category?: string; limit?: number }) =>
    api.get("/patient/medicines", { params }),
  createPayment: (data: { appointment_id: number; type: string }) =>
    api.post("/payment/create", data),
  getPayment: (paymentId: number) =>
    api.get(`/payment/${paymentId}`),
};
