import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { API_BASE } from "../utils";
import { Icons } from "./UI";

function resolvePageTitle(pathname) {
  if (pathname === "/") return "Dashboard";
  if (pathname === "/invoices") return "Invoices";
  if (pathname.startsWith("/invoices/")) return "Invoice Review";
  if (pathname === "/upload") return "Upload Invoices";
  if (pathname === "/vendors") return "Vendors";
  if (pathname.startsWith("/vendors/")) return "Vendor Profile";
  if (pathname === "/users") return "Users";
  if (pathname === "/audit") return "Audit & Compliance";
  if (pathname === "/settings") return "Settings";
  return "Cortex Invoice Reader";
}

export default function Layout() {
  const { user, org, logout, can } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  const notifRef = useRef(null);
  const profileRef = useRef(null);

  useEffect(() => {
    function handleOutside(e) {
      if (notifRef.current && !notifRef.current.contains(e.target)) setNotifOpen(false);
      if (profileRef.current && !profileRef.current.contains(e.target)) setProfileOpen(false);
    }
    function handleKey(e) {
      if (e.key === "Escape") {
        setNotifOpen(false);
        setProfileOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, []);

  const workspaceLinks = [
    { to: "/", label: "Dashboard", icon: <Icons.Dashboard />, end: true, show: true },
    { to: "/invoices", label: "Invoices", icon: <Icons.Invoices />, show: true },
    { to: "/upload", label: "Upload", icon: <Icons.Upload />, show: can("upload") },
    { to: "/vendors", label: "Vendors", icon: <Icons.Vendors />, show: can("vendors") },
  ].filter((l) => l.show);

  const adminLinks = [
    { to: "/users", label: "Users", icon: <Icons.Users />, show: can("manageUsers") },
    { to: "/audit", label: "Audit & Compliance", icon: <Icons.Audit />, show: can("audit") },
    { to: "/settings", label: "Settings", icon: <Icons.Settings />, show: can("settings") },
  ].filter((l) => l.show);

  const brandName = org?.org_name || "Cortex Invoice Reader";
  const logoSrc = org?.has_logo && org?.logo_url ? `${API_BASE}${org.logo_url}` : null;
  const currentTitle = resolvePageTitle(location.pathname);
  const initials = (user.full_name || user.email || "U")[0].toUpperCase();

  return (
    <div className={`saas-shell ${collapsed ? "is-collapsed" : ""}`}>
      {mobileOpen && <div className="sidebar-backdrop" onClick={() => setMobileOpen(false)} />}

      <aside className={`sidebar ${mobileOpen ? "mobile-open" : ""}`}>
        <div className="sidebar-head">
          <div className="brand-wrap" title={brandName}>
            {logoSrc ? (
              <img src={logoSrc} alt={brandName} className="org-logo-img" />
            ) : (
              <span className="logo">{brandName[0].toUpperCase()}</span>
            )}
            {!collapsed && <span className="brand-text">{brandName}</span>}
          </div>
          <button
            className="icon-btn desktop-only"
            onClick={() => setCollapsed((c) => !c)}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <Icons.Expand /> : <Icons.Collapse />}
          </button>
        </div>

        <nav className="sidebar-nav" aria-label="Primary navigation">
          {!collapsed && <div className="nav-section-label">Workspace</div>}
          {workspaceLinks.map((l) => (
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

          {adminLinks.length > 0 && (
            <>
              {!collapsed ? <div className="nav-section-label nav-section-spaced">Administration</div> : <div className="nav-divider" />}
              {adminLinks.map((l) => (
                <NavLink
                  key={l.to}
                  to={l.to}
                  onClick={() => setMobileOpen(false)}
                  title={collapsed ? l.label : undefined}
                  className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
                >
                  <span className="nav-icon">{l.icon}</span>
                  {!collapsed && <span className="nav-label">{l.label}</span>}
                </NavLink>
              ))}
            </>
          )}
        </nav>

        <div className="sidebar-foot">
          <div className="sidebar-user">
            <div className="avatar">{initials}</div>
            {!collapsed && (
              <div className="user-meta">
                <div className="user-name" title={user.email}>{user.full_name || user.email}</div>
                <span className="sidebar-role">{user.role}</span>
              </div>
            )}
          </div>
          <button
            className="nav-item logout-btn"
            title="Sign out"
            onClick={() => {
              logout();
              navigate("/login");
            }}
          >
            <span className="nav-icon"><Icons.Logout /></span>
            {!collapsed && <span className="nav-label">Sign out</span>}
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="app-header">
          <div className="app-header-left">
            <button
              className="icon-btn mobile-only"
              onClick={() => setMobileOpen((o) => !o)}
              aria-label="Toggle navigation"
            >
              <Icons.Menu />
            </button>
            <div className="header-brand-mobile">
              {logoSrc ? (
                <img src={logoSrc} alt={brandName} className="org-logo-img sm" />
              ) : (
                <span className="logo sm">{brandName[0].toUpperCase()}</span>
              )}
            </div>
            <div className="header-title-group">
              <span className="header-app-name">{brandName}</span>
              <span className="header-sep" aria-hidden="true">/</span>
              <h1 className="header-page-title">{currentTitle}</h1>
            </div>
          </div>

          <div className="app-header-right">
            {can("upload") && location.pathname !== "/upload" && (
              <button className="btn btn-primary btn-sm header-upload-btn" onClick={() => navigate("/upload")}>
                <Icons.Upload />
                <span>Upload</span>
              </button>
            )}

            <div className="dropdown-wrap" ref={notifRef}>
              <button
                type="button"
                className={`header-icon-btn ${notifOpen ? "is-open" : ""}`}
                aria-label="Notifications"
                aria-expanded={notifOpen}
                onClick={() => {
                  setNotifOpen((v) => !v);
                  setProfileOpen(false);
                }}
              >
                <Icons.Bell />
              </button>
              {notifOpen && (
                <div className="dropdown-menu dropdown-notif" role="menu">
                  <div className="dropdown-head">
                    <span>Notifications</span>
                  </div>
                  <div className="dropdown-body">
                    <button
                      type="button"
                      className="dropdown-item"
                      onClick={() => {
                        setNotifOpen(false);
                        navigate("/invoices?status=needs_review");
                      }}
                    >
                      <span className="dropdown-item-title">Review queue</span>
                      <span className="dropdown-item-sub">Check invoices awaiting approval</span>
                    </button>
                    <button
                      type="button"
                      className="dropdown-item"
                      onClick={() => {
                        setNotifOpen(false);
                        navigate("/invoices?duplicate_only=true");
                      }}
                    >
                      <span className="dropdown-item-title">Duplicate checks</span>
                      <span className="dropdown-item-sub">Inspect flagged duplicate invoices</span>
                    </button>
                  </div>
                </div>
              )}
            </div>

            <div className="dropdown-wrap" ref={profileRef}>
              <button
                type="button"
                className={`profile-trigger ${profileOpen ? "is-open" : ""}`}
                aria-expanded={profileOpen}
                onClick={() => {
                  setProfileOpen((v) => !v);
                  setNotifOpen(false);
                }}
              >
                <span className="avatar avatar-sm">{initials}</span>
                <span className="profile-trigger-name">{user.full_name || user.email}</span>
                <Icons.ChevronDown />
              </button>

              {profileOpen && (
                <div className="dropdown-menu dropdown-profile" role="menu">
                  <div className="dropdown-user-card">
                    <div className="dropdown-user-name">{user.full_name || "Workspace user"}</div>
                    <div className="dropdown-user-email">{user.email}</div>
                    <span className={`role role-${user.role}`}>{user.role}</span>
                  </div>
                  <div className="dropdown-divider" />
                  {can("settings") && (
                    <button
                      type="button"
                      className="dropdown-item-row"
                      onClick={() => {
                        setProfileOpen(false);
                        navigate("/settings");
                      }}
                    >
                      <Icons.Settings />
                      <span>Organization settings</span>
                    </button>
                  )}
                  <button
                    type="button"
                    className="dropdown-item-row danger"
                    onClick={() => {
                      setProfileOpen(false);
                      logout();
                      navigate("/login");
                    }}
                  >
                    <Icons.Logout />
                    <span>Sign out</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="content">
          <div key={location.pathname} className="page-enter">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
