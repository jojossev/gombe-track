from datetime import datetime, timedelta

from models.database import db_cursor

DOCUMENT_CATALOG = [
    {
        "key": "carte_grise",
        "label": "Carte grise",
        "organisme": "DGI (MINISTÈRE FINANCES) — ORGANISME PRINCIPAL D'IMMATRICULATION",
        "api_verification": "Non fiable actuellement",
        "manual_only": True,
        "contact": "DIRECTION GÉNÉRALE DES IMPÔTS – KINSHASA",
        "delai_validite": "Valide à vie (sauf changement de propriétaire)",
        "validity_days": None,
        "alerte_period_days": None,
        "alerte_si": "Pas d'alerte",
        "action_gombetrack": "Cocher une fois",
    },
    {
        "key": "permis_conduire",
        "label": "Permis de conduire",
        "organisme": "CONADEP (MINISTÈRE TRANSPORTS)",
        "api_verification": "Oui via site web conadep.cd",
        "manual_only": True,
        "contact": "WWW.CONADEP.CD / +243 902 888 888",
        "delai_validite": "5 à 10 ans selon catégorie",
        "validity_days": 365 * 5,
        "alerte_period_days": 365 * 5,
        "alerte_si": "Alerte tous les 5 ans",
        "action_gombetrack": "Cocher, à revérifier périodiquement",
    },
    {
        "key": "vignette",
        "label": "Vignette",
        "organisme": "DGRK / BANQUES",
        "api_verification": "Non fiable (retards fréquents)",
        "manual_only": True,
        "contact": "DIRECTION GÉNÉRALE DES RECETTES DE KINSHASA",
        "delai_validite": "1 an (renouvellement annuel)",
        "validity_days": 365,
        "alerte_period_days": 365,
        "alerte_si": "Alerte tous les 12 mois",
        "action_gombetrack": "Cocher chaque année",
    },
    {
        "key": "assurance",
        "label": "Assurance",
        "organisme": "COMPAGNIES PRIVÉES (ARCA)",
        "api_verification": "Non (sauf API à développer avec ARCA)",
        "manual_only": True,
        "contact": "AUTORITÉ DE RÉGULATION ET DE CONTRÔLE DES ASSURANCES",
        "delai_validite": "1 an (renouvellement annuel)",
        "validity_days": 365,
        "alerte_period_days": 365,
        "alerte_si": "Alerte tous les 12 mois",
        "action_gombetrack": "Cocher chaque année",
    },
    {
        "key": "controle_technique",
        "label": "Contrôle technique",
        "organisme": "CENTRES AGRÉÉS (MINISTÈRE TRANSPORTS)",
        "api_verification": "Non (souvent achat de document)",
        "manual_only": True,
        "contact": "MINISTÈRE DES TRANSPORTS",
        "delai_validite": "2 ans (renouvellement biennal)",
        "validity_days": 365 * 2,
        "alerte_period_days": 365 * 2,
        "alerte_si": "Alerte tous les 24 mois",
        "action_gombetrack": "Cocher tous les 2 ans",
    },
]

DOCUMENT_TYPES = [
    {"key": item["key"], "label": item["label"], "organisme": item["organisme"]}
    for item in DOCUMENT_CATALOG
]

DOCUMENT_TYPE_KEYS = [item["key"] for item in DOCUMENT_CATALOG]

VALIDATION_ORGANISME_STATUSES = {"en_attente", "approuve", "rejete"}

ROLE_DOCUMENT_MAP = {
    "organisme_dgi": "carte_grise",
    "organisme_conadep": "permis_conduire",
    "organisme_dgrk": "vignette",
    "organisme_arca": "assurance",
    "organisme_ct": "controle_technique",
}


def display_organisme(value: str | None) -> str:
    return (value or "").strip().upper()


def get_document_type_for_role(role: str) -> str | None:
    return ROLE_DOCUMENT_MAP.get((role or "").strip().lower())


