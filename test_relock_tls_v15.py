
# File: test_relock_tls_v15.py
# Commit: Fix TLS crash relock SQL expiration V1.5.1
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.7.6.1

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time

from pathlib import Path
from datetime import datetime

import psycopg
from psycopg import sql

import probe_auth_local as auth
import probe_relock_guard as guard
import probe_relock_local_v15 as relock
import run_relock_guard_v15 as runner


# ==========================================
# 1. CONFIGURATION
# ==========================================

VERSION = "1.5.1"

REAL_AUTH_ENABLED = False
REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False
AUTOMATIC_RETRIES = False

APPROVAL = "ALLOW_ISOLATED_RELOCK_TLS_V15"
APPROVAL_ENV = "DOGE_RELOCK_TLS_APPROVAL"

SOURCE = Path(__file__).resolve().parent
STATE_ROOT = Path("/runtime")

AUTHORIZATION_SECONDS = 45
READY_TIMEOUT = 12
RELOCK_TIMEOUT = 80
POLL_INTERVAL = 0.1
MAX_RELOCK_DELAY_SECONDS = 15

WORKER_READY = "worker_ready.json"
SURVIVOR_READY = "survivor_ready.json"


# ==========================================
# 2. SECURITY ERRORS
# ==========================================

class IntegrationTestError(Exception):
    pass


def require(condition, label):
    if condition is not True:
        raise IntegrationTestError(label)


def marker(message):
    print(message, flush=True)


def report_error(error):
    marker(
        "RELOCK_TLS_V15_TEST_FAILED: "
        + type(error).__name__
    )

    if isinstance(error, IntegrationTestError):
        marker("FAILED_CHECK: " + str(error))

    if isinstance(error, psycopg.Error):
        marker(
            "DATABASE_SQLSTATE: "
            + str(error.sqlstate or "UNKNOWN")
        )


# ==========================================
# 3. RUNTIME VALIDATION
# ==========================================

def validate_runtime():

    relock.validate_runtime()
    runner.validate_runtime()

    require(
        all(
            flag is False
            for flag in (
                REAL_AUTH_ENABLED,
                REAL_MARKET_ENABLED,
                LIVE_TRADING_ENABLED,
                FINANCIAL_WRITES_ENABLED,
                AUTOMATIC_RETRIES
            )
        ),
        "UNSAFE_TEST_CONFIGURATION"
    )

    require(
        os.environ.get(APPROVAL_ENV) == APPROVAL,
        "TEST_APPROVAL_REQUIRED"
    )

    require(
        os.getuid() != 0,
        "ROOT_EXECUTION_REJECTED"
    )

    require(
        set(os.listdir("/sys/class/net")) == {"lo"},
        "NETWORK_ISOLATION_REQUIRED"
    )

    require(
        psycopg.pq.__impl__ == "binary",
        "BINARY_PSYCOPG_REQUIRED"
    )

    relock.verify_production_gates()


# ==========================================
# 4. ADMINISTRATIVE HELPERS
# ==========================================

def admin_query(query, parameters=None):

    connection = relock.connect_admin()

    try:
        with connection.cursor() as cursor:

            cursor.execute(query, parameters)

            if cursor.description is None:
                return None

            return cursor.fetchall()

    finally:
        auth.close_and_verify(connection)


def verify_initial_lock():

    evidence = relock.execute_local_relock()

    require(
        evidence.verified is True,
        "INITIAL_LOCK_NOT_VERIFIED"
    )

    marker("INITIAL_TEST_ROLE_LOCKED")


# ==========================================
# 5. PRIVATE EVIDENCE FILES
# ==========================================

