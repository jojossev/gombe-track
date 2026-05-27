from datetime import datetime
from math import asin, cos, radians, sin, sqrt

from models.database import db_cursor


def _zone_filter_clause(column_name: str, zone: str | None) -> tuple[str, list]:
    if not zone:
        return "", []
    return f" AND UPPER({column_name}) LIKE UPPER(?) ", [f"%{zone}%"]


def _to_float(value) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * r * asin(sqrt(a))


def get_agent_dashboard(username: str, role: str, zone: str | None) -> dict:
    zone_clause, zone_params = _zone_filter_clause("a.lieu", zone)
    with db_cursor() as cursor:
        cursor.execute(
            f"""
            SELECT COUNT(*) AS total
            FROM alertes a
            WHERE a.statut IN ('envoyee', 'intervention_en_cours')
              AND datetime(a.date) >= datetime('now', '-1 day')
              {zone_clause}
            """,
            tuple(zone_params),
        )
        alertes_actives = cursor.fetchone()["total"]

        cursor.execute(
            f"""
            SELECT a.id, a.plaque, a.type_alerte, a.date, a.lieu, a.statut
            FROM alertes a
            WHERE a.type_alerte IN ('vole', 'interdit', 'sous_enquete')
              {zone_clause}
            ORDER BY datetime(a.date) DESC
            LIMIT 10
            """,
            tuple(zone_params),
        )
        vehicules_recherches = [dict(row) for row in cursor.fetchall()]

    passages_recents = list_agent_passages(zone=zone, limit=10)
    notifications = list_notifications(username=username, role=role, unread_only=True, limit=10)
    return {
        "alertes_actives": alertes_actives,
        "vehicules_recherches": vehicules_recherches,
        "passages_recents": passages_recents,
        "notifications": notifications,
        "zone": zone,
    }


def list_agent_alertes(
    zone: str | None = None,
    statut: str | None = None,
    plaque: str | None = None,
    radius_km: float | None = None,
    center_lat: float | None = None,
    center_lng: float | None = None,
    limit: int = 100,
) -> list[dict]:
    clauses = []
    params: list = []
    if zone:
        clauses.append("UPPER(a.lieu) LIKE UPPER(?)")
        params.append(f"%{zone}%")
    if statut:
        clauses.append("a.statut = ?")
        params.append(statut)
    if plaque:
        clauses.append("UPPER(a.plaque) LIKE UPPER(?)")
        params.append(f"%{plaque}%")

    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT
            a.id,
            a.plaque,
            a.type_alerte,
            a.date,
            a.statut,
            a.lieu,
            a.traitee_par,
            a.image_associee,
            a.latitude,
            a.longitude,
            i.agent_username,
            i.statut AS intervention_statut,
            i.start_at AS intervention_debut,
            i.end_at AS intervention_fin
        FROM alertes a
        LEFT JOIN interventions i ON i.id = (
            SELECT ii.id
            FROM interventions ii
            WHERE ii.alerte_id = a.id
            ORDER BY ii.id DESC
            LIMIT 1
        )
        {where_clause}
        ORDER BY datetime(a.date) DESC
        LIMIT ?
    """
    params.append(max(1, min(limit, 500)))
    with db_cursor() as cursor:
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
    items = [dict(row) for row in rows]

    radius_km = _to_float(radius_km)
    center_lat = _to_float(center_lat)
    center_lng = _to_float(center_lng)
    if radius_km and radius_km > 0 and center_lat is not None and center_lng is not None:
        filtered = []
        for item in items:
            alert_lat = _to_float(item.get("latitude"))
            alert_lng = _to_float(item.get("longitude"))
            if alert_lat is None or alert_lng is None:
                continue
            distance = _haversine_km(center_lat, center_lng, alert_lat, alert_lng)
            if distance <= radius_km:
                item["distance_km"] = round(distance, 2)
                filtered.append(item)
        return filtered
    return items


def list_agent_passages(
    zone: str | None = None,
    plaque: str | None = None,
    date_debut: str | None = None,
    date_fin: str | None = None,
    limit: int = 200,
) -> list[dict]:
    clauses = []
    params: list = []
    if zone:
        clauses.append("UPPER(lieu) LIKE UPPER(?)")
        params.append(f"%{zone}%")
    if plaque:
        clauses.append("UPPER(plaque) LIKE UPPER(?)")
        params.append(f"%{plaque}%")
    if date_debut:
        clauses.append("datetime(date_heure) >= datetime(?)")
        params.append(date_debut)
    if date_fin:
        clauses.append("datetime(date_heure) <= datetime(?)")
        params.append(date_fin)

    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT id, plaque, date_heure, lieu, image_associee
        FROM passages
        {where_clause}
        ORDER BY datetime(date_heure) DESC
        LIMIT ?
    """
    params.append(max(1, min(limit, 1000)))
    with db_cursor() as cursor:
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def create_intervention(alerte_id: int, agent_username: str, commentaire: str | None = None) -> tuple[bool, str]:
    now = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        cursor.execute("SELECT id, statut FROM alertes WHERE id = ?", (alerte_id,))
        alerte = cursor.fetchone()
        if not alerte:
            return False, "Alerte introuvable"
        if alerte["statut"] in {"traitee", "fausse_alerte"}:
            return False, "Alerte déjà clôturée"

        cursor.execute(
            """
            SELECT id
            FROM interventions
            WHERE alerte_id = ?
              AND statut IN ('en_cours', 'transmission_superieur')
            """,
            (alerte_id,),
        )
        active = cursor.fetchone()
        if active:
            return False, "Alerte déjà prise en charge"

        cursor.execute(
            """
            INSERT INTO interventions
                (alerte_id, agent_username, statut, commentaire, start_at, updated_at)
            VALUES (?, ?, 'en_cours', ?, ?, ?)
            """,
            (alerte_id, agent_username, commentaire, now, now),
        )
        cursor.execute("UPDATE alertes SET statut = 'intervention_en_cours' WHERE id = ?", (alerte_id,))
    return True, ""


