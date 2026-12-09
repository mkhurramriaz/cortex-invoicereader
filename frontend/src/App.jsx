import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import ProtectedRoute from "./components/ProtectedRoute";
import InvoiceList from "./pages/InvoiceList";
import InvoiceReview from "./pages/InvoiceReview";
import Login from "./pages/Login";
import Upload from "./pages/Upload";
import Users from "./pages/Users";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<Navigate to="/invoices" replace />} />
        <Route path="/invoices" element={<InvoiceList />} />
        <Route path="/invoices/:id" element={<InvoiceReview />} />
        <Route
          path="/upload"
          element={
            <ProtectedRoute perm="upload">
              <Upload />
            </ProtectedRoute>
          }
        />
        <Route
          path="/users"
          element={
            <ProtectedRoute perm="manageUsers">
              <Users />
            </ProtectedRoute>
          }
        />
      </Route>
      <Route path="*" element={<Navigate to="/invoices" replace />} />
    </Routes>
  );
}
