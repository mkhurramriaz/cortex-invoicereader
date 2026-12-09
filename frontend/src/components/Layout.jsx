import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";

export default function Layout() {
  const { user, logout, can } = useAuth();
  const navigate = useNavigate();

  const links = [
    { to: "/invoices", label: "Invoices", show: true },
    { to: "/upload", label: "Upload", show: can("upload") },
    { to: "/users", label: "Users", show: can("manageUsers") },
  ].filter((l) => l.show);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo">C</span> Cortex <b>InvoiceReader</b>
        </div>
        <nav>
          {links.map((l) => (
            <NavLink key={l.to} to={l.to} className={({ isActive }) => (isActive ? "active" : "")}>
              {l.label}
            </NavLink>
          ))}
        </nav>
        <div className="userbox">
          <div className="who">
            <div>{user.full_name || user.email}</div>
            <span className={`role role-${user.role}`}>{user.role}</span>
          </div>
          <button
            className="btn btn-ghost"
            onClick={() => {
              logout();
              navigate("/login");
            }}
          >
            Sign out
          </button>
        </div>
      </header>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