def write_json(directory, filename, payload):

    require(
        filename in (
            WORKER_READY,
            SURVIVOR_READY
        ),
        "INVALID_WORKER_EVIDENCE_FILE"
    )

    destination = directory / filename

    temporary = directory / (
        filename
        + "."
        + str(os.getpid())
        + ".tmp"
    )

    descriptor = os.open(
        temporary,
        os.O_CREAT
        | os.O_EXCL
        | os.O_WRONLY
        | os.O_NOFOLLOW,
        0o600
    )

    try:

        with os.fdopen(
            descriptor,
            "w",
            encoding="utf-8"
        ) as stream:

            json.dump(
                payload,
                stream,
                allow_nan=False,
                sort_keys=True
            )

            stream.flush()
            os.fsync(stream.fileno())

        os.link(
            temporary,
            destination,
            follow_symlinks=False
        )

    finally:
        temporary.unlink(missing_ok=True)


def read_json(path):

    require(
        path.is_file()
        and not path.is_symlink(),
        "INVALID_EVIDENCE_PATH"
    )

    information = path.stat()

    require(
        information.st_uid == os.getuid()
        and information.st_mode & 0o077 == 0
        and information.st_size <= 65536,
        "UNSAFE_EVIDENCE_FILE"
    )

    with path.open(
        "r",
        encoding="utf-8"
    ) as stream:

        return json.load(stream)


def wait_json(path, process, timeout):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        if path.exists():
            return read_json(path)

        require(
            process.poll() is None,
            "PROCESS_EXITED_BEFORE_EVIDENCE"
        )

        time.sleep(POLL_INTERVAL)

    raise IntegrationTestError(
        "EVIDENCE_TIMEOUT"
    )


# ==========================================
# 6. AUTHORIZATION HELPERS
# ==========================================

def authorization_from_state(state):

    return auth.LocalAuthorization(
        approval=auth.LOCAL_APPROVAL_CODE,
        guard_id=state["guard_id"],
        issued_at=state["issued_at"],
        expires_at=state["expires_at"]
    )


def verify_guard_ready(
    directory,
    persistent_guard,
    guard_process=None
):

    ready = read_json(
        directory / runner.READY_FILE
    )

    state = persistent_guard.snapshot()

    require(
        ready["status"] == "READY"
        and ready["guard_id"] == state["guard_id"]
        and ready["expires_at"] == state["expires_at"],
        "GUARD_READINESS_MISMATCH"
    )

    require(
        state["state"] in (
            guard.STATE_ARMED,
            guard.STATE_CONSUMED
        ),
        "AUTHORIZATION_NOT_ACTIVE"
    )

    require(
        time.monotonic() < state["expires_at"],
        "AUTHORIZATION_EXPIRED"
    )

    require(
        not (
            directory / runner.RESULT_FILE
        ).exists(),
        "GUARD_ALREADY_FINISHED"
    )

    pid = ready["pid"]

    require(
        type(pid) is int and pid > 1,
        "INVALID_GUARD_PID"
    )

    os.kill(pid, 0)

    if guard_process is not None:

        require(
            guard_process.pid == pid
            and guard_process.poll() is None,
            "GUARD_PROCESS_NOT_RUNNING"
        )

    return ready


# ==========================================
# 7. SQL EXPIRATION FIX V1.5.1
# ==========================================

def build_unlock_statement(expiration):

    require(
        isinstance(expiration, datetime),
        "INVALID_EXPIRATION_TYPE"
    )

    require(
        expiration.tzinfo is not None
        and expiration.utcoffset() is not None,
        "INVALID_EXPIRATION_TIMEZONE"
    )

    expiration_text = expiration.isoformat()

    statement = sql.SQL(
        """
        ALTER ROLE doge_probe_login
            LOGIN
            CONNECTION LIMIT 2
            PASSWORD {}
            VALID UNTIL {}
        """
    ).format(
        sql.Literal(auth.LOCAL_PASSWORD),
        sql.Literal(expiration_text)
    )

    rendered = statement.as_string()

    require(
        "::" not in rendered,
        "UNEXPECTED_SQL_TYPE_CAST"
    )

    require(
        "VALID UNTIL " in rendered,
        "PASSWORD_EXPIRATION_MISSING"
    )

    return statement


