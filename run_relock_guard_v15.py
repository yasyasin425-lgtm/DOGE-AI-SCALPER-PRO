
# File: run_relock_guard_v15.py
# Commit: Add independent TLS relock process V1.5
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.7.3

"""
Independent local TLS relock process.

Production authentication disabled.
Production trading disabled.
Isolated integration tests only.
"""

import argparse
import fcntl
import json
import os
import signal
import stat
import sys
import time

from pathlib import Path
from dataclasses import asdict

import probe_auth_local as auth
import probe_relock_guard as guard
import probe_relock_local_v15 as relock


# ==========================================
# 1. SECURITY CONFIGURATION
# ==========================================

VERSION = "1.5"

REAL_AUTH_ENABLED = False
REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False
PRODUCTION_GUARD_ENABLED = False

AUTOMATIC_RETRIES = False

APPROVAL = "ALLOW_ISOLATED_RELOCK_TLS_V15"

APPROVAL_ENV = "DOGE_RELOCK_TLS_APPROVAL"

STATE_ROOT = Path("/runtime")

POLL_INTERVAL_SECONDS = 0.1

MAX_MONITOR_SECONDS = 130

READY_FILE = "guard_ready.json"

RESULT_FILE = "guard_result.json"

LOCK_FILE = "guard_process.lock"

STOP_REQUESTED = False


# ==========================================
# 2. SECURITY ERRORS
# ==========================================

class IndependentGuardError(Exception):

    pass


def require(condition, label):

    if condition is not True:

        raise IndependentGuardError(label)


# ==========================================
# 3. SECURITY VALIDATION
# ==========================================

def validate_configuration():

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
                PRODUCTION_GUARD_ENABLED,
                AUTOMATIC_RETRIES
            )
        ),
        "UNSAFE_INDEPENDENT_GUARD_CONFIGURATION"
    )

    require(
        auth.LOCAL_AUTH_ENABLED is False
        and guard.DATABASE_RELOCK_ENABLED
            is False,
        "ORIGINAL_SECURITY_GATES_CHANGED"
    )


def validate_runtime():

    validate_configuration()

    relock.validate_runtime()

    require(
        os.environ.get(APPROVAL_ENV)
        == APPROVAL,
        "ISOLATED_APPROVAL_REQUIRED"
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
        STATE_ROOT.is_dir()
        and not STATE_ROOT.is_symlink()
        and STATE_ROOT.resolve() == STATE_ROOT,
        "UNSAFE_RUNTIME_ROOT"
    )


# ==========================================
# 4. PRIVATE GUARD DIRECTORY
# ==========================================

def validate_state_directory(directory):

    path = guard.validate_directory(
        directory
    )

    require(
        path.parent == STATE_ROOT,
        "STATE_DIRECTORY_OUTSIDE_RUNTIME"
    )

    require(
        path.name.startswith("doge-relock-"),
        "INVALID_STATE_DIRECTORY_NAME"
    )

    require(
        (path / "guard_state.sqlite3").is_file(),
        "PERSISTENT_GUARD_STATE_MISSING"
    )

    return path


# ==========================================
# 5. EXCLUSIVE PROCESS LOCK
# ==========================================

def acquire_process_lock(directory):

    path = directory / LOCK_FILE

    flags = (
        os.O_CREAT
        | os.O_RDWR
        | os.O_NOFOLLOW
        | os.O_CLOEXEC
    )

    descriptor = os.open(
        path,
        flags,
        0o600
    )

    try:

        info = os.fstat(descriptor)

        require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and info.st_nlink == 1
            and info.st_mode & 0o077 == 0,
            "UNSAFE_PROCESS_LOCK_FILE"
        )

        fcntl.flock(
            descriptor,
            fcntl.LOCK_EX
            | fcntl.LOCK_NB
        )

        return descriptor

    except BaseException:

        os.close(descriptor)

        raise


# ==========================================
# 6. ATOMIC EVIDENCE FILES
# ==========================================

def write_evidence(directory, filename, payload):

    require(
        filename in (
            READY_FILE,
            RESULT_FILE
        ),
        "INVALID_EVIDENCE_FILENAME"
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
                sort_keys=True,
                allow_nan=False
            )

            stream.flush()

            os.fsync(stream.fileno())

        # Publish without replacing old evidence.

        os.link(
            temporary,
            destination,
            follow_symlinks=False
        )

    finally:

        temporary.unlink(missing_ok=True)

    directory_fd = os.open(
        directory,
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
    )

    try:

        os.fsync(directory_fd)

    finally:

        os.close(directory_fd)


# ==========================================
# 7. SIGNAL HANDLING
# ==========================================

def request_stop(signum, frame):

    global STOP_REQUESTED

    STOP_REQUESTED = True


