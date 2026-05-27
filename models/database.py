import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = os.getenv("DATABASE_PATH", "gombetrack.db")
DB_FILE = Path(DATABASE_PATH)
if not DB_FILE.is_absolute():
    DB_FILE = BASE_DIR / DB_FILE


def get_connection() -> sqlite3.Connection:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_FILE))
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_cursor(commit: bool = False):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        yield cursor
        if commit:
            conn.commit()
    finally:
        cursor.close()
        conn.close()


def init_db() -> None:
    schema = """
    CREATE TABLE IF NOT EXISTS proprietaires (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT NOT NULL,
        prenom TEXT NOT NULL,
        adresse TEXT,
        telephone TEXT,
        email TEXT,
        photo_path TEXT
    );

    CREATE TABLE IF NOT EXISTS vehicules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        plaque TEXT NOT NULL UNIQUE,
        marque TEXT,
        modele TEXT,
        couleur TEXT,
        type TEXT,
        annee_fabrication INTEGER,
        numero_chassis TEXT,
        photo_path TEXT,
        proprietaire_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        deleted_at TEXT,
        FOREIGN KEY (proprietaire_id) REFERENCES proprietaires(id)
    );

    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vehicule_id INTEGER NOT NULL,
        type_document TEXT NOT NULL,
        date_expiration TEXT NOT NULL,
        statut TEXT NOT NULL,
        FOREIGN KEY (vehicule_id) REFERENCES vehicules(id)
    );

    CREATE TABLE IF NOT EXISTS statut_vehicule (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        vehicule_id INTEGER NOT NULL,
        statut TEXT NOT NULL,
        date_debut TEXT NOT NULL,
        date_fin TEXT,
        note TEXT,
        changed_by TEXT,
        FOREIGN KEY (vehicule_id) REFERENCES vehicules(id)
    );

    CREATE TABLE IF NOT EXISTS passages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        plaque TEXT NOT NULL,
        date_heure TEXT NOT NULL,
        lieu TEXT NOT NULL,
        image_associee TEXT,
        latitude REAL,
        longitude REAL
    );

    CREATE TABLE IF NOT EXISTS alertes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        plaque TEXT NOT NULL,
        type_alerte TEXT NOT NULL,
        date TEXT NOT NULL,
        statut TEXT NOT NULL DEFAULT 'envoyee',
        lieu TEXT,
        traitee_par TEXT,
        image_associee TEXT,
        latitude REAL,
        longitude REAL
    );

    CREATE TABLE IF NOT EXISTS utilisateurs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT NOT NULL,
        prenom TEXT NOT NULL,
        email TEXT UNIQUE,
        role TEXT NOT NULL,
        mot_de_passe_hash TEXT NOT NULL,
        username TEXT NOT NULL UNIQUE,
        is_active INTEGER NOT NULL DEFAULT 1,
        last_login_at TEXT,
        telephone TEXT,
        zone_affectation TEXT,
        push_enabled INTEGER NOT NULL DEFAULT 1,
        photo_url TEXT
    );

    CREATE TABLE IF NOT EXISTS cameras (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        rue TEXT,
        commune TEXT,
        active INTEGER NOT NULL DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS action_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        role TEXT,
        action TEXT NOT NULL,
        details TEXT,
        ip_address TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS interventions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        alerte_id INTEGER NOT NULL,
        agent_username TEXT NOT NULL,
        statut TEXT NOT NULL,
        rapport TEXT,
        commentaire TEXT,
        preuve_path TEXT,
        transmission_superieur INTEGER NOT NULL DEFAULT 0,
        start_at TEXT NOT NULL,
        end_at TEXT,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (alerte_id) REFERENCES alertes(id)
    );

    CREATE TABLE IF NOT EXISTS signalements_terrain (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent_username TEXT NOT NULL,
        plaque TEXT,
        lieu TEXT NOT NULL,
        date_heure TEXT NOT NULL,
        commentaire TEXT,
        photo_path TEXT,
        type_signalement TEXT NOT NULL DEFAULT 'vehicule_suspect',
        statut TEXT NOT NULL DEFAULT 'nouveau',
        latitude REAL,
        longitude REAL
    );

    CREATE TABLE IF NOT EXISTS agent_positions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent_username TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        accuracy_m REAL,
        source TEXT,
        recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS demandes_renfort (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        alerte_id INTEGER,
        agent_username TEXT NOT NULL,
        message TEXT,
        latitude REAL,
        longitude REAL,
        statut TEXT NOT NULL DEFAULT 'ouverte',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        handled_by TEXT,
        handled_at TEXT,
        FOREIGN KEY (alerte_id) REFERENCES alertes(id)
    );

    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        role_target TEXT,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        type_notification TEXT NOT NULL DEFAULT 'systeme',
        is_read INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS messages_internes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_username TEXT NOT NULL,
        recipient_username TEXT NOT NULL,
        message TEXT NOT NULL,
        attachment_path TEXT,
        is_urgent INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        read_at TEXT
    );

    CREATE TABLE IF NOT EXISTS zones_geographiques (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT NOT NULL,
        commune TEXT,
        description TEXT,
        latitude REAL,
        longitude REAL,
        perimetre_geojson TEXT,
        active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS app_settings (
        key TEXT PRIMARY KEY,
        value TEXT,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE INDEX IF NOT EXISTS idx_vehicules_plaque ON vehicules(plaque);
    CREATE INDEX IF NOT EXISTS idx_passages_plaque ON passages(plaque);
    CREATE INDEX IF NOT EXISTS idx_alertes_statut ON alertes(statut);
    CREATE INDEX IF NOT EXISTS idx_action_logs_created_at ON action_logs(created_at);
    CREATE INDEX IF NOT EXISTS idx_interventions_alert ON interventions(alerte_id);
    CREATE INDEX IF NOT EXISTS idx_signalements_agent ON signalements_terrain(agent_username);
    CREATE INDEX IF NOT EXISTS idx_notifications_read ON notifications(is_read);
    CREATE INDEX IF NOT EXISTS idx_messages_recipient ON messages_internes(recipient_username);
    CREATE INDEX IF NOT EXISTS idx_zones_nom ON zones_geographiques(nom);
    CREATE INDEX IF NOT EXISTS idx_agent_positions_agent_time ON agent_positions(agent_username, recorded_at);
    CREATE INDEX IF NOT EXISTS idx_renforts_created_at ON demandes_renfort(created_at);
    """
    with get_connection() as conn:
        conn.executescript(schema)
        conn.commit()

    _run_migrations()
    seed_default_cameras()


