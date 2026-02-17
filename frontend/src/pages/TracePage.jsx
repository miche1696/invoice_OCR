import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getDocument } from "../api";

export default function TracePage() {
  const { documentId } = useParams();
  const [doc, setDoc] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getDocument(documentId)
      .then(setDoc)
      .catch((err) => setError(err.response?.data?.detail || err.message));
  }, [documentId]);

  if (error) return <div className="panel error-text">{error}</div>;
  if (!doc) return <div className="panel">Loading trace...</div>;

  return (
    <div className="stack-large">
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Trace: {doc.document_id}</h2>
            <p className="muted">{doc.filename}</p>
          </div>
          <Link to={`/documents/${doc.document_id}`}>Back to Review</Link>
        </div>
      </section>

      <section className="panel">
        <h3>Stage Timeline</h3>
        <table className="data-table">
          <thead>
            <tr>
              <th>Stage</th>
              <th>Status</th>
              <th>Duration (ms)</th>
              <th>Model</th>
              <th>Artifact</th>
              <th>Error</th>
            </tr>
          </thead>
          <tbody>
            {(doc.traces || []).map((trace, idx) => (
              <tr key={idx}>
                <td>{trace.stage}</td>
                <td>{trace.status}</td>
                <td>{trace.duration_ms}</td>
                <td>{trace.model_version || "-"}</td>
                <td className="mono">{trace.artifact_key || "-"}</td>
                <td>{trace.error || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <h3>Audit Events</h3>
        <table className="data-table">
          <thead>
            <tr>
              <th>Revision</th>
              <th>Action</th>
              <th>Reason</th>
              <th>Actor</th>
              <th>Time</th>
            </tr>
          </thead>
          <tbody>
            {(doc.audits || []).map((audit, idx) => (
              <tr key={idx}>
                <td>{audit.revision}</td>
                <td>{audit.action}</td>
                <td>{audit.reason || "-"}</td>
                <td>{audit.actor}</td>
                <td>{new Date(audit.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <h3>Export Versions</h3>
        <table className="data-table">
          <thead>
            <tr>
              <th>Version</th>
              <th>Idempotency key</th>
              <th>Webhook status</th>
              <th>Payload hash</th>
              <th>Time</th>
            </tr>
          </thead>
          <tbody>
            {(doc.exports || []).map((exp, idx) => (
              <tr key={idx}>
                <td>{exp.export_version}</td>
                <td className="mono">{exp.idempotency_key}</td>
                <td>{exp.webhook_status || "SKIPPED"}</td>
                <td className="mono">{exp.payload_hash}</td>
                <td>{new Date(exp.exported_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
