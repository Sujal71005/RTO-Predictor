import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.data_import import DataImport
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.product import Product
from app.services.phone_lookup import phone_lookup_hash

REQUIRED_COLUMNS = {
    "order_id",
    "order_date",
    "pincode",
    "order_value",
    "payment_method",
    "customer_id",
    "product_category",
    "order_status",
}

OPTIONAL_COLUMNS = {
    "previous_orders",
    "previous_delivered",
    "previous_rto",
    "shipment_date",
    "product_sku",
    "product_name",
    "customer_phone",
}

# Common aliases across Shopify, WooCommerce, Shiprocket, Delhivery, and custom seller CSV exports
COLUMN_ALIASES: Dict[str, List[str]] = {
    "order_id": ["order_id", "order id", "order_no", "order number", "name", "channel_order_id", "awb_order_id", "id"],
    "order_date": ["order_date", "order date", "created_at", "created at", "date", "order_created_at", "timestamp"],
    "pincode": ["pincode", "pin_code", "pin code", "shipping_zip", "shipping zip", "postal_code", "postal code", "zip", "postcode", "delivery_pincode"],
    "order_value": ["order_value", "order value", "total", "total_price", "total price", "amount", "invoice_value", "grand_total", "order_amount"],
    "payment_method": ["payment_method", "payment method", "payment_mode", "payment mode", "gateway", "payment_type", "cod_prepaid"],
    "customer_id": ["customer_id", "customer id", "buyer_id", "customer_email", "email", "customer_phone", "phone", "buyer_email"],
    "product_category": ["product_category", "product category", "category", "product_type", "product type", "item_category", "department"],
    "order_status": ["order_status", "order status", "status", "delivery_status", "delivery status", "fulfillment_status", "shipment_status", "final_status"],
    "shipment_date": ["shipment_date", "shipment date", "shipped_at", "dispatch_date", "fulfilled_at"],
    "previous_orders": ["previous_orders", "prev_orders"],
    "previous_delivered": ["previous_delivered", "prev_delivered"],
    "previous_rto": ["previous_rto", "prev_rto"],
    "product_sku": ["product_sku", "sku", "lineitem sku", "item_sku"],
    "product_name": ["product_name", "lineitem name", "item_name", "title"],
    "customer_phone": ["customer_phone", "shipping_phone", "billing_phone", "mobile"],
}

OUTCOME_MAP = {
    "delivered": "delivered",
    "del": "delivered",
    "completed": "delivered",
    "rto": "rto",
    "return_to_origin": "rto",
    "returned_to_origin": "rto",
    "rto_delivered": "rto",
    "rto_initiated": "rto",
    "pending": "pending",
    "in_transit": "pending",
    "shipped": "pending",
    "processing": "pending",
    "cancelled": "cancelled_pre_shipment",
    "canceled": "cancelled_pre_shipment",
    "cancelled_pre_shipment": "cancelled_pre_shipment",
    "cancelled_before_shipment": "cancelled_pre_shipment",
    "unresolved": "unresolved",
    "lost": "unresolved",
    "damaged": "unresolved",
    "unknown": "unresolved",
}


def preview_csv_columns(file_bytes: bytes, max_sample_rows: int = 5) -> Dict[str, Any]:
    """
    Inspect an uploaded CSV file, return detected headers, sample rows,
    and an auto-suggested mapping to the internal schema.
    """
    df = pd.read_csv(io.BytesIO(file_bytes), nrows=max_sample_rows + 5)
    raw_columns = [str(c).strip() for c in df.columns]
    norm_to_raw = {c.lower().strip().replace(" ", "_").replace("-", "_"): c for c in raw_columns}

    suggested_mapping: Dict[str, Optional[str]] = {}
    for target, aliases in COLUMN_ALIASES.items():
        matched = None
        for alias in aliases:
            key = alias.lower().strip().replace(" ", "_").replace("-", "_")
            if key in norm_to_raw:
                matched = norm_to_raw[key]
                break
        suggested_mapping[target] = matched

    missing_required = [col for col in sorted(REQUIRED_COLUMNS) if not suggested_mapping.get(col)]
    sample_df = df.head(max_sample_rows).fillna("")
    sample_rows = [
        {str(k).strip(): str(v) for k, v in row.items()}
        for row in sample_df.to_dict(orient="records")
    ]

    return {
        "detected_columns": raw_columns,
        "required_fields": sorted(REQUIRED_COLUMNS),
        "optional_fields": sorted(OPTIONAL_COLUMNS),
        "suggested_mapping": suggested_mapping,
        "missing_required_after_auto_map": missing_required,
        "sample_rows": sample_rows,
    }


