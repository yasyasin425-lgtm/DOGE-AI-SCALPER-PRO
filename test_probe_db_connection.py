
"""
DOGE AI SCALPER PRO
ISOLATED DATABASE AUTHENTICATION TEST
Version 1.4

PREPARATION MODE
Real authentication remains hard locked.
No market requests.
No financial writes.
No automatic retries.
"""

import os
import sys
import io
import unittest

from contextlib import redirect_stdout
from unittest.mock import Mock, MagicMock, patch

import psycopg


# ==========================================
# 1. CONFIGURATION
# ==========================================

VERSION = "1.4"

HOST = "aws-1-eu-west-2.pooler.supabase.com"
PORT = 5432
DATABASE = "postgres"

LOGIN_ROLE = "doge_probe_login"
WORKER_ROLE = "doge_probe_worker"

USERNAME = "doge_probe_login.lfsvkgbbulorwpsjsfbk"

SSL_ROOT_CERT = "/etc/ssl/certs/ca-certificates.crt"

REAL_AUTH_ENABLED = False
RELOCK_MECHANISM_VERIFIED = False

REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False
AUTOMATIC_RETRIES = False

EXPECTED_TEST_COUNT = 40

APPROVAL_CODE = "ALLOW_ONE_AUTH_TEST"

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

FORBIDDEN_ENVIRONMENT = (
    "SUPABASE_URL",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_URL_V2",
    "SUPABASE_SERVICE_ROLE_KEY_V2",
    "DOGE_PAPER_ACTIVATION",
    "DOGE_MARKET_START",
)


# ==========================================
# 2. SAFETY UTILITIES
# ==========================================

class SafetyError(Exception):
    pass


def require(condition, label):

    if condition is not True:
        raise SafetyError(label)

    print(f"PASS: {label}", flush=True)


def scalar(cursor, query, params=None):

    cursor.execute(query, params)

    row = cursor.fetchone()

    if row is None or len(row) != 1:
        raise SafetyError("INVALID_QUERY_RESULT")

    return row[0]


def validate_configuration():

    require(
        REAL_AUTH_ENABLED is False
        and RELOCK_MECHANISM_VERIFIED is False
        and REAL_MARKET_ENABLED is False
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
        USERNAME ==
        "doge_probe_login.lfsvkgbbulorwpsjsfbk",
        "EXPECTED_AUTHENTICATION_IDENTITY",
    )


def validate_environment():

    require(
        not any(
            os.environ.get(name)
            for name in FORBIDDEN_ENVIRONMENT
        ),
        "PRODUCTION_CREDENTIALS_ABSENT",
    )

    require(
        not any(
            name.startswith("PG")
            for name in os.environ
        ),
        "LIBPQ_ENVIRONMENT_OVERRIDES_ABSENT",
    )


def connection_parameters(password):

    if (
        not isinstance(password, str)
        or not password
        or "\x00" in password
    ):
        raise SafetyError("INVALID_PASSWORD_SECRET")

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


# ==========================================
# 3. DATABASE IDENTITY
# ==========================================

def check_identity(cursor, expected_role):

    cursor.execute(
        "SELECT current_user, session_user"
    )

    row = cursor.fetchone()

    require(
        row == (expected_role, LOGIN_ROLE),
        "DATABASE_IDENTITY_CORRECT",
    )


def check_database_version(cursor):

    require(
        scalar(
            cursor,
            """
            SELECT
                current_database() = 'postgres'
                AND current_setting(
                    'server_version_num'
                )::integer >= 170000
                AND current_setting(
                    'server_version_num'
                )::integer < 180000
            """,
        ),
        "DATABASE_VERSION_AND_NAME_SAFE",
    )


