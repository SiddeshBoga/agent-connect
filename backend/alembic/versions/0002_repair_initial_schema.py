"""Ensure the initial tables exist for databases already stamped at 0001."""
from alembic import op
from app.models.entities import Base

revision = "0002_repair_schema"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    # The original starter migration could be stamped without creating its tables.
    # Create any missing tables in dependency order while preserving existing rows.
    connection = op.get_bind()
    for table in Base.metadata.sorted_tables:
        table.create(bind=connection, checkfirst=True)
    op.execute("CREATE INDEX IF NOT EXISTS ix_posts_embedding_hnsw ON posts USING hnsw (embedding vector_cosine_ops)")

def downgrade():
    # This repair migration is intentionally non-destructive; schema teardown belongs
    # to downgrading the initial schema revision, not this forward repair.
    pass
