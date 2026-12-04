
"""
DOGE AI SCALPER PRO
ISOLATED DATABASE AUTHENTICATION TEST
Version 1.2

Offline preflight supported.
TLS certificate verification required.
No market requests.
No financial writes.
No automatic retries.
"""

import os
import sys
import unittest
from unittest.mock import patch

import psycopg


VERSION = "1.2"

HOST = "aws-1-eu-west-2.pooler.supabase.com"
PORT = 5432
DATABASE = "postgres"

LOGIN_ROLE = "doge_probe_login"
WORKER_ROLE = "doge_probe_worker"

USERNAME = "doge_probe_login.lfsvkgbbulorwpsjsfbk"

SSL_ROOT_CERT = "/etc/ssl/certs/ca-certificates.crt"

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


def validate_configuration():

    require(
        REAL_MARKET_ENABLED is False
        and LIVE_TRADING_ENABLED is False
        and FINANCIAL_WRITES_ENABLED is False
        and AUTOMATIC_RETRIES is False,
        "SAFETY_CONFIGURATION",
    )

    require(
        HOST == "aws-1-eu-west-2.pooler.supabase.com"
        and PORT == 5432
        and DATABASE == "postgres",
        "EXPECTED_DATABASE_ENDPOINT",
    )

    require(
        USERNAME == (
            "doge_probe_login.lfsvkgbbulorwpsjsfbk"
        ),
        "EXPECTED_AUTHENTICATION_IDENTITY",
    )


def connection_parameters(password):

    if not isinstance(password, str) or not password:
        raise SafetyError("PASSWORD_SECRET_MISSING")

    return {
        "host": HOST,
        "port": PORT,
        "dbname": DATABASE,
        "user": USERNAME,
        "password": password,
        "sslmode": "verify-full",
        "sslrootcert": SSL_ROOT_CERT,
        "gssencmode": "disable",
        "connect_timeout": 10,
        "application_name": "doge_probe_auth_test",
        "autocommit": True,
    }