# ==========================================
# 4. ROLE SECURITY
# ==========================================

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
                    NOT pg_catalog.pg_has_role(
                        current_user, %s, 'MEMBER'
                    )
                    AND NOT pg_catalog.pg_has_role(
                        current_user, %s, 'SET'
                    )
                    AND NOT pg_catalog.pg_has_role(
                        current_user, %s, 'USAGE'
                    )
                """,
                (role, role, role),
            ),
            f"PRIVILEGED_ROLE_BLOCKED:{role}",
        )

    require(
        scalar(
            cursor,
            """
            SELECT NOT EXISTS (
                SELECT 1
                FROM pg_catalog.pg_auth_members m
                JOIN pg_catalog.pg_roles r
                  ON r.oid = m.member
                WHERE r.rolname = current_user
                  AND m.admin_option
            )
            """,
        ),
        "ROLE_ADMIN_OPTION_BLOCKED",
    )


def check_worker_membership(cursor):

    require(
        scalar(
            cursor,
            """
            SELECT
                count(*) = 1
                AND coalesce(
                    bool_and(
                        NOT m.admin_option
                        AND NOT m.inherit_option
                        AND m.set_option
                    ),
                    false
                )
            FROM pg_catalog.pg_auth_members m
            JOIN pg_catalog.pg_roles parent
              ON parent.oid = m.roleid
            JOIN pg_catalog.pg_roles member
              ON member.oid = m.member
            WHERE parent.rolname = %s
              AND member.rolname = %s
            """,
            (WORKER_ROLE, LOGIN_ROLE),
        ),
        "EXACT_WORKER_MEMBERSHIP_SAFE",
    )

    require(
        scalar(
            cursor,
            """
            SELECT
                pg_catalog.pg_has_role(
                    current_user, %s, 'SET'
                )
                AND NOT pg_catalog.pg_has_role(
                    current_user, %s, 'USAGE'
                )
            """,
            (WORKER_ROLE, WORKER_ROLE),
        ),
        "SELECTIVE_WORKER_MEMBERSHIP",
    )


def check_all_parent_memberships(cursor):

    require(
        scalar(
            cursor,
            """
            SELECT
                count(*) = 1
                AND coalesce(
                    bool_and(
                        member.rolname = %s
                        AND parent.rolname = %s
                        AND NOT m.admin_option
                        AND NOT m.inherit_option
                        AND m.set_option
                    ),
                    false
                )
            FROM pg_catalog.pg_auth_members m
            JOIN pg_catalog.pg_roles member
              ON member.oid = m.member
            JOIN pg_catalog.pg_roles parent
              ON parent.oid = m.roleid
            WHERE member.rolname IN (%s, %s)
            """,
            (
                LOGIN_ROLE,
                WORKER_ROLE,
                LOGIN_ROLE,
                WORKER_ROLE,
            ),
        ),
        "ALL_PARENT_MEMBERSHIPS_SAFE",
    )


# ==========================================
# 5. PRODUCTION PERMISSIONS
# ==========================================

def check_production_permissions(cursor):

    for function in PRODUCTION_FUNCTIONS:

        require(
            scalar(
                cursor,
                """
                SELECT NOT
                    pg_catalog.has_function_privilege(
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
                    NOT pg_catalog.has_any_column_privilege(
                        current_user,
                        %s,
                        'SELECT,INSERT,UPDATE,REFERENCES'
                    )
                    AND NOT pg_catalog.has_table_privilege(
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
            SELECT NOT EXISTS (
                SELECT 1
                FROM pg_catalog.pg_namespace n
                WHERE pg_catalog.has_schema_privilege(
                    current_user, n.oid, 'CREATE'
                )
            )
            """,
        ),
        "SCHEMA_CREATION_BLOCKED",
    )

    require(
        scalar(
            cursor,
            """
            SELECT NOT
                pg_catalog.has_database_privilege(
                    current_user,
                    current_database(),
                    'CREATE'
                )
            """,
        ),
        "DATABASE_CREATE_BLOCKED",
    )


# ==========================================
# 6. EXPANDED OBJECT PERMISSIONS
# ==========================================

def check_application_functions(cursor):

    require(
        scalar(
            cursor,
            """
            SELECT NOT EXISTS (
                SELECT 1
                FROM pg_catalog.pg_proc p
                JOIN pg_catalog.pg_namespace n
                  ON n.oid = p.pronamespace
                WHERE n.nspname NOT IN (
                    'pg_catalog',
                    'information_schema'
                )
                AND n.nspname NOT LIKE 'pg_toast%'
                AND n.nspname NOT LIKE 'pg_temp_%'
                AND pg_catalog.has_schema_privilege(
                    current_user, n.oid, 'USAGE'
                )
                AND pg_catalog.has_function_privilege(
                    current_user, p.oid, 'EXECUTE'
                )
            )
            """,
        ),
        "DIRECT_APPLICATION_FUNCTION_ACCESS_BLOCKED",
    )


def check_application_tables(cursor):

    require(
        scalar(
            cursor,
            """
            WITH relations AS MATERIALIZED (
                SELECT c.oid, n.oid AS schema_oid
                FROM pg_catalog.pg_class c
                JOIN pg_catalog.pg_namespace n
                  ON n.oid = c.relnamespace
                WHERE c.relkind IN (
                    'r', 'p', 'v', 'm', 'f'
                )
                AND n.nspname NOT IN (
                    'pg_catalog',
                    'information_schema'
                )
                AND n.nspname NOT LIKE 'pg_toast%'
                AND n.nspname NOT LIKE 'pg_temp_%'
            )
            SELECT NOT EXISTS (
                SELECT 1
                FROM relations r
                WHERE pg_catalog.has_schema_privilege(
                    current_user,
                    r.schema_oid,
                    'USAGE'
                )
                AND (
                    pg_catalog.has_table_privilege(
                        current_user,
                        r.oid,
                        'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'
                    )
                    OR pg_catalog.has_any_column_privilege(
                        current_user,
                        r.oid,
                        'SELECT,INSERT,UPDATE,REFERENCES'
                    )
                )
            )
            """,
        ),
        "DIRECT_APPLICATION_TABLE_ACCESS_BLOCKED",
    )


def check_application_sequences(cursor):

    require(
        scalar(
            cursor,
            """
            WITH sequences AS MATERIALIZED (
                SELECT c.oid, n.oid AS schema_oid
                FROM pg_catalog.pg_class c
                JOIN pg_catalog.pg_namespace n
                  ON n.oid = c.relnamespace
                WHERE c.relkind = 'S'
                AND n.nspname NOT IN (
                    'pg_catalog',
                    'information_schema'
                )
                AND n.nspname NOT LIKE 'pg_toast%'
                AND n.nspname NOT LIKE 'pg_temp_%'
            )
            SELECT NOT EXISTS (
                SELECT 1
                FROM sequences s
                WHERE pg_catalog.has_schema_privilege(
                    current_user,
                    s.schema_oid,
                    'USAGE'
                )
                AND pg_catalog.has_sequence_privilege(
                    current_user,
                    s.oid,
                    'USAGE,SELECT,UPDATE'
                )
            )
            """,
        ),
        "DIRECT_APPLICATION_SEQUENCE_ACCESS_BLOCKED",
    )


def check_expanded_permissions(cursor):

    check_application_functions(cursor)
    check_application_tables(cursor)
    check_application_sequences(cursor)


# ==========================================
# 7. TRANSACTION SECURITY
# ==========================================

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
                ) IN ('', '""')
                AND pg_catalog.current_schemas(false)
                    = ARRAY[]::name[]
            """,
        ),
        "TRANSACTION_SECURITY_SAFE",
    )


