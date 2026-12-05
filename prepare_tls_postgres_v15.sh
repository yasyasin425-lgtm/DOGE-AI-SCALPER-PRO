#!/usr/bin/env bash

# File: prepare_tls_postgres_v15.sh
# Commit: Add isolated PostgreSQL TLS configuration V1.5
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.6.3

set -euo pipefail

umask 077

VERSION="1.5"

APPROVAL="ALLOW_ISOLATED_TLS_V15"

# ==========================================
# 1. SAFETY VALIDATION
# ==========================================

test "${DOGE_TLS_TEST_APPROVAL:-}" = "$APPROVAL"

test "$#" -eq 1

test "$(id -un)" = "postgres"

test "$(ls -1 /sys/class/net)" = "lo"

for name in \
    SUPABASE_URL \
    SUPABASE_SERVICE_ROLE_KEY \
    SUPABASE_URL_V2 \
    SUPABASE_SERVICE_ROLE_KEY_V2 \
    DOGE_PROBE_DB_PASSWORD \
    DOGE_DB_TEST_APPROVAL \
    DOGE_PAPER_ACTIVATION \
    DOGE_MARKET_START \
    DATABASE_URL
do

    test -z "${!name:-}"

done

case "$1" in

    --valid-server)

        PORT=55432

        SERVER_TYPE="VALID"

        ;;

    --expired-server)

        PORT=55433

        SERVER_TYPE="EXPIRED"

        ;;

    *)

        echo "INVALID_SERVER_MODE"

        exit 1

        ;;

esac

echo "TLS_SERVER_VERSION: $VERSION"

echo "SERVER_TYPE: $SERVER_TYPE"

echo "SERVER_PORT: $PORT"

echo "LOCAL_APPROVAL_VERIFIED"

echo "NETWORK_ISOLATION_VERIFIED"

# ==========================================
# 2. FIXED LOCAL PATHS
# ==========================================

DATA="/var/lib/postgresql/data"

CERTS="/server-certificates"

SOCKET="/tmp/doge-pg-socket"

test "${PGDATA:-}" = "$DATA"

test -d "$DATA"

test ! -L "$DATA"

test -w "$DATA"

test -z "$(ls -A "$DATA")"

test -d "$CERTS"

test ! -L "$CERTS"

test -f "$CERTS/server.crt"

test -f "$CERTS/server.key"

test ! -L "$CERTS/server.crt"

test ! -L "$CERTS/server.key"

test -r "$CERTS/server.crt"

test -r "$CERTS/server.key"

test "$(stat -c '%a' \
    "$CERTS/server.key")" = "600"

test "$(stat -c '%u' \
    "$CERTS/server.key")" = "$(id -u)"

command -v postgres >/dev/null

command -v initdb >/dev/null

command -v pg_ctl >/dev/null

command -v psql >/dev/null

command -v openssl >/dev/null

postgres --version | grep -Eq \
    'PostgreSQL\) 17\.'

echo "POSTGRESQL_17_VERIFIED"

echo "SERVER_CERTIFICATE_PERMISSIONS_VERIFIED"

# ==========================================
# 3. CERTIFICATE VALIDITY
# ==========================================

if [ "$SERVER_TYPE" = "VALID" ]; then

    openssl x509 \
        -in "$CERTS/server.crt" \
        -noout \
        -checkend 3600

    echo "VALID_SERVER_CERTIFICATE_VERIFIED"

else

    if openssl x509 \
        -in "$CERTS/server.crt" \
        -noout \
        -checkend 0
    then

        echo "EXPIRED_CERTIFICATE_REQUIRED"

        exit 1

    fi

    echo "EXPIRED_SERVER_CERTIFICATE_VERIFIED"

fi

# ==========================================
# 4. INITIALIZE LOCAL DATABASE
# ==========================================

PASSWORD_FILE="$(mktemp /tmp/doge-pg-password.XXXXXXXX)"

STARTED=0

cleanup() {

    rm -f -- "$PASSWORD_FILE"

    if [ "$STARTED" -eq 1 ]; then

        pg_ctl \
            -D "$DATA" \
            -m immediate \
            -w stop >/dev/null 2>&1 || true

    fi

}

trap cleanup EXIT

trap 'exit 1' HUP INT TERM

printf '%s\n' \
    "LOCAL_ADMIN_V15_TEST_ONLY" \
    > "$PASSWORD_FILE"

chmod 600 "$PASSWORD_FILE"

