from models.database import db_cursor


def list_proprietaires(search: str | None = None) -> list[dict]:
    query = """
        SELECT
            p.id,
            p.nom,
            p.prenom,
            p.adresse,
            p.telephone,
            p.email,
            p.photo_path,
            COUNT(v.id) AS vehicules_count,
            GROUP_CONCAT(v.plaque, ', ') AS vehicules_plaques
        FROM proprietaires p
        LEFT JOIN vehicules v ON v.proprietaire_id = p.id AND v.deleted_at IS NULL
    """
    params: tuple = ()
    if search:
        query += """
            WHERE UPPER(p.nom) LIKE UPPER(?)
               OR UPPER(p.prenom) LIKE UPPER(?)
               OR UPPER(IFNULL(p.telephone, '')) LIKE UPPER(?)
               OR UPPER(IFNULL(p.adresse, '')) LIKE UPPER(?)
        """
        like = f"%{search}%"
        params = (like, like, like, like)
    query += " GROUP BY p.id ORDER BY p.id DESC"
    with db_cursor() as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def create_proprietaire(data: dict) -> dict:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO proprietaires (nom, prenom, adresse, telephone, email, photo_path)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("nom"),
                data.get("prenom"),
                data.get("adresse"),
                data.get("telephone"),
                data.get("email"),
                data.get("photo_path"),
            ),
        )
        owner_id = cursor.lastrowid
    return {"id": owner_id, **data}


def update_proprietaire(owner_id: int, data: dict) -> bool:
    fields = []
    values = []
    for field in ["nom", "prenom", "adresse", "telephone", "email", "photo_path"]:
        if field in data:
            fields.append(f"{field} = ?")
            values.append(data[field])
    if not fields:
        return False
    values.append(owner_id)
    with db_cursor(commit=True) as cursor:
        cursor.execute(f"UPDATE proprietaires SET {', '.join(fields)} WHERE id = ?", tuple(values))
        return cursor.rowcount > 0


def delete_proprietaire(owner_id: int) -> tuple[bool, str]:
    with db_cursor() as cursor:
        cursor.execute(
            "SELECT COUNT(*) AS total FROM vehicules WHERE proprietaire_id = ? AND deleted_at IS NULL",
            (owner_id,),
        )
        linked = cursor.fetchone()["total"]
    if linked > 0:
        return False, "Propriétaire lié à des véhicules"
    with db_cursor(commit=True) as cursor:
        cursor.execute("DELETE FROM proprietaires WHERE id = ?", (owner_id,))
        if cursor.rowcount == 0:
            return False, "Propriétaire introuvable"
    return True, ""
