from datetime import datetime

from models.database import db_cursor


def create_alerte(
    plaque: str,
    type_alerte: str,
    lieu: str,
    image_associee: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict:
    date = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO alertes (plaque, type_alerte, date, statut, lieu, image_associee, latitude, longitude)
            VALUES (?, ?, ?, 'envoyee', ?, ?, ?, ?)
            """,
            (plaque, type_alerte, date, lieu, image_associee, latitude, longitude),
        )
        alerte_id = cursor.lastrowid
    return {
        "id": alerte_id,
        "plaque": plaque,
        "type_alerte": type_alerte,
        "date": date,
        "statut": "envoyee",
        "lieu": lieu,
        "image_associee": image_associee,
        "latitude": latitude,
        "longitude": longitude,
    }


def list_alertes(
    statut: str | None = None,
    plaque: str | None = None,
    type_alerte: str | None = None,
    date_debut: str | None = None,
    date_fin: str | None = None,
) -> list[dict]:
    query = """
        SELECT id, plaque, type_alerte, date, statut, lieu, traitee_par, image_associee, latitude, longitude
        FROM alertes
    """
    clauses = []
    params = []
    if statut:
        clauses.append("statut = ?")
        params.append(statut)
    if plaque:
        clauses.append("UPPER(plaque) LIKE UPPER(?)")
        params.append(f"%{plaque}%")
    if type_alerte:
        clauses.append("type_alerte = ?")
        params.append(type_alerte)
    if date_debut:
        clauses.append("datetime(date) >= datetime(?)")
        params.append(date_debut)
    if date_fin:
        clauses.append("datetime(date) <= datetime(?)")
        params.append(date_fin)
    if clauses:
        query += f" WHERE {' AND '.join(clauses)}"
    query += " ORDER BY date DESC"
    with db_cursor() as cursor:
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def mark_alerte_traitee(alerte_id: int, username: str | None = None) -> bool:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            UPDATE alertes
            SET statut = 'traitee', traitee_par = ?
            WHERE id = ?
            """,
            (username, alerte_id),
        )
        return cursor.rowcount > 0


def mark_alerte_fausse(alerte_id: int, username: str | None = None) -> bool:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            UPDATE alertes
            SET statut = 'fausse_alerte', traitee_par = ?
            WHERE id = ?
            """,
            (username, alerte_id),
        )
        return cursor.rowcount > 0
