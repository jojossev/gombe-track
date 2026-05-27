from datetime import datetime
from typing import Optional

from models.database import db_cursor, row_to_dict


def get_vehicle_by_plaque(plaque: str) -> Optional[dict]:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT
                v.*,
                p.nom AS proprietaire_nom,
                p.prenom AS proprietaire_prenom,
                p.photo_path AS proprietaire_photo_path
            FROM vehicules v
            LEFT JOIN proprietaires p ON p.id = v.proprietaire_id
            WHERE UPPER(v.plaque) = UPPER(?)
              AND v.deleted_at IS NULL
            """,
            (plaque,),
        )
        row = cursor.fetchone()
    return row_to_dict(row) if row else None


def list_vehicules(search: str | None = None, include_deleted: bool = False) -> list[dict]:
    params: list = []
    where_parts: list[str] = []
    if not include_deleted:
        where_parts.append("v.deleted_at IS NULL")
    if search:
        like = f"%{search}%"
        where_parts.append(
            """
            (
                UPPER(v.plaque) LIKE UPPER(?)
                OR UPPER(IFNULL(v.marque, '')) LIKE UPPER(?)
                OR UPPER(IFNULL(v.modele, '')) LIKE UPPER(?)
                OR UPPER(IFNULL(v.type, '')) LIKE UPPER(?)
                OR UPPER(IFNULL(p.nom, '')) LIKE UPPER(?)
                OR UPPER(IFNULL(p.prenom, '')) LIKE UPPER(?)
            )
            """
        )
        params.extend([like, like, like, like, like, like])
    where_clause = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""
    with db_cursor() as cursor:
        cursor.execute(
            f"""
            SELECT
                v.*,
                p.nom AS proprietaire_nom,
                p.prenom AS proprietaire_prenom,
                p.photo_path AS proprietaire_photo_path
            FROM vehicules v
            LEFT JOIN proprietaires p ON p.id = v.proprietaire_id
            {where_clause}
            ORDER BY v.id DESC
            """,
            tuple(params),
        )
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def create_vehicule(data: dict) -> dict:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO vehicules
                (plaque, marque, modele, couleur, type, annee_fabrication, numero_chassis, photo_path, proprietaire_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("plaque"),
                data.get("marque"),
                data.get("modele"),
                data.get("couleur"),
                data.get("type"),
                data.get("annee_fabrication"),
                data.get("numero_chassis"),
                data.get("photo_path"),
                data.get("proprietaire_id"),
                datetime.utcnow().isoformat(timespec="seconds"),
                datetime.utcnow().isoformat(timespec="seconds"),
            ),
        )
        vehicule_id = cursor.lastrowid
    return {"id": vehicule_id, **data}


def update_vehicule(vehicule_id: int, data: dict) -> bool:
    fields = []
    values = []
    for field in [
        "plaque",
        "marque",
        "modele",
        "couleur",
        "type",
        "annee_fabrication",
        "numero_chassis",
        "photo_path",
        "proprietaire_id",
    ]:
        if field in data:
            fields.append(f"{field} = ?")
            values.append(data[field])
    if not fields:
        return False
    fields.append("updated_at = ?")
    values.append(datetime.utcnow().isoformat(timespec="seconds"))
    values.append(vehicule_id)
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            f"UPDATE vehicules SET {', '.join(fields)} WHERE id = ?",
            tuple(values),
        )
        return cursor.rowcount > 0


def delete_vehicule(vehicule_id: int, hard_delete: bool = False) -> bool:
    with db_cursor(commit=True) as cursor:
        if hard_delete:
            cursor.execute("DELETE FROM vehicules WHERE id = ?", (vehicule_id,))
        else:
            cursor.execute(
                "UPDATE vehicules SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
                (
                    datetime.utcnow().isoformat(timespec="seconds"),
                    datetime.utcnow().isoformat(timespec="seconds"),
                    vehicule_id,
                ),
            )
        return cursor.rowcount > 0


def get_vehicle_status(plaque: str) -> str:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT s.statut
            FROM statut_vehicule s
            INNER JOIN vehicules v ON v.id = s.vehicule_id
            WHERE UPPER(v.plaque) = UPPER(?)
              AND (s.date_fin IS NULL OR s.date_fin >= date('now'))
            ORDER BY s.date_debut DESC
            LIMIT 1
            """,
            (plaque,),
        )
        row = cursor.fetchone()
    return row["statut"] if row else "autorise"


def set_vehicle_status(
    plaque: str,
    statut: str,
    date_fin: Optional[str] = None,
    note: str | None = None,
    changed_by: str | None = None,
) -> bool:
    vehicle = get_vehicle_by_plaque(plaque)
    if not vehicle:
        return False
    vehicule_id = vehicle["id"]
    date_debut = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            UPDATE statut_vehicule
            SET date_fin = ?
            WHERE vehicule_id = ?
              AND date_fin IS NULL
            """,
            (date_debut, vehicule_id),
        )
        cursor.execute(
            """
            INSERT INTO statut_vehicule (vehicule_id, statut, date_debut, date_fin, note, changed_by)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (vehicule_id, statut, date_debut, date_fin, note, changed_by),
        )
    return True


def get_vehicle_status_history(plaque: str) -> list[dict]:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT s.id, s.statut, s.date_debut, s.date_fin, s.note, s.changed_by
            FROM statut_vehicule s
            INNER JOIN vehicules v ON v.id = s.vehicule_id
            WHERE UPPER(v.plaque) = UPPER(?)
            ORDER BY s.date_debut DESC
            """,
            (plaque,),
        )
        rows = cursor.fetchall()
    return [dict(row) for row in rows]
