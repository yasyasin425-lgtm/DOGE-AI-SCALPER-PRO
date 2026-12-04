
"""
DOGE AI SCALPER PRO
ISOLATED DATABASE CONNECTION TEST
Version 1.0

Manual authentication test only.
No market requests.
No financial writes.
No automatic retries.
"""

import os
import sys
import psycopg


HOST = "aws-1-eu-west-2.pooler.supabase.com"
PORT = 5432
DATABASE = "postgres"

LOGIN_ROLE = "doge_probe_login"
WORKER_ROLE = "doge_probe_worker"

USERNAME = (
    "doge_probe_login.lfsvkgbbulorwpsjsfbk"
)

SSL_ROOT_CERT = (
    "/etc/ssl/certs/ca-certificates.crt"
)

REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False
AUTOMATIC_RETRIES = False

PRODUCTION_FUNCTIONS = (
    "public.consume_market_probe(uuid)",
    "public.finish_market_probe(uuid,integer,bigint,text)",
    "public.grant_market_probe()",
    "public.revoke_market_probe()",
)

PROTECTED_ROLES = (
    "postgres",
    "service_role",
    "authenticator",
    "anon",
    "authenticated",
)

PROTECTED_TABLES = (
    "public.bot_state",
    "public.market_safety",
    "public.market_probe_safety",
    "public.engine_safety",
    "public.engine_events",
    "public.engine_cycles",
    "public.signal_history",
)


class SafetyError(Exception):
    pass


def require(condition, label):

    if condition is not True:
        raise SafetyError(label)

    print(f"PASS: {label}", flush=True)


def scalar(cursor, query, params=None):

    cursor.execute(query, params)

    row = cursor.fetchone()

    if row is None:
        raise SafetyError("EMPTY_QUERY_RESULT")

    return row[0]


def check_identity(cursor, expected_role):

    cursor.execute(
        """
        SELECT current_user, session_user
        """
    )

    current_role, session_role = cursor.fetchone()

    require(
        current_role == expected_role,
        "CURRENT_ROLE_CORRECT",
    )

    require(
        session_role == LOGIN_ROLE,
        "SESSION_ROLE_CORRECT",
    )


def check_role_security(cursor):

    require(
        scalar(
            cursor,
            """
            SELECT
                NOT rolsuper
                AND NOT rolcreaterole
                AND NOT rolcreatedb
                AND NOT rolbypassrls
                AND NOT rolreplication
                AND NOT rolinherit
            FROM pg_catalog.pg_roles
            WHERE rolname = current_user
            """,
        ),
        "ROLE_ATTRIBUTES_SAFE",
    )

    for role in PROTECTED_ROLES:

        require(
            scalar(
                cursor,
                """
                SELECT
                    NOT pg_has_role(
                        current_user,
                        %s,
                        'MEMBER'
                    )
                    AND NOT pg_has_role(
                        current_user,
                        %s,
                        'SET'
                    )
                    AND NOT pg_has_role(
                        current_user,
                        %s,
                        'USAGE'
                    )
                """,
                (role, role, role),
            ),
            f"PRIVILEGED_ROLE_BLOCKED:{role}",
        )


def check_production_permissions(cursor):

    for function in PRODUCTION_FUNCTIONS:

        require(
            scalar(
                cursor,
                """
                SELECT NOT has_function_privilege(
                    current_user,
                    %s,
                    'EXECUTE'
                )
                """,
                (function,),
            ),
            f"RPC_BLOCKED:{function}",
        )

    for table in PROTECTED_TABLES:

        require(
            scalar(
                cursor,
                """
                SELECT
                    NOT has_any_column_privilege(
                        current_user,
                        %s,
                        'SELECT,INSERT,UPDATE,REFERENCES'
                    )
                    AND NOT has_table_privilege(
                        current_user,
                        %s,
                        'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'
                    )
                """,
                (table, table),
            ),
            f"TABLE_ACCESS_BLOCKED:{table}",
        )

    require(
        scalar(
            cursor,
            """
            SELECT NOT has_schema_privilege(
                current_user,
                'public',
                'CREATE'
            )
            """,
        ),
        "PUBLIC_SCHEMA_CREATE_BLOCKED",
    )

    require(
        scalar(
            cursor,
            """
            SELECT NOT has_database_privilege(
                current_user,
                current_database(),
                'CREATE'
            )
            """,
        ),
        "DATABASE_CREATE_BLOCKED",
    )


