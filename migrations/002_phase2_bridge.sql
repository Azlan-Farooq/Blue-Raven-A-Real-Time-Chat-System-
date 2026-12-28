BEGIN;
ALTER TABLE users ADD COLUMN system_admin boolean NOT NULL DEFAULT false,
    ADD COLUMN session_version bigint NOT NULL DEFAULT 1,
    ADD COLUMN authz_version bigint NOT NULL DEFAULT 1,
    ADD COLUMN email_verified boolean NOT NULL DEFAULT false;

CREATE TABLE integration_outbox (
    sequence_id bigserial PRIMARY KEY,
    event_id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    event_type text NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    aggregate_kind text NOT NULL CHECK (aggregate_kind IN ('room','user')),
    aggregate_id bigint NOT NULL,
    data jsonb NOT NULL,
    lease_id uuid,
    lease_until timestamptz,
    acked_at timestamptz
);
CREATE INDEX integration_outbox_unacked ON integration_outbox(sequence_id) WHERE acked_at IS NULL;
CREATE TABLE integration_audience (
    event_id uuid NOT NULL REFERENCES integration_outbox(event_id),
    user_id bigint NOT NULL,
    membership_id bigint NOT NULL,
    PRIMARY KEY(event_id,user_id)
);
CREATE TABLE integration_admin_audit (
    actor_id bigint NOT NULL,
    idempotency_key text NOT NULL,
    target_id bigint NOT NULL,
    active boolean NOT NULL,
    request_id text NOT NULL,
    response jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(actor_id,idempotency_key)
);

-- Canonical message writes and outbox inserts are the same database transaction.
CREATE FUNCTION bridge_message_event() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE eid uuid;
BEGIN
    INSERT INTO integration_outbox(event_type,aggregate_kind,aggregate_id,data)
    VALUES ('message.created','room',NEW.room_id,
      jsonb_build_object('id',NEW.id,'room_id',NEW.room_id,'sender_id',NEW.sender_id,
                         'content',NEW.content,'timestamp',NEW.created_at))
    RETURNING event_id INTO eid;
    INSERT INTO integration_audience(event_id,user_id,membership_id)
    SELECT eid,m.user_id,m.id FROM memberships m JOIN users u ON u.id=m.user_id
    WHERE m.room_id=NEW.room_id AND u.is_active AND m.user_id<>NEW.sender_id;
    RETURN NEW;
END $$;
CREATE TRIGGER bridge_message AFTER INSERT ON messages FOR EACH ROW EXECUTE FUNCTION bridge_message_event();

CREATE FUNCTION bridge_room_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO integration_outbox(event_type,aggregate_kind,aggregate_id,data)
    VALUES ('room.deleted','room',OLD.id,jsonb_build_object('room_id',OLD.id));
    RETURN OLD;
END $$;
CREATE TRIGGER bridge_room AFTER DELETE ON rooms FOR EACH ROW EXECUTE FUNCTION bridge_room_event();

CREATE FUNCTION bridge_membership_event() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE rid bigint; uid bigint; v bigint; op text;
BEGIN
    IF TG_OP='DELETE' THEN rid:=OLD.room_id; uid:=OLD.user_id; op:='removed';
    ELSE rid:=NEW.room_id; uid:=NEW.user_id; op:=CASE WHEN TG_OP='INSERT' THEN 'added' ELSE 'updated' END;
    END IF;
    UPDATE users SET authz_version=authz_version+1 WHERE id=uid RETURNING authz_version INTO v;
    IF FOUND THEN
        INSERT INTO integration_outbox(event_type,aggregate_kind,aggregate_id,data)
        VALUES ('membership.changed','room',rid,jsonb_build_object('room_id',rid,'user_id',uid,'operation',op,'version',v));
    END IF;
    IF TG_OP='DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
END $$;
CREATE TRIGGER bridge_membership AFTER INSERT OR DELETE OR UPDATE OF role ON memberships
FOR EACH ROW EXECUTE FUNCTION bridge_membership_event();

CREATE FUNCTION bridge_account_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.is_active IS DISTINCT FROM OLD.is_active OR NEW.system_admin IS DISTINCT FROM OLD.system_admin THEN
        NEW.session_version:=OLD.session_version+1;
        NEW.authz_version:=OLD.authz_version+1;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER bridge_account_version BEFORE UPDATE OF is_active,system_admin ON users
FOR EACH ROW EXECUTE FUNCTION bridge_account_version();
CREATE FUNCTION bridge_account_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.is_active IS DISTINCT FROM OLD.is_active OR NEW.system_admin IS DISTINCT FROM OLD.system_admin THEN
        INSERT INTO integration_outbox(event_type,aggregate_kind,aggregate_id,data)
        VALUES ('account.status_changed','user',NEW.id,
          jsonb_build_object('user_id',NEW.id,'active',NEW.is_active,'version',NEW.authz_version));
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER bridge_account AFTER UPDATE OF is_active,system_admin ON users
FOR EACH ROW EXECUTE FUNCTION bridge_account_event();

-- Existing history is replayed into a NEW Python projection, without a historical audience.
-- Pause writers before applying. Do not bootstrap AND replay into a previously seeded projection.
INSERT INTO integration_outbox(event_type,occurred_at,aggregate_kind,aggregate_id,data)
SELECT 'message.created',created_at,'room',room_id,
       jsonb_build_object('id',id,'room_id',room_id,'sender_id',sender_id,'content',content,'timestamp',created_at)
FROM messages ORDER BY id;
COMMIT;
