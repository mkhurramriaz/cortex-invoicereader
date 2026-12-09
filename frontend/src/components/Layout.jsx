import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { API_BASE } from "../utils";
import { Icons } from "./UI";

export default function Layout() {
  const { user, org, logout, can } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const links = [
    { to: "/", label: "Dashboard", icon: <Icons.Dashboard />, end: true, show: true },
    { to: "/invoices", label: "Invoices", icon: <Icons.Invoices />, show: true },
    { to: "/upload", label: "Upload", icon: <Icons.Upload />, show: can("upload") },
    { to: "/vendors", label: "Vendors", icon: <Icons.Vendors />, show: can("vendors") },
    { to: "/users", label: "Users", icon: <Icons.Users />, show: can("manageUsers") },
    { to: "/audit", label: "Audit & Compliance", icon: <Icons.Audit />, show: can("audit") },
    { to: "/settings", label: "Settings", icon: <Icons.Settings />, show: can("settings") },
  ].filter((l) => l.show);

  const logoSrc = org?.has_logo && org?.logo_url ? `${API_BASE}${org.logo_url}` : null;
  const currentTitle =
    links.find((l) => (l.end ? location.pathname === l.to : location.pathname.startsWith(l.to)))?.label ||
    org?.org_name ||
    "Cortex InvoiceReader";

  return (
    <div className={`saas-shell ${collapsed ? "is-collapsed" : ""}`}>
      {mobileOpen && <div className="sidebar-backdrop" onClick={() => setMobileOpen(false)} />}

      <aside className={`sidebar ${mobileOpen ? "mobile-open" : ""}`}>
        <div className="sidebar-head">
          <div className="brand-wrap" title={org?.org_name || "Cortex InvoiceReader"}>
            {logoSrc ? (
              <img src={logoSrc} alt={org.org_name} className="org-logo-img" />
            ) : (
              <span className="logo">{(org?.org_name || "C")[0].toUpperCase()}</span>
            )}
            {!collapsed && <span className="brand-text">{org?.org_name || "Cortex InvoiceReader"}</span>}
          </div>
          <button
            className="icon-btn desktop-only"
            onClick={() => setCollapsed((c) => !c)}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <Icons.Expand /> : <Icons.Collapse />}
          </button>
        </div>

        <nav className="sidebar-nav">
          {links.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              end={l.end}
              onClick={() => setMobileOpen(false)}
              title={collapsed ? l.label : undefined}
              className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            >
              <span className="nav-icon">{l.icon}</span>
              {!collapsed && <span className="nav-label">{l.label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-foot">
          <div className="sidebar-user">
            <div className="avatar">{(user.full_name || user.email || "U")[0].toUpperCase()}</div>
            {!collapsed && (
              <div className="user-meta">
                <div className="user-name" title={user.email}>{user.full_name || user.email}</div>
                <span className={`role role-${user.role}`}>{user.role}</span>
              </div>
            )}
          </div>
          <button
            className="nav-item logout-btn"
            title="Logout"
            onClick={() => {
              logout();
              navigate("/login");
            }}
          >
            <span className="nav-icon"><Icons.Logout /></span>
            {!collapsed && <span className="nav-label">Logout</span>}
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="mobile-bar">
          <button className="icon-btn" onClick={() => setMobileOpen((o) => !o)} aria-label="Toggle navigation">
            <Icons.Menu />
          </button>
          <span className="mobile-title">{currentTitle}</span>
          <span className={`role role-${user.role}`}>{user.role}</span>
        </header>

        <main className="content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