def verify_expiration_sql_offline():

    expiration = datetime.fromisoformat(
        "2030-01-01T00:00:00+00:00"
    )

    statement = build_unlock_statement(
        expiration
    )

    rendered = statement.as_string()

    require(
        "VALID UNTIL '2030-01-01T00:00:00+00:00'"
        in rendered,
        "EXPIRATION_SQL_FORMAT_INVALID"
    )

    require(
        "::timestamptz" not in rendered,
        "EXPIRATION_SQL_CAST_REGRESSION"
    )

    marker("SQL_EXPIRATION_FORMAT_VERIFIED")
    marker("SQL_EXPIRATION_CAST_FIX_SUCCESS")


# ==========================================
# 8. TEMPORARY LOCAL ROLE UNLOCK
# ==========================================

def unlock_test_role(
    directory,
    persistent_guard,
    guard_process
):

    validate_runtime()

    verify_guard_ready(
        directory,
        persistent_guard,
        guard_process
    )

    state = persistent_guard.snapshot()

    require(
        state["state"] == guard.STATE_ARMED,
        "UNLOCK_REQUIRES_UNUSED_AUTHORIZATION"
    )

    remaining = (
        state["expires_at"] - time.monotonic()
    )

    require(
        remaining >= 20,
        "INSUFFICIENT_AUTHORIZATION_TIME"
    )

    connection = relock.connect_admin()

    try:

        require(
            relock.verify_role_lock(connection)
            == (True, True, True),
            "ROLE_NOT_INITIALLY_LOCKED"
        )

        require(
            relock.active_test_sessions(connection)
            == (),
            "UNEXPECTED_INITIAL_SESSIONS"
        )

        relock.wallet_snapshot(connection)

        with connection.cursor() as cursor:

            verify_guard_ready(
                directory,
                persistent_guard,
                guard_process
            )

            remaining = (
                state["expires_at"]
                - time.monotonic()
            )

            require(
                remaining >= 20,
                "INSUFFICIENT_UNLOCK_TIME"
            )

            cursor.execute(
                """
                SELECT
                    pg_catalog.clock_timestamp()
                    + (%s * interval '1 second')
                """,
                (max(1, int(remaining) - 2),)
            )

            expiration = cursor.fetchone()[0]

            statement = build_unlock_statement(
                expiration
            )

            cursor.execute(statement)

            cursor.execute(
                """
                SELECT
                    rolcanlogin
                    AND rolconnlimit = 2
                    AND rolvaliduntil >
                        pg_catalog.clock_timestamp()
                    AND rolvaliduntil = %s
                FROM pg_catalog.pg_roles
                WHERE rolname = 'doge_probe_login'
                """,
                (expiration,)
            )

            require(
                cursor.fetchone() == (True,),
                "TEMPORARY_ROLE_UNLOCK_FAILED"
            )

    finally:
        auth.close_and_verify(connection)

    verify_guard_ready(
        directory,
        persistent_guard,
        guard_process
    )

    marker("TEMPORARY_LOCAL_ROLE_UNLOCKED")
    marker("DATABASE_PASSWORD_EXPIRATION_SET")
    marker("DATABASE_EXPIRATION_SQL_FIX_VERIFIED")


# ==========================================
# 9. VERIFY WORKER TLS SESSION
# ==========================================

def verify_worker_connection(connection):

    auth.check_tls(connection)

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT
                current_user,
                session_user,
                current_database(),
                pg_catalog.host(
                    pg_catalog.inet_server_addr()
                ),
                pg_catalog.inet_server_port()
            """
        )

        require(
            cursor.fetchone() == (
                "doge_probe_login",
                "doge_probe_login",
                "postgres",
                "127.0.0.1",
                55432
            ),
            "WORKER_ENDPOINT_MISMATCH"
        )

        cursor.execute(
            """
            SELECT ssl, version, cipher
            FROM pg_catalog.pg_stat_ssl
            WHERE pid = pg_catalog.pg_backend_pid()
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
            "WORKER_TLS_NOT_VERIFIED"
        )

        cursor.execute(
            "SELECT pg_catalog.pg_backend_pid()"
        )

        return cursor.fetchone()[0]


# ==========================================
# 10. PROTECTED WALLET ACCESS
# ==========================================