def install_signal_handlers():

    signal.signal(
        signal.SIGTERM,
        request_stop
    )

    signal.signal(
        signal.SIGINT,
        request_stop
    )

    signal.signal(
        signal.SIGHUP,
        request_stop
    )


# ==========================================
# 8. VERIFY INITIAL DATABASE LOCK
# ==========================================

def verify_initial_database_lock():

    connection = relock.connect_admin()

    try:

        require(
            relock.verify_role_lock(connection)
            == (True, True, True),
            "INITIAL_DATABASE_ROLE_NOT_LOCKED"
        )

        require(
            relock.active_test_sessions(
                connection
            ) == (),
            "INITIAL_DATABASE_SESSIONS_PRESENT"
        )

        relock.wallet_snapshot(connection)

    finally:

        auth.close_and_verify(connection)

    require(
        relock.verify_authentication_denied()
        is True,
        "INITIAL_AUTHENTICATION_NOT_LOCKED"
    )

    print(
        "INITIAL_DATABASE_LOCK_VERIFIED",
        flush=True
    )


# ==========================================
# 9. INDEPENDENT MONITOR
# ==========================================

def monitor_until_relock(persistent_guard):

    started_at = time.monotonic()

    while True:

        state = persistent_guard.poll()

        if state in (
            guard.STATE_PENDING,
            guard.STATE_FAILED
        ):

            return state

        require(
            state in (
                guard.STATE_ARMED,
                guard.STATE_CONSUMED
            ),
            "UNEXPECTED_MONITOR_STATE"
        )

        if STOP_REQUESTED:

            print(
                "GUARD_STOP_REQUESTED",
                flush=True
            )

            return (
                persistent_guard.request_relock()
            )

        elapsed = (
            time.monotonic() - started_at
        )

        if elapsed >= MAX_MONITOR_SECONDS:

            print(
                "GUARD_MONITOR_TIMEOUT",
                flush=True
            )

            return (
                persistent_guard.request_relock()
            )

        time.sleep(
            POLL_INTERVAL_SECONDS
        )


# ==========================================
# 10. GUARD FAILURE HANDLING
# ==========================================

def mark_failure(persistent_guard):

    if persistent_guard is None:

        return False

    try:

        state = persistent_guard.poll()

        if state in (
            guard.STATE_ARMED,
            guard.STATE_CONSUMED
        ):

            persistent_guard.request_relock()

        state = persistent_guard.snapshot()[
            "state"
        ]

        if state in (
            guard.STATE_PENDING,
            guard.STATE_FAILED
        ):

            persistent_guard.mark_relock_unconfirmed()

            return True

    except Exception:

        pass

    return False


# ==========================================
# 11. EMERGENCY LOCAL RELOCK
# ==========================================

def emergency_relock():

    try:

        evidence = relock.execute_local_relock()

        require(
            evidence.verified is True,
            "EMERGENCY_RELOCK_NOT_VERIFIED"
        )

        print(
            "EMERGENCY_LOCAL_RELOCK_VERIFIED",
            flush=True
        )

        return True

    except Exception:

        print(
            "EMERGENCY_LOCAL_RELOCK_UNCONFIRMED",
            flush=True
        )

        return False


# ==========================================
# 12. INDEPENDENT GUARD PROCESS
# ==========================================