def check_identity(cursor, expected_role):

    cursor.execute(
        "SELECT current_user, session_user"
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


def check_role_security(cursor, expected_role):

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

    expected_login = expected_role == LOGIN_ROLE

    expected_limit = 1 if expected_login else 0

    require(
        scalar(
            cursor,
            """
            SELECT
                rolcanlogin = %s
                AND rolconnlimit = %s
            FROM pg_catalog.pg_roles
            WHERE rolname = current_user
            """,
            (expected_login, expected_limit),
        ),
        "ROLE_CONNECTION_LIMIT_SAFE",
    )

    for role in PROTECTED_ROLES:

        require(
            scalar(
                cursor,
                """
                SELECT
                    NOT pg_has_role(
                        current_user, %s, 'MEMBER'
                    )
                    AND NOT pg_has_role(
                        current_user, %s, 'SET'
                    )
                    AND NOT pg_has_role(
                        current_user, %s, 'USAGE'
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
                    current_user, %s, 'EXECUTE'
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
                current_user, 'public', 'CREATE'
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


def check_transaction_security(cursor):

    require(
        scalar(
            cursor,
            """
            SELECT
                current_setting(
                    'transaction_read_only'
                ) = 'on'
                AND current_setting(
                    'statement_timeout'
                ) = '10s'
                AND current_setting(
                    'lock_timeout'
                ) = '3s'
                AND current_setting(
                    'idle_in_transaction_session_timeout'
                ) = '15s'
                AND current_setting(
                    'search_path'
                ) = ''
            """,
        ),
        "TRANSACTION_SECURITY_SAFE",
    )


def check_wallet_read_denied(connection):

    # No wallet rows are requested.
    # A nested transaction isolates the expected error.

    denied = False

    try:

        with connection.transaction():

            with connection.cursor() as cursor:

                cursor.execute(
                    """
                    SELECT id
                    FROM public.bot_state
                    WHERE false
                    """
                )

    except psycopg.errors.InsufficientPrivilege:

        denied = True

    require(
        denied,
        "ACTUAL_WALLET_READ_DENIED",
    )


def run_authentication():

    validate_configuration()

    if os.environ.get(
        "DOGE_DB_TEST_APPROVAL"
    ) != "ALLOW_ONE_AUTH_TEST":

        print("TEST_NOT_AUTHORIZED")
        return 1

    password = os.environ.pop(
        "DOGE_PROBE_DB_PASSWORD",
        None,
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

        parameters = connection_parameters(password)

        try:

            connection = psycopg.connect(
                **parameters
            )

        finally:

            parameters.clear()
            password = None

        require(
            bool(connection.pgconn.ssl_in_use),
            "CLIENT_TLS_ACTIVE",
        )

        print(
            "TLS_VERIFY_FULL_REQUIRED",
            flush=True,
        )

        with connection.cursor() as cursor:

            cursor.execute("BEGIN READ ONLY")

            cursor.execute(
                "SET LOCAL statement_timeout = '10s'"
            )

            cursor.execute(
                "SET LOCAL lock_timeout = '3s'"
            )

            cursor.execute(
                "SET LOCAL idle_in_transaction_session_timeout = '15s'"
            )

            cursor.execute(
                "SET LOCAL search_path TO ''"
            )

            check_transaction_security(cursor)

            check_identity(cursor, LOGIN_ROLE)

            check_role_security(
                cursor,
                LOGIN_ROLE,
            )

            check_production_permissions(cursor)

            check_wallet_read_denied(connection)

            require(
                scalar(
                    cursor,
                    """
                    SELECT
                        pg_has_role(
                            current_user, %s, 'SET'
                        )
                        AND NOT pg_has_role(
                            current_user, %s, 'USAGE'
                        )
                    """,
                    (WORKER_ROLE, WORKER_ROLE),
                ),
                "SELECTIVE_WORKER_MEMBERSHIP",
            )

            cursor.execute(
                "SET LOCAL ROLE doge_probe_worker"
            )

            check_identity(cursor, WORKER_ROLE)

            check_transaction_security(cursor)

            check_role_security(
                cursor,
                WORKER_ROLE,
            )

            check_production_permissions(cursor)

            check_wallet_read_denied(connection)

            cursor.execute("RESET ROLE")

            check_identity(cursor, LOGIN_ROLE)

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
                    print("CONNECTION_CLOSE_UNCONFIRMED")


class OfflinePreflightTests(unittest.TestCase):

    def test_01_configuration(self):

        validate_configuration()

    def test_02_tls_verification(self):

        params = connection_parameters(
            "OFFLINE_TEST_ONLY"
        )

        self.assertEqual(
            params["sslmode"],
            "verify-full",
        )

    def test_03_gss_disabled(self):

        params = connection_parameters(
            "OFFLINE_TEST_ONLY"
        )

        self.assertEqual(
            params["gssencmode"],
            "disable",
        )

    def test_04_endpoint(self):

        params = connection_parameters(
            "OFFLINE_TEST_ONLY"
        )

        self.assertEqual(params["host"], HOST)
        self.assertEqual(params["port"], 5432)
        self.assertEqual(params["user"], USERNAME)

    def test_05_timeout(self):

        params = connection_parameters(
            "OFFLINE_TEST_ONLY"
        )

        self.assertEqual(
            params["connect_timeout"],
            10,
        )

    def test_06_missing_password(self):

        with self.assertRaises(SafetyError):

            connection_parameters("")

    def test_07_missing_approval(self):

        with patch.dict(
            os.environ,
            {},
            clear=True,
        ):

            with patch.object(
                psycopg,
                "connect",
            ) as connect:

                self.assertEqual(
                    run_authentication(),
                    1,
                )

                connect.assert_not_called()

    def test_08_missing_secret(self):

        with patch.dict(
            os.environ,
            {
                "DOGE_DB_TEST_APPROVAL":
                    "ALLOW_ONE_AUTH_TEST"
            },
            clear=True,
        ):

            with patch.object(
                psycopg,
                "connect",
            ) as connect:

                self.assertEqual(
                    run_authentication(),
                    1,
                )

                connect.assert_not_called()

    def test_09_missing_certificate(self):

        with patch.dict(
            os.environ,
            {
                "DOGE_DB_TEST_APPROVAL":
                    "ALLOW_ONE_AUTH_TEST",
                "DOGE_PROBE_DB_PASSWORD":
                    "OFFLINE_TEST_ONLY",
            },
            clear=True,
        ):

            with patch(
                "os.path.isfile",
                return_value=False,
            ):

                with patch.object(
                    psycopg,
                    "connect",
                ) as connect:

                    self.assertEqual(
                        run_authentication(),
                        1,
                    )

                    connect.assert_not_called()

    def test_10_single_failed_attempt(self):

        with patch.dict(
            os.environ,
            {
                "DOGE_DB_TEST_APPROVAL":
                    "ALLOW_ONE_AUTH_TEST",
                "DOGE_PROBE_DB_PASSWORD":
                    "OFFLINE_TEST_ONLY",
            },
            clear=True,
        ):

            with patch(
                "os.path.isfile",
                return_value=True,
            ):

                with patch.object(
                    psycopg,
                    "connect",
                    side_effect=RuntimeError(
                        "OFFLINE_SIMULATION"
                    ),
                ) as connect:

                    self.assertEqual(
                        run_authentication(),
                        1,
                    )

                    connect.assert_called_once()


def run_offline_preflight():

    if os.environ.get("DOGE_PROBE_DB_PASSWORD"):

        print("OFFLINE_TEST_REJECTED_SECRET_PRESENT")
        return 1

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        OfflinePreflightTests
    )

    result = unittest.TextTestRunner(
        verbosity=2
    ).run(suite)

    if not result.wasSuccessful():
        return 1

    if result.testsRun != 10:
        return 1

    if result.skipped or result.expectedFailures:
        return 1

    print("OFFLINE_PREFLIGHT_SUCCESS")
    print("OFFLINE_TESTS_PASSED: 10/10")
    print("REAL_DATABASE_CONNECTIONS: ZERO")

    return 0


def main():

    print(
        f"DOGE AI SCALPER PRO AUTH TEST V{VERSION}",
        flush=True,
    )

    if sys.argv[1:] == ["--offline"]:

        return run_offline_preflight()

    if sys.argv[1:] == ["--auth"]:

        return run_authentication()

    print("EXPLICIT_TEST_MODE_REQUIRED")

    return 1


if __name__ == "__main__":

    sys.exit(main())