def verify_wallet_access_denied(connection):

    with connection.cursor() as cursor:

        auth.begin_read_only(cursor)

        try:

            auth.check_transaction_security(cursor)

            auth.check_database_identity(
                cursor,
                auth.LOCAL_LOGIN_ROLE
            )

            auth.check_exact_membership(cursor)

            for role in (
                auth.LOCAL_LOGIN_ROLE,
                auth.LOCAL_WORKER_ROLE
            ):

                if role == auth.LOCAL_WORKER_ROLE:

                    cursor.execute(
                        "SET LOCAL ROLE doge_probe_worker"
                    )

                auth.check_database_identity(
                    cursor,
                    role
                )

                cursor.execute(
                    "SAVEPOINT wallet_check"
                )

                try:

                    cursor.execute(
                        """
                        SELECT balance
                        FROM public.test_wallet
                        """
                    )

                except psycopg.errors.InsufficientPrivilege:

                    cursor.execute(
                        "ROLLBACK TO SAVEPOINT wallet_check"
                    )

                else:

                    raise IntegrationTestError(
                        "PROTECTED_WALLET_READ_ACCEPTED"
                    )

                cursor.execute(
                    "RELEASE SAVEPOINT wallet_check"
                )

            cursor.execute("RESET ROLE")

        finally:
            cursor.execute("ROLLBACK")

    marker("PROTECTED_WALLET_ACCESS_DENIED")


# ==========================================
# 11. CHILD CONNECTION PROCESS
# ==========================================

def run_child(directory, mode):

    validate_runtime()

    directory = runner.validate_state_directory(
        directory
    )

    persistent_guard = guard.PersistentRelockGuard(
        directory
    )

    verify_guard_ready(
        directory,
        persistent_guard
    )

    state = persistent_guard.snapshot()

    authorization = authorization_from_state(
        state
    )

    if mode == "worker":

        require(
            persistent_guard.consume(
                authorization
            ) is True,
            "AUTHORIZATION_CONSUMPTION_FAILED"
        )

        try:

            persistent_guard.consume(
                authorization
            )

        except guard.GuardSafetyError:

            marker("AUTHORIZATION_REPLAY_DENIED")

        else:

            raise IntegrationTestError(
                "AUTHORIZATION_REPLAY_ACCEPTED"
            )

        filename = WORKER_READY

        application_name = (
            "doge_tls_crash_worker"
        )

    elif mode == "survivor":

        require(
            state["state"] == guard.STATE_CONSUMED,
            "SURVIVOR_REQUIRES_CONSUMED_STATE"
        )

        worker_ready = read_json(
            directory / WORKER_READY
        )

        require(
            worker_ready["guard_id"]
            == authorization.guard_id,
            "WORKER_EVIDENCE_MISMATCH"
        )

        filename = SURVIVOR_READY

        application_name = (
            "doge_tls_survivor_fixture"
        )

    else:

        raise IntegrationTestError(
            "INVALID_CHILD_MODE"
        )

    parameters = auth.connection_parameters(
        relock.LOCAL_CA
    )

    parameters["application_name"] = (
        application_name
    )

    connection = None

    try:

        verify_guard_ready(
            directory,
            persistent_guard
        )

        connection = psycopg.connect(
            **parameters
        )

        backend_pid = verify_worker_connection(
            connection
        )

        verify_wallet_access_denied(connection)

        write_json(
            directory,
            filename,
            {
                "status": "CONNECTED",
                "mode": mode,
                "pid": os.getpid(),
                "backend_pid": backend_pid,
                "guard_id": authorization.guard_id,
                "tls_verified": True
            }
        )

        marker("TLS_CHILD_CONNECTED: " + mode)

        deadline = (
            time.monotonic() + RELOCK_TIMEOUT
        )

        while time.monotonic() < deadline:

            try:

                with connection.cursor() as cursor:

                    cursor.execute("SELECT 1")

                    require(
                        cursor.fetchone() == (1,),
                        "CHILD_QUERY_FAILED"
                    )

            except psycopg.OperationalError as error:

                if mode == "survivor":

                    require(
                        error.sqlstate == "57P01"
                        or "administrator command"
                        in str(error).lower(),
                        "UNEXPECTED_SURVIVOR_DISCONNECT"
                    )

                    marker(
                        "SURVIVOR_SESSION_TERMINATED"
                    )

                    return 0

                raise

            time.sleep(0.2)

        raise IntegrationTestError(
            "CHILD_CONNECTION_TIMEOUT"
        )

    finally:

        parameters.clear()

        if connection is not None:

            auth.close_and_verify(connection)

            marker(
                "CHILD_NORMAL_CLEANUP: " + mode
            )


