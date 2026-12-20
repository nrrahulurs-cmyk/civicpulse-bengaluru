import sqlite3
from contextlib import contextmanager
from pathlib import Path

import bcrypt

DB_PATH = Path(__file__).resolve().parent.parent / "grievance.db"

DEPARTMENTS = [
    (1, "Municipal Administration (All Departments)"),
    (2, "Water Supply & Drainage"),
    (3, "Roads & Public Works"),
    (4, "Waste Management"),
    (5, "Electricity & Street Lights"),
    (6, "Public Health & Safety"),
    (7, "General Municipal Services"),
]

CATEGORY_DEPARTMENT_MAP = {
    "water": 2,
    "sanitation_drainage": 2,
    "roads": 3,
    "waste_management": 4,
    "electricity": 5,
    "street_lights": 5,
    "public_safety": 6,
    "public_health": 6,
    "other": 7,
}

SEED_OFFICERS: list[tuple[str, str, str, int, int]] = []

SEED_CITIZENS: list[tuple[str, str, str, str]] = []


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def get_department_id(category: str) -> int:
    """Resolve an AI/grievance category key to a municipal department ID."""
    return CATEGORY_DEPARTMENT_MAP.get(str(category or "").strip().lower(), 7)


def get_db_connection() -> sqlite3.Connection:
    """Open a SQLite connection configured with row dicts and foreign keys."""
    connection = sqlite3.connect(DB_PATH, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def db_session():
    """Provide a transactional database connection that closes automatically."""
    connection = get_db_connection()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db(seed_demo: bool | None = None) -> None:
    """Create schema tables and optionally seed dev/demo accounts."""
    from app.core.config import get_settings

    if seed_demo is None:
        cfg = get_settings()
        seed_demo = cfg.seed_demo_data and cfg.app_env == "development"

    if seed_demo:
        raise RuntimeError(
            "Hardcoded SQLite demo credentials have been removed. "
            "Use SQLAlchemy migrations and OIDC/bootstrap provisioning."
        )

    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS citizens (
                citizen_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS departments (
                department_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS officers (
                officer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                department_id INTEGER NOT NULL,
                is_admin INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (department_id) REFERENCES departments(department_id)
            );

            CREATE TABLE IF NOT EXISTS grievances (
                grievance_id INTEGER PRIMARY KEY AUTOINCREMENT,
                citizen_id INTEGER NOT NULL,
                department_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                ai_category TEXT NOT NULL,
                location TEXT NOT NULL,
                description TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'Medium',
                priority_reason TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Submitted',
                image_path TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (citizen_id) REFERENCES citizens(citizen_id),
                FOREIGN KEY (department_id) REFERENCES departments(department_id)
            );

            CREATE TABLE IF NOT EXISTS notifications (
                notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
                citizen_id INTEGER NOT NULL,
                grievance_id INTEGER,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (citizen_id) REFERENCES citizens(citizen_id),
                FOREIGN KEY (grievance_id) REFERENCES grievances(grievance_id)
            );
            """
        )

        conn.executemany(
            "INSERT OR IGNORE INTO departments (department_id, name) VALUES (?, ?)",
            DEPARTMENTS,
        )

        if not seed_demo:
            return

        for name, email, password, dept_id, is_admin in SEED_OFFICERS:
            existing = conn.execute(
                "SELECT officer_id FROM officers WHERE email = ?", (email,)
            ).fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO officers (name, email, password_hash, department_id, is_admin)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (name, email, _hash_password(password), dept_id, is_admin),
                )

        for name, email, phone, password in SEED_CITIZENS:
            existing = conn.execute(
                "SELECT citizen_id FROM citizens WHERE email = ?", (email,)
            ).fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO citizens (name, email, phone, password_hash)
                    VALUES (?, ?, ?, ?)
                    """,
                    (name, email, phone, _hash_password(password)),
                )


def seed_demo_grievances() -> None:
    """Populate initial demo grievances and notifications once on an empty database."""
    with db_session() as conn:
        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM grievances").fetchone()
        if count_row and count_row["cnt"] > 0:
            return

        citizen = conn.execute(
            "SELECT citizen_id FROM citizens WHERE email = ?",
            ("citizen@smartgrievance.gov",),
        ).fetchone()
        if not citizen:
            return

        citizen_id = citizen["citizen_id"]
        demo_items = [
            (
                2,
                "Burst water pipe near school gate",
                "Water Supply",
                "Water Supply",
                "Indiranagar 12th Main, Bengaluru",
                "A burst water pipe is flooding the road outside the primary school.",
                "High",
                "Potential safety risk or significant public disruption.",
                "In Progress",
                "2026-12-08T09:15:00+00:00",
                "Grievance #1 Status Updated",
                "Your grievance 'Burst water pipe near school gate' status has been updated to In Progress.",
                0,
            ),
            (
                3,
                "Large pothole near bus stop",
                "Roads & Potholes",
                "Roads & Potholes",
                "MG Road, Bengaluru",
                "A deep pothole near the bus stop is causing traffic congestion.",
                "High",
                "Potential safety risk or significant public disruption.",
                "Submitted",
                "2026-12-09T11:30:00+00:00",
                "Grievance #2 Submitted",
                "Your grievance 'Large pothole near bus stop' under Roads & Potholes has been received with High priority.",
                0,
            ),
            (
                5,
                "Streetlight flickering in park lane",
                "Street Lights",
                "Street Lights",
                "Jayanagar 4th Block, Bengaluru",
                "One streetlight along the park footpath is flickering occasionally.",
                "Low",
                "Appears to be a minor issue with limited impact.",
                "Resolved",
                "2026-12-06T18:45:00+00:00",
                "Grievance #3 Status Updated",
                "Your grievance 'Streetlight flickering in park lane' status has been updated to Resolved.",
                1,
            ),
        ]

        for (
            dept_id,
            title,
            category,
            ai_category,
            location,
            description,
            priority,
            priority_reason,
            status,
            created_at,
            notif_title,
            notif_message,
            is_read,
        ) in demo_items:
            cursor = conn.execute(
                """
                INSERT INTO grievances (
                    citizen_id,
                    department_id,
                    title,
                    category,
                    ai_category,
                    location,
                    description,
                    priority,
                    priority_reason,
                    status,
                    image_path,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                """,
                (
                    citizen_id,
                    dept_id,
                    title,
                    category,
                    ai_category,
                    location,
                    description,
                    priority,
                    priority_reason,
                    status,
                    created_at,
                    created_at,
                ),
            )
            grievance_id = cursor.lastrowid
            conn.execute(
                """
                INSERT INTO notifications (
                    citizen_id,
                    grievance_id,
                    title,
                    message,
                    is_read,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    citizen_id,
                    grievance_id,
                    notif_title,
                    notif_message,
                    is_read,
                    created_at,
                ),
            )
