
# File: probe_relock_local_v15.py
# Commit: Add isolated database relock module V1.5
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.7.2

"""
Isolated PostgreSQL TLS relock module V1.5.

Local integration only.
Production authentication remains disabled.
No production credentials.
No market requests.
No financial writes.
"""

import os
import sys
import time

from pathlib import Path
from dataclasses import dataclass

import psycopg

import probe_auth_local as auth
import probe_relock_guard as guard


# ==========================================
# 1. SECURITY CONFIGURATION
# ==========================================

VERSION = "1.5"

REAL_AUTH_ENABLED = False
REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False
PRODUCTION_RELOCK_ENABLED = False
AUTOMATIC_RETRIES = False

APPROVAL = "ALLOW_ISOLATED_RELOCK_TLS_V15"

APPROVAL_ENV = "DOGE_RELOCK_TLS_APPROVAL"

LOCAL_HOST = "localhost"

LOCAL_HOSTADDR = "127.0.0.1"

LOCAL_PORT = 55432

LOCAL_DATABASE = "postgres"

LOCAL_ADMIN = "postgres"

LOCAL_LOGIN = "doge_probe_login"

LOCAL_WORKER = "doge_probe_worker"

LOCAL_ADMIN_PASSWORD = (
    "LOCAL_ADMIN_V15_TEST_ONLY"
)

LOCAL_CA = Path(
    "/certificates/trusted-ca.crt"
)

SESSION_TERMINATION_TIMEOUT_MS = 5000

VERIFICATION_TIMEOUT_SECONDS = 10

POLL_INTERVAL_SECONDS = 0.1


# ==========================================
# 2. SECURITY ERRORS
# ==========================================

class LocalRelockError(Exception):

    pass


def require(condition, label):

    if condition is not True:

        raise LocalRelockError(label)


# ==========================================
# 3. IMMUTABLE RELOCK EVIDENCE
# ==========================================

@dataclass(frozen=True)
class RelockEvidence:

    role_locked: bool

    password_removed: bool

    password_expired: bool

    sessions_remaining: int

    authentication_denied: bool

    wallet_unchanged: bool

    terminated_sessions: int

    elapsed_seconds: float

    @property
    def verified(self):

        return (
            self.role_locked is True
            and self.password_removed is True
            and self.password_expired is True
            and self.sessions_remaining == 0
            and self.authentication_denied is True
            and self.wallet_unchanged is True
        )


# ==========================================
# 4. RUNTIME SECURITY VALIDATION
# ==========================================

def validate_runtime():

    auth.validate_configuration()

    auth.validate_environment()

    guard.validate_guard_configuration()

    require(
        all(
            flag is False
            for flag in (
                REAL_AUTH_ENABLED,
                REAL_MARKET_ENABLED,
                LIVE_TRADING_ENABLED,
                FINANCIAL_WRITES_ENABLED,
                PRODUCTION_RELOCK_ENABLED,
                AUTOMATIC_RETRIES
            )
        ),
        "UNSAFE_RELOCK_CONFIGURATION"
    )

    require(
        auth.LOCAL_AUTH_ENABLED is False,
        "LOCAL_AUTH_GATE_CHANGED"
    )

    require(
        guard.DATABASE_RELOCK_ENABLED is False,
        "ORIGINAL_GUARD_GATE_CHANGED"
    )

    require(
        os.environ.get(APPROVAL_ENV)
        == APPROVAL,
        "ISOLATED_RELOCK_APPROVAL_REQUIRED"
    )

    require(
        os.getuid() != 0,
        "ROOT_EXECUTION_REJECTED"
    )

    require(
        set(os.listdir("/sys/class/net"))
        == {"lo"},
        "NETWORK_ISOLATION_REQUIRED"
    )

    require(
        psycopg.pq.__impl__ == "binary",
        "BINARY_DRIVER_REQUIRED"
    )

    require(
        LOCAL_HOST == "localhost"
        and LOCAL_HOSTADDR == "127.0.0.1"
        and LOCAL_PORT == 55432
        and LOCAL_DATABASE == "postgres"
        and LOCAL_ADMIN == "postgres"
        and LOCAL_LOGIN == "doge_probe_login"
        and LOCAL_WORKER == "doge_probe_worker",
        "LOCAL_ENDPOINT_CHANGED"
    )

    auth.validate_root_certificate(
        LOCAL_CA
    )


