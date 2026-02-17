export default function ConfidenceBadge({ confidence }) {
  if (confidence === null || confidence === undefined) {
    return <span className="badge neutral">n/a</span>;
  }

  const value = Number(confidence);
  let tone = "good";
  if (value < 0.8) tone = "warn";
  if (value < 0.6) tone = "bad";

  return <span className={`badge ${tone}`}>{Math.round(value * 100)}%</span>;
}
