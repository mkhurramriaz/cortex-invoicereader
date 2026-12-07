import { useEffect, useState } from "react";
import api from "../api";

/** Fetches the original file with the auth header and shows it (image with zoom/rotate, or PDF). */
export default function FileViewer({ invoiceId, contentType }) {
  const [url, setUrl] = useState(null);
  const [error, setError] = useState("");
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const isPdf = contentType === "application/pdf";

  useEffect(() => {
    let objectUrl;
    let cancelled = false;
    setUrl(null);
    setError("");
    api
      .get(`/invoices/${invoiceId}/file`, { responseType: "blob" })
      .then((r) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(r.data);
        setUrl(objectUrl);
      })
      .catch(() => !cancelled && setError("Could not load the file"));
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [invoiceId]);

  return (
    <div className="viewer">
      {!isPdf && (
        <div className="viewer-tools">
          <button className="btn btn-sm" onClick={() => setZoom((z) => Math.max(0.4, z - 0.2))}>-</button>
          <span>{Math.round(zoom * 100)}%</span>
          <button className="btn btn-sm" onClick={() => setZoom((z) => Math.min(3, z + 0.2))}>+</button>
          <button className="btn btn-sm" onClick={() => setRotation((r) => (r + 90) % 360)}>Rotate</button>
          <button className="btn btn-sm" onClick={() => { setZoom(1); setRotation(0); }}>Reset</button>
        </div>
      )}
      <div className="viewer-body">
        {error && <p className="error">{error}</p>}
        {!url && !error && <p className="muted">Loading file...</p>}
        {url && isPdf && <iframe title="invoice" src={url} className="pdf-frame" />}
        {url && !isPdf && (
          <img
            src={url}
            alt="Invoice"
            style={{ transform: `scale(${zoom}) rotate(${rotation}deg)`, transformOrigin: "top center" }}
          />
        )}
      </div>
    </div>
  );
}
