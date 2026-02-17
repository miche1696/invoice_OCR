from __future__ import annotations

import json
import sys
from pathlib import Path

HEADER_FIELDS = [
    ("supplier", "name"),
    ("invoice", "number"),
    ("invoice", "date"),
    ("invoice", "currency"),
    ("totals", "net_amount"),
    ("totals", "vat_amount"),
    ("totals", "gross_amount"),
]


THRESHOLDS = {
    "header_exact_match": 0.90,
    "line_row_recall": 0.80,
    "totals_consistency": 0.95,
}


def field_value(data: dict, section: str, key: str):
    node = data.get(section, {}).get(key, {})
    if isinstance(node, dict):
        return node.get("normalized") if node.get("normalized") is not None else node.get("value")
    return node


def normalize(v):
    if isinstance(v, float):
        return round(v, 2)
    return v


def compute_metrics(gt_dir: Path, pred_dir: Path) -> dict[str, float]:
    gt_files = sorted(gt_dir.glob("*.json"))
    if not gt_files:
        return {"header_exact_match": 0.0, "line_row_recall": 0.0, "totals_consistency": 0.0}

    header_total = 0
    header_correct = 0

    line_total = 0
    line_found = 0

    totals_total = 0
    totals_ok = 0

    for gt_file in gt_files:
        pred_file = pred_dir / gt_file.name
        if not pred_file.exists():
            continue

        gt = json.loads(gt_file.read_text(encoding="utf-8"))
        pred = json.loads(pred_file.read_text(encoding="utf-8"))

        for section, key in HEADER_FIELDS:
            header_total += 1
            if normalize(field_value(gt, section, key)) == normalize(field_value(pred, section, key)):
                header_correct += 1

        gt_lines = gt.get("line_items", [])
        pred_lines = pred.get("line_items", [])
        line_total += len(gt_lines)
        line_found += min(len(gt_lines), len(pred_lines))

        totals_total += 1
        net = field_value(pred, "totals", "net_amount") or 0
        vat = field_value(pred, "totals", "vat_amount") or 0
        gross = field_value(pred, "totals", "gross_amount") or 0
        if abs(float(net) + float(vat) - float(gross)) <= 0.02:
            totals_ok += 1

    return {
        "header_exact_match": header_correct / max(header_total, 1),
        "line_row_recall": line_found / max(line_total, 1),
        "totals_consistency": totals_ok / max(totals_total, 1),
    }


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    gt_dir = root / "data" / "dataset" / "ground_truth"
    pred_dir = root / "data" / "dataset" / "predictions"

    metrics = compute_metrics(gt_dir, pred_dir)

    print("Quality gate metrics:")
    for key, value in metrics.items():
        print(f"- {key}: {value:.3f} (threshold {THRESHOLDS[key]:.2f})")

    failed = [key for key, threshold in THRESHOLDS.items() if metrics[key] < threshold]
    if failed:
        print(f"FAILED gates: {', '.join(failed)}")
        return 1

    print("All hard quality gates passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
