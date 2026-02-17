import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  autofixTotals,
  exportDocument,
  fileUrl,
  getDocument,
  patchDocument,
  validateDocument,
} from "../api";
import ConfidenceBadge from "../components/ConfidenceBadge";
import FieldInput from "../components/FieldInput";
import StatusBadge from "../components/StatusBadge";

function clone(obj) {
  return JSON.parse(JSON.stringify(obj));
}

function setFieldValue(draft, section, key, value) {
  const next = clone(draft);
  next[section] = next[section] || {};
  next[section][key] = next[section][key] || {
    value: "",
    confidence: null,
    source: null,
    normalized: null,
    derived: false,
  };
  next[section][key].value = value;
  next[section][key].normalized = null;
  return next;
}

function formatConfidence(value) {
  if (typeof value !== "number") return "-";
  return value.toFixed(2);
}

function toBoxes(draft) {
  if (!draft) return [];
  const out = [];
  const seen = new Set();
  const deselectedEntityIds = new Set(
    (draft.recognized_entities || [])
      .filter((entity) => entity?.selected === false && entity?.id)
      .map((entity) => String(entity.id)),
  );
  function pushBox(label, source) {
    const bbox = source?.bbox;
    if (!bbox || bbox.length !== 4) return;
    const page = source?.page ?? "";
    const key = [page, ...bbox.map((value) => Number(value).toFixed(6))].join("|");
    if (seen.has(key)) return;
    seen.add(key);
    out.push({ label, bbox });
  }

  const sections = ["supplier", "invoice", "totals"];
  sections.forEach((section) => {
    const map = draft[section] || {};
    Object.entries(map).forEach(([key, field]) => {
      if (field?.entity_id && deselectedEntityIds.has(String(field.entity_id))) {
        return;
      }
      pushBox(`${section}.${key}`, field?.source);
    });
  });
  (draft.line_items || []).forEach((line, idx) => {
    Object.entries(line).forEach(([key, field]) => {
      if (field?.entity_id && deselectedEntityIds.has(String(field.entity_id))) {
        return;
      }
      pushBox(`line ${idx + 1}.${key}`, field?.source);
    });
  });
  (draft.recognized_entities || []).forEach((entity) => {
    if (entity?.selected === false) return;
    pushBox(entity?.type || "entity", entity?.source);
  });
  return out;
}