initdb \
    -D "$DATA" \
    --username=postgres \
    --pwfile="$PASSWORD_FILE" \
    --auth-local=peer \
    --auth-host=scram-sha-256 \
    --encoding=UTF8 \
    --locale=C

rm -f -- "$PASSWORD_FILE"

test ! -e "$PASSWORD_FILE"

mkdir -m 700 "$SOCKET"

install -m 644 \
    "$CERTS/server.crt" \
    "$DATA/server.crt"

install -m 600 \
    "$CERTS/server.key" \
    "$DATA/server.key"

echo "LOCAL_DATABASE_INITIALIZED"

echo "TEMPORARY_PASSWORD_FILE_REMOVED"

# ==========================================
# 5. POSTGRESQL TLS CONFIGURATION
# ==========================================

cat >> "$DATA/postgresql.conf" <<EOF

# DOGE V15 isolated TLS configuration

listen_addresses = '127.0.0.1'

port = $PORT

unix_socket_directories = '$SOCKET'

unix_socket_permissions = 0700

ssl = on

ssl_cert_file = 'server.crt'

ssl_key_file = 'server.key'

ssl_min_protocol_version = 'TLSv1.2'

password_encryption = 'scram-sha-256'

max_connections = 10

shared_buffers = '32MB'

statement_timeout = '10s'

lock_timeout = '3s'

idle_in_transaction_session_timeout = '15s'

idle_session_timeout = '20s'

transaction_timeout = '30s'

log_connections = on

log_disconnections = on

log_statement = 'none'

EOF

# ==========================================
# 6. ENFORCE TLS CONNECTIONS
# ==========================================

cat > "$DATA/pg_hba.conf" <<'EOF'
# Local administrative Unix socket

local   all       postgres          peer
local   all       all               reject

# Reject every unencrypted TCP connection

hostnossl all     all  0.0.0.0/0    reject
hostnossl all     all  ::/0         reject

# Permit only encrypted loopback connections

hostssl postgres  postgres          127.0.0.1/32 scram-sha-256
hostssl postgres  doge_probe_login  127.0.0.1/32 scram-sha-256

# Reject all other connections

host    all       all  0.0.0.0/0    reject
host    all       all  ::/0         reject
EOF

chmod 600 "$DATA/pg_hba.conf"

echo "TLS_REQUIRED_FOR_TCP_CONNECTIONS"

echo "UNENCRYPTED_CONNECTIONS_BLOCKED"

# ==========================================
# 7. START TEMPORARY SERVER
# ==========================================

pg_ctl \
    -D "$DATA" \
    -l "$DATA/bootstrap.log" \
    -w \
    -t 60 \
    start

STARTED=1

echo "LOCAL_TLS_SERVER_STARTED"

# ==========================================
# 8. CREATE ISOLATED TEST ROLES
# ==========================================

psql -X \
    -h "$SOCKET" \
    -p "$PORT" \
    -U postgres \
    -d postgres \
    -v ON_ERROR_STOP=1 <<'SQL'

BEGIN;

CREATE ROLE doge_probe_login

    LOGIN

    NOSUPERUSER

    NOCREATEDB

    NOCREATEROLE

    NOINHERIT

    NOREPLICATION

    NOBYPASSRLS

    CONNECTION LIMIT 1

    PASSWORD 'LOCAL_AUTH_V15_TEST_ONLY';


CREATE ROLE doge_probe_worker

    NOLOGIN

    NOSUPERUSER

    NOCREATEDB

    NOCREATEROLE

    NOINHERIT

    NOREPLICATION

    NOBYPASSRLS

    CONNECTION LIMIT 0;


GRANT doge_probe_worker

    TO doge_probe_login

    WITH ADMIN FALSE,

         INHERIT FALSE,

         SET TRUE;


ALTER ROLE doge_probe_login

    SET search_path TO '';


ALTER ROLE doge_probe_worker

    SET search_path TO '';


REVOKE ALL ON DATABASE postgres

    FROM PUBLIC;


GRANT CONNECT ON DATABASE postgres

    TO doge_probe_login;


REVOKE ALL ON SCHEMA public

    FROM PUBLIC;


GRANT USAGE ON SCHEMA public

    TO doge_probe_login,

       doge_probe_worker;


CREATE TABLE public.test_wallet (

    id integer PRIMARY KEY,

    balance numeric NOT NULL

);


INSERT INTO public.test_wallet

    VALUES (1, 100);


ALTER TABLE public.test_wallet

    ENABLE ROW LEVEL SECURITY;


REVOKE ALL ON public.test_wallet

    FROM PUBLIC,

         doge_probe_login,

         doge_probe_worker;