# ==========================================
# 12. INDEPENDENT PROCESSES
# ==========================================

def start_process(script, arguments, logfile):

    with logfile.open("wb") as stream:

        return subprocess.Popen(
            [
                sys.executable,
                "-B",
                "-E",
                "-s",
                str(SOURCE / script),
                *arguments
            ],
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            close_fds=True,
            start_new_session=True
        )


def stop_process(process):

    if process is None:
        return

    if process.poll() is not None:
        return

    process.terminate()

    try:

        process.wait(timeout=5)

    except subprocess.TimeoutExpired:

        process.kill()
        process.wait(timeout=5)


def read_log(path):

    if not path.is_file():
        return ""

    return path.read_text(
        encoding="utf-8",
        errors="replace"
    )


# ==========================================
# 13. SERVER SESSION EVIDENCE
# ==========================================

def verify_two_sessions(
    worker_backend,
    survivor_backend
):

    rows = admin_query(
        """
        SELECT
            a.pid,
            s.ssl,
            s.version
        FROM pg_catalog.pg_stat_activity a
        JOIN pg_catalog.pg_stat_ssl s
            ON s.pid = a.pid
        WHERE a.usename = 'doge_probe_login'
        AND a.backend_type = 'client backend'
        ORDER BY a.pid
        """
    )

    require(
        len(rows) == 2,
        "EXPECTED_TWO_TEST_SESSIONS"
    )

    require(
        {row[0] for row in rows}
        == {
            worker_backend,
            survivor_backend
        },
        "SESSION_PID_MISMATCH"
    )

    require(
        all(
            row[1] is True
            and row[2] in (
                "TLSv1.2",
                "TLSv1.3"
            )
            for row in rows
        ),
        "SERVER_TLS_EVIDENCE_MISSING"
    )

    marker("TWO_REAL_TLS_SESSIONS_VERIFIED")


def verify_survivor_active(backend_pid):

    rows = admin_query(
        """
        SELECT count(*) = 1
        FROM pg_catalog.pg_stat_activity a
        JOIN pg_catalog.pg_stat_ssl s
            ON s.pid = a.pid
        WHERE a.pid = %s
        AND a.usename = 'doge_probe_login'
        AND s.ssl
        """,
        (backend_pid,)
    )

    require(
        rows == [(True,)],
        "SURVIVOR_SESSION_NOT_ACTIVE"
    )

    marker("ACTIVE_TLS_SESSION_SURVIVED_CRASH")


# ==========================================
# 14. VERIFY GUARD RESULT
# ==========================================

def verify_relock_result(
    result,
    authorization,
    guard_process
):

    require(
        result["status"] == "VERIFIED_LOCKED"
        and result["verified"] is True,
        "GUARD_RESULT_NOT_VERIFIED"
    )

    require(
        result["guard_id"] == authorization.guard_id
        and result["guard_pid"] == guard_process.pid,
        "GUARD_RESULT_IDENTITY_MISMATCH"
    )

    evidence = result["evidence"]

    require(
        evidence["role_locked"] is True
        and evidence["password_removed"] is True
        and evidence["password_expired"] is True
        and evidence["authentication_denied"] is True
        and evidence["wallet_unchanged"] is True
        and evidence["sessions_remaining"] == 0
        and evidence["terminated_sessions"] >= 1,
        "INCOMPLETE_RELOCK_EVIDENCE"
    )

    require(
        result["relock_requested_at"]
        >= authorization.expires_at,
        "DEADLINE_RELOCK_NOT_PROVEN"
    )

    delay = (
        result["finished_at"]
        - authorization.expires_at
    )

    require(
        0 <= delay <= MAX_RELOCK_DELAY_SECONDS,
        "RELOCK_DELAY_OUTSIDE_LIMIT"
    )

    marker(
        f"RELOCK_DELAY_SECONDS: {delay:.6f}"
    )

    marker("DEADLINE_RELOCK_VERIFIED")