export default function ReviewPage() {
  const { documentId } = useParams();
  const [doc, setDoc] = useState(null);
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [editReason, setEditReason] = useState("");
  const [forceReady, setForceReady] = useState(false);
  const [forceReason, setForceReason] = useState("");
  const [sendWebhook, setSendWebhook] = useState(true);
  const [showSaveDialog, setShowSaveDialog] = useState(false);
  const [showFieldsDialog, setShowFieldsDialog] = useState(false);
  const [saveEditReason, setSaveEditReason] = useState("");
  const [saveOverrideReason, setSaveOverrideReason] = useState("");
  const [imagePreviewFailed, setImagePreviewFailed] = useState(false);
  const [showOverlayBoxes, setShowOverlayBoxes] = useState(true);
  const [showWarnings, setShowWarnings] = useState(false);

  async function load() {
    const data = await getDocument(documentId);
    setDoc(data);
    setDraft(data.extraction_result || null);
  }

  useEffect(() => {
    load().catch((err) => setMessage(err.response?.data?.detail || err.message));
  }, [documentId]);

  useEffect(() => {
    if (!doc || doc.status !== "PROCESSING") return;
    const t = setInterval(() => {
      load().catch(() => {});
    }, 3000);
    return () => clearInterval(t);
  }, [doc]);

  useEffect(() => {
    setImagePreviewFailed(false);
  }, [doc?.document_id]);

  useEffect(() => {
    setShowWarnings(false);
  }, [documentId]);

  useEffect(() => {
    setShowOverlayBoxes(true);
  }, [documentId]);

  const boxes = useMemo(() => toBoxes(draft), [draft]);

  function openSaveDialog() {
    setSaveEditReason(editReason);
    setSaveOverrideReason(forceReason);
    setShowSaveDialog(true);
  }

  async function onSave() {
    if (!draft) return;
    setSaving(true);
    try {
      const updated = await patchDocument(documentId, draft, saveEditReason || null);
      setDoc(updated);
      setDraft(updated.extraction_result);
      setEditReason(saveEditReason);
      setForceReason(saveOverrideReason);
      setShowSaveDialog(false);
      setMessage("Saved.");
    } catch (err) {
      setMessage(err.response?.data?.detail || err.message);
    } finally {
      setSaving(false);
    }
  }

  async function onValidate() {
    try {
      const updated = await validateDocument(documentId, {
        force_ready: forceReady,
        reason: forceReason || null,
      });
      setDoc(updated);
      setDraft(updated.extraction_result);
      setMessage("Validation completed.");
    } catch (err) {
      setMessage(err.response?.data?.detail || err.message);
    }
  }

  async function onAutofix() {
    try {
      await autofixTotals(documentId);
      await load();
      setMessage("Totals auto-fixed.");
    } catch (err) {
      setMessage(err.response?.data?.detail || err.message);
    }
  }

  async function onExport() {
    try {
      const result = await exportDocument(documentId, { send_webhook: sendWebhook });
      setMessage(`Exported v${result.export_version}. Webhook: ${result.webhook_status || "SKIPPED"}`);
      await load();
    } catch (err) {
      setMessage(err.response?.data?.detail || err.message);
    }
  }

  function addLine() {
    const next = clone(draft);
    next.line_items = next.line_items || [];
    next.line_items.push({
      line_no: next.line_items.length + 1,
      item_code: { value: "", confidence: null },
      description: { value: "", confidence: null },
      quantity: { value: "", confidence: null },
      uom: { value: "", confidence: null },
      unit_price: { value: "", confidence: null },
      line_net_amount: { value: "", confidence: null },
      vat_rate: { value: "", confidence: null },
    });
    setDraft(next);
  }

  function removeLine(index) {
    const next = clone(draft);
    next.line_items = (next.line_items || []).filter((_, idx) => idx !== index);
    next.line_items.forEach((line, idx) => {
      line.line_no = idx + 1;
    });
    setDraft(next);
  }

  function updateLine(index, field, value) {
    const next = clone(draft);
    next.line_items[index][field] = next.line_items[index][field] || {};
    next.line_items[index][field].value = value;
    next.line_items[index][field].normalized = null;
    setDraft(next);
  }

  function setRecognizedSelection(index, selected) {
    const next = clone(draft);
    next.recognized_entities = next.recognized_entities || [];
    if (!next.recognized_entities[index]) return;
    next.recognized_entities[index].selected = selected;
    setDraft(next);
  }

  function setAllRecognized(selected) {
    const next = clone(draft);
    next.recognized_entities = (next.recognized_entities || []).map((entity) => ({
      ...entity,
      selected,
    }));
    setDraft(next);
  }

  if (!doc || !draft) {
    return <div className="panel">Loading document...</div>;
  }

  const findings = doc.validation_result?.findings || [];
  const errorFindings = findings.filter((finding) => finding.severity === "ERROR");
  const warningFindings = findings.filter((finding) => finding.severity !== "ERROR");
  const recognizedEntities = draft.recognized_entities || [];
  const isPdfPreview = (doc.mime_type || "").toLowerCase() === "application/pdf";
  const useIframePreview = isPdfPreview || imagePreviewFailed;
  const showBoxes = !useIframePreview && showOverlayBoxes;
  const overlayHelpText = useIframePreview
    ? "Overlay disabled for iframe preview because dimensions may not match exactly."
    : showOverlayBoxes
      ? "Red boxes represent extracted field sources with normalized coordinates."
      : "Bounding boxes are hidden. Click the eye icon to show them.";

  return (
    <>
      <div className="review-layout">
        <section className="panel review-doc-panel">
          <div className="panel-header preview-title-row">
            <h3>Document Preview + Bounding Boxes</h3>
            <button
              type="button"
              className={`icon-button preview-eye-button ${showOverlayBoxes ? "is-on" : "is-off"}`}
              onClick={() => setShowOverlayBoxes((prev) => !prev)}
              aria-label={showOverlayBoxes ? "Hide bounding boxes" : "Show bounding boxes"}
              title={showOverlayBoxes ? "Hide boxes" : "Show boxes"}
            >
              {showOverlayBoxes ? (
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M1 12S5 5 12 5s11 7 11 7-4 7-11 7S1 12 1 12z" />
                  <circle cx="12" cy="12" r="3" />
                </svg>
              ) : (
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M17.94 17.94A10.7 10.7 0 0 1 12 19c-7 0-11-7-11-7a20.2 20.2 0 0 1 5.06-5.94" />
                  <path d="M9.9 4.24A11.3 11.3 0 0 1 12 4c7 0 11 7 11 7a20.1 20.1 0 0 1-3.08 4.2" />
                  <path d="M14.12 14.12A3 3 0 1 1 9.88 9.88" />
                  <path d="m1 1 22 22" />
                </svg>
              )}
            </button>
          </div>
          <div className="doc-overlay-scroll">
            <div className={`doc-overlay-stage ${useIframePreview ? "is-iframe" : "is-image"}`}>
              {!useIframePreview ? (
                <img
                  className="doc-overlay-image"
                  src={fileUrl(documentId)}
                  alt={doc.filename}
                  onError={() => setImagePreviewFailed(true)}
                />
              ) : (
                <iframe className="doc-overlay-fallback" title="Invoice preview" src={fileUrl(documentId)} />
              )}
              {showBoxes && (
                <div className="doc-overlay-layer">
                  {boxes.map((box, idx) => (
                    <div
                      className="overlay-box"
                      key={`${box.label}-${idx}`}
                      style={{
                        left: `${box.bbox[0] * 100}%`,
                        top: `${box.bbox[1] * 100}%`,
                        width: `${box.bbox[2] * 100}%`,
                        height: `${box.bbox[3] * 100}%`,
                      }}
                      title={box.label}
                    />
                  ))}
                </div>
              )}
            </div>
          </div>
          <p className="muted">{overlayHelpText}</p>
        </section>

        <section className="panel review-right-panel">
          <div className="panel-header">
            <div className="review-right-title">
              <h2>Review</h2>
            </div>
            <div className="review-header-actions">
              <Link className="button-link" to={`/documents/${documentId}/trace`}>
                Open trace
              </Link>
              <button type="button" onClick={() => setShowFieldsDialog(true)}>
                Select fields
              </button>
              <StatusBadge status={doc.status} />
            </div>
          </div>

          {message && <p className="ok-text">{message}</p>}
          {doc.processing_error && <p className="error-text">{doc.processing_error}</p>}

          <div className="review-right-content">
            <section className="review-section">
              <h3>Header Fields</h3>
              <div className="review-header-grid">
                <FieldInput
                  label="Supplier name"
                  field={draft.supplier?.name}
                  onChange={(v) => setDraft(setFieldValue(draft, "supplier", "name", v))}
                />
                <FieldInput
                  label="Supplier VAT"
                  field={draft.supplier?.vat_id}
                  onChange={(v) => setDraft(setFieldValue(draft, "supplier", "vat_id", v))}
                />
                <FieldInput
                  label="Invoice number"
                  field={draft.invoice?.number}
                  onChange={(v) => setDraft(setFieldValue(draft, "invoice", "number", v))}
                />
                <FieldInput
                  label="Invoice date"
                  field={draft.invoice?.date}
                  onChange={(v) => setDraft(setFieldValue(draft, "invoice", "date", v))}
                />
                <FieldInput
                  label="Currency"
                  field={draft.invoice?.currency}
                  onChange={(v) => setDraft(setFieldValue(draft, "invoice", "currency", v))}
                />
                <FieldInput
                  label="PO number"
                  field={draft.invoice?.po_number}
                  onChange={(v) => setDraft(setFieldValue(draft, "invoice", "po_number", v))}
                />
                <FieldInput
                  label="Net amount"
                  field={draft.totals?.net_amount}
                  onChange={(v) => setDraft(setFieldValue(draft, "totals", "net_amount", v))}
                />
                <FieldInput
                  label="VAT amount"
                  field={draft.totals?.vat_amount}
                  onChange={(v) => setDraft(setFieldValue(draft, "totals", "vat_amount", v))}
                />
                <FieldInput
                  label="Gross amount"
                  field={draft.totals?.gross_amount}
                  onChange={(v) => setDraft(setFieldValue(draft, "totals", "gross_amount", v))}
                />
              </div>
            </section>

            <section className="review-section review-line-items">
              <div className="panel-header">
                <h3>Line Items</h3>
                <button onClick={addLine}>Add line</button>
              </div>

              <div className="line-items-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Code</th>
                      <th>Description</th>
                      <th>Qty</th>
                      <th>UOM</th>
                      <th>Unit price</th>
                      <th>Line net</th>
                      <th>Conf</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(draft.line_items || []).map((line, idx) => (
                      <tr key={idx}>
                        <td>{line.line_no || idx + 1}</td>
                        <td>
                          <input
                            value={line.item_code?.value ?? ""}
                            onChange={(e) => updateLine(idx, "item_code", e.target.value)}
                          />
                        </td>
                        <td>
                          <input
                            value={line.description?.value ?? ""}
                            onChange={(e) => updateLine(idx, "description", e.target.value)}
                          />
                        </td>
                        <td>
                          <input
                            value={line.quantity?.value ?? ""}
                            onChange={(e) => updateLine(idx, "quantity", e.target.value)}
                          />
                        </td>
                        <td>
                          <input
                            value={line.uom?.value ?? ""}
                            onChange={(e) => updateLine(idx, "uom", e.target.value)}
                          />
                        </td>
                        <td>
                          <input
                            value={line.unit_price?.value ?? ""}
                            onChange={(e) => updateLine(idx, "unit_price", e.target.value)}
                          />
                        </td>
                        <td>
                          <input
                            value={line.line_net_amount?.value ?? ""}
                            onChange={(e) => updateLine(idx, "line_net_amount", e.target.value)}
                          />
                        </td>
                        <td>
                          <ConfidenceBadge confidence={line.description?.confidence} />
                        </td>
                        <td>
                          <button className="danger" onClick={() => removeLine(idx)}>
                            Remove
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="review-section review-findings-section">
              <h3>Validation Findings</h3>
              {findings.length === 0 ? (
                <p className="ok-text">No findings.</p>
              ) : (
                <>
                  {errorFindings.length > 0 ? (
                    <ul className="findings-list">
                      {errorFindings.map((f, idx) => (
                        <li key={`error-${f.code}-${idx}`} className="finding-error">
                          <strong>{f.severity}</strong> {f.code} {f.field ? `(${f.field})` : ""}: {f.message}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="ok-text">No errors.</p>
                  )}
                  {warningFindings.length > 0 && (
                    <div className="warnings-toggle-wrap">
                      <button type="button" onClick={() => setShowWarnings((prev) => !prev)}>
                        {showWarnings
                          ? `Hide warnings (${warningFindings.length})`
                          : `Show warnings (${warningFindings.length})`}
                      </button>
                    </div>
                  )}
                  {showWarnings && warningFindings.length > 0 && (
                    <ul className="findings-list">
                      {warningFindings.map((f, idx) => (
                        <li key={`warn-${f.code}-${idx}`} className="finding-warn">
                          <strong>{f.severity}</strong> {f.code} {f.field ? `(${f.field})` : ""}: {f.message}
                        </li>
                      ))}
                    </ul>
                  )}
                </>
              )}
            </section>
          </div>

          <div className="review-actions-footer">
            <div className="review-actions-right">
              <label className="inline-toggle">
                <input
                  type="checkbox"
                  checked={sendWebhook}
                  onChange={(e) => setSendWebhook(e.target.checked)}
                />
                Send webhook
              </label>
              <label className="inline-toggle">
                <input
                  type="checkbox"
                  checked={forceReady}
                  onChange={(e) => setForceReady(e.target.checked)}
                />
                Force READY on revalidate
              </label>
              <button onClick={onAutofix}>Auto-fix totals</button>
              <button onClick={onExport}>Export</button>
              <label className="review-inline-field">
                <span>Override reason</span>
                <input
                  aria-label="Override reason (used only if force-ready checked)"
                  value={forceReason}
                  onChange={(e) => setForceReason(e.target.value)}
                />
              </label>
              <button onClick={openSaveDialog} disabled={saving}>
                Save
              </button>
              <button onClick={onValidate}>Revalidate</button>
            </div>
          </div>
        </section>
      </div>

      {showSaveDialog && (
        <div
          className="modal-backdrop"
          onClick={() => {
            if (!saving) setShowSaveDialog(false);
          }}
        >
          <section
            className="modal-card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="save-dialog-title"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 id="save-dialog-title">Save changes</h3>
            <p className="muted">Provide edit and override reasons before saving.</p>
            <label className="field-row">
              <span>Edit reason</span>
              <input value={saveEditReason} onChange={(e) => setSaveEditReason(e.target.value)} />
            </label>
            <label className="field-row">
              <span>Override reason</span>
              <input value={saveOverrideReason} onChange={(e) => setSaveOverrideReason(e.target.value)} />
            </label>
            <div className="actions-row">
              <button disabled={saving} onClick={() => setShowSaveDialog(false)}>
                Cancel
              </button>
              <button onClick={onSave} disabled={saving}>
                {saving ? "Saving..." : "Save"}
              </button>
            </div>
          </section>
        </div>
      )}

      {showFieldsDialog && (
        <div
          className="modal-backdrop"
          onClick={() => {
            setShowFieldsDialog(false);
          }}
        >
          <section
            className="modal-card fields-modal-card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="fields-dialog-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="panel-header">
              <h3 id="fields-dialog-title">Select fields</h3>
              <div className="inline-actions">
                <button
                  type="button"
                  onClick={() => setAllRecognized(true)}
                  disabled={recognizedEntities.length === 0}
                >
                  Keep all
                </button>
                <button
                  type="button"
                  onClick={() => setAllRecognized(false)}
                  disabled={recognizedEntities.length === 0}
                >
                  Ignore all
                </button>
              </div>
            </div>
            <p className="muted">Unchecked fields are ignored when you save changes.</p>
            {recognizedEntities.length === 0 ? (
              <p className="muted">No recognized entities returned for this document.</p>
            ) : (
              <div className="recognized-entities-list fields-dialog-list">
                {recognizedEntities.map((entity, idx) => (
                  <label
                    key={entity.id || `entity-${idx}`}
                    className={`recognized-entity-item ${entity.selected === false ? "is-off" : ""}`}
                  >
                    <input
                      type="checkbox"
                      checked={entity.selected !== false}
                      onChange={(e) => setRecognizedSelection(idx, e.target.checked)}
                    />
                    <div className="recognized-entity-content">
                      <div className="recognized-entity-title">
                        <span className="mono">{entity.type || "unknown"}</span>
                        {entity?.line_no ? <span className="muted">line {entity.line_no}</span> : null}
                        <span className="muted">p.{entity?.source?.page ?? "-"}</span>
                        <span className="muted">conf {formatConfidence(entity.confidence)}</span>
                      </div>
                      <div className="recognized-entity-value">{entity.value || "(empty value)"}</div>
                    </div>
                  </label>
                ))}
              </div>
            )}
            <div className="actions-row">
              <button type="button" onClick={() => setShowFieldsDialog(false)}>
                Close
              </button>
            </div>
          </section>
        </div>
      )}
    </>
  );
}
