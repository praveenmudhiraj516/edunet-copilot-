import io
import re
from typing import Any, Optional
import pandas as pd
import config
from database.db_manager import execute_write, fetch_all, fetch_one


def create_event(organizer_id: int, event_name: str, event_date: str, status: str = "pending") -> int:
    return execute_write(
        "INSERT INTO events (organizer_id, event_name, event_date, status) VALUES (?, ?, ?, ?)",
        (organizer_id, event_name.strip(), event_date, status),
    )


def add_budget_item(event_id: int, category: str, planned_amount: float) -> int:
    return execute_write(
        "INSERT INTO budget_items (event_id, category, planned_amount) VALUES (?, ?, ?)",
        (event_id, category.strip(), round(float(planned_amount), 2)),
    )


def record_expense(
    event_id: int,
    item_id: Optional[int],
    actual_amount: float,
    description: str = "",
    receipt_name: str = "",
    receipt_bytes: Optional[bytes] = None,
) -> int:
    receipt_uri = receipt_name.strip()
    if receipt_bytes and receipt_name:
        safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", receipt_name)
        dest = config.RECEIPTS_DIR / f"event_{event_id}_{safe_name}"
        with open(dest, "wb") as f:
            f.write(receipt_bytes)
        receipt_uri = str(dest)

    return execute_write(
        """
        INSERT INTO expenses (event_id, item_id, actual_amount, description, receipt_uri)
        VALUES (?, ?, ?, ?, ?)
        """,
        (event_id, item_id, round(float(actual_amount), 2), description.strip(), receipt_uri),
    )


def decide_event_approval(event_id: int, approver_id: int, decision: str, remarks: str = "") -> None:
    if decision not in ("approved", "rejected"):
        raise ValueError("Decision must be 'approved' or 'rejected'.")
    execute_write(
        "INSERT INTO approvals (event_id, approver_id, decision, remarks) VALUES (?, ?, ?, ?)",
        (event_id, approver_id, decision, remarks.strip()),
    )
    execute_write("UPDATE events SET status = ? WHERE event_id = ?", (decision, event_id))


def get_all_events() -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT e.event_id, e.event_name, e.event_date, e.status, u.full_name AS organizer_name
        FROM events e
        JOIN users u ON e.organizer_id = u.user_id
        ORDER BY e.event_date DESC, e.event_id DESC
        """
    )


def get_budget_items(event_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        "SELECT item_id, event_id, category, planned_amount FROM budget_items WHERE event_id = ? ORDER BY item_id",
        (event_id,),
    )


def get_event_variance_df(event_id: Optional[int] = None) -> pd.DataFrame:
    """Deterministic SQL variance query from vw_event_budget_variance."""
    if event_id is not None:
        rows = fetch_all("SELECT * FROM vw_event_budget_variance WHERE event_id = ? ORDER BY item_id", (event_id,))
    else:
        rows = fetch_all("SELECT * FROM vw_event_budget_variance ORDER BY event_id, item_id")

    if not rows:
        return pd.DataFrame(
            columns=["event_id", "event_name", "event_date", "status", "item_id", "category", "planned_amount", "actual_spent", "variance"]
        )
    df = pd.DataFrame(rows)
    df["planned_amount"] = df["planned_amount"].astype(float)
    df["actual_spent"] = df["actual_spent"].astype(float)
    df["variance"] = df["variance"].astype(float)
    df["budget_status"] = df["variance"].apply(lambda v: "OVER BUDGET" if v > 0 else "Within Budget")
    return df


def get_event_expenses(event_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT x.expense_id, COALESCE(b.category, 'Uncategorized') AS category,
               x.actual_amount, x.description, x.receipt_uri, x.recorded_at
        FROM expenses x
        LEFT JOIN budget_items b ON x.item_id = b.item_id
        WHERE x.event_id = ?
        ORDER BY x.recorded_at DESC
        """,
        (event_id,),
    )


def get_approval_history(event_id: Optional[int] = None) -> list[dict[str, Any]]:
    if event_id is not None:
        return fetch_all(
            """
            SELECT a.approval_id, e.event_name, u.full_name AS approver_name,
                   a.decision, a.remarks, a.decided_at
            FROM approvals a
            JOIN events e ON a.event_id = e.event_id
            JOIN users u ON a.approver_id = u.user_id
            WHERE a.event_id = ?
            ORDER BY a.decided_at DESC
            """,
            (event_id,),
        )
    return fetch_all(
        """
        SELECT a.approval_id, e.event_name, u.full_name AS approver_name,
               a.decision, a.remarks, a.decided_at
        FROM approvals a
        JOIN events e ON a.event_id = e.event_id
        JOIN users u ON a.approver_id = u.user_id
        ORDER BY a.decided_at DESC
        """
    )


def get_notifications() -> list[dict[str, str]]:
    alerts: list[dict[str, str]] = []
    pending = fetch_all("SELECT event_name, event_date FROM events WHERE status = 'pending'")
    for ev in pending:
        alerts.append({
            "type": "warning",
            "message": f"Approval Pending: '{ev['event_name']}' (scheduled {ev['event_date']}) awaits budget review.",
        })
    df = get_event_variance_df()
    if not df.empty:
        over = df[df["variance"] > 0]
        for _, row in over.iterrows():
            alerts.append({
                "type": "error",
                "message": (
                    f"Overspending Alert: {row['event_name']} -> {row['category']} exceeded budget by "
                    f"{config.CURRENCY_SYMBOL} {row['variance']:,.2f}."
                ),
            })
    return alerts


def export_variance_excel(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Budget_Variance_Report")
    return buf.getvalue()
