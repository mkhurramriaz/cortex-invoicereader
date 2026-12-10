import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import api, { errMsg } from "../api";
import { Icons } from "../components/UI";

const ACCEPT = ".pdf,.png,.jpg,.jpeg";

export default function Upload() {
  const inputRef = useRef(null);
  const [files, setFiles] = useState([]);
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState(null);
  const [error, setError] = useState("");

  function addFiles(list) {
    const valid = Array.from(list).filter((f) => /\.(pdf|png|jpe?g)$/i.test(f.name));
    setFiles((prev) => [...prev, ...valid]);
    setResults(null);
  }

  async function upload() {
    setBusy(true);
    setError("");
    try {
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f));
      const r = await api.post("/invoices/upload", fd);
      setResults(r.data.results);
      setFiles([]);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card narrow">
      <h2>Upload invoices</h2>
      <p className="muted">PDF, JPG or PNG, up to 15 MB each. Extraction runs automatically after upload.</p>

      <div
        className={`dropzone ${drag ? "drag" : ""}`}
        onClick={() => inputRef.current.click()}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); }}
      >
        <div className="dz-icon"><Icons.Upload /></div>
        <div className="dz-title">Drag and drop invoices here</div>
        <div className="muted">or click to browse files</div>
        <input ref={inputRef} type="file" multiple accept={ACCEPT} hidden onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
      </div>

      {files.length > 0 && (
        <>
          <ul className="filelist">
            {files.map((f, i) => (
              <li key={i}>
                <span className="file-item-name"><Icons.FileText /><span>{f.name}</span></span>
                <span className="muted mono">{(f.size / 1024).toFixed(0)} KB</span>
                <button className="link" onClick={() => setFiles(files.filter((_, j) => j !== i))}>Remove</button>
              </li>
            ))}
          </ul>
          <button className="btn btn-primary" onClick={upload} disabled={busy}>
            {busy ? "Uploading..." : `Upload ${files.length} file${files.length > 1 ? "s" : ""}`}
          </button>
        </>
      )}

      {error && <div className="alert alert-error">{error}</div>}

      {results && (
        <div className="results">
          <h3>Results</h3>
          <ul className="filelist">
            {results.map((r, i) => (
              <li key={i}>
                <span>{r.filename}</span>
                {r.error ? (
                  <span className="error">{r.error}</span>
                ) : (
                  <Link to={`/invoices/${r.id}`}>Uploaded, processing...</Link>
                )}
              </li>
            ))}
          </ul>
          <Link className="btn" to="/invoices">Go to invoice list</Link>
        </div>
      )}
    </div>
  );
}
