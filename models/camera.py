from models.database import db_cursor


def list_cameras(active_only: bool = False) -> list[dict]:
    query = "SELECT id, nom, latitude, longitude, rue, commune, active FROM cameras"
    params: tuple = ()
    if active_only:
        query += " WHERE active = 1"
    query += " ORDER BY id"
    with db_cursor() as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def create_camera(data: dict) -> dict:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO cameras (nom, latitude, longitude, rue, commune, active)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("nom"),
                data.get("latitude"),
                data.get("longitude"),
                data.get("rue"),
                data.get("commune"),
                int(data.get("active", 1)),
            ),
        )
        camera_id = cursor.lastrowid
    return {"id": camera_id, **data}


def update_camera(camera_id: int, data: dict) -> bool:
    fields = []
    values = []
    for field in ["nom", "latitude", "longitude", "rue", "commune", "active"]:
        if field in data:
            fields.append(f"{field} = ?")
            if field == "active":
                values.append(int(data[field]))
            else:
                values.append(data[field])
    if not fields:
        return False
    values.append(camera_id)
    with db_cursor(commit=True) as cursor:
        cursor.execute(f"UPDATE cameras SET {', '.join(fields)} WHERE id = ?", tuple(values))
        return cursor.rowcount > 0


def delete_camera(camera_id: int) -> bool:
    with db_cursor(commit=True) as cursor:
        cursor.execute("DELETE FROM cameras WHERE id = ?", (camera_id,))
        return cursor.rowcount > 0
