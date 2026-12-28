# SQL schema is deliberately migration-owned; repositories use SQLAlchemy Core text with binds.
# IDs referring to Go entities are external references, not foreign keys.
TABLES = (
    "message_read",
    "room_tombstone",
    "event_inbox",
    "activity_event",
    "notification_pref",
    "notification_job",
    "notification_attempt",
    "webhook_config",
    "fanout",
    "quarantine",
    "projection_state",
)
