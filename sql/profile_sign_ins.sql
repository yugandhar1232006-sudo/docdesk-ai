-- DocDesk Supabase only. Run as the same privileged PostgreSQL role used by
-- the server, or separately grant that dedicated role SELECT and INSERT.
BEGIN;
CREATE SCHEMA IF NOT EXISTS docdesk;
REVOKE ALL ON SCHEMA docdesk FROM PUBLIC, anon, authenticated;
CREATE TABLE IF NOT EXISTS docdesk.profile_sign_ins (
    owner_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    signed_in_at timestamptz NOT NULL,
    PRIMARY KEY (owner_id, signed_in_at)
);
ALTER TABLE docdesk.profile_sign_ins ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE docdesk.profile_sign_ins FROM PUBLIC, anon, authenticated, service_role;
COMMIT;