def check_read_only(cursor):

    require(
        scalar(
            cursor,
            """
            SELECT current_setting(
                'transaction_read_only'
            ) = 'on'
            """
        ),
        "READ_ONLY_TRANSACTION",
    )


def main():

    print(
        "DOGE AI SCALPER PRO",
        flush=True,
    )

    print(
        "ISOLATED DATABASE CONNECTION TEST",
        flush=True,
    )

    if os.environ.get(
        "DOGE_DB_TEST_APPROVAL"
    ) != "ALLOW_ONE_AUTH_TEST":

        print("TEST_NOT_AUTHORIZED")
        return 1

    password = os.environ.get(
        "DOGE_PROBE_DB_PASSWORD"
    )

    if not password:

        print("PASSWORD_SECRET_MISSING")
        return 1

    if not os.path.isfile(SSL_ROOT_CERT):

        print("TRUSTED_CA_FILE_MISSING")
        return 1

    connection = None

    try:

        print("CONNECTING_ONCE", flush=True)

        connection = psycopg.connect(
            host=HOST,
            port=PORT,
            dbname=DATABASE,
            user=USERNAME,
            password=password,
            sslmode="verify-full",
            sslrootcert=SSL_ROOT_CERT,
            connect_timeout=10,
            application_name="doge_probe_auth_test",
            autocommit=True,
        )

        require(
            bool(connection.pgconn.ssl_in_use),
            "CLIENT_TLS_ACTIVE",
        )

        print(
            "TLS_CERTIFICATE_VERIFICATION_REQUIRED",
            flush=True,
        )

        with connection.cursor() as cursor:

            cursor.execute(
                "BEGIN READ ONLY"
            )

            cursor.execute(
                "SET LOCAL statement_timeout = '10s'"
            )

            cursor.execute(
                "SET LOCAL lock_timeout = '3s'"
            )

            cursor.execute(
                "SET LOCAL search_path TO ''"
            )

            check_read_only(cursor)

            check_identity(
                cursor,
                LOGIN_ROLE,
            )

            check_role_security(cursor)

            check_production_permissions(cursor)

            require(
                scalar(
                    cursor,
                    """
                    SELECT
                        pg_has_role(
                            current_user,
                            %s,
                            'SET'
                        )
                        AND NOT pg_has_role(
                            current_user,
                            %s,
                            'USAGE'
                        )
                    """,
                    (WORKER_ROLE, WORKER_ROLE),
                ),
                "SELECTIVE_WORKER_MEMBERSHIP",
            )

            cursor.execute(
                "SET LOCAL ROLE doge_probe_worker"
            )

            check_identity(
                cursor,
                WORKER_ROLE,
            )

            check_read_only(cursor)

            check_role_security(cursor)

            check_production_permissions(cursor)

            cursor.execute("RESET ROLE")

            check_identity(
                cursor,
                LOGIN_ROLE,
            )

            cursor.execute("ROLLBACK")

        connection.close()

        require(
            connection.closed,
            "CONNECTION_CLOSED",
        )

        print("REAL_MARKET_REQUESTS: ZERO")
        print("FINANCIAL_WRITES: ZERO")
        print("AUTOMATIC_RETRIES: ZERO")
        print("PRODUCTION_RPC_CALLS: ZERO")
        print("DATABASE_AUTH_TEST_SUCCESS")

        return 0

    except SafetyError as exc:

        print(
            f"SAFETY_TEST_FAILED: {exc}",
            flush=True,
        )

        return 1

    except Exception as exc:

        print(
            "DATABASE_AUTH_TEST_FAILED",
            flush=True,
        )

        print(
            f"ERROR_TYPE: {type(exc).__name__}",
            flush=True,
        )

        state = getattr(exc, "sqlstate", None)

        if state:
            print(f"SQLSTATE: {state}")

        return 1

    finally:

        if connection is not None:

            if not connection.closed:

                try:
                    connection.close()

                except Exception:
                    pass


if __name__ == "__main__":

    sys.exit(main())
