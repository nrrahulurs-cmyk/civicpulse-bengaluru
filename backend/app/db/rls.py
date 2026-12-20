"""PostgreSQL Row-Level Security (RLS) policy builders and cross-org isolation guards."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Select, text
from sqlalchemy.orm import Session

CITIZEN_AND_ORG_SCOPED_TABLES = ("grievances", "appeals")
ORG_ONLY_SCOPED_TABLES = (
    "attachments",
    "assignments",
    "work_orders",
    "assets",
    "ai_evaluations",
)
ALL_RLS_TABLES = CITIZEN_AND_ORG_SCOPED_TABLES + ORG_ONLY_SCOPED_TABLES
# Protected by migration 0015. The tables above are protected by 0002, which runs before this one exists.
HISTORY_RLS_TABLES = ("grievance_status_history",)


def build_rls_statements(
    citizen_and_org: tuple[str, ...] = CITIZEN_AND_ORG_SCOPED_TABLES,
    org_only: tuple[str, ...] = ORG_ONLY_SCOPED_TABLES,
) -> list[str]:
    """Return PostgreSQL DDL statements enabling strict cross-organization RLS isolation."""
    statements: list[str] = []

    for table in citizen_and_org:
        statements.extend(
            [
                f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
                f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY",
                f"DROP POLICY IF EXISTS {table}_isolation_policy ON {table}",
                f"""
                CREATE POLICY {table}_isolation_policy ON {table}
                USING (
                    current_setting('app.current_role', true) IN ('gba_admin', 'auditor', 'system_migration')
                    OR (
                        current_setting('app.current_role', true) = 'citizen'
                        AND citizen_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
                    )
                    OR (
                        current_setting('app.current_role', true) NOT IN ('', 'citizen')
                        AND org_id = NULLIF(current_setting('app.current_org_id', true), '')::integer
                    )
                )
                WITH CHECK (
                    current_setting('app.current_role', true) IN ('gba_admin', 'system_migration')
                    OR (
                        current_setting('app.current_role', true) = 'citizen'
                        AND citizen_id = NULLIF(current_setting('app.current_user_id', true), '')::integer
                    )
                    OR (
                        current_setting('app.current_role', true) NOT IN ('', 'citizen', 'auditor')
                        AND org_id = NULLIF(current_setting('app.current_org_id', true), '')::integer
                    )
                )
                """.strip(),
            ]
        )

    for table in org_only:
        statements.extend(
            [
                f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
                f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY",
                f"DROP POLICY IF EXISTS {table}_org_isolation_policy ON {table}",
                f"""
                CREATE POLICY {table}_org_isolation_policy ON {table}
                USING (
                    current_setting('app.current_role', true) IN ('gba_admin', 'auditor', 'system_migration')
                    OR (
                        current_setting('app.current_role', true) NOT IN ('', 'citizen')
                        AND org_id = NULLIF(current_setting('app.current_org_id', true), '')::integer
                    )
                )
                WITH CHECK (
                    current_setting('app.current_role', true) IN ('gba_admin', 'system_migration')
                    OR (
                        current_setting('app.current_role', true) NOT IN ('', 'citizen', 'auditor')
                        AND org_id = NULLIF(current_setting('app.current_org_id', true), '')::integer
                    )
                )
                """.strip(),
            ]
        )

    return statements


def apply_rls_context(
    session: Session,
    *,
    role: str,
    user_id: int | None = None,
    org_id: int | None = None,
) -> None:
    """Bind tenant/role context to PostgreSQL transaction and ORM session metadata."""
    session.info["rls_context"] = {
        "role": role,
        "user_id": user_id,
        "org_id": org_id,
    }
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
        session.execute(text("SELECT set_config('app.current_role', :role, true)"), {"role": role})
        session.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": "" if user_id is None else str(user_id)},
        )
        session.execute(
            text("SELECT set_config('app.current_org_id', :oid, true)"),
            {"oid": "" if org_id is None else str(org_id)},
        )


def scope_query_by_context(stmt: Select[Any], model: Any, session: Session) -> Select[Any]:
    """Enforce identical cross-organization & citizen scoping in application queries."""
    ctx = session.info.get("rls_context") or {}
    role = ctx.get("role", "")
    user_id = ctx.get("user_id")
    org_id = ctx.get("org_id")

    if role in ("gba_admin", "auditor", "system_migration"):
        return stmt
    if role == "citizen" and hasattr(model, "citizen_id"):
        if user_id is None:
            return stmt.where(text("1 = 0"))
        return stmt.where(model.citizen_id == user_id)
    if role and role != "citizen" and hasattr(model, "org_id"):
        if org_id is None:
            return stmt.where(text("1 = 0"))
        return stmt.where(model.org_id == org_id)
    return stmt.where(text("1 = 0"))
