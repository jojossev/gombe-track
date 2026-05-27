from models.database import db_cursor


def get_dashboard_stats() -> dict:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM passages
            WHERE datetime(date_heure) >= datetime('now', '-1 day')
            """
        )
        passages_today = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM alertes WHERE statut = 'envoyee'")
        pending_alerts = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT COUNT(DISTINCT s.vehicule_id) AS total
            FROM statut_vehicule s
            WHERE s.statut IN ('vole', 'sous_enquete')
              AND (s.date_fin IS NULL OR datetime(s.date_fin) >= datetime('now'))
            """
        )
        flagged_vehicles = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM documents
            WHERE datetime(date_expiration) < datetime('now')
            """
        )
        expired_documents = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT
                SUM(CASE WHEN plaque <> 'INCONNUE' THEN 1 ELSE 0 END) AS ok_count,
                COUNT(*) AS total_count
            FROM passages
            WHERE datetime(date_heure) >= datetime('now', '-7 day')
            """
        )
        row = cursor.fetchone()
        ok_count = row["ok_count"] or 0
        total_count = row["total_count"] or 0
        recognition_rate = round((ok_count / total_count) * 100, 2) if total_count else 0.0

    return {
        "passages_today": passages_today,
        "pending_alerts": pending_alerts,
        "flagged_vehicles": flagged_vehicles,
        "expired_documents": expired_documents,
        "recognition_rate": recognition_rate,
    }


def get_passages_series(days: int = 7) -> list[dict]:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT substr(date_heure, 1, 10) AS day, COUNT(*) AS total
            FROM passages
            WHERE datetime(date_heure) >= datetime('now', ?)
            GROUP BY substr(date_heure, 1, 10)
            ORDER BY day ASC
            """,
            (f"-{days} day",),
        )
        rows = cursor.fetchall()
    return [dict(row) for row in rows]
