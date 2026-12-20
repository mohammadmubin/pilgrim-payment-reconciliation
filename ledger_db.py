"""Read a month of CSV reports and keep a durable inbox of verified events."""
import csv
import hashlib
import hmac
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
TABLES = {
    "store_orders": "order_id created_at total payment_method financial_status delivered_at",
    "razorpay_payments": "id order_receipt amount status fee tax created_at",
    "cashfree_payments": "cf_payment_id order_id payment_amount payment_status payment_time service_charge service_tax",
    "refunds": "refund_id gateway order_id payment_id amount status created_at",
    "chargebacks": "dispute_id payment_id amount status opened_at",
    "razorpay_settlements": "settlement_id type entity_id amount fee tax settled_on utr",
    "cashfree_settlements": "settlement_id transfer_type reference_id amount service_charge service_tax settlement_date utr_no",
    "cod_remittances": "awb order_id cod_collected remitted_amount remittance_ref remittance_date",
    "bank_statement": "date narration credit debit",
}


def paise(value):
    amount = Decimal(str(value)) * 100
    if not amount.is_finite() or amount != amount.to_integral_value():
        raise ValueError("Expected rupees with at most two decimal places")
    return int(amount)


def rupees(value):
    return f"{Decimal(value) / 100:.2f}"


def india(iso):
    stamp = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Include a timezone")
    return stamp.astimezone(IST)


@contextmanager
def connect(path):
    db = sqlite3.connect(path, timeout=15)
    try:
        with db:
            yield db
    finally:
        db.close()


def load_reports(path, folder):
    """Atomically replace file evidence, retaining signed deliveries for the same period."""
    with connect(path) as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS reports(source TEXT, row_data TEXT);
        CREATE TABLE IF NOT EXISTS inbox(
            period TEXT, event_id TEXT, fingerprint TEXT, payload TEXT,
            PRIMARY KEY(period, event_id));
        CREATE TABLE IF NOT EXISTS active(singleton INTEGER PRIMARY KEY, period TEXT);
        """)
        db.execute("DELETE FROM reports")
        months = set()
        for source, names in TABLES.items():
            with (Path(folder) / (source + ".csv")).open(encoding="utf-8-sig", newline="") as f:
                rows = csv.DictReader(f)
                fields = names.split()
                missing = set(fields) - set(rows.fieldnames or [])
                if missing:
                    raise ValueError(f"{source} needs {sorted(missing)}")
                for row in rows:
                    if source == "store_orders":
                        months.add(india(row["created_at"]).strftime("%Y-%m"))
                    item = {key: row[key].strip() for key in fields}
                    db.execute("INSERT INTO reports VALUES(?,?)", (source, json.dumps(item)))
        if len(months) != 1:
            raise ValueError("Use a single IST month of store orders")
        db.execute("INSERT OR REPLACE INTO active VALUES(1,?)", (months.pop(),))


def evidence(path):
    files = {name: [] for name in TABLES}
    with connect(path) as db:
        db.execute("BEGIN")
        period = db.execute("SELECT period FROM active").fetchone()[0]
        for name, row in db.execute("SELECT source,row_data FROM reports"):
            files[name].append(json.loads(row))
        events = [json.loads(row) for (row,) in db.execute(
            "SELECT payload FROM inbox WHERE period=?", (period,))]
    return period, files, events


def receive(path, secret, body, signature, header_id):
    """Authenticate raw bytes before parsing. The primary key handles simultaneous retries."""
    if not secret:
        return 503
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not re.fullmatch("[0-9a-f]{64}", signature) or not hmac.compare_digest(signature, expected):
        return 401
    try:
        e = json.loads(body, parse_float=Decimal)
        kind, data = e["type"], e["data"]
        if kind not in ("payment.captured", "payment.failed", "refund.processed", "refund.failed"):
            return 422
        if header_id != e["id"] or data["gateway"] not in ("cashfree", "razorpay"):
            return 422
        ids = [header_id, data["payment_id"], data["order_id"]]
        if kind.startswith("refund."):
            ids.append(data["refund_id"])
        if not all(isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", s) for s in ids):
            return 422
        data["amount"] = rupees(paise(data["amount"]))
        if paise(data["amount"]) <= 0:
            return 422
        india(e["created_at"])
        payload = json.dumps(e, sort_keys=True)
    except (TypeError, ValueError, KeyError, ArithmeticError, AttributeError):
        return 422
    digest = hashlib.sha256(payload.encode()).hexdigest()
    with connect(path) as db:
        period = db.execute("SELECT period FROM active").fetchone()[0]
        inserted = db.execute("INSERT OR IGNORE INTO inbox VALUES(?,?,?,?)",
                              (period, header_id, digest, payload))
        if inserted.rowcount:
            return 201
        previous = db.execute("SELECT fingerprint FROM inbox WHERE period=? AND event_id=?",
                              (period, header_id)).fetchone()[0]
        return 200 if previous == digest else 409
