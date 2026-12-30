-- ===========================================================================
-- user_status_event — one row per user status change (docs/plans/USER_STATUS_EVENTS.md).
--
--   Apply with:  mysql -u <hpc-writer> -h <host> -p sam \
--                      < scripts/sql/create_user_status_event.sql
--
-- Written by UserStatusEvent.record only, and only when USER_STATUS_EVENTS_ENABLED
-- is on, so applying this script first costs nothing. NO DROP; idempotent.
--
-- NO FOREIGN KEYS, deliberately: a `purged` row records the deletion of the very
-- user it names, so an FK to `users` would fail or block the insert.
-- ===========================================================================

CREATE TABLE IF NOT EXISTS user_status_event (
  user_status_event_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id        INT              NULL,
  username       VARCHAR(35)      NULL,
  `change`       VARCHAR(24)  NOT NULL,   -- created|deactivation_pending|deactivation_canceled|
                                          -- reactivated|locked|unlocked|deactivated|restored|purged
  source         VARCHAR(16)  NOT NULL,   -- ldapsync|directory|cli|lifecycle|purge
  event_time     DATETIME     NOT NULL,   -- the caller's now, naive-Mountain
  detail         VARCHAR(255)     NULL,
  creation_time  DATETIME     NOT NULL,   -- app clock, no DB default
  PRIMARY KEY (user_status_event_id),
  KEY user_status_event_user_time   (username, event_time),
  KEY user_status_event_change_time (`change`, event_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb3 COLLATE=utf8mb3_general_ci;

-- Verification: 0 rows, 8 columns, 3 indexes (the primary key included), 0 foreign keys.
SELECT COUNT(*) AS rows_expect_0 FROM user_status_event;
SELECT COUNT(*) AS columns_expect_8 FROM information_schema.COLUMNS
 WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'user_status_event';
SELECT COUNT(DISTINCT INDEX_NAME) AS indexes_expect_3 FROM information_schema.STATISTICS
 WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'user_status_event';
SELECT COUNT(*) AS fks_expect_0 FROM information_schema.KEY_COLUMN_USAGE
 WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'user_status_event'
   AND REFERENCED_TABLE_NAME IS NOT NULL;