def get_organisme_info_for_role(role: str) -> dict | None:
    doc_type = get_document_type_for_role(role)
    if not doc_type:
        return None
    meta = _catalog_by_key().get(doc_type)
    if not meta:
        return None
    info = {
        "type_document": doc_type,
        "label": meta["label"],
        "organisme": display_organisme(meta["organisme"]),
        "api_verification": meta["api_verification"],
        "contact": display_organisme(meta.get("contact")),
        "delai_validite": meta.get("delai_validite"),
        "action_gombetrack": meta.get("action_gombetrack"),
        "alerte_si": meta.get("alerte_si"),
    }
    if (role or "").strip().lower() == "organisme_dgi":
        info["is_organisme_principal"] = True
        info["role_description"] = (
            "Organisme principal — gestion du système d'immatriculation et "
            "centralisation de la base nationale véhicules / propriétaires"
        )
    return info


def get_document_catalog() -> list[dict]:
    items = []
    for item in DOCUMENT_CATALOG:
        row = dict(item)
        row["organisme"] = display_organisme(row.get("organisme"))
        row["contact"] = display_organisme(row.get("contact"))
        items.append(row)
    return items


def _parse_date(value: str | None):
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00").split("+")[0])
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw[:19], fmt)
        except ValueError:
            continue
    return None


def compute_expiration_date(type_document: str, en_ordre: bool, verified_at: datetime | None = None) -> str:
    meta = _catalog_by_key().get(type_document, {})
    now = datetime.utcnow()
    if not en_ordre:
        return (now - timedelta(days=1)).strftime("%Y-%m-%d")
    validity_days = meta.get("validity_days")
    if validity_days is None:
        return "2099-12-31"
    base = verified_at or now
    return (base + timedelta(days=int(validity_days))).strftime("%Y-%m-%d")


def _document_effective_status(row: dict | None, meta: dict) -> dict:
    if row is None or row.get("statut") != "en_ordre":
        return {
            "en_ordre": False,
            "expired": False,
            "never_verified": row is None,
            "jours_restants": None,
            "needs_reverification": False,
        }

    validity_days = meta.get("validity_days")
    expiration_raw = row.get("date_expiration")
    verified_at = _parse_date(row.get("verifie_at"))
    if validity_days is not None and verified_at and not expiration_raw:
        expiration_raw = compute_expiration_date(meta["key"], True, verified_at)

    expiration = _parse_date(expiration_raw)
    today = datetime.utcnow().date()
    if validity_days is None:
        return {
            "en_ordre": True,
            "expired": False,
            "never_verified": False,
            "jours_restants": None,
            "needs_reverification": False,
        }

    if not expiration:
        return {
            "en_ordre": False,
            "expired": False,
            "never_verified": verified_at is None,
            "jours_restants": None,
            "needs_reverification": True,
        }

    days_left = (expiration.date() - today).days
    expired = days_left < 0
    return {
        "en_ordre": not expired,
        "expired": expired,
        "never_verified": False,
        "jours_restants": days_left,
        "needs_reverification": expired,
    }


def _default_expiration(type_document: str, en_ordre: bool, verified_at: datetime | None = None) -> str:
    return compute_expiration_date(type_document, en_ordre, verified_at)


def _catalog_by_key() -> dict[str, dict]:
    return {item["key"]: item for item in DOCUMENT_CATALOG}


