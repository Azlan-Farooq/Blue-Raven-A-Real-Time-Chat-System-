-- LOCAL ONLY. Production provision secrets and privileges externally.
CREATE ROLE br_owner NOLOGIN;
CREATE ROLE br_migrator LOGIN PASSWORD 'local-migrator';
CREATE ROLE br_runtime LOGIN PASSWORD 'local-runtime';
GRANT br_owner TO br_migrator;
CREATE DATABASE br_python OWNER br_owner;
REVOKE ALL ON DATABASE br_python FROM PUBLIC;
GRANT CONNECT ON DATABASE br_python TO br_runtime,br_migrator;
\connect br_python
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE,CREATE ON SCHEMA public TO br_migrator;
GRANT USAGE ON SCHEMA public TO br_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE br_migrator IN SCHEMA public GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO br_runtime;
-- Separate test core DB only to demonstrate runtime cannot connect.
CREATE DATABASE br_core_isolation_fixture;
REVOKE ALL ON DATABASE br_core_isolation_fixture FROM PUBLIC;