def seed_default_cameras() -> None:
    with db_cursor(commit=True) as cursor:
        cursor.execute("SELECT COUNT(*) AS total FROM cameras")
        total = cursor.fetchone()["total"]
        if total > 0:
            return
        default_cameras = [
            ("Cam-RondPointSocimat", -4.3254, 15.3012, "Avenue des Aviateurs", "Gombe"),
            ("Cam-Boulevard30Juin", -4.3218, 15.3070, "Boulevard du 30 Juin", "Gombe"),
            ("Cam-GareCentrale", -4.3191, 15.3133, "Avenue Colonel Ebeya", "Gombe"),
        ]
        cursor.executemany(
            """
            INSERT INTO cameras (nom, latitude, longitude, rue, commune, active)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            default_cameras,
        )


def row_to_dict(row: sqlite3.Row) -> dict:
    return dict(row) if row is not None else {}


def _run_migrations() -> None:
    migrations = [
        ("vehicules", "modele", "TEXT"),
        ("vehicules", "numero_chassis", "TEXT"),
        ("vehicules", "photo_path", "TEXT"),
        ("vehicules", "created_at", "TEXT DEFAULT CURRENT_TIMESTAMP"),
        ("vehicules", "updated_at", "TEXT DEFAULT CURRENT_TIMESTAMP"),
        ("vehicules", "deleted_at", "TEXT"),
        ("statut_vehicule", "note", "TEXT"),
        ("statut_vehicule", "changed_by", "TEXT"),
        ("passages", "latitude", "REAL"),
        ("passages", "longitude", "REAL"),
        ("alertes", "image_associee", "TEXT"),
        ("alertes", "latitude", "REAL"),
        ("alertes", "longitude", "REAL"),
        ("utilisateurs", "email", "TEXT"),
        ("utilisateurs", "is_active", "INTEGER NOT NULL DEFAULT 1"),
        ("utilisateurs", "last_login_at", "TEXT"),
        ("utilisateurs", "telephone", "TEXT"),
        ("utilisateurs", "zone_affectation", "TEXT"),
        ("utilisateurs", "push_enabled", "INTEGER NOT NULL DEFAULT 1"),
        ("utilisateurs", "photo_url", "TEXT"),
        ("cameras", "active", "INTEGER NOT NULL DEFAULT 1"),
        ("proprietaires", "photo_path", "TEXT"),
        ("signalements_terrain", "latitude", "REAL"),
        ("signalements_terrain", "longitude", "REAL"),
        ("documents", "verifie_par", "TEXT"),
        ("documents", "verifie_at", "TEXT"),
        ("documents", "validation_organisme", "TEXT DEFAULT 'en_attente'"),
        ("documents", "validateur_organisme", "TEXT"),
        ("documents", "commentaire_organisme", "TEXT"),
    ]
    with db_cursor(commit=True) as cursor:
        for table_name, column_name, column_def in migrations:
            cursor.execute(f"PRAGMA table_info({table_name})")
            columns = {row["name"] for row in cursor.fetchall()}
            if column_name in columns:
                continue
            cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")
        cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS agent_positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_username TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                accuracy_m REAL,
                source TEXT,
                recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS demandes_renfort (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alerte_id INTEGER,
                agent_username TEXT NOT NULL,
                message TEXT,
                latitude REAL,
                longitude REAL,
                statut TEXT NOT NULL DEFAULT 'ouverte',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                handled_by TEXT,
                handled_at TEXT,
                FOREIGN KEY (alerte_id) REFERENCES alertes(id)
            );
            CREATE INDEX IF NOT EXISTS idx_agent_positions_agent_time ON agent_positions(agent_username, recorded_at);
            CREATE INDEX IF NOT EXISTS idx_renforts_created_at ON demandes_renfort(created_at);
            """
        )
