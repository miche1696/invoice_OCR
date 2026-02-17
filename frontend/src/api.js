import axios from "axios";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export const api = axios.create({
  baseURL: API_BASE,
});

export function fileUrl(documentId) {
  return `${API_BASE}/documents/${documentId}/file`;
}

export async function listDocuments() {
  const { data } = await api.get("/documents");
  return data.items;
}

export async function uploadDocument(file) {
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await api.post("/documents", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function getDocument(documentId) {
  const { data } = await api.get(`/documents/${documentId}`);
  return data;
}

export async function deleteDocument(documentId) {
  await api.delete(`/documents/${documentId}`);
}

export async function patchDocument(documentId, extractionResult, reason) {
  const { data } = await api.patch(`/documents/${documentId}`, {
    extraction_result: extractionResult,
    reason,
  });
  return data;
}

export async function validateDocument(documentId, payload) {
  const { data } = await api.post(`/documents/${documentId}/validate`, payload || {});
  return data;
}

export async function autofixTotals(documentId) {
  const { data } = await api.post(`/documents/${documentId}/autofix-totals`);
  return data;
}

export async function exportDocument(documentId, payload) {
  const { data } = await api.post(`/documents/${documentId}/export`, payload || {});
  return data;
}

export async function getSettings() {
  const { data } = await api.get("/settings");
  return data;
}

export async function patchSettings(payload) {
  const { data } = await api.patch("/settings", payload);
  return data;
}

export async function importPurchaseOrders(file) {
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await api.post("/purchase-orders/import", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}
