import { HashRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import PatientDepartments from "./pages/patient/Departments";
import PatientDoctors from "./pages/patient/DoctorList";
import PatientAppointments from "./pages/patient/Appointments";
import PatientAppointmentDetail from "./pages/patient/AppointmentDetail";
import PatientTriage from "./pages/patient/Triage";
import PatientDoctorDetail from "./pages/patient/DoctorDetail";
import DoctorDashboard from "./pages/doctor/Dashboard";
import DoctorPrescription from "./pages/doctor/PrescriptionForm";
import DoctorReview from "./pages/doctor/ReviewResult";
import DoctorSchedules from "./pages/doctor/Schedules";
import DoctorReviews from "./pages/doctor/Reviews";
import AdminDashboard from "./pages/admin/Dashboard";
import AdminDepartments from "./pages/admin/Departments";
import AdminDoctors from "./pages/admin/Doctors";
import AdminEscalations from "./pages/admin/Escalations";
import AdminRag from "./pages/admin/RagManagement";
import AdminOrderItems from "./pages/admin/OrderItems";
import PatientPayment from "./pages/patient/PaymentPage";
import NotFound from "./pages/NotFound";
import ErrorBoundary from "./components/ErrorBoundary";

function ProtectedRoute({ role, children }: { role?: string; children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="flex justify-center py-20"><p className="text-gray-400">加载中...</p></div>;
  if (!user) return <Navigate to="/login" />;
  if (role && user.role !== role) return <Navigate to="/" />;
  return <>{children}</>;
}

function AppRoutes() {
  const { user, loading } = useAuth();
  return (
    <ErrorBoundary>
    <Routes>
      <Route path="/login" element={!loading && user ? <Navigate to="/" /> : <Login />} />
      <Route element={<Layout />}>
        <Route path="/" element={<Navigate to={user?.role === "patient" ? "/patient/departments" : user?.role === "doctor" ? "/doctor/dashboard" : "/admin/dashboard"} />} />
        <Route path="/patient/departments" element={<ProtectedRoute role="patient"><PatientDepartments /></ProtectedRoute>} />
        <Route path="/patient/doctors" element={<ProtectedRoute role="patient"><PatientDoctors /></ProtectedRoute>} />
        <Route path="/patient/appointments/:id" element={<ProtectedRoute role="patient"><PatientAppointmentDetail /></ProtectedRoute>} />
        <Route path="/patient/appointments" element={<ProtectedRoute role="patient"><PatientAppointments /></ProtectedRoute>} />
        <Route path="/patient/triage" element={<ProtectedRoute role="patient"><PatientTriage /></ProtectedRoute>} />
        <Route path="/patient/doctors/:id" element={<ProtectedRoute role="patient"><PatientDoctorDetail /></ProtectedRoute>} />
        <Route path="/patient/payment/:paymentId" element={<ProtectedRoute role="patient"><PatientPayment /></ProtectedRoute>} />
        <Route path="/doctor/dashboard" element={<ProtectedRoute role="doctor"><DoctorDashboard /></ProtectedRoute>} />
        <Route path="/doctor/prescription/:apptId" element={<ProtectedRoute role="doctor"><DoctorPrescription /></ProtectedRoute>} />
        <Route path="/doctor/review/:prescriptionId" element={<ProtectedRoute role="doctor"><DoctorReview /></ProtectedRoute>} />
        <Route path="/doctor/schedules" element={<ProtectedRoute role="doctor"><DoctorSchedules /></ProtectedRoute>} />
        <Route path="/doctor/reviews" element={<ProtectedRoute role="doctor"><DoctorReviews /></ProtectedRoute>} />
        <Route path="/admin/dashboard" element={<ProtectedRoute role="admin"><AdminDashboard /></ProtectedRoute>} />
        <Route path="/admin/departments" element={<ProtectedRoute role="admin"><AdminDepartments /></ProtectedRoute>} />
        <Route path="/admin/doctors" element={<ProtectedRoute role="admin"><AdminDoctors /></ProtectedRoute>} />
        <Route path="/admin/escalations" element={<ProtectedRoute role="admin"><AdminEscalations /></ProtectedRoute>} />
        <Route path="/admin/rag" element={<ProtectedRoute role="admin"><AdminRag /></ProtectedRoute>} />
        <Route path="/admin/medicines" element={<ProtectedRoute role="admin"><AdminOrderItems /></ProtectedRoute>} />
        <Route path="/*" element={<NotFound />} />
      </Route>
    </Routes>
    </ErrorBoundary>
  );
}

export default function App() {
  return (
    <HashRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </HashRouter>
  );
}
