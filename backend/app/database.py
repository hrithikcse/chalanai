"""Tiny SQLite persistence layer (stdlib sqlite3, no ORM)."""
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from .config import get_settings
from .schemas import InvoiceData, InvoiceRecord, InvoiceSummary, ValidationResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    created_at TEXT NOT NULL,
    source TEXT NOT NULL,
    status TEXT NOT NULL,
    vendor_name TEXT,
    invoice_date TEXT,
    invoice_number TEXT,
    grand_total REAL,
    data_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    file_path TEXT,
    owner TEXT NOT NULL DEFAULT '',
    file_hash TEXT
);
CREATE INDEX IF NOT EXISTS idx_invoices_created ON invoices(created_at);
CREATE INDEX IF NOT EXISTS idx_invoices_date ON invoices(invoice_date);
CREATE TABLE IF NOT EXISTS ai_usage (day TEXT PRIMARY KEY, calls INTEGER NOT NULL);
"""

# Columns added after v1.0 — applied to existing databases on startup.
MIGRATIONS = {
    "owner": "ALTER TABLE invoices ADD COLUMN owner TEXT NOT NULL DEFAULT ''",
    "file_hash": "ALTER TABLE invoices ADD COLUMN file_hash TEXT",
}

ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EFFECTIVE_DATE = "COALESCE(invoice_date, substr(created_at, 1, 10))"


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    path = Path(get_settings().database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(invoices)")}
        for column, statement in MIGRATIONS.items():
            if column not in columns:
                conn.execute(statement)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_invoices_owner ON invoices(owner, file_hash)")


def reserve_ai_call(day: str, limit: int) -> bool:
    """Atomically count one AI call for `day`. Returns False once the daily limit is used up."""
    with get_conn() as conn:
        conn.execute("INSERT OR IGNORE INTO ai_usage (day, calls) VALUES (?, 0)", (day,))
        cur = conn.execute(
            "UPDATE ai_usage SET calls = calls + 1 WHERE day = ? AND (? <= 0 OR calls < ?)", (day, limit, limit)
        )
        return cur.rowcount == 1


def _iso_or_none(value: Optional[str]) -> Optional[str]:
    return value if value and ISO_DATE.match(value) else None


def _find_duplicate(conn: sqlite3.Connection, row: sqlite3.Row) -> Optional[str]:
    """Earlier invoice of the same owner with the same file, or same vendor + number + total."""
    match = conn.execute(
        """SELECT id FROM invoices
           WHERE owner = :owner AND source = :source AND rowid < (SELECT rowid FROM invoices WHERE id = :id)
             AND ((file_hash IS NOT NULL AND file_hash = :file_hash)
                  OR (vendor_name = :vendor_name AND invoice_number = :invoice_number AND grand_total = :grand_total))
           ORDER BY rowid LIMIT 1""",
        {k: row[k] for k in ("owner", "source", "id", "file_hash", "vendor_name", "invoice_number", "grand_total")},
    ).fetchone()
    return match["id"] if match else None


def _row_to_record(row: sqlite3.Row, duplicate_of: Optional[str] = None) -> InvoiceRecord:
    file_path = row["file_path"]
    return InvoiceRecord(
        id=row["id"],
        filename=row["filename"],
        mime_type=row["mime_type"],
        created_at=row["created_at"],
        source=row["source"],
        status=row["status"],
        data=InvoiceData.model_validate_json(row["data_json"]),
        validation=ValidationResult.model_validate_json(row["validation_json"]),
        has_file=bool(file_path) and Path(file_path).exists(),
        duplicate_of=duplicate_of,
    )


def insert_invoice(
    *,
    invoice_id: str,
    filename: str,
    mime_type: str,
    created_at: str,
    source: str,
    data: InvoiceData,
    validation: ValidationResult,
    file_path: Optional[str],
    owner: str,
    file_hash: Optional[str] = None,
) -> InvoiceRecord:
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO invoices (id, filename, mime_type, created_at, source, status, vendor_name,
               invoice_date, invoice_number, grand_total, data_json, validation_json, file_path,
               owner, file_hash)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                invoice_id,
                filename,
                mime_type,
                created_at,
                source,
                validation.status,
                data.vendor_name,
                _iso_or_none(data.date),
                data.invoice_number,
                data.grand_total,
                data.model_dump_json(),
                validation.model_dump_json(),
                file_path,
                owner,
                file_hash,
            ),
        )
    record = get_invoice(invoice_id, owner)
    assert record is not None
    return record


def update_invoice(invoice_id: str, owner: str, data: InvoiceData, validation: ValidationResult) -> Optional[InvoiceRecord]:
    with get_conn() as conn:
        cur = conn.execute(
            """UPDATE invoices SET status = ?, vendor_name = ?, invoice_date = ?, invoice_number = ?,
               grand_total = ?, data_json = ?, validation_json = ? WHERE id = ? AND owner = ?""",
            (
                validation.status,
                data.vendor_name,
                _iso_or_none(data.date),
                data.invoice_number,
                data.grand_total,
                data.model_dump_json(),
                validation.model_dump_json(),
                invoice_id,
                owner,
            ),
        )
        if cur.rowcount == 0:
            return None
    return get_invoice(invoice_id, owner)


def get_invoice(invoice_id: str, owner: str) -> Optional[InvoiceRecord]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM invoices WHERE id = ? AND owner = ?", (invoice_id, owner)).fetchone()
        return _row_to_record(row, _find_duplicate(conn, row)) if row else None


def get_file_info(invoice_id: str, owner: str) -> Optional[tuple[str, str, str]]:
    """Return (file_path, mime_type, filename) or None."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT file_path, mime_type, filename FROM invoices WHERE id = ? AND owner = ?",
            (invoice_id, owner),
        ).fetchone()
    if not row or not row["file_path"]:
        return None
    return row["file_path"], row["mime_type"], row["filename"]


