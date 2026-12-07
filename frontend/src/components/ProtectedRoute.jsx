import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../auth";

/** Requires login. Optional `perm` ("upload" | "review" | "manageUsers") restricts by role. */
export default function ProtectedRoute({ perm, children }) {
  const { user, loading, can } = useAuth();
  const location = useLocation();

  if (loading) return <div className="center-screen">Loading...</div>;
  if (!user) return <Navigate to="/login" state={{ from: location }} replace />;
  if (perm && !can(perm)) {
    return (
      <div className="card narrow">
        <h2>Access denied</h2>
        <p className="muted">Your role ({user.role}) does not have permission to view this page.</p>
      </div>
    );
  }
  return children;
}