def check_wallet_read_denied(cursor):

    cursor.execute(
        "SAVEPOINT wallet_access_test"
    )

    denied = False

    try:

        cursor.execute(
            """
            SELECT id
            FROM public.bot_state
            WHERE false
            """
        )

    except psycopg.errors.InsufficientPrivilege:

        denied = True

    finally:

        cursor.execute(
            "ROLLBACK TO SAVEPOINT wallet_access_test"
        )

        cursor.execute(
            "RELEASE SAVEPOINT wallet_access_test"
        )

    require(
        denied,
        "ACTUAL_WALLET_READ_DENIED",
    )


# ==========================================
# 8. CONNECTION INSPECTION
# ==========================================

def inspect_connection(connection):

    require(
        connection.pgconn.ssl_in_use is True,
        "CLIENT_TLS_ACTIVE",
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
        check_database_version(cursor)
        check_identity(cursor, LOGIN_ROLE)
        check_role_security(cursor, LOGIN_ROLE)

        check_all_parent_memberships(cursor)
        check_worker_membership(cursor)

        check_production_permissions(cursor)
        check_expanded_permissions(cursor)
        check_wallet_read_denied(cursor)

        cursor.execute(
            "SET LOCAL ROLE doge_probe_worker"
        )

        check_identity(cursor, WORKER_ROLE)
        check_transaction_security(cursor)
        check_role_security(cursor, WORKER_ROLE)

        check_all_parent_memberships(cursor)
        check_production_permissions(cursor)
        check_expanded_permissions(cursor)
        check_wallet_read_denied(cursor)

        cursor.execute("RESET ROLE")

        check_identity(cursor, LOGIN_ROLE)

        cursor.execute("ROLLBACK")


# ==========================================
# 9. REAL AUTHENTICATION GATE
# ==========================================

def real_authentication_gate():

    # Permanent preparation-stage hard lock.
    # Do not remove before independent review
    # and explicit user authorization.

    raise SafetyError(
        "REAL_AUTHENTICATION_HARD_LOCKED"
    )


def run_real_authentication():

    # No secret is retrieved.
    # No connector is invoked.
    # No database connection is attempted.

    try:

        real_authentication_gate()

    except Exception:

        print("REAL_AUTHENTICATION_HARD_LOCKED")
        return 1

    # Fail closed even if the gate is
    # accidentally changed to return.

    print("REAL_AUTHENTICATION_NOT_IMPLEMENTED")
    return 1


# ==========================================
# 10. OFFLINE AUTHENTICATION SIMULATION
# ==========================================

def run_authentication(connector=None):

    connection = None

    try:

        validate_configuration()

        if connector is None:

            return run_real_authentication()

        if not isinstance(connector, Mock):

            print("NON_MOCK_CONNECTOR_REJECTED")
            return 1

        validate_environment()

        if os.environ.get(
            "DOGE_DB_TEST_APPROVAL"
        ) != APPROVAL_CODE:

            print("TEST_NOT_AUTHORIZED")
            return 1

        password = os.environ.pop(
            "DOGE_PROBE_DB_PASSWORD",
            None,
        )

        if password not in (
            "OFFLINE_TEST_ONLY",
            "OFFLINE_PRIVATE_SECRET",
        ):

            print("NON_TEST_SECRET_REJECTED")
            return 1

        if not os.path.isfile(SSL_ROOT_CERT):

            print("TRUSTED_CA_FILE_MISSING")
            return 1

        parameters = connection_parameters(password)

        try:

            connection = connector(**parameters)

        finally:

            parameters.clear()
            password = None

        if not isinstance(connection, Mock):

            raise SafetyError(
                "NON_MOCK_CONNECTION_REJECTED"
            )

        inspect_connection(connection)

        connection.close()

        require(
            connection.closed is True,
            "CONNECTION_CLOSED",
        )

        print("SIMULATED_AUTHENTICATION_SUCCESS")
        print("REAL_MARKET_REQUESTS: ZERO")
        print("FINANCIAL_WRITES: ZERO")
        print("PRODUCTION_RPC_CALLS: ZERO")

        return 0

    except SafetyError:

        # Never print exception contents.

        print("SAFETY_TEST_FAILED")
        return 1

    except Exception:

        # No exception messages or tracebacks
        # are emitted by this execution path.

        print("DATABASE_AUTH_TEST_FAILED")
        return 1

    finally:

        if isinstance(connection, Mock):

            try:

                if connection.closed is not True:

                    connection.close()

            except Exception:

                print(
                    "CONNECTION_CLOSE_UNCONFIRMED"
                )


# ==========================================
# 11. OFFLINE TEST SUITE
# ==========================================

class OfflinePreflightTests(unittest.TestCase):

    def simulated_connection(self):

        connection = MagicMock()
        cursor = MagicMock()

        connection.closed = False
        connection.pgconn.ssl_in_use = True

        connection.cursor.return_value.__enter__.return_value = cursor

        state = {"role": LOGIN_ROLE}

        def execute(query, params=None):

            normalized = " ".join(query.split())

            if normalized == "SET LOCAL ROLE doge_probe_worker":

                state["role"] = WORKER_ROLE

            elif normalized == "RESET ROLE":

                state["role"] = LOGIN_ROLE

            elif normalized.startswith(
                "SELECT id FROM public.bot_state"
            ):

                raise psycopg.errors.InsufficientPrivilege(
                    "OFFLINE_EXPECTED_DENIAL"
                )

            if normalized == "SELECT current_user, session_user":

                cursor.fetchone.return_value = (
                    state["role"],
                    LOGIN_ROLE,
                )

            else:

                cursor.fetchone.return_value = (True,)

        def close():

            connection.closed = True

        cursor.execute.side_effect = execute
        connection.close.side_effect = close

        return connection, cursor

    def run_simulated(self, connector, env=None, ca=True):

        if env is None:

            env = {
                "DOGE_DB_TEST_APPROVAL":
                    APPROVAL_CODE,

                "DOGE_PROBE_DB_PASSWORD":
                    "OFFLINE_TEST_ONLY",
            }

        with patch.dict(
            os.environ,
            env,
            clear=True,
        ):

            with patch(
                "os.path.isfile",
                return_value=ca,
            ):

                return run_authentication(connector)

    # --------------------------------------
    # Tests 01-10
    # --------------------------------------

    def test_01_configuration(self):

        validate_configuration()

    def test_02_tls_verification(self):

        params = connection_parameters("OFFLINE")

        self.assertEqual(
            params["sslmode"],
            "verify-full",
        )

    def test_03_gss_disabled(self):

        self.assertEqual(
            connection_parameters("OFFLINE")["gssencmode"],
            "disable",
        )

    def test_04_endpoint(self):

        params = connection_parameters("OFFLINE")

        self.assertEqual(params["host"], HOST)
        self.assertEqual(params["port"], PORT)
        self.assertEqual(params["user"], USERNAME)
        self.assertEqual(params["dbname"], DATABASE)

    def test_05_timeout(self):

        self.assertEqual(
            connection_parameters("OFFLINE")["connect_timeout"],
            10,
        )

    def test_06_missing_password(self):

        with self.assertRaises(SafetyError):

            connection_parameters("")

    def test_07_missing_approval(self):

        connector = Mock()

        self.assertEqual(
            self.run_simulated(connector, env={}),
            1,
        )

        connector.assert_not_called()

    def test_08_missing_secret(self):

        connector = Mock()

        self.assertEqual(
            self.run_simulated(
                connector,
                env={
                    "DOGE_DB_TEST_APPROVAL":
                        APPROVAL_CODE,
                },
            ),
            1,
        )

        connector.assert_not_called()

    def test_09_missing_certificate(self):

        connector = Mock()

        self.assertEqual(
            self.run_simulated(connector, ca=False),
            1,
        )

        connector.assert_not_called()

    def test_10_single_failed_attempt(self):

        connector = Mock(
            side_effect=RuntimeError("OFFLINE_FAILURE")
        )

        self.assertEqual(
            self.run_simulated(connector),
            1,
        )

        connector.assert_called_once()

    # --------------------------------------
    # Tests 11-20
    # --------------------------------------

    def test_11_real_auth_hard_locked(self):

        self.assertEqual(
            run_authentication(),
            1,
        )

    def test_12_non_mock_connector_rejected(self):

        self.assertEqual(
            self.run_simulated(lambda **kwargs: None),
            1,
        )

    def test_13_successful_simulated_auth(self):

        connection, cursor = self.simulated_connection()

        connector = Mock(return_value=connection)

        self.assertEqual(
            self.run_simulated(connector),
            0,
        )

        connector.assert_called_once()

        self.assertTrue(connection.closed)

    def test_14_tls_inactive_rejected(self):

        connection, cursor = self.simulated_connection()

        connection.pgconn.ssl_in_use = False

        self.assertEqual(
            self.run_simulated(
                Mock(return_value=connection)
            ),
            1,
        )

        self.assertTrue(connection.closed)

        cursor.execute.assert_not_called()

    def test_15_identity_mismatch(self):

        cursor = MagicMock()

        cursor.fetchone.return_value = (
            "unexpected_role",
            LOGIN_ROLE,
        )

        with self.assertRaises(SafetyError):

            check_identity(cursor, LOGIN_ROLE)

    def test_16_transaction_security_rejected(self):

        cursor = MagicMock()

        cursor.fetchone.return_value = (False,)

        with self.assertRaises(SafetyError):

            check_transaction_security(cursor)

    def test_17_admin_option_rejected(self):

        cursor = MagicMock()

        cursor.fetchone.side_effect = [
            (True,),
            (True,),
            *[(True,)] * len(PROTECTED_ROLES),
            (False,),
        ]

        with self.assertRaisesRegex(
            SafetyError,
            "ROLE_ADMIN_OPTION_BLOCKED",
        ):

            check_role_security(cursor, LOGIN_ROLE)

    def test_18_membership_rejected(self):

        cursor = MagicMock()

        cursor.fetchone.return_value = (False,)

        with self.assertRaises(SafetyError):

            check_worker_membership(cursor)

    def test_19_wallet_denial_savepoint(self):

        connection, cursor = self.simulated_connection()

        check_wallet_read_denied(cursor)

        queries = [
            call.args[0].strip()
            for call in cursor.execute.call_args_list
        ]

        self.assertIn(
            "SAVEPOINT wallet_access_test",
            queries,
        )

        self.assertIn(
            "ROLLBACK TO SAVEPOINT wallet_access_test",
            queries,
        )

        self.assertIn(
            "RELEASE SAVEPOINT wallet_access_test",
            queries,
        )

    def test_20_unexpected_wallet_access_rejected(self):

        cursor = MagicMock()

        with self.assertRaisesRegex(
            SafetyError,
            "ACTUAL_WALLET_READ_DENIED",
        ):

            check_wallet_read_denied(cursor)

    # --------------------------------------
    # Tests 21-25
    # --------------------------------------

    def test_21_unexpected_wallet_error_rejected(self):

        cursor = MagicMock()

        cursor.execute.side_effect = [
            None,
            RuntimeError("UNEXPECTED_ERROR"),
            None,
            None,
        ]

        with self.assertRaises(RuntimeError):

            check_wallet_read_denied(cursor)

    def test_22_connection_closed_after_failure(self):

        connection, cursor = self.simulated_connection()

        cursor.execute.side_effect = RuntimeError(
            "OFFLINE_QUERY_FAILURE"
        )

        self.assertEqual(
            self.run_simulated(
                Mock(return_value=connection)
            ),
            1,
        )

        connection.close.assert_called_once()

        self.assertTrue(connection.closed)

    def test_23_secret_not_printed(self):

        output = io.StringIO()

        connector = Mock(
            side_effect=RuntimeError(
                "OFFLINE_PRIVATE_SECRET"
            )
        )

        with redirect_stdout(output):

            result = self.run_simulated(
                connector,
                env={
                    "DOGE_DB_TEST_APPROVAL":
                        APPROVAL_CODE,

                    "DOGE_PROBE_DB_PASSWORD":
                        "OFFLINE_PRIVATE_SECRET",
                },
            )

        self.assertEqual(result, 1)

        self.assertNotIn(
            "OFFLINE_PRIVATE_SECRET",
            output.getvalue(),
        )

    def test_24_read_only_and_role_sequence(self):

        connection, cursor = self.simulated_connection()

        self.assertEqual(
            self.run_simulated(
                Mock(return_value=connection)
            ),
            0,
        )

        queries = [
            " ".join(call.args[0].split())
            for call in cursor.execute.call_args_list
        ]

        self.assertEqual(
            queries[0],
            "BEGIN READ ONLY",
        )

        self.assertLess(
            queries.index(
                "SET LOCAL ROLE doge_probe_worker"
            ),
            queries.index("RESET ROLE"),
        )

        self.assertEqual(
            queries[-1],
            "ROLLBACK",
        )

        self.assertNotIn("COMMIT", queries)

    def test_25_production_rpc_denial(self):

        cursor = MagicMock()

        cursor.fetchone.return_value = (False,)

        with self.assertRaisesRegex(
            SafetyError,
            "RPC_BLOCKED",
        ):

            check_production_permissions(cursor)

    # --------------------------------------
    # New V1.4 tests: 26-40
    # --------------------------------------

    def test_26_real_gate_locked(self):

        with self.assertRaisesRegex(
            SafetyError,
            "REAL_AUTHENTICATION_HARD_LOCKED",
        ):

            real_authentication_gate()

    def test_27_real_auth_with_approval_still_locked(self):

        with patch.dict(
            os.environ,
            {
                "DOGE_DB_TEST_APPROVAL":
                    APPROVAL_CODE,
                "DOGE_PROBE_DB_PASSWORD":
                    "OFFLINE_TEST_ONLY",
            },
            clear=True,
        ):

            self.assertEqual(
                run_real_authentication(),
                1,
            )

            self.assertEqual(
                os.environ.get(
                    "DOGE_PROBE_DB_PASSWORD"
                ),
                "OFFLINE_TEST_ONLY",
            )

    def test_28_gate_return_still_fails_closed(self):

        with patch.object(
            sys.modules[__name__],
            "real_authentication_gate",
            return_value=None,
        ):

            self.assertEqual(
                run_real_authentication(),
                1,
            )

    def test_29_non_test_secret_rejected(self):

        connector = Mock()

        self.assertEqual(
            self.run_simulated(
                connector,
                env={
                    "DOGE_DB_TEST_APPROVAL":
                        APPROVAL_CODE,
                    "DOGE_PROBE_DB_PASSWORD":
                        "UNAPPROVED_TEST_VALUE",
                },
            ),
            1,
        )

        connector.assert_not_called()

    def test_30_production_credentials_rejected(self):

        for name in FORBIDDEN_ENVIRONMENT:

            with self.subTest(name=name):

                connector = Mock()

                self.assertEqual(
                    self.run_simulated(
                        connector,
                        env={
                            "DOGE_DB_TEST_APPROVAL":
                                APPROVAL_CODE,
                            "DOGE_PROBE_DB_PASSWORD":
                                "OFFLINE_TEST_ONLY",
                            name: "OFFLINE_FORBIDDEN",
                        },
                    ),
                    1,
                )

                connector.assert_not_called()

    def test_31_libpq_override_rejected(self):

        connector = Mock()

        self.assertEqual(
            self.run_simulated(
                connector,
                env={
                    "DOGE_DB_TEST_APPROVAL":
                        APPROVAL_CODE,
                    "DOGE_PROBE_DB_PASSWORD":
                        "OFFLINE_TEST_ONLY",
                    "PGHOST": "invalid.example",
                },
            ),
            1,
        )

        connector.assert_not_called()

    def test_32_database_version_rejected(self):

        cursor = MagicMock()
        cursor.fetchone.return_value = (False,)

        with self.assertRaisesRegex(
            SafetyError,
            "DATABASE_VERSION_AND_NAME_SAFE",
        ):

            check_database_version(cursor)

    def test_33_unexpected_parent_membership(self):

        cursor = MagicMock()
        cursor.fetchone.return_value = (False,)

        with self.assertRaisesRegex(
            SafetyError,
            "ALL_PARENT_MEMBERSHIPS_SAFE",
        ):

            check_all_parent_memberships(cursor)

    def test_34_application_function_access(self):

        cursor = MagicMock()
        cursor.fetchone.return_value = (False,)

        with self.assertRaisesRegex(
            SafetyError,
            "DIRECT_APPLICATION_FUNCTION_ACCESS_BLOCKED",
        ):

            check_application_functions(cursor)

    def test_35_application_table_access(self):

        cursor = MagicMock()
        cursor.fetchone.return_value = (False,)

        with self.assertRaisesRegex(
            SafetyError,
            "DIRECT_APPLICATION_TABLE_ACCESS_BLOCKED",
        ):

            check_application_tables(cursor)

    def test_36_application_sequence_access(self):

        cursor = MagicMock()
        cursor.fetchone.return_value = (False,)

        with self.assertRaisesRegex(
            SafetyError,
            "DIRECT_APPLICATION_SEQUENCE_ACCESS_BLOCKED",
        ):

            check_application_sequences(cursor)

    def test_37_schema_usage_checks_present(self):

        cursor = MagicMock()
        cursor.fetchone.return_value = (True,)

        check_expanded_permissions(cursor)

        queries = [
            call.args[0]
            for call in cursor.execute.call_args_list
        ]

        self.assertEqual(len(queries), 3)

        for query in queries:

            self.assertIn(
                "has_schema_privilege",
                query,
            )

            self.assertIn("'USAGE'", query)

    def test_38_safety_error_secret_not_printed(self):

        output = io.StringIO()

        connector = Mock(
            side_effect=SafetyError(
                "OFFLINE_PRIVATE_SECRET"
            )
        )

        with redirect_stdout(output):

            result = self.run_simulated(connector)

        self.assertEqual(result, 1)

        self.assertNotIn(
            "OFFLINE_PRIVATE_SECRET",
            output.getvalue(),
        )

    def test_39_invalid_scalar_result(self):

        cursor = MagicMock()

        for value in (None, (), (True, False)):

            cursor.fetchone.return_value = value

            with self.assertRaises(SafetyError):

                scalar(cursor, "SELECT true")

    def test_40_expanded_checks_both_roles(self):

        connection, cursor = self.simulated_connection()

        with patch.object(
            sys.modules[__name__],
            "check_expanded_permissions",
            wraps=check_expanded_permissions,
        ) as expanded:

            self.assertEqual(
                self.run_simulated(
                    Mock(return_value=connection)
                ),
                0,
            )

            self.assertEqual(
                expanded.call_count,
                2,
            )

        self.assertTrue(connection.closed)


# ==========================================
# 12. OFFLINE EXECUTION
# ==========================================

def run_offline_preflight():

    if os.environ.get("DOGE_PROBE_DB_PASSWORD"):

        print("OFFLINE_TEST_REJECTED_SECRET_PRESENT")

        return 1

    try:

        validate_configuration()
        validate_environment()

    except Exception:

        print("OFFLINE_ENVIRONMENT_REJECTED")
        return 1

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        OfflinePreflightTests
    )

    with patch.object(
        psycopg,
        "connect",
        side_effect=SafetyError(
            "REAL_DATABASE_CONNECTION_FORBIDDEN"
        ),
    ) as real_connect:

        result = unittest.TextTestRunner(
            verbosity=2
        ).run(suite)

        if real_connect.call_count != 0:

            print("REAL_CONNECT_ATTEMPT_DETECTED")

            return 1

    if not result.wasSuccessful():

        return 1

    if result.testsRun != EXPECTED_TEST_COUNT:

        print("UNEXPECTED_TEST_COUNT")

        return 1

    if result.skipped or result.expectedFailures:

        return 1

    print("OFFLINE_PREFLIGHT_SUCCESS")

    print(
        f"OFFLINE_TESTS_PASSED: "
        f"{EXPECTED_TEST_COUNT}/{EXPECTED_TEST_COUNT}"
    )

    print("REAL_DATABASE_CONNECTIONS: ZERO")
    print("REAL_AUTHENTICATION_HARD_LOCKED")
    print("RELOCK_MECHANISM_NOT_YET_VERIFIED")
    print("EXPANDED_PERMISSION_CHECKS_TESTED")
    print("PRODUCTION_CREDENTIALS_NOT_USED")
    print("REAL_MARKET_REQUESTS: ZERO")
    print("FINANCIAL_WRITES: ZERO")
    print("AUTH_SECURITY_V1_4_SUCCESS")

    return 0


# ==========================================
# 13. ENTRY POINT
# ==========================================

def main():

    print(
        f"DOGE AI SCALPER PRO AUTH TEST V{VERSION}",
        flush=True,
    )

    if sys.argv[1:] == ["--offline"]:

        return run_offline_preflight()

    if sys.argv[1:] == ["--auth"]:

        return run_real_authentication()

    print("EXPLICIT_TEST_MODE_REQUIRED")

    return 1


if __name__ == "__main__":

    sys.exit(main())