# ==========================================
# 5. ADMINISTRATIVE TLS PARAMETERS
# ==========================================

def admin_parameters():

    validate_runtime()

    return {
        "host": LOCAL_HOST,
        "hostaddr": LOCAL_HOSTADDR,
        "port": LOCAL_PORT,
        "dbname": LOCAL_DATABASE,
        "user": LOCAL_ADMIN,
        "password": LOCAL_ADMIN_PASSWORD,
        "sslmode": "verify-full",
        "sslrootcert": str(LOCAL_CA),
        "gssencmode": "disable",
        "connect_timeout": 10,
        "autocommit": True,
        "application_name":
            "doge_isolated_relock_guard"
    }


# ==========================================
# 6. VERIFY LOCAL DATABASE IDENTITY
# ==========================================

def verify_admin_identity(connection):

    auth.check_tls(connection)

    require(
        connection.autocommit is True,
        "ADMIN_AUTOCOMMIT_REQUIRED"
    )

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT
                current_user,
                session_user,
                pg_catalog.current_database(),
                pg_catalog.host(
                    pg_catalog.inet_server_addr()
                ),
                pg_catalog.inet_server_port(),
                pg_catalog.current_setting(
                    'server_version_num'
                )::integer
            """
        )

        row = cursor.fetchone()

        require(
            row is not None
            and row[:5] == (
                LOCAL_ADMIN,
                LOCAL_ADMIN,
                LOCAL_DATABASE,
                LOCAL_HOSTADDR,
                LOCAL_PORT
            )
            and 170000 <= row[5] <= 179999,
            "ADMIN_DATABASE_IDENTITY_UNSAFE"
        )

        cursor.execute(
            """
            SELECT
                ssl,
                version,
                cipher
            FROM pg_catalog.pg_stat_ssl
            WHERE pid =
                pg_catalog.pg_backend_pid()
            """
        )

        row = cursor.fetchone()

        require(
            row is not None
            and row[0] is True
            and row[1] in (
                "TLSv1.2",
                "TLSv1.3"
            )
            and bool(row[2]),
            "ADMIN_TLS_NOT_VERIFIED"
        )

        cursor.execute(
            """
            SELECT
                pg_catalog.current_setting(
                    'listen_addresses'
                ) = '127.0.0.1'
                AND pg_catalog.current_setting(
                    'ssl'
                ) = 'on'
                AND pg_catalog.current_setting(
                    'ssl_min_protocol_version'
                ) = 'TLSv1.2'
            """
        )

        require(
            cursor.fetchone() == (True,),
            "SERVER_CONFIGURATION_UNSAFE"
        )

        cursor.execute(
            """
            SELECT rolsuper
            FROM pg_catalog.pg_roles
            WHERE rolname = current_user
            """
        )

        require(
            cursor.fetchone() == (True,),
            "LOCAL_ADMIN_PRIVILEGE_REQUIRED"
        )


# ==========================================
# 7. VERIFY ISOLATED TEST FIXTURES
# ==========================================

def verify_test_fixtures(connection):

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT count(*) = 2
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
            """
        )

        require(
            cursor.fetchone() == (True,),
            "TEST_ROLE_ATTRIBUTES_UNSAFE"
        )

        cursor.execute(
            """
            SELECT
                NOT rolcanlogin
                AND rolconnlimit = 0
            FROM pg_catalog.pg_roles
            WHERE rolname =
                'doge_probe_worker'
            """
        )

        require(
            cursor.fetchone() == (True,),
            "WORKER_ROLE_NOT_LOCKED"
        )

        auth.check_exact_membership(cursor)

        cursor.execute(
            """
            SELECT
                c.relrowsecurity
            FROM pg_catalog.pg_class c
            JOIN pg_catalog.pg_namespace n
                ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
            AND c.relname = 'test_wallet'
            AND c.relkind = 'r'
            """
        )

        require(
            cursor.fetchone() == (True,),
            "LOCAL_WALLET_FIXTURE_UNSAFE"
        )

        cursor.execute(
            """
            SELECT NOT EXISTS (
                SELECT 1
                FROM pg_catalog.pg_tables
                WHERE schemaname = 'public'
                AND tablename IN (
                    'bot_state',
                    'engine_cycles',
                    'engine_events',
                    'engine_safety',
                    'signal_history',
                    'market_safety',
                    'market_probe_safety'
                )
            )
            """
        )

        require(
            cursor.fetchone() == (True,),
            "PRODUCTION_TABLES_DETECTED"
        )


