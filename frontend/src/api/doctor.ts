import api from "./client";

export const doctorApi = {
  getAppointments: () => api.get("/doctor/appointments"),
  getAppointment: (appointmentId: number) =>
    api.get(`/doctor/appointments/${appointmentId}`),
  startConsultation: (apptId: number) =>
    api.patch(`/doctor/appointments/${apptId}/start-consultation`),
  createPrescription: (data: {
    appointment_id: number;
    items: { drug_name: string; dosage: string; frequency: string; duration?: string }[];
  }) => api.post("/doctor/prescriptions", data),
  getPrescription: (prescriptionId: number) =>
    api.get(`/doctor/prescriptions/${prescriptionId}`),
  getReview: (prescriptionId: number) =>
    api.get(`/doctor/prescriptions/${prescriptionId}/review`),
  reopenPrescription: (prescriptionId: number) =>
    api.post(`/doctor/prescriptions/${prescriptionId}/reopen`),
  dispense: (apptId: number) =>
    api.post(`/doctor/appointments/${apptId}/dispense`),
  getSchedules: () => api.get("/doctor/schedules"),
  getReviews: () => api.get("/doctor/reviews"),
};