def get_vehicle_compliance(vehicule_id: int) -> dict:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT
                type_document,
                statut,
                date_expiration,
                verifie_par,
                verifie_at,
                validation_organisme,
                validateur_organisme,
                commentaire_organisme
            FROM documents
            WHERE vehicule_id = ?
            """,
            (vehicule_id,),
        )
        rows = {row["type_document"]: dict(row) for row in cursor.fetchall()}

    catalog = _catalog_by_key()
    items = []
    non_conformes = 0
    for doc_type in DOCUMENT_TYPES:
        key = doc_type["key"]
        meta = catalog[key]
        row = rows.get(key)
        effective = _document_effective_status(row, meta)
        en_ordre = effective["en_ordre"]
        if not en_ordre:
            non_conformes += 1
        items.append(
            {
                "type_document": key,
                "label": doc_type["label"],
                "organisme": display_organisme(meta["organisme"]),
                "api_verification": meta["api_verification"],
                "manual_only": meta["manual_only"],
                "contact": meta.get("contact"),
                "delai_validite": meta.get("delai_validite"),
                "action_gombetrack": meta.get("action_gombetrack"),
                "alerte_si": meta.get("alerte_si"),
                "validity_days": meta.get("validity_days"),
                "en_ordre": en_ordre,
                "expired": effective["expired"],
                "needs_reverification": effective["needs_reverification"],
                "never_verified": effective["never_verified"],
                "jours_restants": effective["jours_restants"],
                "verifie_par": row.get("verifie_par") if row else None,
                "verifie_at": row.get("verifie_at") if row else None,
                "derniere_verification": row.get("verifie_at") if row else None,
                "validation_organisme": row.get("validation_organisme") if row else "en_attente",
                "validateur_organisme": row.get("validateur_organisme") if row else None,
                "commentaire_organisme": row.get("commentaire_organisme") if row else None,
                "date_expiration": row.get("date_expiration") if row else None,
            }
        )

    global_ok = non_conformes == 0
    return {
        "vehicule_id": vehicule_id,
        "catalog": get_document_catalog(),
        "items": items,
        "non_conformes_count": non_conformes,
        "statut_global": "EN ORDRE" if global_ok else "PAS EN ORDRE",
        "statut_global_ok": global_ok,
    }


def _normalize_item_payload(raw_value) -> dict:
    if isinstance(raw_value, dict):
        return {
            "en_ordre": bool(raw_value.get("en_ordre")),
            "verifie_par": (raw_value.get("verifie_par") or "").strip() or None,
        }
    return {"en_ordre": bool(raw_value), "verifie_par": None}


def update_vehicle_compliance(vehicule_id: int, compliance: dict) -> dict:
    now = datetime.utcnow().isoformat(timespec="seconds")
    with db_cursor(commit=True) as cursor:
        for key in DOCUMENT_TYPE_KEYS:
            if key not in compliance:
                continue
            payload = _normalize_item_payload(compliance[key])
            en_ordre = payload["en_ordre"]
            statut = "en_ordre" if en_ordre else "non_conforme"
            verified_at = datetime.utcnow() if en_ordre else None
            date_expiration = _default_expiration(key, en_ordre, verified_at)
            verifie_par = payload["verifie_par"]
            verifie_at = now if en_ordre else None
            cursor.execute(
                """
                SELECT id
                FROM documents
                WHERE vehicule_id = ?
                  AND type_document = ?
                LIMIT 1
                """,
                (vehicule_id, key),
            )
            existing = cursor.fetchone()
            if existing:
                cursor.execute(
                    """
                    UPDATE documents
                    SET statut = ?,
                        date_expiration = ?,
                        verifie_par = ?,
                        verifie_at = ?
                    WHERE id = ?
                    """,
                    (statut, date_expiration, verifie_par, verifie_at, existing["id"]),
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO documents (
                        vehicule_id,
                        type_document,
                        date_expiration,
                        statut,
                        verifie_par,
                        verifie_at,
                        validation_organisme
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 'en_attente')
                    """,
                    (vehicule_id, key, date_expiration, statut, verifie_par, verifie_at),
                )
    return get_vehicle_compliance(vehicule_id)


def update_single_organ_document(
    vehicule_id: int,
    type_document: str,
    en_ordre: bool,
    verifie_par: str | None,
    validateur_username: str,
) -> dict:
    if type_document not in DOCUMENT_TYPE_KEYS:
        raise ValueError("Type de document invalide")
    now = datetime.utcnow().isoformat(timespec="seconds")
    verified_at = datetime.utcnow() if en_ordre else None
    statut = "en_ordre" if en_ordre else "non_conforme"
    date_expiration = _default_expiration(type_document, en_ordre, verified_at)
    verifier = (verifie_par or "").strip() or validateur_username
    validation_organisme = "approuve" if en_ordre else "rejete"
    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id
            FROM documents
            WHERE vehicule_id = ?
              AND type_document = ?
            LIMIT 1
            """,
            (vehicule_id, type_document),
        )
        existing = cursor.fetchone()
        if existing:
            cursor.execute(
                """
                UPDATE documents
                SET statut = ?,
                    date_expiration = ?,
                    verifie_par = ?,
                    verifie_at = ?,
                    validation_organisme = ?,
                    validateur_organisme = ?
                WHERE id = ?
                """,
                (
                    statut,
                    date_expiration,
                    verifier,
                    now,
                    validation_organisme,
                    validateur_username,
                    existing["id"],
                ),
            )
        else:
            cursor.execute(
                """
                INSERT INTO documents (
                    vehicule_id,
                    type_document,
                    date_expiration,
                    statut,
                    verifie_par,
                    verifie_at,
                    validation_organisme,
                    validateur_organisme
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vehicule_id,
                    type_document,
                    date_expiration,
                    statut,
                    verifier,
                    now,
                    validation_organisme,
                    validateur_username,
                ),
            )
    return get_vehicle_compliance(vehicule_id)


