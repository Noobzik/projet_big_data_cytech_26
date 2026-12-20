\getenv readonly_user POSTGRES_READONLY_USER
\getenv readonly_password POSTGRES_READONLY_PASSWORD

\if :{?readonly_user}
\else
    \echo 'POSTGRES_READONLY_USER is required'
    \quit 3
\endif

\if :{?readonly_password}
\else
    \echo 'POSTGRES_READONLY_PASSWORD is required'
    \quit 3
\endif

SELECT format(
    'CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT',
    :'readonly_user',
    :'readonly_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'readonly_user')
\gexec

SELECT format(
    'ALTER ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT',
    :'readonly_user',
    :'readonly_password'
)
WHERE EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'readonly_user')
\gexec