def _apply_column_mapping(df: pd.DataFrame, column_mapping: Optional[Dict[str, str]]) -> pd.DataFrame:
    """Rename columns from seller's CSV headers to internal canonical names."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    if column_mapping:
        rename_map: Dict[str, str] = {}
        # column_mapping is {target_field: source_csv_column}
        col_lookup = {c.lower(): c for c in df.columns}
        for target_field, source_col in column_mapping.items():
            if not source_col:
                continue
            src_clean = str(source_col).strip()
            actual_col = src_clean if src_clean in df.columns else col_lookup.get(src_clean.lower())
            if actual_col:
                rename_map[actual_col] = target_field.strip().lower()
        df = df.rename(columns=rename_map)

    df.columns = [str(c).strip().lower() for c in df.columns]
    # Deduplicate column names if mapping collided, keeping first occurrence
    if df.columns.duplicated().any():
        df = df.loc[:, ~df.columns.duplicated()]
    return df


def _normalize_payment(raw: Any) -> Optional[str]:
    if raw is None or pd.isna(raw):
        return None
    val = str(raw).strip().upper()
    if val in {"COD", "CASH ON DELIVERY", "CASH_ON_DELIVERY", "CASH", "CASH ON DELIVERY (COD)"}:
        return "COD"
    if val in {
        "PREPAID",
        "UPI",
        "CARD",
        "CREDIT CARD",
        "DEBIT CARD",
        "NETBANKING",
        "ONLINE",
        "WALLET",
        "PAID",
        "RAZORPAY",
        "PAYU",
        "STRIPE",
        "CASHFREE",
    }:
        return "PREPAID"
    return None


def _normalize_pincode(raw: Any) -> Optional[str]:
    if raw is None or pd.isna(raw):
        return None
    s = str(raw).strip()
    if s.endswith(".0"):
        s = s[:-2]
    s = s.replace(" ", "")
    if s.isdigit() and len(s) == 6 and not s.startswith("0"):
        return s
    return None


def _parse_datetime(raw: Any) -> Optional[datetime]:
    if raw is None or pd.isna(raw) or str(raw).strip() == "":
        return None
    try:
        dt = pd.to_datetime(raw, utc=True)
        if pd.isna(dt):
            return None
        return dt.to_pydatetime()
    except Exception:
        return None


def _parse_optional_int(raw: Any) -> Optional[int]:
    if raw is None or pd.isna(raw) or str(raw).strip() == "":
        return None
    try:
        val = int(float(raw))
        return val if val >= 0 else None
    except (ValueError, TypeError):
        return None


def ingest_historical_csv(
    db: Session,
    seller_id: int,
    filename: str,
    file_bytes: bytes,
    is_synthetic: bool = False,
    source: str = "csv",
    column_mapping: Optional[Dict[str, str]] = None,
) -> DataImport:
    """
    Validate, clean, remap columns (if provided), deduplicate, and save historical order CSV data into PostgreSQL.
    Maintains full DataImport audit history with row-level errors and warnings.
    """
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    try:
        df = pd.read_csv(io.BytesIO(file_bytes))
    except Exception as exc:
        imp = DataImport(
            seller_id=seller_id,
            filename=filename,
            source=source,
            status="failed",
            total_rows=0,
            successful_rows=0,
            failed_rows=0,
            duplicate_rows=0,
            is_synthetic=is_synthetic,
            errors=[{"row": 0, "field": "file", "message": f"Failed to parse CSV: {exc}"}],
            warnings=[],
        )
        db.add(imp)
        db.commit()
        db.refresh(imp)
        return imp

    df = _apply_column_mapping(df, column_mapping)

    missing_cols = sorted(REQUIRED_COLUMNS - set(df.columns))
    if missing_cols:
        imp = DataImport(
            seller_id=seller_id,
            filename=filename,
            source=source,
            status="failed",
            total_rows=len(df),
            successful_rows=0,
            failed_rows=len(df),
            duplicate_rows=0,
            is_synthetic=is_synthetic,
            errors=[
                {
                    "row": 0,
                    "field": "columns",
                    "message": f"Missing required columns: {', '.join(missing_cols)}",
                }
            ],
            warnings=[],
        )
        db.add(imp)
        db.commit()
        db.refresh(imp)
        return imp

    if column_mapping:
        warnings.append(
            {
                "row": 0,
                "field": "column_mapping",
                "message": f"Applied custom column mapping for {len([v for v in column_mapping.values() if v])} fields.",
            }
        )

    if {"previous_orders", "previous_delivered", "previous_rto"} & set(df.columns):
        warnings.append(
            {
                "row": 0,
                "field": "previous_orders",
                "message": "Reported previous_* columns are stored for reference, while ML training recomputes customer history strictly chronologically to prevent data leakage.",
            }
        )

    imp = DataImport(
        seller_id=seller_id,
        filename=filename,
        source=source,
        status="processing",
        total_rows=len(df),
        successful_rows=0,
        failed_rows=0,
        duplicate_rows=0,
        is_synthetic=is_synthetic,
        errors=[],
        warnings=[],
    )
    db.add(imp)
    db.flush()

    existing_order_ids = {
        row[0]
        for row in db.query(Order.external_order_id).filter(Order.seller_id == seller_id).all()
    }
    customer_cache: Dict[str, Customer] = {
        c.external_customer_id: c
        for c in db.query(Customer).filter(Customer.seller_id == seller_id).all()
    }
    product_cache: Dict[str, Product] = {
        p.sku: p
        for p in db.query(Product).filter(Product.seller_id == seller_id).all()
    }

    seen_in_file = set()
    successful_rows = 0
    failed_rows = 0
    duplicate_rows = 0

    has_shipment_date = "shipment_date" in df.columns
    has_customer_phone = "customer_phone" in df.columns
    has_product_sku = "product_sku" in df.columns
    has_product_name = "product_name" in df.columns
    has_prev_orders = "previous_orders" in df.columns
    has_prev_delivered = "previous_delivered" in df.columns
    has_prev_rto = "previous_rto" in df.columns

    validated_rows: List[Dict[str, Any]] = []
    new_customers: Dict[str, Customer] = {}
    new_products: Dict[str, Product] = {}

    for idx, row in enumerate(df.to_dict(orient="records")):
        row_num = idx + 2  # CSV 1-based + header row

        ext_order_id = str(row.get("order_id", "")).strip()
        if not ext_order_id or ext_order_id.lower() == "nan":
            failed_rows += 1
            errors.append({"row": row_num, "field": "order_id", "message": "Missing order_id"})
            continue

        if ext_order_id in seen_in_file or ext_order_id in existing_order_ids:
            duplicate_rows += 1
            warnings.append({"row": row_num, "field": "order_id", "message": f"Duplicate order_id '{ext_order_id}' skipped"})
            continue

        order_date = _parse_datetime(row.get("order_date"))
        if not order_date:
            failed_rows += 1
            errors.append({"row": row_num, "field": "order_date", "message": "Invalid or missing order_date"})
            continue

        pincode = _normalize_pincode(row.get("pincode"))
        if not pincode:
            failed_rows += 1
            errors.append({"row": row_num, "field": "pincode", "message": f"Invalid Indian 6-digit pincode: '{row.get('pincode')}'"})
            continue

        try:
            order_value = Decimal(str(row.get("order_value")).strip().replace(",", "").replace("₹", ""))
            if order_value <= 0:
                raise InvalidOperation()
        except Exception:
            failed_rows += 1
            errors.append({"row": row_num, "field": "order_value", "message": f"Invalid positive order_value: '{row.get('order_value')}'"})
            continue

        payment_method = _normalize_payment(row.get("payment_method"))
        if not payment_method:
            failed_rows += 1
            errors.append({"row": row_num, "field": "payment_method", "message": f"Unsupported payment_method: '{row.get('payment_method')}'"})
            continue

        ext_customer_id = str(row.get("customer_id", "")).strip()
        if not ext_customer_id or ext_customer_id.lower() == "nan":
            failed_rows += 1
            errors.append({"row": row_num, "field": "customer_id", "message": "Missing customer_id"})
            continue

        category = str(row.get("product_category", "")).strip()
        if not category or category.lower() == "nan":
            failed_rows += 1
            errors.append({"row": row_num, "field": "product_category", "message": "Missing product_category"})
            continue
        category = category.title()

        raw_status = str(row.get("order_status", "")).strip()
        norm_status = OUTCOME_MAP.get(raw_status.lower().replace(" ", "_"))
        if not norm_status:
            norm_status = "unresolved"
            warnings.append(
                {
                    "row": row_num,
                    "field": "order_status",
                    "message": f"Unrecognized order_status '{raw_status}' classified as 'unresolved' (excluded from training).",
                }
            )

        shipment_date = _parse_datetime(row.get("shipment_date")) if has_shipment_date else None

        if ext_customer_id not in customer_cache and ext_customer_id not in new_customers:
            phone_val = str(row.get("customer_phone", "")).strip() if has_customer_phone else ""
            new_customers[ext_customer_id] = Customer(
                seller_id=seller_id,
                external_customer_id=ext_customer_id,
                phone_masked=phone_val if phone_val and phone_val.lower() != "nan" else None,
                phone_lookup_hash=phone_lookup_hash(phone_val),
            )

        raw_sku = str(row.get("product_sku", "")).strip() if has_product_sku else ""
        sku = raw_sku if raw_sku and raw_sku.lower() != "nan" else f"CAT-{category.upper().replace(' ', '_')}"
        raw_prod_name = str(row.get("product_name", "")).strip() if has_product_name else ""
        prod_name = raw_prod_name if raw_prod_name and raw_prod_name.lower() != "nan" else f"{category} Item"

        if sku not in product_cache and sku not in new_products:
            new_products[sku] = Product(
                seller_id=seller_id,
                sku=sku,
                name=prod_name,
                category=category,
                unit_price=order_value,
            )

        validated_rows.append(
            {
                "ext_order_id": ext_order_id,
                "ext_customer_id": ext_customer_id,
                "sku": sku,
                "order_date": order_date,
                "shipment_date": shipment_date,
                "pincode": pincode,
                "order_value": order_value,
                "payment_method": payment_method,
                "category": category,
                "prev_orders": _parse_optional_int(row.get("previous_orders")) if has_prev_orders else None,
                "prev_delivered": _parse_optional_int(row.get("previous_delivered")) if has_prev_delivered else None,
                "prev_rto": _parse_optional_int(row.get("previous_rto")) if has_prev_rto else None,
                "norm_status": norm_status,
                "raw_status": raw_status,
            }
        )
        seen_in_file.add(ext_order_id)
        existing_order_ids.add(ext_order_id)
        successful_rows += 1

    # Single batched flush per table (massive speedup for 5,000+ row CSV uploads)
    if new_customers:
        db.add_all(new_customers.values())
        db.flush()
        customer_cache.update(new_customers)

    if new_products:
        db.add_all(new_products.values())
        db.flush()
        product_cache.update(new_products)

    new_orders: List[Order] = []
    outcome_meta: List[tuple] = []
    for vr in validated_rows:
        order = Order(
            seller_id=seller_id,
            customer_id=customer_cache[vr["ext_customer_id"]].id,
            product_id=product_cache[vr["sku"]].id,
            data_import_id=imp.id,
            external_order_id=vr["ext_order_id"],
            external_customer_id=vr["ext_customer_id"],
            order_date=vr["order_date"],
            shipment_date=vr["shipment_date"],
            pincode=vr["pincode"],
            order_value=vr["order_value"],
            payment_method=vr["payment_method"],
            product_category=vr["category"],
            reported_previous_orders=vr["prev_orders"],
            reported_previous_delivered=vr["prev_delivered"],
            reported_previous_rto=vr["prev_rto"],
            source=source,
            is_synthetic=is_synthetic,
        )
        new_orders.append(order)
        outcome_meta.append((vr["norm_status"], vr["raw_status"]))

    if new_orders:
        db.add_all(new_orders)
        db.flush()
        new_outcomes = [
            OrderOutcome(
                seller_id=seller_id,
                order_id=order.id,
                outcome_status=norm_status,
                raw_status=raw_status,
            )
            for order, (norm_status, raw_status) in zip(new_orders, outcome_meta)
        ]
        db.add_all(new_outcomes)

    imp.successful_rows = successful_rows
    imp.failed_rows = failed_rows
    imp.duplicate_rows = duplicate_rows
    imp.errors = errors[:100]
    imp.warnings = warnings[:100]
    imp.status = "completed" if successful_rows > 0 else ("completed_with_duplicates" if duplicate_rows > 0 else "failed")

    db.commit()
    db.refresh(imp)
    return imp
