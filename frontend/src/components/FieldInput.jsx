import ConfidenceBadge from "./ConfidenceBadge";

export default function FieldInput({ label, field, onChange }) {
  return (
    <label className="field-row">
      <span>{label}</span>
      <div className="field-with-meta">
        <input
          value={field?.value ?? ""}
          onChange={(e) => onChange(e.target.value)}
          placeholder={label}
        />
        <ConfidenceBadge confidence={field?.confidence} />
      </div>
    </label>
  );
}