# ==========================================
# 8. OPEN VERIFIED ADMIN CONNECTION
# ==========================================

def connect_admin():

    parameters = admin_parameters()

    connection = None

    try:

        connection = psycopg.connect(
            **parameters
        )

        verify_admin_identity(connection)

        verify_test_fixtures(connection)

        return connection

    except BaseException:

        if connection is not None:

            auth.close_and_verify(connection)

        raise

    finally:

        parameters.clear()


# ==========================================
# 9. LOCAL WALLET SNAPSHOT
# ==========================================

def wallet_snapshot(connection):

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT id, balance
            FROM public.test_wallet
            ORDER BY id
            """
        )

        rows = cursor.fetchall()

        require(
            len(rows) == 1
            and rows[0][0] == 1
            and rows[0][1] == 100,
            "LOCAL_WALLET_STATE_CHANGED"
        )

        return tuple(rows)


# ==========================================
# 10. ACTIVE TEST SESSIONS
# ==========================================

def active_test_sessions(connection):

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT pid
            FROM pg_catalog.pg_stat_activity
            WHERE usename IN (
                'doge_probe_login',
                'doge_probe_worker'
            )
            AND backend_type =
                'client backend'
            AND pid <>
                pg_catalog.pg_backend_pid()
            ORDER BY pid
            """
        )

        return tuple(
            row[0]
            for row in cursor.fetchall()
        )


# ==========================================
# 11. EXECUTE DATABASE ROLE RELOCK
# ==========================================

def lock_test_role(connection):

    validate_runtime()

    verify_admin_identity(connection)

    verify_test_fixtures(connection)

    with connection.cursor() as cursor:

        cursor.execute(
            """
            ALTER ROLE doge_probe_login
                NOLOGIN
                CONNECTION LIMIT 0
                PASSWORD NULL
                VALID UNTIL
                    '2000-01-01 00:00:00+00'
            """
        )

    # Autocommit makes the role lock visible
    # before terminating existing sessions.

    role_locked, removed, expired = (
        verify_role_lock(connection)
    )

    require(
        role_locked is True
        and removed is True
        and expired is True,
        "DATABASE_ROLE_RELOCK_UNCONFIRMED"
    )

    print(
        "LOCAL_DATABASE_ROLE_RELOCKED",
        flush=True
    )

    print(
        "LOCAL_ROLE_PASSWORD_REMOVED",
        flush=True
    )


# ==========================================
# 12. VERIFY DATABASE ROLE LOCK
# ==========================================

def verify_role_lock(connection):

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT
                NOT rolcanlogin
                    AND rolconnlimit = 0
                    AND NOT rolsuper
                    AND NOT rolcreatedb
                    AND NOT rolcreaterole
                    AND NOT rolreplication
                    AND NOT rolbypassrls
                    AND NOT rolinherit,

                rolpassword IS NULL,

                coalesce(
                    rolvaliduntil <
                        pg_catalog.clock_timestamp(),
                    false
                )

            FROM pg_catalog.pg_authid

            WHERE rolname =
                'doge_probe_login'
            """
        )

        row = cursor.fetchone()

        require(
            row is not None
            and len(row) == 3,
            "ROLE_LOCK_EVIDENCE_MISSING"
        )

        return tuple(row)


# ==========================================
# 13. TERMINATE REMAINING TEST SESSIONS
# ==========================================

def terminate_test_sessions(connection):

    validate_runtime()

    verify_admin_identity(connection)

    require(
        verify_role_lock(connection)
        == (True, True, True),
        "ROLE_MUST_BE_LOCKED_FIRST"
    )

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT
                pid,
                pg_catalog.pg_terminate_backend(
                    pid,
                    %s::bigint
                )
            FROM pg_catalog.pg_stat_activity
            WHERE usename IN (
                'doge_probe_login',
                'doge_probe_worker'
            )
            AND backend_type =
                'client backend'
            AND pid <>
                pg_catalog.pg_backend_pid()
            """,
            (SESSION_TERMINATION_TIMEOUT_MS,)
        )

        results = cursor.fetchall()

    terminated = sum(
        1
        for _, success in results
        if success is True
    )

    deadline = (
        time.monotonic()
        + VERIFICATION_TIMEOUT_SECONDS
    )

    while True:

        remaining = active_test_sessions(
            connection
        )

        if not remaining:

            break

        require(
            time.monotonic() < deadline,
            "ACTIVE_SESSIONS_REMAIN"
        )

        time.sleep(
            POLL_INTERVAL_SECONDS
        )

    print(
        f"LOCAL_SESSIONS_TERMINATED: {terminated}",
        flush=True
    )

    print(
        "REMAINING_PROBE_SESSIONS: ZERO",
        flush=True
    )

    return terminated