# ==========================================
# 15. PERSISTENT REPLAY REJECTION
# ==========================================

def verify_replay_denied(
    persistent_guard,
    authorization
):

    try:

        persistent_guard.consume(
            authorization
        )

    except (
        auth.LocalSafetyError,
        guard.GuardSafetyError
    ):

        marker("POST_RELOCK_REPLAY_DENIED")

    else:

        raise IntegrationTestError(
            "POST_RELOCK_REPLAY_ACCEPTED"
        )

    try:

        persistent_guard.arm(
            auth.LOCAL_APPROVAL_CODE,
            duration=10
        )

    except guard.GuardSafetyError:

        marker("POST_RELOCK_REARM_DENIED")

    else:

        raise IntegrationTestError(
            "POST_RELOCK_REARM_ACCEPTED"
        )


# ==========================================
# 16. FINAL DATABASE AUDIT
# ==========================================

def final_database_audit():

    connection = relock.connect_admin()

    try:

        require(
            relock.verify_role_lock(connection)
            == (True, True, True),
            "FINAL_ROLE_LOCK_UNCONFIRMED"
        )

        require(
            relock.active_test_sessions(connection)
            == (),
            "FINAL_SESSIONS_REMAIN"
        )

        relock.wallet_snapshot(connection)

    finally:

        auth.close_and_verify(connection)

    require(
        relock.verify_authentication_denied()
        is True,
        "FINAL_AUTHENTICATION_ACCEPTED"
    )

    marker("FINAL_DATABASE_LOCK_VERIFIED")
    marker("FINAL_LOCAL_WALLET_UNCHANGED")
    marker("FINAL_PROBE_SESSIONS: ZERO")


# ==========================================
# 17. REAL CRASH INTEGRATION
# ==========================================

