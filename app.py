import os
from functools import wraps
from itertools import combinations
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.utils import secure_filename

from models.admin_stats import get_dashboard_stats, get_passages_series
from models.agent_ops import (
    create_reinforcement_request,
    create_intervention,
    create_message,
    create_notification,
    create_signalement,
    get_latest_agent_position,
    get_agent_dashboard,
    list_agent_alertes,
    list_agent_interventions,
    list_agent_passages,
    list_messages,
    list_notifications,
    list_reinforcement_requests,
    list_signalements,
    mark_message_read,
    mark_notification_read,
    update_agent_position,
    update_intervention_status,
)
from models.alerte import create_alerte, list_alertes, mark_alerte_fausse, mark_alerte_traitee
from models.audit import list_action_logs, log_action
from models.camera import create_camera, delete_camera, list_cameras, update_camera
from models.dgi_registry import (
    get_dgi_owner_record,
    get_dgi_registry_stats,
    get_dgi_vehicle_record,
    list_dgi_registry_vehicles,
)
from models.document import (
    get_compliance_by_plaque,
    get_compliance_report,
    get_document_catalog,
    get_document_type_for_role,
    get_organ_document_report,
    get_organisme_info_for_role,
    update_single_organ_document,
)
from models.database import db_cursor, init_db
from models.passage import create_passage, get_passages
from models.proprietaire import create_proprietaire, delete_proprietaire, list_proprietaires, update_proprietaire
from models.settings import delete_setting, get_setting, set_setting
from models.utilisateur import (
    ROLE_ADMIN_MUNICIPAL,
    ROLE_ADMIN_POLICE,
    ROLE_ADMIN_TECHNIQUE,
    ROLE_AGENT_CIRCULATION,
    ROLE_AGENT_MOBILE,
    ROLE_AGENT_POLICE,
    ROLE_ORG_ARCA,
    ROLE_ORG_CONADEP,
    ROLE_ORG_CT,
    ROLE_ORG_DGI,
    ROLE_ORG_DGRK,
    ROLE_SUPER_ADMIN,
    ORGANISME_ROLES,
    authenticate_user,
    create_user,
    delete_user,
    ensure_default_admin,
    is_organisme_role,
    list_users,
    normalize_role,
    update_user,
)
from models.vehicule import (
    create_vehicule,
    delete_vehicule,
    get_vehicle_by_plaque,
    get_vehicle_status,
    get_vehicle_status_history,
    list_vehicules,
    set_vehicle_status,
    update_vehicule,
)
from models.zone import create_zone, delete_zone, list_zones, update_zone
from processing.detect_plate import detect_plate_region
from processing.ocr import read_plate_text
from processing.postprocess import postprocess_plate
from processing.preprocess import load_image, preprocess_for_plate
from utils.exporters import csv_response
from utils.helpers import allowed_file, ensure_dir, relpath_from_root, unique_upload_name

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = BASE_DIR / os.getenv("UPLOAD_FOLDER", "static/uploads")
ALERT_STATUSES = {"vole", "interdit", "sous_enquete"}
AGENT_ROLES = {ROLE_AGENT_POLICE, ROLE_AGENT_CIRCULATION, ROLE_AGENT_MOBILE}
APP_LOGO_SETTING_KEY = "app.logo_path"

ROLE_PERMISSIONS = {
    "dashboard:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE, ROLE_ADMIN_MUNICIPAL},
    "vehicules:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE, ROLE_ADMIN_MUNICIPAL},
    "vehicules:manage": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE},
    "documents:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE, ROLE_ADMIN_MUNICIPAL},
    "organ:document:manage": ORGANISME_ROLES,
    "organ:dgi:registry:view": {ROLE_ORG_DGI},
    "organ:dgi:registry:manage": {ROLE_ORG_DGI},
    "proprietaires:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_TECHNIQUE, ROLE_ADMIN_MUNICIPAL},
    "proprietaires:manage": {ROLE_SUPER_ADMIN, ROLE_ADMIN_TECHNIQUE},
    "statuts:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_MUNICIPAL},
    "statuts:manage": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE},
    "alertes:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_MUNICIPAL},
    "alertes:manage": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE},
    "passages:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_MUNICIPAL},
    "cameras:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE, ROLE_ADMIN_MUNICIPAL},
    "cameras:manage": {ROLE_SUPER_ADMIN, ROLE_ADMIN_TECHNIQUE},
    "users:view": {ROLE_SUPER_ADMIN},
    "users:manage": {ROLE_SUPER_ADMIN},
    "logs:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_TECHNIQUE},
    "exports:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE, ROLE_ADMIN_MUNICIPAL},
    "zones:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE, ROLE_ADMIN_MUNICIPAL},
    "zones:manage": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE},
    "branding:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE, ROLE_ADMIN_MUNICIPAL},
    "branding:manage": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_ADMIN_TECHNIQUE, ROLE_ADMIN_MUNICIPAL},
    "agent:dashboard:view": {
        ROLE_SUPER_ADMIN,
        ROLE_ADMIN_POLICE,
        ROLE_ADMIN_TECHNIQUE,
        ROLE_AGENT_POLICE,
        ROLE_AGENT_CIRCULATION,
        ROLE_AGENT_MOBILE,
    },
    "agent:alerts:view": {
        ROLE_SUPER_ADMIN,
        ROLE_ADMIN_POLICE,
        ROLE_AGENT_POLICE,
        ROLE_AGENT_CIRCULATION,
        ROLE_AGENT_MOBILE,
    },
    "agent:alerts:manage": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_AGENT_POLICE},
    "agent:passages:view": {
        ROLE_SUPER_ADMIN,
        ROLE_ADMIN_POLICE,
        ROLE_AGENT_POLICE,
        ROLE_AGENT_CIRCULATION,
        ROLE_AGENT_MOBILE,
    },
    "agent:signalement:create": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_AGENT_POLICE, ROLE_AGENT_CIRCULATION, ROLE_AGENT_MOBILE},
    "agent:notifications:view": {
        ROLE_SUPER_ADMIN,
        ROLE_ADMIN_POLICE,
        ROLE_AGENT_POLICE,
        ROLE_AGENT_CIRCULATION,
        ROLE_AGENT_MOBILE,
    },
    "agent:messages:use": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_AGENT_POLICE, ROLE_AGENT_CIRCULATION, ROLE_AGENT_MOBILE},
    "agent:status:request": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_AGENT_POLICE},
    "agent:location:share": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_AGENT_POLICE, ROLE_AGENT_CIRCULATION, ROLE_AGENT_MOBILE},
    "agent:reinforcement:request": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_AGENT_POLICE, ROLE_AGENT_CIRCULATION, ROLE_AGENT_MOBILE},
    "agent:reinforcement:view": {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE, ROLE_AGENT_POLICE, ROLE_AGENT_CIRCULATION, ROLE_AGENT_MOBILE},
}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-secret")
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)

ensure_dir(str(UPLOAD_FOLDER))
init_db()
ensure_default_admin()


@app.context_processor
def inject_branding():
    logo_path = get_setting(APP_LOGO_SETTING_KEY)
    return {"app_logo_path": logo_path}


def _is_json_request() -> bool:
    accept = request.headers.get("Accept", "")
    return (
        request.is_json
        or "application/json" in accept
        or request.path.startswith("/admin/")
        or request.path.startswith("/agent/")
    )


def _current_user() -> dict | None:
    user = session.get("user")
    if not user:
        return None
    user["role"] = normalize_role(user.get("role", ""))
    return user


def _has_permission(role: str, permission: str) -> bool:
    role = normalize_role(role)
    if role == ROLE_SUPER_ADMIN:
        return True
    return role in ROLE_PERMISSIONS.get(permission, set())


def _nav_items_for_role(role: str) -> list[dict]:
    role = normalize_role(role)
    if is_organisme_role(role):
        return [{"label": "Organisme", "endpoint": "organisme_page", "prefix": "/organisme"}]
    if role in AGENT_ROLES:
        return [
            {"label": "Agent", "endpoint": "agent_page", "prefix": "/agent"},
            {"label": "Upload", "endpoint": "upload", "prefix": "/upload"},
            {"label": "Carte", "endpoint": "map_page", "prefix": "/map"},
        ]
    if _has_permission(role, "dashboard:view"):
        items = [{"label": "Admin", "endpoint": "admin_page", "prefix": "/admin"}]
        if _has_permission(role, "alertes:view"):
            items.append({"label": "Alertes", "endpoint": "alerts_page", "prefix": "/alerts"})
        if _has_permission(role, "passages:view"):
            items.extend(
                [
                    {"label": "Upload", "endpoint": "upload", "prefix": "/upload"},
                    {"label": "Carte", "endpoint": "map_page", "prefix": "/map"},
                ]
            )
        return items
    return []


@app.context_processor
def inject_nav():
    user = _current_user()
    role = user.get("role", "") if user else ""
    return {"nav_items": _nav_items_for_role(role)}


def _unauthorized(api: bool):
    if api:
        return jsonify({"error": "Authentification requise"}), 401
    return redirect(url_for("login"))


def _forbidden():
    return jsonify({"error": "Permission insuffisante"}), 403


def _require_auth(api: bool = False):
    if not _current_user():
        return _unauthorized(api=api or _is_json_request())
    return None


