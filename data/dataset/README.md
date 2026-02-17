# Dataset Layout

Place demo files under `data/dataset/files` and expected outputs under `data/dataset/ground_truth`.

For each source invoice, create a matching JSON file with canonical schema:
- `data/dataset/ground_truth/<doc_name>.json`
- `data/dataset/predictions/<doc_name>.json`

`backend/scripts/run_quality_gate.py` compares ground truth vs predictions and enforces hard thresholds.