def run_guard(directory):

    global STOP_REQUESTED

    STOP_REQUESTED = False

    os.umask(0o077)

    persistent_guard = None

    lock_descriptor = None

    directory = None if directory is None else Path(
        directory
    )

    emergency_allowed = False

    relock_started = False

    try:

        validate_runtime()

        directory = validate_state_directory(
            directory
        )

        lock_descriptor = acquire_process_lock(
            directory
        )

        require(
            not os.path.lexists(
                directory / READY_FILE
            )
            and not os.path.lexists(
                directory / RESULT_FILE
            ),
            "STALE_GUARD_EVIDENCE_REJECTED"
        )

        persistent_guard = (
            guard.PersistentRelockGuard(
                directory
            )
        )

        initial = persistent_guard.snapshot()

        require(
            initial["state"]
            == guard.STATE_ARMED,
            "GUARD_MUST_BE_ARMED_FIRST"
        )

        require(
            isinstance(
                initial["guard_id"],
                str
            )
            and len(initial["guard_id"]) == 32,
            "INVALID_GUARD_ID"
        )

        emergency_allowed = True

        install_signal_handlers()

        verify_initial_database_lock()

        require(
            persistent_guard.poll()
            == guard.STATE_ARMED,
            "AUTHORIZATION_EXPIRED_BEFORE_READY"
        )

        require(
            STOP_REQUESTED is False,
            "GUARD_STOPPED_BEFORE_READY"
        )

        write_evidence(
            directory,
            READY_FILE,
            {
                "version": VERSION,
                "status": "READY",
                "pid": os.getpid(),
                "guard_id": initial["guard_id"],
                "expires_at": initial["expires_at"],
                "ready_at": time.monotonic()
            }
        )

        print(
            "INDEPENDENT_GUARD_READY",
            flush=True
        )

        print(
            "GUARD_MONITOR_STARTED",
            flush=True
        )

        state = monitor_until_relock(
            persistent_guard
        )

        require(
            state in (
                guard.STATE_PENDING,
                guard.STATE_FAILED
            ),
            "RELOCK_STATE_INVALID"
        )

        requested = persistent_guard.snapshot()

        print(
            "INDEPENDENT_RELOCK_TRIGGERED",
            flush=True
        )

        relock_started = True

        evidence = relock.execute_guard_relock(
            persistent_guard
        )

        require(
            evidence.verified is True,
            "DATABASE_RELOCK_NOT_VERIFIED"
        )

        final_state = persistent_guard.snapshot()

        require(
            final_state["state"]
            in (
                guard.STATE_PENDING,
                guard.STATE_FAILED
            ),
            "PERSISTENT_REARM_NOT_BLOCKED"
        )

        require(
            final_state["guard_id"]
            == initial["guard_id"],
            "GUARD_ID_CHANGED"
        )

        finished_at = time.monotonic()

        write_evidence(
            directory,
            RESULT_FILE,
            {
                "version": VERSION,
                "status": "VERIFIED_LOCKED",
                "guard_id": initial["guard_id"],
                "guard_pid": os.getpid(),
                "persistent_state":
                    final_state["state"],
                "relock_requested_at":
                    requested["relock_required_at"],
                "finished_at": finished_at,
                "evidence": asdict(evidence),
                "verified": True
            }
        )

        print(
            "PERSISTENT_REARM_BLOCKED",
            flush=True
        )

        print(
            "INDEPENDENT_DATABASE_RELOCK_VERIFIED",
            flush=True
        )

        print(
            "KEEP_ALL_CONNECTIONS_LOCKED",
            flush=True
        )

        print(
            "INDEPENDENT_TLS_GUARD_SUCCESS",
            flush=True
        )

        return 0

    except BaseException as error:

        # Never report success after an error.
        # Emergency relock is allowed only after
        # isolated runtime and state validation.
        # Do not retry a failed relock operation.

        if emergency_allowed:

            mark_failure(persistent_guard)

            if not relock_started:

                emergency_relock()

        print(
            "INDEPENDENT_TLS_GUARD_FAILED:",
            type(error).__name__,
            flush=True
        )

        print(
            "KEEP_ALL_CONNECTIONS_LOCKED",
            flush=True
        )

        return 1

    finally:

        if lock_descriptor is not None:

            os.close(lock_descriptor)


# ==========================================
# 13. PRODUCTION HARD LOCK
# ==========================================

def run_production_guard(*args, **kwargs):

    raise IndependentGuardError(
        "PRODUCTION_GUARD_HARD_LOCKED"
    )


# ==========================================
# 14. OFFLINE PREFLIGHT
# ==========================================

def run_preflight():

    try:

        validate_configuration()

        relock.verify_production_gates()

        try:

            run_production_guard()

        except IndependentGuardError:

            pass

        else:

            raise IndependentGuardError(
                "PRODUCTION_GUARD_NOT_LOCKED"
            )

        print(
            "INDEPENDENT_GUARD_VERSION: "
            + VERSION
        )

        print(
            "EXCLUSIVE_PROCESS_LOCK_PREPARED"
        )

        print(
            "ATOMIC_EVIDENCE_PREPARED"
        )

        print(
            "DEADLINE_MONITOR_PREPARED"
        )

        print(
            "SIGNAL_HANDLING_PREPARED"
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
            "PRODUCTION_GUARD_HARD_LOCKED"
        )

        print(
            "KEEP_ALL_CONNECTIONS_LOCKED"
        )

        print(
            "INDEPENDENT_GUARD_PREFLIGHT_SUCCESS"
        )

        return 0

    except Exception as error:

        print(
            "INDEPENDENT_GUARD_PREFLIGHT_FAILED:",
            type(error).__name__
        )

        return 1


# ==========================================
# 15. EXPLICIT COMMAND LINE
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
        "--isolated-guard",
        action="store_true"
    )

    parser.add_argument(
        "--state-dir"
    )

    arguments = parser.parse_args()

    if arguments.preflight:

        if arguments.state_dir is not None:

            return 1

        return run_preflight()

    if not arguments.state_dir:

        print(
            "STATE_DIRECTORY_REQUIRED"
        )

        return 1

    return run_guard(
        arguments.state_dir
    )


if __name__ == "__main__":

    raise SystemExit(main())
