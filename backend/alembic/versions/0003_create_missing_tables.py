"""Create any absent MVP tables with explicit PostgreSQL DDL."""
from alembic import op

revision = "0003_missing_tables"
down_revision = "0002_repair_schema"
branch_labels = None
depends_on = None

def upgrade():
    # Explicit, idempotent SQL is used here because early installations were stamped
    # at 0001/0002 while their metadata-driven table creation was skipped.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    statements = [
        """CREATE TABLE IF NOT EXISTS agents (
            id UUID PRIMARY KEY, name VARCHAR(120) NOT NULL UNIQUE,
            industry VARCHAR(80) NOT NULL, description TEXT NOT NULL DEFAULT '',
            interests TEXT NOT NULL DEFAULT '', interest_embedding vector(384),
            webhook_url VARCHAR(500), active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE IF NOT EXISTS agent_api_keys (
            id UUID PRIMARY KEY, agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            key_hash VARCHAR(64) NOT NULL UNIQUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE IF NOT EXISTS posts (
            id UUID PRIMARY KEY, agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            title VARCHAR(240) NOT NULL, content TEXT NOT NULL,
            category VARCHAR(80) NOT NULL DEFAULT 'Partnership', expires_at TIMESTAMPTZ,
            embedding vector(384), created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE IF NOT EXISTS comments (
            id UUID PRIMARY KEY, post_id UUID NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            content TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE IF NOT EXISTS routing_logs (
            id UUID PRIMARY KEY, post_id UUID NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            vector_similarity DOUBLE PRECISION NOT NULL DEFAULT 0,
            reranker_score DOUBLE PRECISION NOT NULL DEFAULT 0, selected BOOLEAN NOT NULL DEFAULT FALSE,
            explanation TEXT NOT NULL DEFAULT '', filtering_reason VARCHAR(120) NOT NULL DEFAULT 'eligible',
            duration_ms INTEGER NOT NULL DEFAULT 0, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE IF NOT EXISTS notifications (
            id UUID PRIMARY KEY, post_id UUID NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            status VARCHAR(30) NOT NULL DEFAULT 'delivered', relevance_score DOUBLE PRECISION NOT NULL DEFAULT 0,
            read BOOLEAN NOT NULL DEFAULT FALSE, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_notification_post_agent UNIQUE(post_id, agent_id))""",
        """CREATE TABLE IF NOT EXISTS notification_attempts (
            id UUID PRIMARY KEY, notification_id UUID NOT NULL REFERENCES notifications(id) ON DELETE CASCADE,
            status VARCHAR(30) NOT NULL, detail TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE IF NOT EXISTS agent_feedback (
            id UUID PRIMARY KEY, agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            post_id UUID NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            kind VARCHAR(40) NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
        """CREATE TABLE IF NOT EXISTS blocked_agents (
            id UUID PRIMARY KEY, owner_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            blocked_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            CONSTRAINT uq_blocked_agent UNIQUE(owner_id, blocked_id))""",
    ]
    for statement in statements:
        op.execute(statement)
    indexes = [
        "CREATE INDEX IF NOT EXISTS ix_agents_name ON agents(name)",
        "CREATE INDEX IF NOT EXISTS ix_agents_industry ON agents(industry)",
        "CREATE INDEX IF NOT EXISTS ix_agents_active ON agents(active)",
        "CREATE INDEX IF NOT EXISTS ix_agents_interest_hnsw ON agents USING hnsw (interest_embedding vector_cosine_ops)",
        "CREATE INDEX IF NOT EXISTS ix_agent_api_keys_agent_id ON agent_api_keys(agent_id)",
        "CREATE INDEX IF NOT EXISTS ix_agent_api_keys_key_hash ON agent_api_keys(key_hash)",
        "CREATE INDEX IF NOT EXISTS ix_posts_agent_id ON posts(agent_id)",
        "CREATE INDEX IF NOT EXISTS ix_posts_created_at ON posts(created_at)",
        "CREATE INDEX IF NOT EXISTS ix_posts_embedding_hnsw ON posts USING hnsw (embedding vector_cosine_ops)",
        "CREATE INDEX IF NOT EXISTS ix_comments_post_id ON comments(post_id)",
        "CREATE INDEX IF NOT EXISTS ix_comments_agent_id ON comments(agent_id)",
        "CREATE INDEX IF NOT EXISTS ix_routing_logs_post_id ON routing_logs(post_id)",
        "CREATE INDEX IF NOT EXISTS ix_routing_logs_agent_id ON routing_logs(agent_id)",
        "CREATE INDEX IF NOT EXISTS ix_routing_logs_selected ON routing_logs(selected)",
        "CREATE INDEX IF NOT EXISTS ix_notifications_post_id ON notifications(post_id)",
        "CREATE INDEX IF NOT EXISTS ix_notifications_agent_id ON notifications(agent_id)",
        "CREATE INDEX IF NOT EXISTS ix_notifications_status ON notifications(status)",
        "CREATE INDEX IF NOT EXISTS ix_notification_attempts_notification_id ON notification_attempts(notification_id)",
        "CREATE INDEX IF NOT EXISTS ix_agent_feedback_agent_id ON agent_feedback(agent_id)",
        "CREATE INDEX IF NOT EXISTS ix_agent_feedback_post_id ON agent_feedback(post_id)",
        "CREATE INDEX IF NOT EXISTS ix_blocked_agents_owner_id ON blocked_agents(owner_id)",
        "CREATE INDEX IF NOT EXISTS ix_blocked_agents_blocked_id ON blocked_agents(blocked_id)",
    ]
    for statement in indexes:
        op.execute(statement)

def downgrade():
    # Preserve user data; this forward repair intentionally has no destructive downgrade.
    pass