def run_integration():

    validate_runtime()

    verify_expiration_sql_offline()

    os.umask(0o077)

    guard_process = None
    worker_process = None
    survivor_process = None

    successful = False

    with tempfile.TemporaryDirectory(
        prefix="doge-relock-",
        dir=STATE_ROOT
    ) as directory_name:

        directory = Path(
            directory_name
        ).resolve()

        guard_log = directory / "guard.log"
        worker_log = directory / "worker.log"
        survivor_log = directory / "survivor.log"

        try:

            verify_initial_lock()

            persistent_guard = (
                guard.PersistentRelockGuard(
                    directory
                )
            )

            authorization = persistent_guard.arm(
                auth.LOCAL_APPROVAL_CODE,
                duration=AUTHORIZATION_SECONDS
            )

            marker(
                "SINGLE_USE_AUTHORIZATION_ARMED"
            )

            guard_process = start_process(
                "run_relock_guard_v15.py",
                [
                    "--isolated-guard",
                    "--state-dir",
                    str(directory)
                ],
                guard_log
            )

            wait_json(
                directory / runner.READY_FILE,
                guard_process,
                READY_TIMEOUT
            )

            verify_guard_ready(
                directory,
                persistent_guard,
                guard_process
            )

            marker(
                "INDEPENDENT_GUARD_READY_VERIFIED"
            )

            unlock_test_role(
                directory,
                persistent_guard,
                guard_process
            )

            worker_process = start_process(
                "test_relock_tls_v15.py",
                [
                    "--worker",
                    "--state-dir",
                    str(directory)
                ],
                worker_log
            )

            worker = wait_json(
                directory / WORKER_READY,
                worker_process,
                READY_TIMEOUT
            )

            require(
                worker["pid"] == worker_process.pid
                and worker["tls_verified"] is True
                and worker["guard_id"]
                == authorization.guard_id,
                "INVALID_WORKER_EVIDENCE"
            )

            require(
                persistent_guard.snapshot()["state"]
                == guard.STATE_CONSUMED,
                "AUTHORIZATION_NOT_CONSUMED"
            )

            survivor_process = start_process(
                "test_relock_tls_v15.py",
                [
                    "--survivor",
                    "--state-dir",
                    str(directory)
                ],
                survivor_log
            )

            survivor = wait_json(
                directory / SURVIVOR_READY,
                survivor_process,
                READY_TIMEOUT
            )

            require(
                survivor["pid"] == survivor_process.pid
                and survivor["tls_verified"] is True
                and survivor["guard_id"]
                == authorization.guard_id,
                "INVALID_SURVIVOR_EVIDENCE"
            )

            verify_two_sessions(
                worker["backend_pid"],
                survivor["backend_pid"]
            )

            require(
                time.monotonic()
                < authorization.expires_at - 3,
                "INSUFFICIENT_TIME_FOR_CRASH_TEST"
            )

            require(
                guard_process.poll() is None,
                "GUARD_EXITED_BEFORE_CRASH"
            )

            # Kill the actual psycopg process.

            worker_process.kill()

            exit_code = worker_process.wait(
                timeout=5
            )

            require(
                exit_code == -signal.SIGKILL,
                "SIGKILL_NOT_CONFIRMED"
            )

            marker(
                "PSYCOPG_WORKER_SIGKILL_CONFIRMED"
            )

            require(
                "CHILD_NORMAL_CLEANUP: worker"
                not in read_log(worker_log),
                "NORMAL_CLEANUP_WAS_EXECUTED"
            )

            marker(
                "NORMAL_WORKER_CLEANUP_NOT_EXECUTED"
            )

            require(
                guard_process.poll() is None,
                "INDEPENDENT_GUARD_DID_NOT_SURVIVE"
            )

            marker(
                "INDEPENDENT_GUARD_SURVIVED_CRASH"
            )

            verify_survivor_active(
                survivor["backend_pid"]
            )

            # The independent deadline must
            # trigger the relock.

            require(
                guard_process.wait(
                    timeout=RELOCK_TIMEOUT
                ) == 0,
                "INDEPENDENT_GUARD_FAILED"
            )

            result = read_json(
                directory / runner.RESULT_FILE
            )

            verify_relock_result(
                result,
                authorization,
                guard_process
            )

            require(
                survivor_process.wait(
                    timeout=10
                ) == 0,
                "SURVIVOR_TERMINATION_NOT_VERIFIED"
            )

            require(
                "SURVIVOR_SESSION_TERMINATED"
                in read_log(survivor_log),
                "SURVIVOR_TERMINATION_EVIDENCE_MISSING"
            )

            require(
                "AUTHORIZATION_REPLAY_DENIED"
                in read_log(worker_log),
                "INITIAL_REPLAY_EVIDENCE_MISSING"
            )

            require(
                "PROTECTED_WALLET_ACCESS_DENIED"
                in read_log(worker_log)
                and "PROTECTED_WALLET_ACCESS_DENIED"
                in read_log(survivor_log),
                "WALLET_PROTECTION_EVIDENCE_MISSING"
            )

            verify_replay_denied(
                persistent_guard,
                authorization
            )

            final_database_audit()

            successful = True

        finally:

            cleanup_failed = False

            for process in (
                worker_process,
                survivor_process,
                guard_process
            ):

                try:

                    stop_process(process)

                except Exception:

                    cleanup_failed = True

                    marker(
                        "CHILD_PROCESS_CLEANUP_FAILED"
                    )

            if not successful or cleanup_failed:

                marker(
                    "EMERGENCY_CLEANUP_REQUIRED"
                )

                try:

                    emergency = (
                        relock.execute_local_relock()
                    )

                    require(
                        emergency.verified is True,
                        "EMERGENCY_RELOCK_UNCONFIRMED"
                    )

                    marker(
                        "EMERGENCY_CLEANUP_RELOCK_VERIFIED"
                    )

                except Exception:

                    marker(
                        "EMERGENCY_RELOCK_UNCONFIRMED"
                    )

            for logfile in (
                guard_log,
                worker_log,
                survivor_log
            ):

                marker(
                    "PROCESS_LOG: " + logfile.name
                )

                print(
                    read_log(logfile),
                    flush=True
                )

            require(
                cleanup_failed is False,
                "PROCESS_CLEANUP_UNCONFIRMED"
            )

    require(
        successful is True,
        "INTEGRATION_TEST_NOT_SUCCESSFUL"
    )

    require(
        not directory.exists(),
        "TEMPORARY_STATE_NOT_REMOVED"
    )

    relock.verify_production_gates()

    marker("LOCAL_TEMPORARY_STATE_REMOVED")
    marker("REAL_PSYCOPG_TLS_CRASH_VERIFIED")
    marker("INDEPENDENT_DATABASE_RELOCK_VERIFIED")

    marker("PRODUCTION_DATABASE_CONNECTIONS: ZERO")
    marker("PRODUCTION_FINANCIAL_WRITES: ZERO")
    marker("REAL_MARKET_REQUESTS: ZERO")

    marker("TRADING_ENGINE_NOT_STARTED")
    marker("KEEP_ALL_CONNECTIONS_LOCKED")

    marker("RELOCK_TLS_V151_INTEGRATION_SUCCESS")

    # Preserve the original workflow marker.

    marker("RELOCK_TLS_V15_INTEGRATION_SUCCESS")

    return 0