COMMIT;

SQL

echo "LOCAL_TEST_ROLES_CREATED"

echo "LOCAL_WALLET_FIXTURE_CREATED"

# ==========================================
# 9. VERIFY SERVER CONFIGURATION
# ==========================================

RESULT="$(psql -X \
    -h "$SOCKET" \
    -p "$PORT" \
    -U postgres \
    -d postgres \
    -At \
    -v ON_ERROR_STOP=1 \
    -c "
        SELECT

            current_setting('ssl') = 'on'

            AND current_setting(
                'ssl_min_protocol_version'
            ) = 'TLSv1.2'

            AND current_setting(
                'listen_addresses'
            ) = '127.0.0.1'

            AND current_setting(
                'port'
            )::integer = $PORT

            AND current_setting(
                'password_encryption'
            ) = 'scram-sha-256'

            AND current_setting(
                'server_version_num'
            )::integer
                BETWEEN 170000 AND 179999

            AND NOT EXISTS (

                SELECT 1

                FROM pg_catalog.pg_hba_file_rules

                WHERE error IS NOT NULL

            )

            AND (

                SELECT count(*)

                FROM public.test_wallet

                WHERE id = 1

                AND balance = 100

            ) = 1;
    ")"

test "$RESULT" = "t"

echo "SERVER_TLS_CONFIGURATION_VERIFIED"

echo "HBA_CONFIGURATION_VERIFIED"

echo "LOCAL_WALLET_INITIAL_STATE_VERIFIED"

# ==========================================
# 10. VERIFY ROLE SECURITY
# ==========================================

RESULT="$(psql -X \
    -h "$SOCKET" \
    -p "$PORT" \
    -U postgres \
    -d postgres \
    -At \
    -v ON_ERROR_STOP=1 \
    -c "
        SELECT

            (

                SELECT count(*)

                FROM pg_catalog.pg_roles

                WHERE rolname IN (

                    'doge_probe_login',

                    'doge_probe_worker'

                )

                AND NOT rolsuper

                AND NOT rolcreatedb

                AND NOT rolcreaterole

                AND NOT rolreplication

                AND NOT rolbypassrls

                AND NOT rolinherit

            ) = 2

            AND (

                SELECT rolcanlogin

                    AND rolconnlimit = 1

                FROM pg_catalog.pg_roles

                WHERE rolname = 'doge_probe_login'

            )

            AND (

                SELECT NOT rolcanlogin

                    AND rolconnlimit = 0

                FROM pg_catalog.pg_roles

                WHERE rolname = 'doge_probe_worker'

            )

            AND (

                SELECT count(*)

                FROM pg_catalog.pg_auth_members m

                JOIN pg_catalog.pg_roles r

                    ON r.oid = m.roleid

                JOIN pg_catalog.pg_roles u

                    ON u.oid = m.member

                JOIN pg_catalog.pg_roles g

                    ON g.oid = m.grantor

                WHERE r.rolname = 'doge_probe_worker'

                AND u.rolname = 'doge_probe_login'

                AND g.rolname = 'postgres'

                AND NOT m.admin_option

                AND NOT m.inherit_option

                AND m.set_option

            ) = 1

            AND NOT has_table_privilege(

                'doge_probe_login',

                'public.test_wallet',

                'SELECT'

            )

            AND NOT has_table_privilege(

                'doge_probe_worker',

                'public.test_wallet',

                'SELECT'

            );
    ")"

test "$RESULT" = "t"

echo "LOCAL_ROLE_SECURITY_VERIFIED"

echo "LOCAL_MEMBERSHIP_GRANTOR_VERIFIED"

echo "LOCAL_WALLET_ACCESS_BLOCKED"

# ==========================================
# 11. STOP BOOTSTRAP SERVER
# ==========================================

pg_ctl \
    -D "$DATA" \
    -m fast \
    -w \
    -t 60 \
    stop

STARTED=0

test ! -e "$DATA/postmaster.pid"

echo "BOOTSTRAP_SERVER_STOPPED"

echo "LOCAL_TLS_SERVER_PREPARATION_SUCCESS"

echo "PRODUCTION_DATABASE_CONNECTIONS: ZERO"

echo "REAL_MARKET_REQUESTS: ZERO"

echo "PRODUCTION_FINANCIAL_WRITES: ZERO"

echo "KEEP_ALL_CONNECTIONS_LOCKED"

# ==========================================
# 12. START FOREGROUND POSTGRESQL
# ==========================================

trap - EXIT HUP INT TERM

exec postgres -D "$DATA"
