import { Navigate, Outlet } from "react-router-dom";
import { useAuthStore } from "../../store/auth";

export default function PrivateRoute() {
  const { token } = useAuthStore();
  return token ? <Outlet /> : <Navigate to="/login" replace />;
}