# ==========================================
# 18. OFFLINE PREFLIGHT
# ==========================================

def run_preflight():

    auth.validate_configuration()
    auth.validate_environment()

    guard.validate_guard_configuration()

    relock.verify_production_gates()
    runner.validate_configuration()

    require(
        all(
            flag is False
            for flag in (
                REAL_AUTH_ENABLED,
                REAL_MARKET_ENABLED,
                LIVE_TRADING_ENABLED,
                FINANCIAL_WRITES_ENABLED,
                AUTOMATIC_RETRIES
            )
        ),
        "UNSAFE_PREFLIGHT_CONFIGURATION"
    )

    verify_expiration_sql_offline()

    marker(
        "RELOCK_TLS_TEST_VERSION: " + VERSION
    )

    marker("PSYCOPG_CRASH_TEST_PREPARED")
    marker("SURVIVOR_SESSION_TEST_PREPARED")
    marker("INDEPENDENT_DEADLINE_TEST_PREPARED")

    marker("DATABASE_CONNECTIONS: ZERO")
    marker("KEEP_ALL_CONNECTIONS_LOCKED")

    marker("RELOCK_TLS_V15_PREFLIGHT_SUCCESS")

    return 0


# ==========================================
# 19. EXPLICIT ENTRY POINT
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    modes = parser.add_mutually_exclusive_group(
        required=True
    )

    modes.add_argument(
        "--preflight",
        action="store_true"
    )

    modes.add_argument(
        "--isolated-relock-test",
        action="store_true"
    )

    modes.add_argument(
        "--worker",
        action="store_true"
    )

    modes.add_argument(
        "--survivor",
        action="store_true"
    )

    parser.add_argument("--state-dir")

    arguments = parser.parse_args()

    try:

        if arguments.preflight:

            require(
                arguments.state_dir is None,
                "UNEXPECTED_STATE_DIRECTORY"
            )

            return run_preflight()

        if arguments.isolated_relock_test:

            require(
                arguments.state_dir is None,
                "UNEXPECTED_STATE_DIRECTORY"
            )

            return run_integration()

        require(
            bool(arguments.state_dir),
            "STATE_DIRECTORY_REQUIRED"
        )

        mode = (
            "worker"
            if arguments.worker
            else "survivor"
        )

        return run_child(
            arguments.state_dir,
            mode
        )

    except Exception as error:

        report_error(error)

        marker("KEEP_ALL_CONNECTIONS_LOCKED")

        return 1


if __name__ == "__main__":

    raise SystemExit(main())