def _request_ip() -> str:
    return request.headers.get("X-Forwarded-For", request.remote_addr or "")


def _to_float(value) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _owner_exists(owner_id: int) -> bool:
    with db_cursor() as cursor:
        cursor.execute("SELECT 1 FROM proprietaires WHERE id = ? LIMIT 1", (owner_id,))
        return cursor.fetchone() is not None


def _alnum_upper(value: str | None) -> str:
    return "".join(ch for ch in str(value or "").upper() if ch.isalnum())


def _levenshtein_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _ocr_candidate_variants(text: str) -> set[str]:
    base = _alnum_upper(text)
    if not base:
        return set()
    confusable = {
        "0": ["O", "D", "Q"],
        "O": ["0", "D", "Q"],
        "1": ["I", "L"],
        "I": ["1", "L"],
        "L": ["1", "I"],
        "8": ["B"],
        "B": ["8"],
        "5": ["S"],
        "S": ["5"],
        "2": ["Z"],
        "Z": ["2"],
        "6": ["G"],
        "G": ["6"],
    }
    variants = {base}
    mutable_positions = [(idx, confusable[ch]) for idx, ch in enumerate(base) if ch in confusable]
    for idx, replacements in mutable_positions:
        for repl in replacements:
            chars = list(base)
            chars[idx] = repl
            variants.add("".join(chars))
    for (idx_a, repl_a), (idx_b, repl_b) in combinations(mutable_positions, 2):
        for ra in repl_a:
            for rb in repl_b:
                chars = list(base)
                chars[idx_a] = ra
                chars[idx_b] = rb
                variants.add("".join(chars))
                if len(variants) > 700:
                    return variants
    return variants


VEHICLE_SUGGEST_PERMISSIONS = (
    "vehicules:view",
    "organ:document:manage",
    "organ:dgi:registry:view",
    "agent:passages:view",
    "alertes:view",
    "passages:view",
)


def _can_suggest_vehicles(role: str) -> bool:
    return any(_has_permission(role, perm) for perm in VEHICLE_SUGGEST_PERMISSIONS)


def _vehicle_suggest_label(vehicle: dict) -> str:
    plaque = vehicle.get("plaque") or ""
    parts = [part for part in (vehicle.get("marque"), vehicle.get("modele")) if part]
    if parts:
        return f"{plaque} – {' '.join(parts)}"
    return plaque


def _vehicle_search_score(query: str, vehicle: dict) -> int:
    q_norm = _alnum_upper(query)
    q_text = (query or "").strip().upper()
    plaque = vehicle.get("plaque") or ""
    plaque_norm = _alnum_upper(plaque)
    marque = (vehicle.get("marque") or "").upper()
    modele = (vehicle.get("modele") or "").upper()
    owner = f"{vehicle.get('proprietaire_prenom') or ''} {vehicle.get('proprietaire_nom') or ''}".upper().strip()
    combined = f"{plaque} {marque} {modele} {owner}".upper()

    if q_norm and plaque_norm == q_norm:
        return 0
    if q_text and plaque.upper().startswith(q_text):
        return 1
    if q_norm and plaque_norm.startswith(q_norm):
        return 2
    if q_text and q_text in combined:
        return 3
    if q_norm and q_norm in _alnum_upper(combined):
        return 4
    if q_norm and plaque_norm:
        if abs(len(q_norm) - len(plaque_norm)) <= 2:
            distance = _levenshtein_distance(q_norm, plaque_norm)
            if distance <= 2:
                return 10 + distance
    return 999


def _rank_vehicles_for_query(query: str, vehicles: list[dict]) -> list[dict]:
    scored: list[tuple[int, dict]] = []
    seen: set[int | None] = set()
    for vehicle in vehicles:
        vehicle_id = vehicle.get("id")
        if vehicle_id in seen:
            continue
        seen.add(vehicle_id)
        score = _vehicle_search_score(query, vehicle)
        if score < 999:
            scored.append((score, vehicle))
    scored.sort(key=lambda item: (item[0], item[1].get("plaque") or ""))
    return [vehicle for _, vehicle in scored]


def _owner_search_score(query: str, owner: dict) -> int:
    q_text = (query or "").strip().upper()
    q_norm = _alnum_upper(query)
    full_name = f"{owner.get('prenom') or ''} {owner.get('nom') or ''}".upper().strip()
    telephone = (owner.get("telephone") or "").upper()
    adresse = (owner.get("adresse") or "").upper()
    plaques = (owner.get("vehicules_plaques") or "").upper()
    combined = f"{full_name} {telephone} {adresse} {plaques}".strip()

    if q_text and full_name == q_text:
        return 0
    if q_text and full_name.startswith(q_text):
        return 1
    if q_text and q_text in combined:
        return 2
    if q_norm and q_norm in _alnum_upper(combined):
        return 3
    return 999


def _rank_owners_for_query(query: str, owners: list[dict]) -> list[dict]:
    scored: list[tuple[int, dict]] = []
    seen: set[int | None] = set()
    for owner in owners:
        owner_id = owner.get("id")
        if owner_id in seen:
            continue
        seen.add(owner_id)
        score = _owner_search_score(query, owner)
        if score < 999:
            scored.append((score, owner))
    scored.sort(key=lambda item: (item[0], item[1].get("nom") or "", item[1].get("prenom") or ""))
    return [owner for _, owner in scored]


def _resolve_plate_from_known_vehicles(candidates: set[str]) -> str | None:
    normalized_candidates = {_alnum_upper(item) for item in candidates if _alnum_upper(item)}
    if not normalized_candidates:
        return None
    with db_cursor() as cursor:
        cursor.execute("SELECT plaque FROM vehicules WHERE deleted_at IS NULL")
        rows = cursor.fetchall()
    best_match = None
    best_distance = 999
    for row in rows:
        plate_original = row["plaque"]
        plate_norm = _alnum_upper(plate_original)
        if not plate_norm:
            continue
        for candidate in normalized_candidates:
            if abs(len(candidate) - len(plate_norm)) > 2:
                continue
            distance = _levenshtein_distance(candidate, plate_norm)
            if distance < best_distance:
                best_distance = distance
                best_match = plate_original
                if best_distance == 0:
                    return best_match
    if best_distance <= 1:
        return best_match
    if best_distance <= 2 and any(len(c) >= 7 for c in normalized_candidates):
        return best_match
    return None


def _recover_plate_from_ocr(fallback_raw_text: str, fallback_result: dict) -> str | None:
    seeds = {
        _alnum_upper(fallback_raw_text),
        _alnum_upper(fallback_result.get("raw")),
        _alnum_upper(fallback_result.get("normalized")),
    }
    variants = set()
    for seed in seeds:
        variants |= _ocr_candidate_variants(seed)
    if not variants:
        return None
    return _resolve_plate_from_known_vehicles(variants)


def _remove_uploaded_asset(rel_path: str | None) -> None:
    if not rel_path:
        return
    normalized = rel_path.replace("\\", "/").strip("/")
    if not normalized.startswith("static/uploads/"):
        return
    file_path = BASE_DIR / normalized
    try:
        if file_path.exists():
            file_path.unlink()
    except OSError:
        # Keep this non-blocking: branding update should still succeed.
        pass


def _save_uploaded_photo(field_name: str = "photo") -> tuple[str | None, str | None]:
    photo = request.files.get(field_name)
    if not photo or not photo.filename:
        return None, None
    if not allowed_file(photo.filename):
        return None, "Extension photo non supportée"
    photo_name = unique_upload_name(secure_filename(photo.filename))
    saved = UPLOAD_FOLDER / photo_name
    photo.save(saved)
    return relpath_from_root(str(saved), str(BASE_DIR)), None


def _log_action(action: str, details: dict | None = None):
    user = _current_user()
    if not user:
        return
    log_action(
        username=user.get("username", "unknown"),
        role=user.get("role", "unknown"),
        action=action,
        details=details,
        ip_address=_request_ip(),
    )


def _check_permission(permission: str):
    auth = _require_auth(api=True)
    if auth:
        return auth
    role = _current_user().get("role", "")
    if not _has_permission(role, permission):
        return _forbidden()
    return None


def _agent_zone(user: dict | None = None) -> str | None:
    user = user or _current_user()
    if not user:
        return None
    zone = (user.get("zone_affectation") or "").strip()
    return zone or None


def require_permission(permission: str, api: bool = True):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            auth = _require_auth(api=api)
            if auth:
                return auth
            user = _current_user()
            if not _has_permission(user.get("role", ""), permission):
                if api:
                    return _forbidden()
                return redirect(url_for("index"))
            return func(*args, **kwargs)

        return wrapper

    return decorator


AUTH_EXEMPT_ENDPOINTS = {"login", "logout", "static"}


def _wants_json_response() -> bool:
    if _is_json_request():
        return True
    if request.path.startswith("/api/"):
        return True
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        return True
    accept = request.headers.get("Accept", "")
    return "application/json" in accept and "text/html" not in accept


@app.before_request
def enforce_authentication():
    if request.endpoint in AUTH_EXEMPT_ENDPOINTS:
        return None
    if not _current_user():
        if _wants_json_response():
            return _unauthorized(api=True)
        return redirect(url_for("login", next=request.path))
    return None


