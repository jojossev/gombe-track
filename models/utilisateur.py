from models.database import db_cursor
from utils.security import hash_password, verify_password

ROLE_SUPER_ADMIN = "super_admin"
ROLE_ADMIN_POLICE = "admin_police"
ROLE_ADMIN_TECHNIQUE = "admin_technique"
ROLE_ADMIN_MUNICIPAL = "admin_municipal"
ROLE_AGENT_POLICE = "agent_police"
ROLE_AGENT_CIRCULATION = "agent_circulation"
ROLE_AGENT_MOBILE = "agent_mobile"
ROLE_ORG_DGI = "organisme_dgi"
ROLE_ORG_CONADEP = "organisme_conadep"
ROLE_ORG_DGRK = "organisme_dgrk"
ROLE_ORG_ARCA = "organisme_arca"
ROLE_ORG_CT = "organisme_ct"

ORGANISME_ROLES = {
    ROLE_ORG_DGI,
    ROLE_ORG_CONADEP,
    ROLE_ORG_DGRK,
    ROLE_ORG_ARCA,
    ROLE_ORG_CT,
}

ORGANISME_ROLE_LABELS = {
    ROLE_ORG_DGI: "ORGANISME DGI",
    ROLE_ORG_CONADEP: "ORGANISME CONADEP",
    ROLE_ORG_DGRK: "ORGANISME DGRK",
    ROLE_ORG_ARCA: "ORGANISME ARCA",
    ROLE_ORG_CT: "ORGANISME CT",
}

LEGACY_ROLE_MAP = {
    "admin_general": ROLE_SUPER_ADMIN,
    "police": ROLE_ADMIN_POLICE,
    "admin_banque": ROLE_ADMIN_TECHNIQUE,
    "agent": ROLE_AGENT_POLICE,
}

VALID_ROLES = {
    ROLE_SUPER_ADMIN,
    ROLE_ADMIN_POLICE,
    ROLE_ADMIN_TECHNIQUE,
    ROLE_ADMIN_MUNICIPAL,
    ROLE_AGENT_POLICE,
    ROLE_AGENT_CIRCULATION,
    ROLE_AGENT_MOBILE,
    ROLE_ORG_DGI,
    ROLE_ORG_CONADEP,
    ROLE_ORG_DGRK,
    ROLE_ORG_ARCA,
    ROLE_ORG_CT,
}


def is_organisme_role(role: str) -> bool:
    return normalize_role(role) in ORGANISME_ROLES


def normalize_role(role: str) -> str:
    role = (role or "").strip().lower()
    return LEGACY_ROLE_MAP.get(role, role)


def create_user(data: dict) -> dict:
    role = normalize_role(data["role"])
    if role not in VALID_ROLES:
        raise ValueError("Rôle utilisateur invalide.")
    password_hash = hash_password(data["password"])
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            INSERT INTO utilisateurs
                (nom, prenom, email, role, mot_de_passe_hash, username, is_active, telephone, zone_affectation, push_enabled, photo_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["nom"],
                data["prenom"],
                data.get("email"),
                role,
                password_hash,
                data["username"],
                int(data.get("is_active", 1)),
                data.get("telephone"),
                data.get("zone_affectation"),
                int(data.get("push_enabled", 1)),
                data.get("photo_url"),
            ),
        )
        user_id = cursor.lastrowid
    return {"id": user_id, "username": data["username"], "role": role}


def list_users(active_only: bool | None = None) -> list[dict]:
    query = """
        SELECT
            id,
            nom,
            prenom,
            email,
            role,
            username,
            is_active,
            last_login_at,
            telephone,
            zone_affectation,
            push_enabled,
            photo_url
        FROM utilisateurs
    """
    params: tuple = ()
    if active_only is True:
        query += " WHERE is_active = 1"
    elif active_only is False:
        query += " WHERE is_active = 0"
    query += " ORDER BY id DESC"
    with db_cursor() as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()
    return [dict(row) for row in rows]


def get_user_by_username(username: str) -> dict | None:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT
                id,
                nom,
                prenom,
                email,
                role,
                mot_de_passe_hash,
                username,
                is_active,
                last_login_at,
                telephone,
                zone_affectation,
                push_enabled,
                photo_url
            FROM utilisateurs
            WHERE username = ?
            """,
            (username,),
        )
        row = cursor.fetchone()
    return dict(row) if row else None


def authenticate_user(username: str, password: str) -> dict | None:
    user = get_user_by_username(username)
    if not user:
        return None
    if not user.get("is_active", 1):
        return None
    if not verify_password(user["mot_de_passe_hash"], password):
        return None
    role = normalize_role(user["role"])
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            "UPDATE utilisateurs SET role = ?, last_login_at = datetime('now') WHERE id = ?",
            (role, user["id"]),
        )
    user["role"] = role
    user.pop("mot_de_passe_hash", None)
    return user


def update_user(user_id: int, data: dict) -> bool:
    fields = []
    values = []
    for field in ["nom", "prenom", "email", "username", "telephone", "zone_affectation", "photo_url"]:
        if field in data:
            fields.append(f"{field} = ?")
            values.append(data[field])

    if "role" in data:
        role = normalize_role(data["role"])
        if role not in VALID_ROLES:
            raise ValueError("Rôle utilisateur invalide.")
        fields.append("role = ?")
        values.append(role)

    if "is_active" in data:
        fields.append("is_active = ?")
        values.append(int(data["is_active"]))

    if "push_enabled" in data:
        fields.append("push_enabled = ?")
        values.append(int(data["push_enabled"]))

    if "password" in data and data["password"]:
        fields.append("mot_de_passe_hash = ?")
        values.append(hash_password(data["password"]))

    if not fields:
        return False

    values.append(user_id)
    with db_cursor(commit=True) as cursor:
        cursor.execute(f"UPDATE utilisateurs SET {', '.join(fields)} WHERE id = ?", tuple(values))
        return cursor.rowcount > 0


def delete_user(user_id: int) -> bool:
    with db_cursor(commit=True) as cursor:
        cursor.execute("DELETE FROM utilisateurs WHERE id = ?", (user_id,))
        return cursor.rowcount > 0


def ensure_default_admin() -> None:
    with db_cursor() as cursor:
        cursor.execute("SELECT COUNT(*) AS total FROM utilisateurs")
        total = cursor.fetchone()["total"]
    if total > 0:
        ensure_default_organismes()
        return
    create_user(
        {
            "nom": "System",
            "prenom": "Admin",
            "email": "admin@gombetrack.local",
            "role": ROLE_SUPER_ADMIN,
            "username": "admin",
            "password": "admin1234",
            "is_active": 1,
        }
    )
    ensure_default_organismes()


def ensure_default_organismes() -> None:
    defaults = [
        ("dgi", "DGI", "Agent", ROLE_ORG_DGI, "dgi1234"),
        ("conadep", "CONADEP", "Agent", ROLE_ORG_CONADEP, "conadep1234"),
        ("dgrk", "DGRK", "Agent", ROLE_ORG_DGRK, "dgrk1234"),
        ("arca", "ARCA", "Agent", ROLE_ORG_ARCA, "arca1234"),
        ("ct", "CT", "TECHNIQUE", ROLE_ORG_CT, "ct1234"),
    ]
    for username, prenom, nom, role, password in defaults:
        if get_user_by_username(username):
            continue
        create_user(
            {
                "nom": nom,
                "prenom": prenom,
                "email": f"{username}@gombetrack.local",
                "role": role,
                "username": username,
                "password": password,
                "is_active": 1,
            }
        )
