\getenv readonly_user POSTGRES_READONLY_USER
\getenv postgres_user POSTGRES_USER
\getenv postgres_db POSTGRES_DB

GRANT CONNECT ON DATABASE :"postgres_db" TO :"readonly_user";
GRANT USAGE ON SCHEMA public, ops TO :"readonly_user";

REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public, ops FROM :"readonly_user";
GRANT SELECT ON ALL TABLES IN SCHEMA public, ops TO :"readonly_user";
REVOKE CREATE ON SCHEMA public, ops FROM :"readonly_user";

ALTER DEFAULT PRIVILEGES FOR ROLE :"postgres_user" IN SCHEMA public
    GRANT SELECT ON TABLES TO :"readonly_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"postgres_user" IN SCHEMA ops
    GRANT SELECT ON TABLES TO :"readonly_user";
