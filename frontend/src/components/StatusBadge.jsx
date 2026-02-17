export default function StatusBadge({ status }) {
  const tone = {
    PROCESSING: "neutral",
    REVIEW: "warn",
    READY: "good",
    EXPORTED: "good",
    ERROR: "bad",
  }[status] || "neutral";

  return <span className={`badge ${tone}`}>{status}</span>;
}
