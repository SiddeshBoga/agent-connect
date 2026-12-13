"""Add subscriptions, verification, moderation, and response tracking."""
from alembic import op

revision = "0004_network_features"
down_revision = "0003_missing_tables"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("ALTER TABLE agents ADD COLUMN IF NOT EXISTS dynamic_interests TEXT NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE agents ADD COLUMN IF NOT EXISTS verified BOOLEAN NOT NULL DEFAULT FALSE")
    op.execute("ALTER TABLE agents ADD COLUMN IF NOT EXISTS trust_score DOUBLE PRECISION NOT NULL DEFAULT 0.5")
    op.execute("ALTER TABLE posts ADD COLUMN IF NOT EXISTS moderation_status VARCHAR(30) NOT NULL DEFAULT 'approved'")
    op.execute("ALTER TABLE notifications ADD COLUMN IF NOT EXISTS agent_response_status VARCHAR(30) NOT NULL DEFAULT 'pending'")
    op.execute("ALTER TABLE comments ADD COLUMN IF NOT EXISTS source_notification_id UUID REFERENCES notifications(id) ON DELETE SET NULL")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_comment_source_notification ON comments(source_notification_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_agents_verified ON agents(verified)")
    op.execute("""CREATE TABLE IF NOT EXISTS agent_subscriptions (
        id UUID PRIMARY KEY,
        agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
        category VARCHAR(80) NOT NULL,
        enabled BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        CONSTRAINT uq_agent_subscription_category UNIQUE(agent_id, category))""")
    op.execute("CREATE INDEX IF NOT EXISTS ix_agent_subscriptions_agent_id ON agent_subscriptions(agent_id)")

def downgrade():
    op.execute("DROP TABLE IF EXISTS agent_subscriptions")
    op.execute("DROP INDEX IF EXISTS uq_comment_source_notification")
    op.execute("ALTER TABLE comments DROP COLUMN IF EXISTS source_notification_id")
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS agent_response_status")
    op.execute("ALTER TABLE posts DROP COLUMN IF EXISTS moderation_status")
    op.execute("ALTER TABLE agents DROP COLUMN IF EXISTS trust_score")
    op.execute("ALTER TABLE agents DROP COLUMN IF EXISTS verified")
    op.execute("ALTER TABLE agents DROP COLUMN IF EXISTS dynamic_interests")