# ==========================================
# 14. VERIFY AUTHENTICATION REJECTION
# ==========================================

def verify_authentication_denied():

    validate_runtime()

    parameters = auth.connection_parameters(
        LOCAL_CA
    )

    require(
        parameters["host"] == LOCAL_HOST
        and parameters["hostaddr"]
            == LOCAL_HOSTADDR
        and parameters["port"] == LOCAL_PORT
        and parameters["dbname"]
            == LOCAL_DATABASE
        and parameters["user"] == LOCAL_LOGIN
        and parameters["sslmode"]
            == "verify-full"
        and parameters["gssencmode"]
            == "disable",
        "REJECTION_TEST_PARAMETERS_UNSAFE"
    )

    connection = None

    try:

        connection = psycopg.connect(
            **parameters
        )

    except psycopg.OperationalError as error:

        message = str(error).lower()

        expected = (
            "password authentication failed",
            "is not permitted to log in",
            "too many connections for role"
        )

        require(
            any(
                marker in message
                for marker in expected
            )
            and LOCAL_LOGIN in message,
            "UNEXPECTED_AUTHENTICATION_FAILURE"
        )

        print(
            "POST_RELOCK_AUTHENTICATION_DENIED",
            flush=True
        )

        return True

    finally:

        parameters.clear()

        if connection is not None:

            auth.close_and_verify(connection)

    raise LocalRelockError(
        "POST_RELOCK_AUTHENTICATION_ACCEPTED"
    )


# ==========================================
# 15. FULL LOCAL RELOCK OPERATION
# ==========================================

def execute_local_relock():

    validate_runtime()

    started_at = time.monotonic()

    connection = connect_admin()

    try:

        # Lock first, even if later verification
        # or wallet inspection fails.

        lock_test_role(connection)

        terminated = terminate_test_sessions(
            connection
        )

        role_locked, removed, expired = (
            verify_role_lock(connection)
        )

        authentication_denied = (
            verify_authentication_denied()
        )

        remaining = active_test_sessions(
            connection
        )

        wallet_snapshot(connection)

        evidence = RelockEvidence(
            role_locked=role_locked,
            password_removed=removed,
            password_expired=expired,
            sessions_remaining=len(remaining),
            authentication_denied=(
                authentication_denied
            ),
            wallet_unchanged=True,
            terminated_sessions=terminated,
            elapsed_seconds=round(
                time.monotonic() - started_at,
                6
            )
        )

        require(
            evidence.verified is True,
            "LOCAL_RELOCK_NOT_VERIFIED"
        )

    finally:

        auth.close_and_verify(connection)

    print(
        "LOCAL_WALLET_UNCHANGED",
        flush=True
    )

    print(
        "ADMIN_TLS_CONNECTION_CLOSED",
        flush=True
    )

    print(
        "LOCAL_DATABASE_RELOCK_VERIFIED",
        flush=True
    )

    return evidence


# ==========================================
# 16. PERSISTENT GUARD INTEGRATION
# ==========================================

