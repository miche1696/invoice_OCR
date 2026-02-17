from __future__ import annotations

import csv
import io
from collections import defaultdict

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models import PurchaseOrder, PurchaseOrderLine
from app.schemas import PurchaseOrderImportResponse, PurchaseOrderResponse

router = APIRouter(prefix="/purchase-orders", tags=["purchase-orders"])


@router.get("/{po_number}", response_model=PurchaseOrderResponse)
def get_purchase_order(po_number: str, db: Session = Depends(get_db)) -> PurchaseOrderResponse:
    po = db.scalar(
        select(PurchaseOrder)
        .options(selectinload(PurchaseOrder.lines))
        .where(PurchaseOrder.po_number == po_number)
    )
    if po is None:
        raise HTTPException(status_code=404, detail="PO not found")

    return PurchaseOrderResponse(
        po_number=po.po_number,
        supplier_name=po.supplier_name,
        supplier_vat_id=po.supplier_vat_id,
        currency=po.currency,
        total_amount=float(po.total_amount) if po.total_amount is not None else None,
        lines=[
            {
                "line_no": line.line_no,
                "item_code": line.item_code,
                "description": line.description,
                "quantity": line.quantity,
                "uom": line.uom,
                "unit_price": line.unit_price,
                "line_amount": line.line_amount,
            }
            for line in sorted(po.lines, key=lambda x: x.line_no)
        ],
    )


@router.post("/import", response_model=PurchaseOrderImportResponse)
def import_purchase_orders(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> PurchaseOrderImportResponse:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="CSV file required")

    content = file.file.read().decode("utf-8")
    reader = csv.DictReader(io.StringIO(content))

    required_columns = {
        "po_number",
        "supplier_name",
        "supplier_vat_id",
        "currency",
        "total_amount",
        "line_no",
        "item_code",
        "description",
        "quantity",
        "uom",
        "unit_price",
        "line_amount",
    }

    missing = required_columns - set(reader.fieldnames or [])
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing columns: {', '.join(sorted(missing))}")

    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in reader:
        grouped[row["po_number"].strip()].append(row)

    imported_headers = 0
    imported_lines = 0

    for po_number, rows in grouped.items():
        first = rows[0]
        existing = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == po_number))
        if existing:
            db.execute(delete(PurchaseOrderLine).where(PurchaseOrderLine.po_id == existing.id))
            po = existing
            po.supplier_name = first["supplier_name"].strip()
            po.supplier_vat_id = first["supplier_vat_id"].strip() or None
            po.currency = first["currency"].strip() or "EUR"
            po.total_amount = float(first["total_amount"]) if first["total_amount"] else None
        else:
            po = PurchaseOrder(
                po_number=po_number,
                supplier_name=first["supplier_name"].strip(),
                supplier_vat_id=first["supplier_vat_id"].strip() or None,
                currency=first["currency"].strip() or "EUR",
                total_amount=float(first["total_amount"]) if first["total_amount"] else None,
            )
            db.add(po)
            db.flush()
            imported_headers += 1

        for row in rows:
            line = PurchaseOrderLine(
                po_id=po.id,
                line_no=int(row["line_no"]),
                item_code=row["item_code"].strip() or None,
                description=row["description"].strip(),
                quantity=float(row["quantity"]) if row["quantity"] else None,
                uom=row["uom"].strip() or None,
                unit_price=float(row["unit_price"]) if row["unit_price"] else None,
                line_amount=float(row["line_amount"]) if row["line_amount"] else None,
            )
            db.add(line)
            imported_lines += 1

    db.commit()

    return PurchaseOrderImportResponse(imported_headers=imported_headers, imported_lines=imported_lines)