@app.route("/")
def index():
    user = _current_user()
    if user:
        role = user.get("role", "")
        if role in AGENT_ROLES:
            return redirect(url_for("agent_page"))
        if is_organisme_role(role):
            return redirect(url_for("organisme_page"))
        return redirect(url_for("admin_page"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    payload = request.form if request.form else (request.get_json(silent=True) or {})
    username = payload.get("username", "").strip()
    password = payload.get("password", "")
    user = authenticate_user(username, password)

    if not user:
        if _is_json_request():
            return jsonify({"error": "Identifiants invalides"}), 401
        return render_template("login.html", error="Identifiants invalides"), 401

    session["user"] = user
    _log_action("auth.login_success", {"username": username})
    if _is_json_request():
        return jsonify({"message": "Connexion réussie", "user": user})
    next_url = (request.args.get("next") or request.form.get("next") or "").strip()
    if next_url.startswith("/") and not next_url.startswith("//"):
        return redirect(next_url)
    role = user.get("role", "")
    if role in AGENT_ROLES:
        return redirect(url_for("agent_page"))
    if is_organisme_role(role):
        return redirect(url_for("organisme_page"))
    return redirect(url_for("admin_page"))


@app.route("/logout")
def logout():
    _log_action("auth.logout", {})
    session.pop("user", None)
    return redirect(url_for("index"))


@app.route("/upload", methods=["GET", "POST"])
def upload():
    if request.method == "GET":
        return render_template("upload.html")

    if "image" not in request.files:
        return jsonify({"error": "Aucun fichier image reçu"}), 400

    file = request.files["image"]
    if file.filename == "":
        return jsonify({"error": "Nom de fichier vide"}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": "Extension non supportée"}), 400

    original_name = secure_filename(file.filename)
    filename = unique_upload_name(original_name)
    saved_path = UPLOAD_FOLDER / filename
    file.save(saved_path)
    image_relative_path = relpath_from_root(str(saved_path), str(BASE_DIR))

    manual_plate = "".join(ch for ch in (request.form.get("plaque_manuelle", "").upper()) if ch.isalnum()).strip() or None
    passage_latitude = _to_float(request.form.get("latitude"))
    passage_longitude = _to_float(request.form.get("longitude"))
    if (passage_latitude is None) != (passage_longitude is None):
        return jsonify({"error": "latitude et longitude doivent être renseignées ensemble"}), 400

    try:
        image = load_image(str(saved_path))
        processed = preprocess_for_plate(image)
        plate_img, bbox = detect_plate_region(processed["original"], processed["binary"])
        lieu = request.form.get("lieu", "Position non renseignée")

        def _result_from_plate(normalized_plate: str, plate_result: dict, bbox_value=None, detection_method: str = "auto"):
            passage = create_passage(
                plaque=normalized_plate,
                lieu=lieu,
                image_associee=image_relative_path,
                latitude=passage_latitude,
                longitude=passage_longitude,
            )
            vehicle = get_vehicle_by_plaque(normalized_plate)
            vehicle_status = get_vehicle_status(normalized_plate) if vehicle else "inconnu"

            alert = None
            admin_compliance = None
            if vehicle:
                admin_report = get_compliance_by_plaque(normalized_plate)
                if admin_report:
                    admin_compliance = {
                        "statut_global": admin_report["statut_global"],
                        "statut_global_ok": admin_report["statut_global_ok"],
                        "non_conformes_count": admin_report["non_conformes_count"],
                        "items": admin_report["items"],
                    }
                    if not admin_report["statut_global_ok"]:
                        missing_docs = ", ".join(
                            item["label"]
                            + (" (expiré)" if item.get("expired") else "")
                            + (" (non vérifié)" if item.get("never_verified") and not item.get("expired") else "")
                            for item in admin_report["items"]
                            if not item["en_ordre"]
                        )
                        alert = create_alerte(
                            plaque=normalized_plate,
                            type_alerte="admin_non_conforme",
                            lieu=lieu,
                            image_associee=image_relative_path,
                            latitude=passage_latitude,
                            longitude=passage_longitude,
                        )
                        create_notification(
                            title="Véhicule pas en ordre administrativement",
                            message=f"Plaque {normalized_plate} – documents manquants: {missing_docs}",
                            type_notification="alerte_critique",
                            role_target=ROLE_AGENT_POLICE,
                        )
                        create_notification(
                            title="Véhicule pas en ordre administrativement",
                            message=f"Plaque {normalized_plate} – documents manquants: {missing_docs}",
                            type_notification="alerte_critique",
                            role_target=ROLE_ADMIN_POLICE,
                        )

            if alert is None and vehicle_status in ALERT_STATUSES:
                alert = create_alerte(
                    plaque=normalized_plate,
                    type_alerte=vehicle_status,
                    lieu=lieu,
                    image_associee=image_relative_path,
                    latitude=passage_latitude,
                    longitude=passage_longitude,
                )
                create_notification(
                    title="Alerte véhicule signalé",
                    message=f"Plaque {normalized_plate} détectée à {lieu}",
                    type_notification="alerte_critique",
                    role_target=ROLE_AGENT_POLICE,
                )
                create_notification(
                    title="Alerte véhicule signalé",
                    message=f"Plaque {normalized_plate} détectée à {lieu}",
                    type_notification="alerte_critique",
                    role_target=ROLE_ADMIN_POLICE,
                )

            return jsonify(
                {
                    "plate": plate_result,
                    "vehicle_found": bool(vehicle),
                    "vehicle": vehicle,
                    "status": vehicle_status,
                    "bbox": bbox_value,
                    "passage": passage,
                    "alert": alert,
                    "admin_compliance": admin_compliance,
                    "detection_method": detection_method,
                }
            )

        if plate_img is None:
            if manual_plate:
                manual_result = {
                    "raw": manual_plate,
                    "normalized": manual_plate,
                    "is_valid": True,
                    "expected_format": "MANUEL",
                }
                return _result_from_plate(manual_plate, manual_result, bbox_value=None, detection_method="manual_input")

            fallback_raw_text = read_plate_text(processed["original"])
            fallback_result = postprocess_plate(fallback_raw_text)
            fallback_plate = fallback_result.get("normalized") or ""
            fallback_vehicle = get_vehicle_by_plaque(fallback_plate) if fallback_plate else None
            fallback_usable = bool(fallback_plate) and (fallback_result.get("is_valid") or fallback_vehicle)

            if fallback_usable:
                return _result_from_plate(
                    fallback_plate,
                    fallback_result,
                    bbox_value=None,
                    detection_method="ocr_full_image_fallback",
                )

            recovered_plate = _recover_plate_from_ocr(fallback_raw_text, fallback_result)
            if recovered_plate:
                recovered_result = {
                    **fallback_result,
                    "normalized": recovered_plate,
                    "is_valid": True,
                    "resolved_by": "fuzzy_db_match",
                }
                return _result_from_plate(
                    recovered_plate,
                    recovered_result,
                    bbox_value=None,
                    detection_method="ocr_fuzzy_db_match",
                )

            passage = create_passage(
                plaque="INCONNUE",
                lieu=lieu,
                image_associee=image_relative_path,
                latitude=passage_latitude,
                longitude=passage_longitude,
            )
            return jsonify(
                {
                    "status": "no_plate_detected",
                    "message": "Plaque non détectée",
                    "passage": passage,
                    "image_path": image_relative_path,
                    "fallback_ocr": fallback_result,
                }
            )

        raw_text = read_plate_text(plate_img)
        plate_result = postprocess_plate(raw_text)
        normalized_plate = plate_result["normalized"] or "INCONNUE"
        return _result_from_plate(normalized_plate, plate_result, bbox_value=bbox, detection_method="auto")
    except Exception as exc:
        return jsonify({"error": f"Traitement impossible: {exc}"}), 500


@app.route("/search", methods=["GET"])
def search_vehicle():
    plaque = request.args.get("plaque", "").strip()
    if not plaque:
        return jsonify({"error": "Paramètre 'plaque' requis"}), 400
    vehicle = get_vehicle_by_plaque(plaque)
    if not vehicle:
        return jsonify({"found": False, "plaque": plaque, "status": "inconnu"}), 404
    return jsonify(
        {
            "found": True,
            "vehicle": vehicle,
            "status": get_vehicle_status(plaque),
            "passages_count": len(get_passages(plaque=plaque)),
        }
    )


@app.route("/passages", methods=["GET"])
def passages():
    plaque = request.args.get("plaque")
    date_debut = request.args.get("date_debut")
    date_fin = request.args.get("date_fin")
    lieu = request.args.get("lieu")
    partial = request.args.get("partial", "0") == "1"
    return jsonify(
        {
            "items": get_passages(
                plaque=plaque,
                date_debut=date_debut,
                date_fin=date_fin,
                lieu=lieu,
                partial_plaque=partial,
            )
        }
    )


@app.route("/alerts", methods=["GET"])
@require_permission("alertes:view", api=True)
def alerts():
    return jsonify(
        {
            "items": list_alertes(
                statut=request.args.get("statut"),
                plaque=request.args.get("plaque"),
                type_alerte=request.args.get("type_alerte"),
                date_debut=request.args.get("date_debut"),
                date_fin=request.args.get("date_fin"),
            )
        }
    )


@app.route("/alerts/page", methods=["GET"])
@require_permission("alertes:view", api=False)
def alerts_page():
    return render_template("alerts.html")


@app.route("/alerts/mark", methods=["POST"])
@require_permission("alertes:manage", api=True)
def mark_alert():
    payload = request.get_json(silent=True) or request.form
    alerte_id = payload.get("alerte_id")
    if not alerte_id:
        return jsonify({"error": "Champ alerte_id requis"}), 400

    username = _current_user().get("username")
    success = mark_alerte_traitee(int(alerte_id), username=username)
    if not success:
        return jsonify({"error": "Alerte introuvable"}), 404

    _log_action("alert.mark_traitee", {"alerte_id": int(alerte_id)})
    return jsonify({"message": "Alerte marquée comme traitée"})


@app.route("/alerts/false", methods=["POST"])
@require_permission("alertes:manage", api=True)
def mark_alert_false():
    payload = request.get_json(silent=True) or request.form
    alerte_id = payload.get("alerte_id")
    if not alerte_id:
        return jsonify({"error": "Champ alerte_id requis"}), 400

    username = _current_user().get("username")
    success = mark_alerte_fausse(int(alerte_id), username=username)
    if not success:
        return jsonify({"error": "Alerte introuvable"}), 404

    _log_action("alert.mark_false", {"alerte_id": int(alerte_id)})
    return jsonify({"message": "Alerte marquée comme fausse alerte"})


@app.route("/admin", methods=["GET"])
@require_permission("dashboard:view", api=False)
def admin_page():
    return render_template("admin.html", user=_current_user())


@app.route("/admin/me", methods=["GET"])
def admin_me():
    auth = _require_auth(api=True)
    if auth:
        return auth
    user = _current_user()
    role = user.get("role", "")
    permissions = [perm for perm in ROLE_PERMISSIONS if _has_permission(role, perm)]
    return jsonify({"user": user, "permissions": permissions})


@app.route("/admin/dashboard", methods=["GET"])
@require_permission("dashboard:view", api=True)
def admin_dashboard():
    return jsonify({"widgets": get_dashboard_stats(), "series": get_passages_series(days=7)})


@app.route("/admin/vehicules", methods=["GET", "POST", "PUT", "DELETE"])
def admin_vehicules():
    if request.method == "GET":
        denial = _check_permission("vehicules:view")
    else:
        denial = _check_permission("vehicules:manage")
    if denial:
        return denial

    if request.method == "GET":
        search = request.args.get("search")
        include_deleted = request.args.get("include_deleted", "0") == "1"
        return jsonify({"items": list_vehicules(search=search, include_deleted=include_deleted)})

    payload = request.get_json(silent=True) or request.form.to_dict()
    photo_path, photo_error = _save_uploaded_photo("photo")
    if photo_error:
        return jsonify({"error": photo_error}), 400
    if photo_path:
        payload["photo_path"] = photo_path

    if request.method == "POST":
        if not payload.get("plaque"):
            return jsonify({"error": "Le champ plaque est obligatoire"}), 400
        owner_id_raw = payload.get("proprietaire_id")
        if owner_id_raw in (None, ""):
            return jsonify({"error": "Un véhicule doit être rattaché à un propriétaire"}), 400
        try:
            owner_id = int(owner_id_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "proprietaire_id invalide"}), 400
        if not _owner_exists(owner_id):
            return jsonify({"error": "Propriétaire introuvable"}), 404
        payload["plaque"] = payload["plaque"].upper()
        payload["proprietaire_id"] = owner_id
        created = create_vehicule(payload)
        _log_action("vehicule.create", {"vehicule_id": created["id"], "plaque": created["plaque"]})
        return jsonify({"message": "Véhicule créé", "vehicle": created}), 201

    if request.method == "PUT":
        vehicle_id = payload.get("id")
        if not vehicle_id:
            return jsonify({"error": "Le champ id est obligatoire"}), 400
        if "plaque" in payload and payload["plaque"]:
            payload["plaque"] = payload["plaque"].upper()
        if "proprietaire_id" in payload:
            owner_id_raw = payload.get("proprietaire_id")
            if owner_id_raw in (None, ""):
                return jsonify({"error": "Un véhicule doit rester rattaché à un propriétaire"}), 400
            try:
                owner_id = int(owner_id_raw)
            except (TypeError, ValueError):
                return jsonify({"error": "proprietaire_id invalide"}), 400
            if not _owner_exists(owner_id):
                return jsonify({"error": "Propriétaire introuvable"}), 404
            payload["proprietaire_id"] = owner_id
        success = update_vehicule(int(vehicle_id), payload)
        if not success:
            return jsonify({"error": "Véhicule introuvable ou payload vide"}), 404
        _log_action("vehicule.update", {"vehicule_id": int(vehicle_id)})
        return jsonify({"message": "Véhicule mis à jour"})

    vehicle_id = payload.get("id")
    if not vehicle_id:
        return jsonify({"error": "Le champ id est obligatoire"}), 400
    hard_delete = str(payload.get("hard_delete", "0")) in {"1", "true", "True"}
    success = delete_vehicule(int(vehicle_id), hard_delete=hard_delete)
    if not success:
        return jsonify({"error": "Véhicule introuvable"}), 404
    _log_action("vehicule.delete", {"vehicule_id": int(vehicle_id), "hard_delete": hard_delete})
    return jsonify({"message": "Véhicule supprimé"})


@app.route("/admin/proprietaires", methods=["GET", "POST", "PUT", "DELETE"])
def admin_proprietaires():
    if request.method == "GET":
        denial = _check_permission("proprietaires:view")
    else:
        denial = _check_permission("proprietaires:manage")
    if denial:
        return denial

    if request.method == "GET":
        return jsonify({"items": list_proprietaires(search=request.args.get("search"))})

    payload = request.get_json(silent=True) or request.form.to_dict()
    photo_path, photo_error = _save_uploaded_photo("photo")
    if photo_error:
        return jsonify({"error": photo_error}), 400
    if photo_path:
        payload["photo_path"] = photo_path

    if request.method == "POST":
        if not payload.get("nom") or not payload.get("prenom"):
            return jsonify({"error": "Champs nom et prenom requis"}), 400
        owner = create_proprietaire(payload)
        _log_action("owner.create", {"owner_id": owner["id"]})
        return jsonify({"message": "Propriétaire créé", "owner": owner}), 201

    if request.method == "PUT":
        owner_id = payload.get("id")
        if not owner_id:
            return jsonify({"error": "Champ id requis"}), 400
        success = update_proprietaire(int(owner_id), payload)
        if not success:
            return jsonify({"error": "Propriétaire introuvable ou payload vide"}), 404
        _log_action("owner.update", {"owner_id": int(owner_id)})
        return jsonify({"message": "Propriétaire mis à jour"})

    owner_id = payload.get("id")
    if not owner_id:
        return jsonify({"error": "Champ id requis"}), 400
    ok, reason = delete_proprietaire(int(owner_id))
    if not ok:
        status = 409 if reason == "Propriétaire lié à des véhicules" else 404
        return jsonify({"error": reason}), status
    _log_action("owner.delete", {"owner_id": int(owner_id)})
    return jsonify({"message": "Propriétaire supprimé"})


@app.route("/admin/vehicules/<int:vehicule_id>/documents/compliance", methods=["GET"])
@require_permission("documents:view", api=True)
def admin_vehicle_compliance(vehicule_id: int):
    report = get_compliance_report(vehicule_id)
    if not report:
        return jsonify({"error": "Véhicule introuvable"}), 404
    return jsonify(report)


@app.route("/admin/documents/catalog", methods=["GET"])
@require_permission("documents:view", api=True)
def admin_documents_catalog():
    return jsonify({"items": get_document_catalog()})


@app.route("/organisme", methods=["GET"])
@require_permission("organ:document:manage", api=False)
def organisme_page():
    user = _current_user()
    org_info = get_organisme_info_for_role(user.get("role", ""))
    return render_template("organisme.html", user=user, org_info=org_info)


@app.route("/organisme/me", methods=["GET"])
def organisme_me():
    auth = _require_auth(api=True)
    if auth:
        return auth
    user = _current_user()
    role = user.get("role", "")
    if not is_organisme_role(role):
        return _forbidden()
    permissions = [perm for perm in ROLE_PERMISSIONS if _has_permission(role, perm)]
    org_info = get_organisme_info_for_role(role)
    return jsonify({"user": user, "permissions": permissions, "organisme": org_info})


@app.route("/organisme/vehicules", methods=["GET"])
@require_permission("organ:document:manage", api=True)
def organisme_list_vehicles():
    search = (request.args.get("search") or "").strip() or None
    items = list_vehicules(search=search)
    return jsonify(
        {
            "items": [
                {
                    "id": item["id"],
                    "plaque": item.get("plaque"),
                    "marque": item.get("marque"),
                    "modele": item.get("modele"),
                    "couleur": item.get("couleur"),
                }
                for item in items
            ]
        }
    )


@app.route("/organisme/vehicules/search", methods=["GET"])
@require_permission("organ:document:manage", api=True)
def organisme_search_vehicle():
    plaque = request.args.get("plaque", "").strip()
    if not plaque:
        return jsonify({"error": "Paramètre plaque requis"}), 400
    vehicle = get_vehicle_by_plaque(plaque)
    if not vehicle:
        return jsonify({"error": "Véhicule introuvable"}), 404
    user = _current_user()
    doc_type = get_document_type_for_role(user.get("role", ""))
    if not doc_type:
        return jsonify({"error": "Organisme non reconnu"}), 403
    report = get_organ_document_report(vehicle["id"], doc_type)
    if not report:
        return jsonify({"error": "Document introuvable"}), 404
    return jsonify({"found": True, "report": report})


@app.route("/organisme/vehicules/<int:vehicule_id>/document", methods=["GET", "PUT"])
@require_permission("organ:document:manage", api=True)
def organisme_vehicle_document(vehicule_id: int):
    user = _current_user()
    doc_type = get_document_type_for_role(user.get("role", ""))
    if not doc_type:
        return jsonify({"error": "Organisme non reconnu"}), 403

    if request.method == "GET":
        report = get_organ_document_report(vehicule_id, doc_type)
        if not report:
            return jsonify({"error": "Véhicule introuvable"}), 404
        return jsonify(report)

    payload = request.get_json(silent=True) or {}
    en_ordre = bool(payload.get("en_ordre"))
    verifie_par = (payload.get("verifie_par") or "").strip() or None
    if not get_compliance_report(vehicule_id):
        return jsonify({"error": "Véhicule introuvable"}), 404
    try:
        update_single_organ_document(
            vehicule_id=vehicule_id,
            type_document=doc_type,
            en_ordre=en_ordre,
            verifie_par=verifie_par,
            validateur_username=user.get("username") or "organisme",
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    report = get_organ_document_report(vehicule_id, doc_type)
    _log_action(
        "organisme.document.update",
        {
            "vehicule_id": vehicule_id,
            "type_document": doc_type,
            "en_ordre": en_ordre,
            "validateur": user.get("username"),
        },
    )
    return jsonify(report)


@app.route("/organisme/dgi/registry/stats", methods=["GET"])
@require_permission("organ:dgi:registry:view", api=True)
def dgi_registry_stats():
    return jsonify(get_dgi_registry_stats())


@app.route("/organisme/dgi/registry/vehicules", methods=["GET", "POST", "PUT"])
def dgi_registry_vehicules():
    if request.method == "GET":
        denial = _check_permission("organ:dgi:registry:view")
        if denial:
            return denial
        search = (request.args.get("search") or "").strip() or None
        return jsonify({"items": list_dgi_registry_vehicles(search=search)})

    denial = _check_permission("organ:dgi:registry:manage")
    if denial:
        return denial

    payload = request.get_json(silent=True) or request.form.to_dict()
    photo_path, photo_error = _save_uploaded_photo("photo")
    if photo_error:
        return jsonify({"error": photo_error}), 400
    if photo_path:
        payload["photo_path"] = photo_path

    if request.method == "POST":
        if not payload.get("plaque"):
            return jsonify({"error": "Le champ plaque est obligatoire"}), 400
        owner_id_raw = payload.get("proprietaire_id")
        if owner_id_raw in (None, ""):
            return jsonify({"error": "Un véhicule immatriculé doit être rattaché à un propriétaire"}), 400
        try:
            owner_id = int(owner_id_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "proprietaire_id invalide"}), 400
        if not _owner_exists(owner_id):
            return jsonify({"error": "Propriétaire introuvable"}), 404
        payload["plaque"] = payload["plaque"].upper()
        payload["proprietaire_id"] = owner_id
        created = create_vehicule(payload)
        _log_action(
            "dgi.registry.vehicule.create",
            {"vehicule_id": created["id"], "plaque": created["plaque"]},
        )
        return jsonify({"message": "Véhicule immatriculé dans le registre national", "vehicle": created}), 201

    vehicle_id = payload.get("id")
    if not vehicle_id:
        return jsonify({"error": "Le champ id est obligatoire"}), 400
    if "plaque" in payload and payload["plaque"]:
        payload["plaque"] = payload["plaque"].upper()
    if "proprietaire_id" in payload:
        owner_id_raw = payload.get("proprietaire_id")
        if owner_id_raw in (None, ""):
            return jsonify({"error": "Un véhicule doit rester rattaché à un propriétaire"}), 400
        try:
            owner_id = int(owner_id_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "proprietaire_id invalide"}), 400
        if not _owner_exists(owner_id):
            return jsonify({"error": "Propriétaire introuvable"}), 404
        payload["proprietaire_id"] = owner_id
    success = update_vehicule(int(vehicle_id), payload)
    if not success:
        return jsonify({"error": "Véhicule introuvable ou payload vide"}), 404
    _log_action("dgi.registry.vehicule.update", {"vehicule_id": int(vehicle_id)})
    return jsonify({"message": "Fiche véhicule mise à jour dans le registre national"})


@app.route("/organisme/dgi/registry/vehicules/<int:vehicule_id>", methods=["GET"])
@require_permission("organ:dgi:registry:view", api=True)
def dgi_registry_vehicle_detail(vehicule_id: int):
    record = get_dgi_vehicle_record(vehicule_id)
    if not record:
        return jsonify({"error": "Véhicule introuvable"}), 404
    return jsonify(record)


@app.route("/organisme/dgi/registry/proprietaires", methods=["GET", "POST", "PUT"])
def dgi_registry_proprietaires():
    if request.method == "GET":
        denial = _check_permission("organ:dgi:registry:view")
        if denial:
            return denial
        search = (request.args.get("search") or "").strip() or None
        return jsonify({"items": list_proprietaires(search=search)})

    denial = _check_permission("organ:dgi:registry:manage")
    if denial:
        return denial

    payload = request.get_json(silent=True) or request.form.to_dict()
    photo_path, photo_error = _save_uploaded_photo("photo")
    if photo_error:
        return jsonify({"error": photo_error}), 400
    if photo_path:
        payload["photo_path"] = photo_path

    if request.method == "POST":
        if not payload.get("nom") or not payload.get("prenom"):
            return jsonify({"error": "Champs nom et prenom requis"}), 400
        owner = create_proprietaire(payload)
        _log_action("dgi.registry.proprietaire.create", {"owner_id": owner["id"]})
        return jsonify({"message": "Propriétaire enregistré dans le registre national", "owner": owner}), 201

    owner_id = payload.get("id")
    if not owner_id:
        return jsonify({"error": "Champ id requis"}), 400
    success = update_proprietaire(int(owner_id), payload)
    if not success:
        return jsonify({"error": "Propriétaire introuvable ou payload vide"}), 404
    _log_action("dgi.registry.proprietaire.update", {"owner_id": int(owner_id)})
    return jsonify({"message": "Fiche propriétaire mise à jour"})


@app.route("/organisme/dgi/registry/proprietaires/<int:owner_id>", methods=["GET"])
@require_permission("organ:dgi:registry:view", api=True)
def dgi_registry_owner_detail(owner_id: int):
    record = get_dgi_owner_record(owner_id)
    if not record:
        return jsonify({"error": "Propriétaire introuvable"}), 404
    return jsonify(record)


@app.route("/admin/statut", methods=["POST"])
@require_permission("statuts:manage", api=True)
def admin_statut():
    payload = request.get_json(silent=True) or request.form
    plaque = payload.get("plaque", "").upper()
    statut = payload.get("statut", "").lower()
    date_fin = payload.get("date_fin")
    note = payload.get("note")
    if not plaque or not statut:
        return jsonify({"error": "Champs plaque et statut requis"}), 400

    username = _current_user().get("username")
    success = set_vehicle_status(
        plaque=plaque,
        statut=statut,
        date_fin=date_fin,
        note=note,
        changed_by=username,
    )
    if not success:
        return jsonify({"error": "Véhicule introuvable"}), 404

    if statut in ALERT_STATUSES:
        create_alerte(plaque=plaque, type_alerte=statut, lieu="Mise à jour statut par admin")
        create_notification(
            title="Mise à jour statut critique",
            message=f"La plaque {plaque} est passée au statut {statut}",
            type_notification="alerte_critique",
            role_target=ROLE_AGENT_POLICE,
        )

    _log_action("status.update", {"plaque": plaque, "statut": statut})
    return jsonify({"message": "Statut mis à jour", "plaque": plaque, "statut": statut})


@app.route("/admin/statut/history", methods=["GET"])
@require_permission("statuts:view", api=True)
def admin_statut_history():
    plaque = request.args.get("plaque", "").strip()
    if not plaque:
        return jsonify({"error": "Paramètre plaque requis"}), 400
    return jsonify({"plaque": plaque.upper(), "items": get_vehicle_status_history(plaque)})


@app.route("/admin/passages", methods=["GET"])
@require_permission("passages:view", api=True)
def admin_passages():
    return jsonify(
        {
            "items": get_passages(
                plaque=request.args.get("plaque"),
                date_debut=request.args.get("date_debut"),
                date_fin=request.args.get("date_fin"),
                lieu=request.args.get("lieu"),
                partial_plaque=request.args.get("partial", "1") == "1",
            )
        }
    )


@app.route("/admin/cameras", methods=["GET", "POST", "PUT", "DELETE"])
def admin_cameras():
    if request.method == "GET":
        denial = _check_permission("cameras:view")
    else:
        denial = _check_permission("cameras:manage")
    if denial:
        return denial

    if request.method == "GET":
        active_only = request.args.get("active_only", "0") == "1"
        return jsonify({"items": list_cameras(active_only=active_only)})

    payload = request.get_json(silent=True) or request.form.to_dict()

    if request.method == "POST":
        required = ["nom", "latitude", "longitude"]
        if any(payload.get(k) in (None, "") for k in required):
            return jsonify({"error": "Champs nom, latitude et longitude requis"}), 400
        camera = create_camera(payload)
        _log_action("camera.create", {"camera_id": camera["id"]})
        return jsonify({"message": "Caméra créée", "camera": camera}), 201

    if request.method == "PUT":
        camera_id = payload.get("id")
        if not camera_id:
            return jsonify({"error": "Champ id requis"}), 400
        success = update_camera(int(camera_id), payload)
        if not success:
            return jsonify({"error": "Caméra introuvable ou payload vide"}), 404
        _log_action("camera.update", {"camera_id": int(camera_id)})
        return jsonify({"message": "Caméra mise à jour"})

    camera_id = payload.get("id")
    if not camera_id:
        return jsonify({"error": "Champ id requis"}), 400
    success = delete_camera(int(camera_id))
    if not success:
        return jsonify({"error": "Caméra introuvable"}), 404
    _log_action("camera.delete", {"camera_id": int(camera_id)})
    return jsonify({"message": "Caméra supprimée"})


@app.route("/admin/utilisateurs", methods=["GET", "POST", "PUT", "DELETE"])
def admin_utilisateurs():
    if request.method == "GET":
        denial = _check_permission("users:view")
    else:
        denial = _check_permission("users:manage")
    if denial:
        return denial

    if request.method == "GET":
        active_only_arg = request.args.get("active_only")
        active_only = None
        if active_only_arg == "1":
            active_only = True
        elif active_only_arg == "0":
            active_only = False
        return jsonify({"items": list_users(active_only=active_only)})

    payload = request.get_json(silent=True) or request.form.to_dict()

    if request.method == "POST":
        required = ["nom", "prenom", "username", "role", "password"]
        missing = [k for k in required if not payload.get(k)]
        if missing:
            return jsonify({"error": f"Champs requis manquants: {', '.join(missing)}"}), 400
        try:
            created = create_user(payload)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        _log_action("user.create", {"user_id": created["id"], "role": created["role"]})
        return jsonify({"message": "Utilisateur créé", "user": created}), 201

    if request.method == "PUT":
        user_id = payload.get("id")
        if not user_id:
            return jsonify({"error": "Champ id requis"}), 400
        try:
            success = update_user(int(user_id), payload)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if not success:
            return jsonify({"error": "Utilisateur introuvable ou payload vide"}), 404
        _log_action("user.update", {"user_id": int(user_id)})
        return jsonify({"message": "Utilisateur mis à jour"})

    user_id = payload.get("id")
    if not user_id:
        return jsonify({"error": "Champ id requis"}), 400
    if int(user_id) == int(_current_user().get("id", -1)):
        return jsonify({"error": "Suppression de son propre compte interdite"}), 400
    success = delete_user(int(user_id))
    if not success:
        return jsonify({"error": "Utilisateur introuvable"}), 404
    _log_action("user.delete", {"user_id": int(user_id)})
    return jsonify({"message": "Utilisateur supprimé"})


@app.route("/admin/action-logs", methods=["GET"])
@require_permission("logs:view", api=True)
def admin_action_logs():
    limit = int(request.args.get("limit", 200))
    return jsonify({"items": list_action_logs(limit=max(1, min(limit, 1000)))})


@app.route("/admin/zones", methods=["GET", "POST", "PUT", "DELETE"])
def admin_zones():
    if request.method == "GET":
        denial = _check_permission("zones:view")
    else:
        denial = _check_permission("zones:manage")
    if denial:
        return denial

    if request.method == "GET":
        active_only_arg = request.args.get("active_only")
        active_only = None
        if active_only_arg == "1":
            active_only = True
        elif active_only_arg == "0":
            active_only = False
        return jsonify({"items": list_zones(active_only=active_only)})

    payload = request.get_json(silent=True) or request.form.to_dict()

    if request.method == "POST":
        if not payload.get("nom"):
            return jsonify({"error": "Champ nom requis"}), 400
        zone = create_zone(payload)
        _log_action("zone.create", {"zone_id": zone["id"], "nom": zone.get("nom")})
        return jsonify({"message": "Zone créée", "zone": zone}), 201

    if request.method == "PUT":
        zone_id = payload.get("id")
        if not zone_id:
            return jsonify({"error": "Champ id requis"}), 400
        success = update_zone(int(zone_id), payload)
        if not success:
            return jsonify({"error": "Zone introuvable ou payload vide"}), 404
        _log_action("zone.update", {"zone_id": int(zone_id)})
        return jsonify({"message": "Zone mise à jour"})

    zone_id = payload.get("id")
    if not zone_id:
        return jsonify({"error": "Champ id requis"}), 400
    success = delete_zone(int(zone_id))
    if not success:
        return jsonify({"error": "Zone introuvable"}), 404
    _log_action("zone.delete", {"zone_id": int(zone_id)})
    return jsonify({"message": "Zone supprimée"})


@app.route("/admin/branding/logo", methods=["GET", "POST", "DELETE"])
def admin_branding_logo():
    if request.method == "GET":
        denial = _check_permission("branding:view")
    else:
        denial = _check_permission("branding:manage")
    if denial:
        return denial

    if request.method == "GET":
        return jsonify({"logo_path": get_setting(APP_LOGO_SETTING_KEY)})

    if request.method == "POST":
        logo_path, logo_error = _save_uploaded_photo("logo")
        if logo_error:
            return jsonify({"error": logo_error}), 400
        if not logo_path:
            return jsonify({"error": "Fichier logo requis"}), 400
        previous = get_setting(APP_LOGO_SETTING_KEY)
        set_setting(APP_LOGO_SETTING_KEY, logo_path)
        if previous and previous != logo_path:
            _remove_uploaded_asset(previous)
        _log_action("branding.logo.update", {"logo_path": logo_path})
        return jsonify({"message": "Logo mis à jour", "logo_path": logo_path})

    previous = get_setting(APP_LOGO_SETTING_KEY)
    delete_setting(APP_LOGO_SETTING_KEY)
    _remove_uploaded_asset(previous)
    _log_action("branding.logo.delete", {})
    return jsonify({"message": "Logo supprimé"})


@app.route("/admin/export/<resource>.csv", methods=["GET"])
@require_permission("exports:view", api=True)
def admin_export_csv(resource: str):
    resource = resource.strip().lower()
    if resource == "vehicules":
        rows = list_vehicules(search=request.args.get("search"), include_deleted=True)
    elif resource == "alertes":
        rows = list_alertes(
            statut=request.args.get("statut"),
            plaque=request.args.get("plaque"),
            type_alerte=request.args.get("type_alerte"),
            date_debut=request.args.get("date_debut"),
            date_fin=request.args.get("date_fin"),
        )
    elif resource == "passages":
        rows = get_passages(
            plaque=request.args.get("plaque"),
            date_debut=request.args.get("date_debut"),
            date_fin=request.args.get("date_fin"),
            lieu=request.args.get("lieu"),
            partial_plaque=True,
        )
    elif resource == "proprietaires":
        rows = list_proprietaires(search=request.args.get("search"))
    elif resource == "cameras":
        rows = list_cameras(active_only=False)
    elif resource == "zones":
        rows = list_zones(active_only=None)
    elif resource == "utilisateurs":
        denial = _check_permission("users:view")
        if denial:
            return denial
        rows = list_users(active_only=None)
    else:
        return jsonify({"error": "Ressource export non supportée"}), 400
    _log_action("export.csv", {"resource": resource, "rows": len(rows)})
    return csv_response(rows, filename_prefix=resource)


@app.route("/agent", methods=["GET"])
@require_permission("agent:dashboard:view", api=False)
def agent_page():
    return render_template("agent.html", user=_current_user())


@app.route("/agent/dashboard", methods=["GET"])
@require_permission("agent:dashboard:view", api=True)
def agent_dashboard():
    user = _current_user()
    return jsonify(get_agent_dashboard(username=user["username"], role=user["role"], zone=_agent_zone(user)))


@app.route("/agent/alerts", methods=["GET"])
@require_permission("agent:alerts:view", api=True)
def agent_alerts():
    user = _current_user()
    zone = request.args.get("zone") or _agent_zone(user)
    radius_km = _to_float(request.args.get("radius_km"))
    center_lat = _to_float(request.args.get("center_lat"))
    center_lng = _to_float(request.args.get("center_lng"))
    if radius_km and (center_lat is None or center_lng is None):
        latest_position = get_latest_agent_position(user["username"])
        if latest_position:
            center_lat = _to_float(latest_position.get("latitude"))
            center_lng = _to_float(latest_position.get("longitude"))
    return jsonify(
        {
            "items": list_agent_alertes(
                zone=zone,
                statut=request.args.get("statut"),
                plaque=request.args.get("plaque"),
                radius_km=radius_km,
                center_lat=center_lat,
                center_lng=center_lng,
                limit=int(request.args.get("limit", 100)),
            )
        }
    )


@app.route("/agent/location", methods=["GET", "POST"])
@require_permission("agent:location:share", api=True)
def agent_location():
    user = _current_user()
    if request.method == "GET":
        latest = get_latest_agent_position(user["username"])
        return jsonify({"item": latest})

    payload = request.get_json(silent=True) or request.form
    latitude = _to_float(payload.get("latitude"))
    longitude = _to_float(payload.get("longitude"))
    if latitude is None or longitude is None:
        return jsonify({"error": "latitude et longitude requis"}), 400
    accuracy_m = _to_float(payload.get("accuracy_m"))
    source = (payload.get("source") or "browser").strip() or "browser"
    item = update_agent_position(
        agent_username=user["username"],
        latitude=latitude,
        longitude=longitude,
        accuracy_m=accuracy_m,
        source=source,
    )
    _log_action("agent.location.update", {"position_id": item["id"]})
    return jsonify({"message": "Position enregistrée", "item": item}), 201


@app.route("/agent/alerts/<int:alerte_id>/take", methods=["POST"])
@require_permission("agent:alerts:manage", api=True)
def agent_take_alert(alerte_id: int):
    payload = request.get_json(silent=True) or request.form
    user = _current_user()
    success, reason = create_intervention(
        alerte_id=alerte_id,
        agent_username=user["username"],
        commentaire=payload.get("commentaire"),
    )
    if not success:
        return jsonify({"error": reason}), 409
    _log_action("agent.alert.take", {"alerte_id": alerte_id})
    return jsonify({"message": "Alerte prise en charge"})


@app.route("/agent/alerts/<int:alerte_id>/close", methods=["POST"])
@require_permission("agent:alerts:manage", api=True)
def agent_close_alert(alerte_id: int):
    payload = request.get_json(silent=True) or request.form
    user = _current_user()
    success, reason = update_intervention_status(
        alerte_id=alerte_id,
        agent_username=user["username"],
        statut="terminee",
        rapport=payload.get("rapport"),
        commentaire=payload.get("commentaire"),
        preuve_path=payload.get("preuve_path"),
    )
    if not success:
        return jsonify({"error": reason}), 404
    mark_alerte_traitee(alerte_id, username=user["username"])
    create_notification(
        title="Alerte clôturée par agent",
        message=f"L'alerte #{alerte_id} a été clôturée par {user['username']}",
        role_target=ROLE_ADMIN_POLICE,
        type_notification="intervention",
    )
    _log_action("agent.alert.close", {"alerte_id": alerte_id})
    return jsonify({"message": "Alerte clôturée"})


@app.route("/agent/alerts/<int:alerte_id>/escalate", methods=["POST"])
@require_permission("agent:alerts:view", api=True)
def agent_escalate_alert(alerte_id: int):
    payload = request.get_json(silent=True) or request.form
    user = _current_user()
    success, reason = update_intervention_status(
        alerte_id=alerte_id,
        agent_username=user["username"],
        statut="transmission_superieur",
        commentaire=payload.get("commentaire", "Transmission au supérieur"),
    )
    if not success:
        # create one if none exists yet
        created, why = create_intervention(alerte_id, user["username"], commentaire="Transmission initiale")
        if not created:
            return jsonify({"error": why}), 404
        update_intervention_status(
            alerte_id=alerte_id,
            agent_username=user["username"],
            statut="transmission_superieur",
            commentaire=payload.get("commentaire", "Transmission au supérieur"),
        )
    create_notification(
        title="Alerte transmise",
        message=f"Alerte #{alerte_id} transmise par {user['username']}",
        role_target=ROLE_ADMIN_POLICE,
        type_notification="intervention",
    )
    _log_action("agent.alert.escalate", {"alerte_id": alerte_id})
    return jsonify({"message": "Alerte transmise au supérieur"})


@app.route("/agent/alerts/<int:alerte_id>/reject", methods=["POST"])
@require_permission("agent:alerts:manage", api=True)
def agent_reject_alert(alerte_id: int):
    payload = request.get_json(silent=True) or request.form
    user = _current_user()
    update_intervention_status(
        alerte_id=alerte_id,
        agent_username=user["username"],
        statut="echec",
        commentaire=payload.get("commentaire", "Signalée comme fausse alerte"),
    )
    mark_alerte_fausse(alerte_id, username=user["username"])
    _log_action("agent.alert.reject", {"alerte_id": alerte_id})
    return jsonify({"message": "Alerte marquée comme fausse"})


@app.route("/agent/passages", methods=["GET"])
@require_permission("agent:passages:view", api=True)
def agent_passages():
    user = _current_user()
    zone = request.args.get("zone") or _agent_zone(user)
    return jsonify(
        {
            "items": list_agent_passages(
                zone=zone,
                plaque=request.args.get("plaque"),
                date_debut=request.args.get("date_debut"),
                date_fin=request.args.get("date_fin"),
                limit=int(request.args.get("limit", 200)),
            )
        }
    )


@app.route("/agent/search", methods=["GET"])
@require_permission("agent:passages:view", api=True)
def agent_search():
    plaque = request.args.get("plaque", "").strip()
    if not plaque:
        return jsonify({"error": "Paramètre plaque requis"}), 400
    vehicle = get_vehicle_by_plaque(plaque)
    passages = list_agent_passages(zone=request.args.get("zone") or _agent_zone(), plaque=plaque, limit=200)
    if not vehicle:
        return jsonify({"found": False, "plaque": plaque, "passages": passages}), 404
    return jsonify(
        {
            "found": True,
            "vehicle": vehicle,
            "status": get_vehicle_status(plaque),
            "passages": passages,
            "status_history": get_vehicle_status_history(plaque),
        }
    )


@app.route("/agent/signalements", methods=["GET", "POST"])
def agent_signalements():
    if request.method == "GET":
        denial = _check_permission("agent:passages:view")
    else:
        denial = _check_permission("agent:signalement:create")
    if denial:
        return denial

    user = _current_user()
    if request.method == "GET":
        scope = request.args.get("scope", "me")
        username = user["username"] if scope == "me" else None
        return jsonify({"items": list_signalements(agent_username=username, limit=int(request.args.get("limit", 100)))})

    payload = request.form.to_dict() if request.form else (request.get_json(silent=True) or {})
    lieu = payload.get("lieu", "").strip()
    commentaire = payload.get("commentaire", "").strip()
    if not lieu:
        return jsonify({"error": "Lieu requis"}), 400
    if not commentaire:
        return jsonify({"error": "Commentaire requis"}), 400

    latitude = _to_float(payload.get("latitude"))
    longitude = _to_float(payload.get("longitude"))
    photo_path = payload.get("photo_path")
    if "photo" in request.files:
        photo = request.files["photo"]
        if photo and photo.filename and allowed_file(photo.filename):
            photo_name = unique_upload_name(secure_filename(photo.filename))
            saved = UPLOAD_FOLDER / photo_name
            photo.save(saved)
            photo_path = relpath_from_root(str(saved), str(BASE_DIR))

    signalement_type = payload.get("type_signalement", "vehicule_suspect")
    plaque = (payload.get("plaque") or "").upper().strip() or None
    item = create_signalement(
        agent_username=user["username"],
        plaque=plaque,
        lieu=lieu,
        commentaire=commentaire,
        photo_path=photo_path,
        type_signalement=signalement_type,
        latitude=latitude,
        longitude=longitude,
    )
    # A field signalement must appear in the operational alerts queue.
    signalement_alert_type = {
        "vehicule_suspect": "sous_enquete",
        "document_expire": "interdit",
        "autre": "sous_enquete",
    }.get(signalement_type, "sous_enquete")
    zone = _agent_zone(user)
    alert_lieu = lieu
    if zone and zone.lower() not in lieu.lower():
        alert_lieu = f"{zone} - {lieu}"
    created_alert = create_alerte(
        plaque=plaque or "INCONNUE",
        type_alerte=signalement_alert_type,
        lieu=alert_lieu,
        image_associee=photo_path,
        latitude=latitude,
        longitude=longitude,
    )
    create_notification(
        title="Nouveau signalement terrain",
        message=f"{user['username']} a signalé un incident à {lieu}",
        role_target=ROLE_ADMIN_POLICE,
        type_notification="signalement",
    )
    _log_action("agent.signalement.create", {"signalement_id": item["id"]})
    return jsonify({"message": "Signalement enregistré", "item": item, "alerte": created_alert}), 201


@app.route("/agent/status-request", methods=["POST"])
@require_permission("agent:status:request", api=True)
def agent_status_request():
    payload = request.get_json(silent=True) or request.form
    plaque = (payload.get("plaque") or "").upper().strip()
    statut = (payload.get("statut") or "").strip().lower()
    if not plaque or not statut:
        return jsonify({"error": "plaque et statut requis"}), 400
    commentaire = payload.get("commentaire", "")
    user = _current_user()
    create_notification(
        title="Demande changement statut",
        message=f"{user['username']} demande {plaque} -> {statut}. {commentaire}",
        role_target=ROLE_ADMIN_POLICE,
        type_notification="demande_statut",
    )
    _log_action("agent.status.request", {"plaque": plaque, "statut": statut})
    return jsonify({"message": "Demande envoyée au supérieur"})


@app.route("/agent/reinforcements", methods=["GET", "POST"])
@require_permission("agent:reinforcement:view", api=True)
def agent_reinforcements():
    user = _current_user()
    if request.method == "GET":
        scope = request.args.get("scope", "me")
        statut = request.args.get("statut")
        target_username = None if scope == "all" and user["role"] in {ROLE_SUPER_ADMIN, ROLE_ADMIN_POLICE} else user["username"]
        return jsonify(
            {
                "items": list_reinforcement_requests(
                    agent_username=target_username,
                    statut=statut,
                    limit=int(request.args.get("limit", 100)),
                )
            }
        )

    denial = _check_permission("agent:reinforcement:request")
    if denial:
        return denial
    payload = request.get_json(silent=True) or request.form
    message = (payload.get("message") or "").strip()
    if not message:
        return jsonify({"error": "message requis"}), 400
    alerte_id_raw = payload.get("alerte_id")
    alerte_id = int(alerte_id_raw) if str(alerte_id_raw or "").isdigit() else None
    latitude = _to_float(payload.get("latitude"))
    longitude = _to_float(payload.get("longitude"))
    item = create_reinforcement_request(
        agent_username=user["username"],
        message=message,
        alerte_id=alerte_id,
        latitude=latitude,
        longitude=longitude,
    )
    create_notification(
        title="Demande de renfort",
        message=f"{user['username']} demande des renforts (alerte #{alerte_id or 'n/a'})",
        role_target=ROLE_ADMIN_POLICE,
        type_notification="renfort",
    )
    _log_action("agent.reinforcement.request", {"request_id": item["id"], "alerte_id": alerte_id})
    return jsonify({"message": "Renfort demandé", "item": item}), 201


@app.route("/agent/interventions", methods=["GET"])
@require_permission("agent:alerts:view", api=True)
def agent_interventions():
    return jsonify({"items": list_agent_interventions(agent_username=_current_user()["username"])})


@app.route("/agent/notifications", methods=["GET"])
@require_permission("agent:notifications:view", api=True)
def agent_notifications():
    user = _current_user()
    unread_only = request.args.get("unread_only", "0") == "1"
    return jsonify(
        {
            "items": list_notifications(
                username=user["username"],
                role=user["role"],
                unread_only=unread_only,
                limit=int(request.args.get("limit", 100)),
            )
        }
    )


@app.route("/agent/notifications/read", methods=["POST"])
@require_permission("agent:notifications:view", api=True)
def agent_notifications_mark_read():
    payload = request.get_json(silent=True) or request.form
    notification_id = payload.get("notification_id")
    if not notification_id:
        return jsonify({"error": "notification_id requis"}), 400
    user = _current_user()
    success = mark_notification_read(int(notification_id), username=user["username"], role=user["role"])
    if not success:
        return jsonify({"error": "Notification introuvable"}), 404
    return jsonify({"message": "Notification marquée comme lue"})


@app.route("/agent/messages", methods=["GET", "POST"])
@require_permission("agent:messages:use", api=True)
def agent_messages():
    user = _current_user()
    if request.method == "GET":
        return jsonify({"items": list_messages(username=user["username"], limit=int(request.args.get("limit", 200)))})

    payload = request.get_json(silent=True) or request.form
    recipient = payload.get("recipient_username")
    message = payload.get("message", "").strip()
    if not recipient or not message:
        return jsonify({"error": "recipient_username et message requis"}), 400

    created = create_message(
        sender_username=user["username"],
        recipient_username=recipient,
        message=message,
        is_urgent=str(payload.get("is_urgent", "0")) in {"1", "true", "True"},
        attachment_path=payload.get("attachment_path"),
    )
    create_notification(
        title="Nouveau message interne",
        message=f"Message de {user['username']}",
        username=recipient,
        type_notification="messagerie",
    )
    return jsonify({"message": "Message envoyé", "item": created}), 201


@app.route("/agent/messages/read", methods=["POST"])
@require_permission("agent:messages:use", api=True)
def agent_messages_read():
    payload = request.get_json(silent=True) or request.form
    message_id = payload.get("message_id")
    if not message_id:
        return jsonify({"error": "message_id requis"}), 400
    success = mark_message_read(int(message_id), username=_current_user()["username"])
    if not success:
        return jsonify({"error": "Message introuvable"}), 404
    return jsonify({"message": "Message marqué comme lu"})


@app.route("/agent/export/activity.csv", methods=["GET"])
@require_permission("agent:passages:view", api=True)
def agent_export_activity():
    user = _current_user()
    interventions = list_agent_interventions(agent_username=user["username"], limit=500)
    signalements = list_signalements(agent_username=user["username"], limit=500)
    rows = []
    for item in interventions:
        rows.append({"type": "intervention", **item})
    for item in signalements:
        rows.append({"type": "signalement", **item})
    _log_action("agent.export.activity", {"rows": len(rows)})
    return csv_response(rows, filename_prefix=f"agent-activity-{user['username']}")


@app.route("/agent/map-data", methods=["GET"])
@require_permission("agent:passages:view", api=True)
def agent_map_data():
    user = _current_user()
    zone = request.args.get("zone") or _agent_zone(user)
    radius_km = _to_float(request.args.get("radius_km"))
    center_lat = _to_float(request.args.get("center_lat"))
    center_lng = _to_float(request.args.get("center_lng"))
    if radius_km and (center_lat is None or center_lng is None):
        latest_position = get_latest_agent_position(user["username"])
        if latest_position:
            center_lat = _to_float(latest_position.get("latitude"))
            center_lng = _to_float(latest_position.get("longitude"))
    return jsonify(
        {
            "cameras": list_cameras(active_only=True),
            "alerts": list_agent_alertes(
                zone=zone,
                statut=request.args.get("statut"),
                radius_km=radius_km,
                center_lat=center_lat,
                center_lng=center_lng,
                limit=200,
            ),
            "zone": zone,
        }
    )


@app.route("/api/suggest/vehicles", methods=["GET"])
def api_suggest_vehicles():
    auth = _require_auth(api=True)
    if auth:
        return auth
    role = _current_user().get("role", "")
    if not _can_suggest_vehicles(role):
        return _forbidden()
    query = (request.args.get("q") or request.args.get("query") or "").strip()
    try:
        limit = min(max(int(request.args.get("limit", 10)), 1), 25)
    except (TypeError, ValueError):
        limit = 10
    if not query:
        return jsonify({"items": []})

    items = list_vehicules(search=query)
    norm_q = _alnum_upper(query)
    if norm_q:
        recovered = _resolve_plate_from_known_vehicles({norm_q})
        if recovered:
            exact = get_vehicle_by_plaque(recovered)
            if exact and not any(item.get("id") == exact.get("id") for item in items):
                items.insert(0, exact)

    ranked = _rank_vehicles_for_query(query, items)
    return jsonify(
        {
            "items": [
                {
                    "id": item.get("id"),
                    "plaque": item.get("plaque"),
                    "marque": item.get("marque"),
                    "modele": item.get("modele"),
                    "couleur": item.get("couleur"),
                    "proprietaire_nom": item.get("proprietaire_nom"),
                    "proprietaire_prenom": item.get("proprietaire_prenom"),
                    "label": _vehicle_suggest_label(item),
                }
                for item in ranked[:limit]
            ]
        }
    )


@app.route("/api/suggest/proprietaires", methods=["GET"])
def api_suggest_proprietaires():
    denial = _check_permission("proprietaires:view")
    if denial:
        return denial
    query = (request.args.get("q") or request.args.get("query") or "").strip()
    try:
        limit = min(max(int(request.args.get("limit", 10)), 1), 25)
    except (TypeError, ValueError):
        limit = 10
    if not query:
        return jsonify({"items": []})

    ranked = _rank_owners_for_query(query, list_proprietaires(search=query))
    return jsonify(
        {
            "items": [
                {
                    "id": item.get("id"),
                    "nom": item.get("nom"),
                    "prenom": item.get("prenom"),
                    "telephone": item.get("telephone"),
                    "vehicules_plaques": item.get("vehicules_plaques"),
                    "label": f"{item.get('prenom') or ''} {item.get('nom') or ''}".strip()
                    + (f" ({item.get('telephone')})" if item.get("telephone") else ""),
                }
                for item in ranked[:limit]
            ]
        }
    )


@app.route("/map", methods=["GET"])
def map_page():
    return render_template("map.html")


@app.route("/api/cameras", methods=["GET"])
def api_cameras():
    active_only = request.args.get("active_only", "1") == "1"
    return jsonify({"items": list_cameras(active_only=active_only)})


@app.route("/api/zones", methods=["GET"])
def api_zones():
    active_only_arg = request.args.get("active_only")
    active_only = None
    if active_only_arg == "1":
        active_only = True
    elif active_only_arg == "0":
        active_only = False
    return jsonify({"items": list_zones(active_only=active_only)})


@app.route("/api/trajectory", methods=["GET"])
def api_trajectory():
    plaque = request.args.get("plaque")
    if not plaque:
        return jsonify({"error": "Paramètre plaque requis"}), 400
    points = []
    for passage in get_passages(plaque=plaque):
        points.append(
            {
                "plaque": passage["plaque"],
                "date_heure": passage["date_heure"],
                "lieu": passage["lieu"],
                "latitude": passage.get("latitude"),
                "longitude": passage.get("longitude"),
            }
        )
    return jsonify({"items": points})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
