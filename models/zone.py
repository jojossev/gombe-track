from datetime import datetime

from models.database import db_cursor


def list_zones(active_only: bool | None = None) -> list[dict]:
    query = """
        SELECT
            id,
            nom,
            commune,
            description,
            latitude,
            longitude,
            perimetre_geojson,
            active,
            created_at,
            updated_at
        FROM zones_geographiques
    """
    params: list = []
    if active_only is True:
        query += " WHERE active = 1"
    elif active_only is False:
        query += " WHERE active = 0"
    query += " ORDER BY id DESC"
    with db_cursor() as cursor:
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def create_zone(data: dict) -> dict:
    now = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO zones_geographiques
                (nom, commune, description, latitude, longitude, perimetre_geojson, active, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("nom"),
                data.get("commune"),
                data.get("description"),
                data.get("latitude"),
                data.get("longitude"),
                data.get("perimetre_geojson"),
                int(data.get("active", 1)),
                now,
                now,
            ),
        )
        zone_id = cursor.lastrowid
    return {"id": zone_id, **data, "created_at": now, "updated_at": now}


def update_zone(zone_id: int, data: dict) -> bool:
    old_zone_name = None
    new_zone_name = data.get("nom")
    with db_cursor() as cursor:
        cursor.execute("SELECT nom FROM zones_geographiques WHERE id = ?", (zone_id,))
        row = cursor.fetchone()
        if not row:
            return False
        old_zone_name = row["nom"]

    fields = []
    values = []
    for field in ["nom", "commune", "description", "latitude", "longitude", "perimetre_geojson", "active"]:
        if field in data:
            fields.append(f"{field} = ?")
            if field == "active":
                values.append(int(data[field]))
            else:
                values.append(data[field])
    if not fields:
        return False
    fields.append("updated_at = ?")
    values.append(datetime.utcnow().isoformat(timespec="seconds"))
    values.append(zone_id)
    with db_cursor(commit=True) as cursor:
        cursor.execute(f"UPDATE zones_geographiques SET {', '.join(fields)} WHERE id = ?", tuple(values))
        updated = cursor.rowcount > 0
        if updated and new_zone_name and old_zone_name and new_zone_name != old_zone_name:
            # Keep users aligned with renamed zone labels.
            cursor.execute(
                """
                UPDATE utilisateurs
                SET zone_affectation = ?
                WHERE zone_affectation = ?
                """,
                (new_zone_name, old_zone_name),
            )
        return updated


def delete_zone(zone_id: int) -> bool:
    with db_cursor(commit=True) as cursor:
        cursor.execute("SELECT nom FROM zones_geographiques WHERE id = ?", (zone_id,))
        row = cursor.fetchone()
        if not row:
            return False
        zone_name = row["nom"]
        cursor.execute("DELETE FROM zones_geographiques WHERE id = ?", (zone_id,))
        deleted = cursor.rowcount > 0
        if deleted and zone_name:
            # Clear orphaned zone labels on users.
            cursor.execute(
                """
                UPDATE utilisateurs
                SET zone_affectation = NULL
                WHERE zone_affectation = ?
                """,
                (zone_name,),
            )
        return deleted