def get_invoices(ids: list[str], owner: str) -> list[InvoiceRecord]:
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    with get_conn() as conn:
        rows = conn.execute(f"SELECT * FROM invoices WHERE owner = ? AND id IN ({placeholders})", [owner, *ids]).fetchall()
    by_id = {r["id"]: _row_to_record(r) for r in rows}
    return [by_id[i] for i in ids if i in by_id]


def list_invoices(
    owner: str,
    q: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 200,
) -> list[InvoiceSummary]:
    sql = "SELECT * FROM invoices WHERE owner = ?"
    params: list = [owner]
    if q:
        like = f"%{q.strip()}%"
        sql += " AND (vendor_name LIKE ? OR invoice_number LIKE ? OR filename LIKE ?)"
        params += [like, like, like]
    if date_from:
        sql += f" AND {EFFECTIVE_DATE} >= ?"
        params.append(date_from)
    if date_to:
        sql += f" AND {EFFECTIVE_DATE} <= ?"
        params.append(date_to)
    if status in ("verified", "needs_review"):
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(max(1, min(limit, 1000)))

    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    parsed = [(r, json.loads(r["data_json"])) for r in rows]
    return [
        InvoiceSummary(
            id=r["id"],
            filename=r["filename"],
            created_at=r["created_at"],
            source=r["source"],
            status=r["status"],
            vendor_name=r["vendor_name"],
            date=data.get("date"),
            currency=data.get("currency"),
            invoice_number=r["invoice_number"],
            grand_total=r["grand_total"],
        )
        for r, data in parsed
    ]


def delete_invoice(invoice_id: str, owner: str) -> tuple[bool, Optional[str]]:
    """Delete a row. Returns (deleted, file_path)."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT file_path FROM invoices WHERE id = ? AND owner = ?", (invoice_id, owner)
        ).fetchone()
        if not row:
            return False, None
        conn.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
    return True, row["file_path"]