def update_intervention_status(
    alerte_id: int,
    agent_username: str,
    statut: str,
    rapport: str | None = None,
    commentaire: str | None = None,
    preuve_path: str | None = None,
) -> tuple[bool, str]:
    now = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id, statut
            FROM interventions
            WHERE alerte_id = ?
              AND agent_username = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (alerte_id, agent_username),
        )
        row = cursor.fetchone()
        if not row:
            return False, "Intervention introuvable pour cet agent"

        end_at = now if statut in {"terminee", "echec"} else None
        transmission = 1 if statut == "transmission_superieur" else 0
        cursor.execute(
            """
            UPDATE interventions
            SET statut = ?,
                rapport = COALESCE(?, rapport),
                commentaire = COALESCE(?, commentaire),
                preuve_path = COALESCE(?, preuve_path),
                transmission_superieur = ?,
                end_at = COALESCE(?, end_at),
                updated_at = ?
            WHERE id = ?
            """,
            (statut, rapport, commentaire, preuve_path, transmission, end_at, now, row["id"]),
        )
    return True, ""


def list_agent_interventions(agent_username: str, limit: int = 100) -> list[dict]:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT
                i.id,
                i.alerte_id,
                i.agent_username,
                i.statut,
                i.rapport,
                i.commentaire,
                i.preuve_path,
                i.transmission_superieur,
                i.start_at,
                i.end_at,
                a.plaque,
                a.type_alerte,
                a.lieu
            FROM interventions i
            LEFT JOIN alertes a ON a.id = i.alerte_id
            WHERE i.agent_username = ?
            ORDER BY datetime(i.updated_at) DESC
            LIMIT ?
            """,
            (agent_username, max(1, min(limit, 500))),
        )
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def create_signalement(
    agent_username: str,
    lieu: str,
    commentaire: str,
    plaque: str | None = None,
    photo_path: str | None = None,
    type_signalement: str = "vehicule_suspect",
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict:
    date_heure = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO signalements_terrain
                (agent_username, plaque, lieu, date_heure, commentaire, photo_path, type_signalement, statut, latitude, longitude)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'nouveau', ?, ?)
            """,
            (agent_username, plaque, lieu, date_heure, commentaire, photo_path, type_signalement, latitude, longitude),
        )
        signalement_id = cursor.lastrowid
    return {
        "id": signalement_id,
        "agent_username": agent_username,
        "plaque": plaque,
        "lieu": lieu,
        "date_heure": date_heure,
        "commentaire": commentaire,
        "photo_path": photo_path,
        "type_signalement": type_signalement,
        "statut": "nouveau",
        "latitude": latitude,
        "longitude": longitude,
    }


def list_signalements(agent_username: str | None = None, limit: int = 100) -> list[dict]:
    query = """
        SELECT
            id,
            agent_username,
            plaque,
            lieu,
            date_heure,
            commentaire,
            photo_path,
            type_signalement,
            statut,
            latitude,
            longitude
        FROM signalements_terrain
    """
    params: list = []
    if agent_username:
        query += " WHERE agent_username = ?"
        params.append(agent_username)
    query += " ORDER BY datetime(date_heure) DESC LIMIT ?"
    params.append(max(1, min(limit, 500)))
    with db_cursor() as cursor:
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def create_notification(
    title: str,
    message: str,
    type_notification: str = "systeme",
    username: str | None = None,
    role_target: str | None = None,
) -> dict:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO notifications (username, role_target, title, message, type_notification, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (username, role_target, title, message, type_notification, datetime.utcnow().isoformat(timespec="seconds")),
        )
        notification_id = cursor.lastrowid
    return {
        "id": notification_id,
        "username": username,
        "role_target": role_target,
        "title": title,
        "message": message,
        "type_notification": type_notification,
        "is_read": 0,
    }


