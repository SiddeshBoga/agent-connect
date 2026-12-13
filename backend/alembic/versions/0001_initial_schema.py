"""Initial AgentConnect relational schema and pgvector extension."""
from alembic import op
from app.models.entities import Base

revision="0001_initial"
down_revision=None
branch_labels=None
depends_on=None

def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # Create the tables individually so every operation is explicit and visible to Alembic.
    connection = op.get_bind()
    for table in Base.metadata.sorted_tables:
        table.create(bind=connection, checkfirst=False)
    op.execute("CREATE INDEX IF NOT EXISTS ix_posts_embedding_hnsw ON posts USING hnsw (embedding vector_cosine_ops)")

def downgrade():
    connection = op.get_bind()
    for table in reversed(Base.metadata.sorted_tables):
        table.drop(bind=connection, checkfirst=True)
