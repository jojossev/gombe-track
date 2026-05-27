from datetime import datetime

from models.database import db_cursor


def get_setting(key: str, default: str | None = None) -> str | None:
    with db_cursor() as cursor:
        cursor.execute("SELECT value FROM app_settings WHERE key = ? LIMIT 1", (key,))
        row = cursor.fetchone()
    if not row:
        return default
    return row["value"]


def set_setting(key: str, value: str | None) -> None:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key)
            DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
            """,
            (key, value, datetime.utcnow().isoformat(timespec="seconds")),
        )


def delete_setting(key: str) -> None:
    with db_cursor(commit=True) as cursor:
        cursor.execute("DELETE FROM app_settings WHERE key = ?", (key,))
