import axios from "axios";

const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000" });

api.interceptors.request.use((cfg) => {
  const token = localStorage.getItem("token");
  if (token) cfg.headers.Authorization = `Bearer ${token}`;
  return cfg;
});

api.interceptors.response.use(
  (r) => r,
  (err) => {
    const isLogin = err.config?.url?.includes("/auth/login");
    if (err.response?.status === 401 && !isLogin) {
      localStorage.removeItem("token");
      if (!window.location.pathname.startsWith("/login")) window.location.href = "/login";
    }
    return Promise.reject(err);
  }
);

export function errMsg(e) {
  if (e?.request && !e?.response) return "Cannot reach the server. Check that the backend is running.";
  const d = e?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x) => x.msg).join("; ");
  if (d?.message) return d.message;
  if (e?.response?.status >= 500) return "Server error. Please try again.";
  return e?.message || "Something went wrong";
}

/** Like errMsg, but for requests made with responseType "blob" (error body arrives as a Blob). */
export async function blobErrMsg(e) {
  if (e?.response?.data instanceof Blob) {
    try {
      const body = JSON.parse(await e.response.data.text());
      return errMsg({ response: { ...e.response, data: body } });
    } catch {
      return errMsg({ ...e, response: undefined, request: undefined });
    }
  }
  return errMsg(e);
}

export default api;
