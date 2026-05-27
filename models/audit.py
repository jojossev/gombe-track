import json
from datetime import datetime

from models.database import db_cursor


def log_action(username: str, role: str, action: str, details: dict | None = None, ip_address: str | None = None) -> None:
    payload = json.dumps(details or {}, ensure_ascii=True)
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO action_logs (username, role, action, details, ip_address, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (username, role, action, payload, ip_address, datetime.utcnow().isoformat(timespec="seconds")),
        )


def list_action_logs(limit: int = 200) -> list[dict]:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT id, username, role, action, details, ip_address, created_at
            FROM action_logs
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = cursor.fetchall()
    return [dict(row) for row in rows]
