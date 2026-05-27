# GombeTrack

Application web de traçabilité et de contrôle administratif des véhicules à Kinshasa (RDC), avec lecture automatique de plaques (ANPR), gestion des alertes et espaces dédiés par rôle.

## Fonctionnalités principales

### Sécurité & accès
- Connexion obligatoire pour toute action ou consultation des données
- RBAC granulaire (admin, agent, organismes)
- Navigation adaptée au profil connecté

### ANPR & passages
- Upload d'image avec détection OCR (OpenCV + Tesseract)
- Enregistrement des passages avec géolocalisation
- Recherche intelligente (autocomplétion, debounce, correspondance floue)
- Carte interactive (caméras, zones, trajectoires véhicules)

### Alertes
- Alertes automatiques (volé, interdit, sous enquête, non-conformité administrative)
- Centre d'alertes avec filtres et traitement

### Administration
- Tableau de bord KPI (passages, alertes, documents expirés, OCR)
- Gestion véhicules, propriétaires, caméras, zones
- Consultation du statut administratif RDC (5 documents)
- Gestion utilisateurs, logo, journal d'actions
- Exports CSV

### Espace agent
- Alertes terrain, passages, signalements
- Notifications, messagerie interne, partage de position

### Organismes (validation documentaire RDC)
Chaque organisme valide **son** document depuis son espace :

| Organisme | Document |
|-----------|----------|
| **DGI** | Carte grise (+ registre national d'immatriculation) |
| **CONADEP** | Permis de conduire |
| **DGRK** | Vignette |
| **ARCA** | Assurance |
| **CT** | Contrôle technique |

La **DGI** dispose en plus du **registre national** : centralisation véhicules / propriétaires, statistiques et immatriculation.

## Prérequis

- Python 3.10+
- [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) installé sur la machine
- Windows : binaire UB Mannheim recommandé

## Installation

```powershell
# 1. Cloner le dépôt
git clone https://github.com/jojossev/gombe-track.git
cd gombe-track

# 2. Environnement virtuel
python -m venv venv
.\venv\Scripts\Activate.ps1

# 3. Dépendances
pip install -r requirements.txt

# 4. Configuration
copy .env.example .env
# Éditer .env si besoin (SECRET_KEY, TESSERACT_CMD, etc.)

# 5. Lancer
python app.py
```

L'application démarre sur `http://127.0.0.1:5000`.

## Comptes de démonstration

| Utilisateur | Mot de passe | Rôle |
|-------------|--------------|------|
| `admin` | `admin1234` | Super administrateur |
| `dgi` | `dgi1234` | Organisme DGI |
| `conadep` | `conadep1234` | Organisme CONADEP |
| `dgrk` | `dgrk1234` | Organisme DGRK |
| `arca` | `arca1234` | Organisme ARCA |
| `ct` | `ct1234` | Organisme CT |

> Changez ces mots de passe en production.

## Structure du projet

```
gombe-track/
├── app.py                 # Application Flask (routes, permissions)
├── models/                # Accès données (SQLite), métier
├── processing/            # Pipeline OCR / détection plaque
├── templates/             # Pages HTML (admin, agent, organisme…)
├── static/
│   ├── css/style.css
│   ├── js/search.js       # Recherche intelligente
│   └── uploads/           # Images uploadées
├── utils/                 # Helpers, sécurité, exports
├── requirements.txt
└── .env.example
```

## Variables d'environnement

| Variable | Description | Défaut |
|----------|-------------|--------|
| `SECRET_KEY` | Clé de session Flask | `change-this-secret` |
| `DATABASE_PATH` | Fichier SQLite | `gombetrack.db` |
| `UPLOAD_FOLDER` | Dossier des uploads | `static/uploads` |
| `TESSERACT_CMD` | Chemin vers `tesseract.exe` (Windows) | auto |

## API principales (authentification requise)

- `POST /upload` — analyse plaque + enregistrement passage
- `GET /search?plaque=` — recherche véhicule
- `GET /passages` — historique des passages
- `GET /alerts` — liste des alertes
- `GET /admin/*` — administration
- `GET /agent/*` — opérations terrain
- `GET /organisme/*` — validation documentaire
- `GET /api/suggest/vehicles?q=` — autocomplétion véhicules

## Notes techniques

- Base **SQLite** initialisée automatiquement au premier lancement (`init_db()`).
- Le fichier `psycopg2-binary` est listé pour une migration PostgreSQL future.
- Mode clair / nuit disponible dans l'interface.

## Licence

Projet prototype — usage interne / démonstration.
