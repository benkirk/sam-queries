-- ===========================================================================
-- user_status_event — the Postgres twin of create_user_status_event.sql (sam_dev).
--
--   Apply with:  psql -h csg-postgres.k8s.ucar.edu -d sam_dev \
--                     -f scripts/sql/create_user_status_event_pg.sql
--
-- Same columns, keys and rules as the MySQL script; a make refresh-dev builds the
-- same table from the ORM. NO FOREIGN KEYS: a `purged` row names a deleted user.
-- Index names share Postgres's namespace with tables. NO DROP; idempotent.
-- ===========================================================================

CREATE TABLE IF NOT EXISTS user_status_event (
  user_status_event_id  SERIAL       PRIMARY KEY,
  user_id        INTEGER          NULL,
  username       VARCHAR(35)      NULL,
  change         VARCHAR(24)  NOT NULL,
  source         VARCHAR(16)  NOT NULL,
  event_time     TIMESTAMP    NOT NULL,
  detail         VARCHAR(255)     NULL,
  creation_time  TIMESTAMP    NOT NULL
);

CREATE INDEX IF NOT EXISTS user_status_event_user_time   ON user_status_event (username, event_time);
CREATE INDEX IF NOT EXISTS user_status_event_change_time ON user_status_event (change, event_time);

-- Applied as the superuser, the table would belong to postgres and the app's role could
-- not read it. Every app table is sam_dev's.
ALTER TABLE user_status_event OWNER TO sam_dev;

-- Verification: 0 rows, 8 columns, 3 indexes (the primary key included), owner sam_dev.
SELECT COUNT(*) AS rows_expect_0 FROM user_status_event;
SELECT COUNT(*) AS columns_expect_8 FROM information_schema.columns
 WHERE table_schema = current_schema() AND table_name = 'user_status_event';
SELECT COUNT(*) AS indexes_expect_3 FROM pg_indexes
 WHERE schemaname = current_schema() AND tablename = 'user_status_event';
SELECT tableowner AS owner_expect_sam_dev FROM pg_tables
 WHERE schemaname = current_schema() AND tablename = 'user_status_event';