def list_notifications(
    username: str,
    role: str,
    unread_only: bool = False,
    limit: int = 100,
) -> list[dict]:
    clauses = ["(username = ? OR role_target = ? OR (username IS NULL AND role_target IS NULL))"]
    params: list = [username, role]
    if unread_only:
        clauses.append("is_read = 0")
    where_clause = f"WHERE {' AND '.join(clauses)}"
    with db_cursor() as cursor:
        cursor.execute(
            f"""
            SELECT id, username, role_target, title, message, type_notification, is_read, created_at
            FROM notifications
            {where_clause}
            ORDER BY datetime(created_at) DESC
            LIMIT ?
            """,
            tuple(params + [max(1, min(limit, 500))]),
        )
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def mark_notification_read(notification_id: int, username: str, role: str) -> bool:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            UPDATE notifications
            SET is_read = 1
            WHERE id = ?
              AND (username = ? OR role_target = ? OR (username IS NULL AND role_target IS NULL))
            """,
            (notification_id, username, role),
        )
        return cursor.rowcount > 0


def create_message(
    sender_username: str,
    recipient_username: str,
    message: str,
    is_urgent: bool = False,
    attachment_path: str | None = None,
) -> dict:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO messages_internes
                (sender_username, recipient_username, message, attachment_path, is_urgent, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                sender_username,
                recipient_username,
                message,
                attachment_path,
                int(is_urgent),
                datetime.utcnow().isoformat(timespec="seconds"),
            ),
        )
        message_id = cursor.lastrowid
    return {
        "id": message_id,
        "sender_username": sender_username,
        "recipient_username": recipient_username,
        "message": message,
        "attachment_path": attachment_path,
        "is_urgent": int(is_urgent),
    }


def list_messages(username: str, limit: int = 200) -> list[dict]:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT
                id,
                sender_username,
                recipient_username,
                message,
                attachment_path,
                is_urgent,
                created_at,
                read_at
            FROM messages_internes
            WHERE sender_username = ? OR recipient_username = ?
            ORDER BY datetime(created_at) DESC
            LIMIT ?
            """,
            (username, username, max(1, min(limit, 500))),
        )
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def mark_message_read(message_id: int, username: str) -> bool:
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            UPDATE messages_internes
            SET read_at = COALESCE(read_at, ?)
            WHERE id = ?
              AND recipient_username = ?
            """,
            (datetime.utcnow().isoformat(timespec="seconds"), message_id, username),
        )
        return cursor.rowcount > 0


def update_agent_position(
    agent_username: str,
    latitude: float,
    longitude: float,
    accuracy_m: float | None = None,
    source: str | None = "browser",
) -> dict:
    recorded_at = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO agent_positions (agent_username, latitude, longitude, accuracy_m, source, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (agent_username, latitude, longitude, accuracy_m, source, recorded_at),
        )
        position_id = cursor.lastrowid
    return {
        "id": position_id,
        "agent_username": agent_username,
        "latitude": latitude,
        "longitude": longitude,
        "accuracy_m": accuracy_m,
        "source": source,
        "recorded_at": recorded_at,
    }


def get_latest_agent_position(agent_username: str) -> dict | None:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT id, agent_username, latitude, longitude, accuracy_m, source, recorded_at
            FROM agent_positions
            WHERE agent_username = ?
            ORDER BY datetime(recorded_at) DESC
            LIMIT 1
            """,
            (agent_username,),
        )
        row = cursor.fetchone()
    return dict(row) if row else None


def create_reinforcement_request(
    agent_username: str,
    message: str,
    alerte_id: int | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict:
    created_at = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO demandes_renfort
                (alerte_id, agent_username, message, latitude, longitude, statut, created_at)
            VALUES (?, ?, ?, ?, ?, 'ouverte', ?)
            """,
            (alerte_id, agent_username, message, latitude, longitude, created_at),
        )
        request_id = cursor.lastrowid
    return {
        "id": request_id,
        "alerte_id": alerte_id,
        "agent_username": agent_username,
        "message": message,
        "latitude": latitude,
        "longitude": longitude,
        "statut": "ouverte",
        "created_at": created_at,
    }


def list_reinforcement_requests(
    agent_username: str | None = None,
    statut: str | None = None,
    limit: int = 100,
) -> list[dict]:
    clauses = []
    params: list = []
    if agent_username:
        clauses.append("r.agent_username = ?")
        params.append(agent_username)
    if statut:
        clauses.append("r.statut = ?")
        params.append(statut)
    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with db_cursor() as cursor:
        cursor.execute(
            f"""
            SELECT
                r.id,
                r.alerte_id,
                r.agent_username,
                r.message,
                r.latitude,
                r.longitude,
                r.statut,
                r.created_at,
                r.handled_by,
                r.handled_at,
                a.plaque,
                a.type_alerte,
                a.lieu
            FROM demandes_renfort r
            LEFT JOIN alertes a ON a.id = r.alerte_id
            {where_clause}
            ORDER BY datetime(r.created_at) DESC
            LIMIT ?
            """,
            tuple(params + [max(1, min(limit, 500))]),
        )
        rows = cursor.fetchall()
    return [dict(row) for row in rows]
