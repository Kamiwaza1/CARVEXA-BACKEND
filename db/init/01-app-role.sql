-- Runtime role for the API. Row-level security never applies to superusers, and the role
-- created by POSTGRES_USER is one, so the API must connect as this ordinary role instead.
-- Runs automatically only when the database volume is first created; on an existing volume run
--   docker compose exec db psql -U carprice -d carprice -f /docker-entrypoint-initdb.d/01-app-role.sql
-- and hand over any tables the superuser already created:
--   docker compose exec db psql -U carprice -d carprice -c "ALTER TABLE estimate_history OWNER TO carprice_app"
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'carprice_app') THEN
    CREATE ROLE carprice_app LOGIN PASSWORD 'carprice_app' NOSUPERUSER NOBYPASSRLS;
  END IF;
END
$$;

GRANT ALL ON SCHEMA public TO carprice_app;
