"""PostgreSQL spatial/vector indexes, NOBYPASSRLS app role, and Row-Level Security policies."""

from collections.abc import Sequence

from alembic import op
from app.db.rls import ALL_RLS_TABLES, build_rls_statements

revision: str = "0002_pg_extensions_rls_policies"
down_revision: str | Sequence[str] | None = "0001_initial_civicpulse_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_wards_geom_gist ON wards USING GIST (geom)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_grievances_location_geom_gist "
        "ON grievances USING GIST (location_geom)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_assets_location_geom_gist "
        "ON assets USING GIST (location_geom)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_grievances_embedding_hnsw "
        "ON grievances USING hnsw (embedding vector_cosine_ops)"
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'civicpulse_app') THEN
                CREATE ROLE civicpulse_app NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOLOGIN;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO civicpulse_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO civicpulse_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO civicpulse_app")
    op.execute("GRANT civicpulse_app TO CURRENT_USER")

    for stmt in build_rls_statements():
        op.execute(stmt)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    for table in ALL_RLS_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_isolation_policy ON {table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_org_isolation_policy ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.execute("DROP INDEX IF EXISTS ix_grievances_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS ix_assets_location_geom_gist")
    op.execute("DROP INDEX IF EXISTS ix_grievances_location_geom_gist")
    op.execute("DROP INDEX IF EXISTS ix_wards_geom_gist")
