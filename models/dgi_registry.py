from models.database import db_cursor
from models.document import get_vehicle_compliance
from models.proprietaire import list_proprietaires
from models.vehicule import list_vehicules


def get_dgi_registry_stats() -> dict:
    with db_cursor() as cursor:
        cursor.execute("SELECT COUNT(*) AS total FROM vehicules WHERE deleted_at IS NULL")
        total_vehicules = cursor.fetchone()["total"]

        cursor.execute("SELECT COUNT(*) AS total FROM proprietaires")
        total_proprietaires = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM vehicules
            WHERE deleted_at IS NULL
              AND datetime(created_at) >= datetime('now', '-30 day')
            """
        )
        immatriculations_30j = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM documents d
            INNER JOIN vehicules v ON v.id = d.vehicule_id
            WHERE v.deleted_at IS NULL
              AND d.type_document = 'carte_grise'
              AND d.statut = 'en_ordre'
            """
        )
        cartes_grises_valides = cursor.fetchone()["total"]

        cursor.execute(
            """
            SELECT COUNT(*) AS total
            FROM vehicules v
            LEFT JOIN documents d
              ON d.vehicule_id = v.id
             AND d.type_document = 'carte_grise'
             AND d.statut = 'en_ordre'
            WHERE v.deleted_at IS NULL
              AND d.id IS NULL
            """
        )
        cartes_grises_manquantes = cursor.fetchone()["total"]

    return {
        "total_vehicules": total_vehicules,
        "total_proprietaires": total_proprietaires,
        "immatriculations_30j": immatriculations_30j,
        "cartes_grises_valides": cartes_grises_valides,
        "cartes_grises_manquantes": cartes_grises_manquantes,
        "organisme_principal": "DIRECTION GÉNÉRALE DES IMPÔTS (DGI)",
        "mission": "Centralisation de la base nationale d'immatriculation (véhicules et propriétaires)",
    }


def _carte_grise_status(vehicule_id: int) -> dict:
    compliance = get_vehicle_compliance(vehicule_id)
    carte = next((item for item in compliance.get("items", []) if item.get("type_document") == "carte_grise"), None)
    if not carte:
        return {"en_ordre": False, "label": "Non renseignée"}
    if carte.get("en_ordre"):
        return {"en_ordre": True, "label": "En ordre"}
    if carte.get("never_verified"):
        return {"en_ordre": False, "label": "Non vérifiée"}
    return {"en_ordre": False, "label": "Non conforme"}


def list_dgi_registry_vehicles(search: str | None = None) -> list[dict]:
    items = list_vehicules(search=search)
    results = []
    for vehicle in items:
        owner_name = f"{vehicle.get('proprietaire_prenom') or ''} {vehicle.get('proprietaire_nom') or ''}".strip()
        carte = _carte_grise_status(vehicle["id"])
        results.append(
            {
                "id": vehicle.get("id"),
                "plaque": vehicle.get("plaque"),
                "marque": vehicle.get("marque"),
                "modele": vehicle.get("modele"),
                "couleur": vehicle.get("couleur"),
                "type": vehicle.get("type"),
                "annee_fabrication": vehicle.get("annee_fabrication"),
                "numero_chassis": vehicle.get("numero_chassis"),
                "photo_path": vehicle.get("photo_path"),
                "proprietaire_id": vehicle.get("proprietaire_id"),
                "proprietaire_nom": vehicle.get("proprietaire_nom"),
                "proprietaire_prenom": vehicle.get("proprietaire_prenom"),
                "proprietaire_label": owner_name or None,
                "created_at": vehicle.get("created_at"),
                "updated_at": vehicle.get("updated_at"),
                "carte_grise_en_ordre": carte["en_ordre"],
                "carte_grise_label": carte["label"],
            }
        )
    return results


def get_dgi_vehicle_record(vehicule_id: int) -> dict | None:
    with db_cursor() as cursor:
        cursor.execute(
            """
            SELECT
                v.*,
                p.nom AS proprietaire_nom,
                p.prenom AS proprietaire_prenom,
                p.telephone AS proprietaire_telephone,
                p.email AS proprietaire_email,
                p.adresse AS proprietaire_adresse,
                p.photo_path AS proprietaire_photo_path
            FROM vehicules v
            LEFT JOIN proprietaires p ON p.id = v.proprietaire_id
            WHERE v.id = ?
              AND v.deleted_at IS NULL
            """,
            (vehicule_id,),
        )
        row = cursor.fetchone()
    if not row:
        return None
    vehicle = dict(row)
    compliance = get_vehicle_compliance(vehicule_id)
    carte = _carte_grise_status(vehicule_id)
    return {
        "vehicle": vehicle,
        "proprietaire": {
            "id": vehicle.get("proprietaire_id"),
            "nom": vehicle.get("proprietaire_nom"),
            "prenom": vehicle.get("proprietaire_prenom"),
            "telephone": vehicle.get("proprietaire_telephone"),
            "email": vehicle.get("proprietaire_email"),
            "adresse": vehicle.get("proprietaire_adresse"),
            "photo_path": vehicle.get("proprietaire_photo_path"),
        },
        "carte_grise": carte,
        "statut_administratif": compliance.get("statut_global"),
        "documents": compliance.get("items", []),
    }


def get_dgi_owner_record(owner_id: int) -> dict | None:
    owners = list_proprietaires()
    owner = next((item for item in owners if item.get("id") == owner_id), None)
    if not owner:
        return None
    vehicles = list_dgi_registry_vehicles()
    linked = [item for item in vehicles if item.get("proprietaire_id") == owner_id]
    return {"owner": owner, "vehicules": linked}