def execute_guard_relock(persistent_guard):

    validate_runtime()

    require(
        isinstance(
            persistent_guard,
            guard.PersistentRelockGuard
        ),
        "INVALID_PERSISTENT_GUARD"
    )

    state = persistent_guard.poll()

    require(
        state in (
            guard.STATE_PENDING,
            guard.STATE_FAILED
        ),
        "RELOCK_NOT_REQUESTED"
    )

    try:

        evidence = execute_local_relock()

        require(
            evidence.verified is True,
            "RELOCK_EVIDENCE_INVALID"
        )

        # Preserve the existing persistent
        # terminal state. Never rearm it.

        require(
            persistent_guard.snapshot()["state"]
            in (
                guard.STATE_PENDING,
                guard.STATE_FAILED
            ),
            "PERSISTENT_GUARD_STATE_CHANGED"
        )

        print(
            "PERSISTENT_GUARD_REARM_BLOCKED",
            flush=True
        )

        return evidence

    except BaseException:

        persistent_guard.mark_relock_unconfirmed()

        print(
            "FAILED_LOCK_UNCONFIRMED",
            flush=True
        )

        raise


# ==========================================
# 17. PRODUCTION HARD LOCK
# ==========================================

def run_production_relock(*args, **kwargs):

    raise LocalRelockError(
        "PRODUCTION_RELOCK_HARD_LOCKED"
    )


def verify_production_gates():

    gates = (
        (
            auth.run_production_authentication,
            auth.LocalSafetyError
        ),
        (
            auth.run_local_authentication,
            auth.LocalSafetyError
        ),
        (
            guard.run_production_guard,
            guard.GuardSafetyError
        ),
        (
            run_production_relock,
            LocalRelockError
        )
    )

    for function, expected_error in gates:

        try:

            function()

        except expected_error:

            continue

        raise LocalRelockError(
            "PRODUCTION_GATE_NOT_LOCKED"
        )

    print(
        "PRODUCTION_GATES_HARD_LOCKED",
        flush=True
    )


# ==========================================
# 18. OFFLINE PREFLIGHT
# ==========================================

def run_preflight():

    try:

        auth.validate_configuration()

        auth.validate_environment()

        guard.validate_guard_configuration()

        verify_production_gates()

        require(
            all(
                flag is False
                for flag in (
                    REAL_AUTH_ENABLED,
                    REAL_MARKET_ENABLED,
                    LIVE_TRADING_ENABLED,
                    FINANCIAL_WRITES_ENABLED,
                    PRODUCTION_RELOCK_ENABLED,
                    AUTOMATIC_RETRIES
                )
            ),
            "UNSAFE_PREFLIGHT_CONFIGURATION"
        )

        print(
            "LOCAL_RELOCK_MODULE_VERSION: "
            + VERSION
        )

        print(
            "LOCAL_TLS_RELOCK_PREPARED"
        )

        print(
            "DATABASE_ROLE_RELOCK_PREPARED"
        )

        print(
            "SESSION_TERMINATION_PREPARED"
        )

        print(
            "AUTHENTICATION_REJECTION_PREPARED"
        )

        print(
            "PERSISTENT_GUARD_INTEGRATION_PREPARED"
        )

        print(
            "DATABASE_CONNECTIONS: ZERO"
        )

        print(
            "REAL_MARKET_REQUESTS: ZERO"
        )

        print(
            "PRODUCTION_FINANCIAL_WRITES: ZERO"
        )

        print(
            "REAL_RELOCK_INTEGRATION_TEST_PENDING"
        )

        print(
            "KEEP_ALL_CONNECTIONS_LOCKED"
        )

        print(
            "LOCAL_RELOCK_V15_PREFLIGHT_SUCCESS"
        )

        return 0

    except Exception as error:

        print(
            "LOCAL_RELOCK_V15_PREFLIGHT_FAILED:",
            type(error).__name__
        )

        return 1


# ==========================================
# 19. EXPLICIT OFFLINE ENTRY POINT
# ==========================================

if __name__ == "__main__":

    if sys.argv[1:] != ["--preflight"]:

        print(
            "DIRECT_DATABASE_RELOCK_DISABLED"
        )

        raise SystemExit(1)

    raise SystemExit(
        run_preflight()
    )
