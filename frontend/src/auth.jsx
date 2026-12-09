import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import api from "./api";

const AuthContext = createContext(null);

// Mirrors backend RBAC (admin always passes)
const PERMS = {
  upload: ["admin", "uploader"],
  review: ["admin", "reviewer"],
  vendors: ["admin", "reviewer", "viewer"],
  manageVendors: ["admin"],
  audit: ["admin", "reviewer"],
  manageUsers: ["admin"],
  settings: ["admin"],
};

const DEFAULT_ORG = { org_name: "Cortex InvoiceReader", has_logo: false, logo_url: null };

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [org, setOrg] = useState(DEFAULT_ORG);
  const [loading, setLoading] = useState(!!localStorage.getItem("token"));

  const refreshOrg = useCallback(async () => {
    try {
      const r = await api.get("/settings/public");
      setOrg(r.data);
    } catch {
      // keep fallback org branding
    }
  }, []);

  useEffect(() => {
    refreshOrg();
    if (!localStorage.getItem("token")) return;
    api
      .get("/auth/me")
      .then((r) => setUser(r.data))
      .catch(() => localStorage.removeItem("token"))
      .finally(() => setLoading(false));
  }, [refreshOrg]);

  const login = useCallback(async (email, password) => {
    const body = new URLSearchParams({ username: email, password });
    const r = await api.post("/auth/login", body);
    localStorage.setItem("token", r.data.access_token);
    setUser(r.data.user);
    return r.data.user;
  }, []);

  const logout = useCallback(() => {
    if (localStorage.getItem("token")) {
      api.post("/auth/logout").catch(() => {});
    }
    localStorage.removeItem("token");
    setUser(null);
  }, []);

  const value = useMemo(() => {
    const can = (perm) => !!user && (PERMS[perm] || []).includes(user.role);
    return { user, org, loading, login, logout, can, refreshOrg };
  }, [user, org, loading, login, logout, refreshOrg]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