def get_organ_document_report(vehicule_id: int, type_document: str) -> dict | None:
    report = get_compliance_report(vehicule_id)
    if not report:
        return None
    item = next((entry for entry in report["items"] if entry["type_document"] == type_document), None)
    if not item:
        return None
    meta = _catalog_by_key().get(type_document, {})
    return {
        "vehicle": report["vehicle"],
        "document": item,
        "organisme": display_organisme(meta.get("organisme")),
        "statut_global": report["statut_global"],
        "statut_global_ok": report["statut_global_ok"],
        "non_conformes_count": report["non_conformes_count"],
    }


def update_organ_validation(
    vehicule_id: int,
    type_document: str,
    validation_organisme: str,
    validateur_organisme: str,
    commentaire_organisme: str | None = None,
) -> dict:
    if type_document not in DOCUMENT_TYPE_KEYS:
        raise ValueError("Type de document invalide")
    if validation_organisme not in VALIDATION_ORGANISME_STATUSES:
        raise ValueError("Statut de validation invalide")

    with db_cursor(commit=True) as cursor:
        cursor.execute(
            """
            SELECT id
            FROM documents
            WHERE vehicule_id = ?
              AND type_document = ?
            LIMIT 1
            """,
            (vehicule_id, type_document),
        )
        existing = cursor.fetchone()
        if not existing:
            cursor.execute(
                """
                INSERT INTO documents (
                    vehicule_id,
                    type_document,
                    date_expiration,
                    statut,
                    validation_organisme,
                    validateur_organisme,
                    commentaire_organisme
                )
                VALUES (?, ?, ?, 'non_conforme', ?, ?, ?)
                """,
                (
                    vehicule_id,
                    type_document,
                    _default_expiration(type_document, False),
                    validation_organisme,
                    validateur_organisme,
                    commentaire_organisme,
                ),
            )
        else:
            cursor.execute(
                """
                UPDATE documents
                SET validation_organisme = ?,
                    validateur_organisme = ?,
                    commentaire_organisme = ?
                WHERE id = ?
                """,
                (validation_organisme, validateur_organisme, commentaire_organisme, existing["id"]),
            )
    return get_vehicle_compliance(vehicule_id)


def get_compliance_report(vehicule_id: int) -> dict | None:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT id, plaque, marque, modele
            FROM vehicules
            WHERE id = ?
              AND deleted_at IS NULL
            LIMIT 1
            """,
            (vehicule_id,),
        )
        vehicle = cursor.fetchone()
    if not vehicle:
        return None
    compliance = get_vehicle_compliance(vehicule_id)
    return {
        "vehicle": dict(vehicle),
        **compliance,
    }


def get_compliance_by_plaque(plaque: str) -> dict | None:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT id
            FROM vehicules
            WHERE UPPER(plaque) = UPPER(?)
              AND deleted_at IS NULL
            LIMIT 1
            """,
            (plaque,),
        )
        row = cursor.fetchone()
    if not row:
        return None
    return get_compliance_report(row["id"])


def get_admin_non_compliance_details(vehicule_id: int) -> tuple[bool, list[str]]:
    compliance = get_vehicle_compliance(vehicule_id)
    missing = []
    for item in compliance["items"]:
        if item["en_ordre"]:
            continue
        if item.get("expired"):
            missing.append(f"{item['label']} (expiré)")
        elif item.get("never_verified"):
            missing.append(f"{item['label']} (non vérifié)")
        else:
            missing.append(item["label"])
    return compliance["statut_global_ok"], missing
