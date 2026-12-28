"""Initial Python-owned schema."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

DDL = [
    """CREATE TABLE message_read (message_id bigint PRIMARY KEY CHECK(message_id>0), room_id bigint NOT NULL CHECK(room_id>0), sender_id bigint NOT NULL CHECK(sender_id>0), content text NOT NULL CHECK(octet_length(content)<=16384), created_at timestamptz NOT NULL, search_vector tsvector GENERATED ALWAYS AS (to_tsvector('simple',content)) STORED)""",
    "CREATE INDEX message_room_time ON message_read(room_id,created_at DESC,message_id DESC)",
    "CREATE INDEX message_time ON message_read(created_at)",
    "CREATE INDEX message_search ON message_read USING GIN(search_vector)",
    "CREATE TABLE room_tombstone (room_id bigint PRIMARY KEY, deleted_at timestamptz NOT NULL)",
    "CREATE TABLE event_inbox (event_id uuid PRIMARY KEY, event_type text NOT NULL, processed_at timestamptz NOT NULL DEFAULT now(), digest text NOT NULL)",
    "CREATE TABLE activity_event (event_id uuid PRIMARY KEY REFERENCES event_inbox, user_id bigint NOT NULL, type text NOT NULL, occurred_at timestamptz NOT NULL)",
    "CREATE INDEX activity_time ON activity_event(occurred_at)",
    "CREATE TABLE notification_pref (user_id bigint PRIMARY KEY, email_enabled boolean NOT NULL DEFAULT false, webhook_enabled boolean NOT NULL DEFAULT false, updated_at timestamptz NOT NULL DEFAULT now())",
    "CREATE TABLE webhook_config (destination_id uuid PRIMARY KEY, owner_id bigint NOT NULL UNIQUE, url text NOT NULL, secret_ref text NOT NULL, active boolean NOT NULL DEFAULT false)",
    """CREATE TABLE fanout (event_id uuid PRIMARY KEY REFERENCES event_inbox, room_id bigint NOT NULL, message_id bigint NOT NULL, sender_id bigint NOT NULL, cursor text, state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','done','failed')), attempts integer NOT NULL DEFAULT 0, due_at timestamptz NOT NULL DEFAULT now())""",
    """CREATE TABLE notification_job (job_id uuid PRIMARY KEY, event_id uuid NOT NULL REFERENCES event_inbox, recipient_id bigint NOT NULL, room_id bigint NOT NULL, message_id bigint NOT NULL, channel text NOT NULL CHECK(channel IN ('pointer','email','webhook')), state text NOT NULL CHECK(state IN ('pending','leased','sent','suppressed','failed')), next_attempt timestamptz NOT NULL DEFAULT now(), attempt_count integer NOT NULL DEFAULT 0 CHECK(attempt_count>=0), lease_until timestamptz, lease_token uuid, created_at timestamptz NOT NULL DEFAULT now(), read_at timestamptz, UNIQUE(event_id,recipient_id,channel), CHECK((state='leased' AND lease_until IS NOT NULL AND lease_token IS NOT NULL) OR (state<>'leased' AND lease_until IS NULL AND lease_token IS NULL)), CHECK(channel='pointer' OR read_at IS NULL), CHECK(recipient_id>0 AND room_id>0 AND message_id>0))""",
    "CREATE INDEX job_due ON notification_job(state,next_attempt,lease_until)",
    "CREATE INDEX job_owner ON notification_job(recipient_id,channel,created_at DESC,job_id DESC)",
    "CREATE INDEX job_room ON notification_job(room_id)",
    "CREATE TABLE notification_attempt (attempt_id uuid PRIMARY KEY, job_id uuid NOT NULL REFERENCES notification_job ON DELETE CASCADE, outcome text NOT NULL, attempted_at timestamptz NOT NULL DEFAULT now())",
    "CREATE TABLE quarantine (event_id text PRIMARY KEY, reason text NOT NULL, first_seen timestamptz NOT NULL DEFAULT now())",
    "CREATE TABLE projection_state (singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton), as_of timestamptz, snapshot_epoch text)",
    "INSERT INTO projection_state(singleton) VALUES(true)",
]


def upgrade():
    for sql in DDL:
        op.execute(sql)
    op.execute("REVOKE INSERT, UPDATE, DELETE ON webhook_config, alembic_version FROM br_runtime")


def downgrade():
    for table in (
        "projection_state",
        "quarantine",
        "notification_attempt",
        "notification_job",
        "fanout",
        "webhook_config",
        "notification_pref",
        "activity_event",
        "event_inbox",
        "room_tombstone",
        "message_read",
    ):
        op.execute(f"DROP TABLE {table}")
