from datetime import datetime
from typing import Optional

from models.database import db_cursor


def create_passage(
    plaque: str,
    lieu: str,
    image_associee: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
) -> dict:
    date_heure = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO passages (plaque, date_heure, lieu, image_associee, latitude, longitude)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (plaque, date_heure, lieu, image_associee, latitude, longitude),
        )
        passage_id = cursor.lastrowid
    return {
        "id": passage_id,
        "plaque": plaque,
        "date_heure": date_heure,
        "lieu": lieu,
        "image_associee": image_associee,
        "latitude": latitude,
        "longitude": longitude,
    }


def get_passages(
    plaque: Optional[str] = None,
    date_debut: Optional[str] = None,
    date_fin: Optional[str] = None,
    lieu: Optional[str] = None,
    partial_plaque: bool = False,
) -> list[dict]:
    clauses = []
    values = []
    if plaque:
        if partial_plaque:
            clauses.append("UPPER(plaque) LIKE UPPER(?)")
            values.append(f"%{plaque}%")
        else:
            clauses.append("UPPER(plaque) = UPPER(?)")
            values.append(plaque)
    if date_debut:
        clauses.append("date_heure >= ?")
        values.append(date_debut)
    if date_fin:
        clauses.append("date_heure <= ?")
        values.append(date_fin)
    if lieu:
        clauses.append("UPPER(lieu) LIKE UPPER(?)")
        values.append(f"%{lieu}%")

    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT id, plaque, date_heure, lieu, image_associee, latitude, longitude
        FROM passages
        {where_clause}
        ORDER BY date_heure DESC
    """
    with db_cursor() as cursor:
        cursor.execute(query, tuple(values))
        rows = cursor.fetchall()
    return [dict(row) for row in rows]
