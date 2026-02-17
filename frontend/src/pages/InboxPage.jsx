import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { deleteDocument, importPurchaseOrders, listDocuments, uploadDocument } from "../api";
import StatusBadge from "../components/StatusBadge";

export default function InboxPage() {
  const navigate = useNavigate();
  const [documents, setDocuments] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState("");
  const [uploadResult, setUploadResult] = useState("");
  const [poImportMsg, setPoImportMsg] = useState("");
  const [actionError, setActionError] = useState("");
  const [deletingDocumentId, setDeletingDocumentId] = useState("");

  async function refresh() {
    try {
      const rows = await listDocuments();
      setDocuments(rows);
    } catch (err) {
      setUploadError(err.response?.data?.detail || err.message);
    }
  }

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, []);

  async function onUpload(e) {
    e.preventDefault();
    const file = e.target.file.files[0];
    if (!file) return;

    setUploading(true);
    setUploadError("");
    setUploadResult("");
    try {
      const result = await uploadDocument(file);
      setUploadResult(`Uploaded ${result.document_id} (${result.status})`);
      await refresh();
      e.target.reset();
    } catch (err) {
      setUploadError(err.response?.data?.detail || err.message);
    } finally {
      setUploading(false);
    }
  }

  async function onImportPO(e) {
    e.preventDefault();
    const file = e.target.csv.files[0];
    if (!file) return;

    try {
      const result = await importPurchaseOrders(file);
      setPoImportMsg(`Imported ${result.imported_headers} POs and ${result.imported_lines} lines`);
      e.target.reset();
    } catch (err) {
      setPoImportMsg(err.response?.data?.detail || err.message);
    }
  }

  async function onDeleteDocument(doc) {
    const confirmed = window.confirm(
      `Delete invoice "${doc.filename}" (${doc.document_id})?\nThis action cannot be undone.`,
    );
    if (!confirmed) return;

    setActionError("");
    setDeletingDocumentId(doc.document_id);
    try {
      await deleteDocument(doc.document_id);
      await refresh();
    } catch (err) {
      setActionError(err.response?.data?.detail || err.message);
    } finally {
      setDeletingDocumentId("");
    }
  }

  return (
    <div className="stack-large">
      <section className="panel upload-hub">
        <div className="panel-header upload-hub-header">
          <div>
            <h2>Upload Center</h2>
            <p className="muted">
              Upload invoices and purchase orders to keep extraction and matching aligned.
            </p>
          </div>
        </div>

        <div className="upload-grid">
          <article className="upload-card">
            <h3>Invoice Upload</h3>
            <p className="muted">Accepted: PDF, PNG, JPG (max 20MB, max 30 pages).</p>
            <form onSubmit={onUpload} className="stack">
              <input name="file" type="file" accept=".pdf,.png,.jpg,.jpeg" />
              <button className="button-primary" disabled={uploading} type="submit">
                {uploading ? "Uploading..." : "Upload Invoice"}
              </button>
            </form>
            {uploadResult && <p className="ok-text">{uploadResult}</p>}
            {uploadError && <p className="error-text">{uploadError}</p>}
          </article>

          <article className="upload-card">
            <h3>Purchase Order Upload</h3>
            <p className="muted">Load or update purchase orders from CSV for invoice matching.</p>
            <form onSubmit={onImportPO} className="stack">
              <input name="csv" type="file" accept=".csv" />
              <button className="button-primary" type="submit">
                Upload Purchase Order CSV
              </button>
            </form>
            {poImportMsg && <p>{poImportMsg}</p>}
          </article>
        </div>
      </section>

      <section className="panel">
        <div className="panel-header">
          <h2>Inbox</h2>
          <button className="button-secondary" onClick={refresh}>
            Refresh
          </button>
        </div>
        {actionError && <p className="error-text">{actionError}</p>}

        <table className="data-table">
          <thead>
            <tr>
              <th>Document</th>
              <th>Status</th>
              <th>Revision</th>
              <th>Exports</th>
              <th>Updated</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {documents.map((doc) => (
              <tr key={doc.document_id}>
                <td>
                  <strong>{doc.filename}</strong>
                  <div className="muted">{doc.document_id}</div>
                </td>
                <td>
                  <StatusBadge status={doc.status} />
                </td>
                <td>{doc.revision}</td>
                <td>{doc.latest_export_version}</td>
                <td>{new Date(doc.updated_at).toLocaleString()}</td>
                <td>
                  <div className="inline-actions">
                    <button
                      type="button"
                      className="button-primary button-sm"
                      onClick={() => navigate(`/documents/${doc.document_id}`)}
                    >
                      Review
                    </button>
                    <Link className="button-link button-sm" to={`/documents/${doc.document_id}/trace`}>
                      Trace
                    </Link>
                    <button
                      className="danger button-sm"
                      type="button"
                      onClick={() => onDeleteDocument(doc)}
                      disabled={Boolean(deletingDocumentId)}
                    >
                      {deletingDocumentId === doc.document_id ? "Deleting..." : "Delete"}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
