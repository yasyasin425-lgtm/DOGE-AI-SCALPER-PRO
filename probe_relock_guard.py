# File: probe_relock_guard.py
# Commit: Add independent relock guard V1.5
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.4.2

"""
Independent Relock Guard V1.5

Local preparation only.
Persistent single-use authorization.
No production database connections.
No market requests.
No production financial writes.
"""

import os
import time
import uuid
import stat
import sqlite3
import tempfile

from pathlib import Path
from contextlib import contextmanager

from probe_auth_local import (
    LocalAuthorization,
    LOCAL_APPROVAL_CODE,
    MAX_AUTHORIZATION_SECONDS,
    validate_configuration,
    validate_environment,
    validate_authorization,
)


# ==========================================
# 1. CONFIGURATION
# ==========================================

VERSION = "1.5"

REAL_AUTH_ENABLED = False
REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False

DATABASE_RELOCK_ENABLED = False

POLL_INTERVAL = 0.25

DEFAULT_AUTHORIZATION_SECONDS = 120

STATE_LOCKED = "LOCKED"
STATE_ARMED = "GUARD_ARMED"
STATE_CONSUMED = "AUTHORIZATION_CONSUMED"
STATE_RELOCKING = "RELOCKING"

STATE_PENDING = "RELOCK_REQUIRED"

STATE_FAILED = "FAILED_LOCK_UNCONFIRMED"

STATE_VERIFIED = "VERIFIED_LOCKED"


# ==========================================
# 2. SAFETY ERRORS
# ==========================================

class GuardSafetyError(Exception):

    pass


def require(condition, label):

    if condition is not True:

        raise GuardSafetyError(label)


# ==========================================
# 3. CONFIGURATION VALIDATION
# ==========================================

def validate_guard_configuration():

    validate_configuration()

    validate_environment()

    require(

        REAL_AUTH_ENABLED is False

        and REAL_MARKET_ENABLED is False

        and LIVE_TRADING_ENABLED is False

        and FINANCIAL_WRITES_ENABLED is False

        and DATABASE_RELOCK_ENABLED is False,

        "GUARD_CONFIGURATION_UNSAFE"

    )


# ==========================================
# 4. PRIVATE LOCAL DIRECTORY
# ==========================================

def validate_directory(directory):

    path = Path(directory)

    require(

        path.is_absolute(),

        "DIRECTORY_NOT_ABSOLUTE"

    )

    require(

        not path.is_symlink(),

        "DIRECTORY_SYMLINK_REJECTED"

    )

    require(

        path.resolve(strict=True) == path,

        "DIRECTORY_PATH_UNSAFE"

    )

    information = path.stat()

    require(

        stat.S_ISDIR(information.st_mode),

        "INVALID_GUARD_DIRECTORY"

    )

    require(

        information.st_uid == os.getuid(),

        "DIRECTORY_OWNER_MISMATCH"

    )

    require(

        information.st_mode & 0o077 == 0,

        "DIRECTORY_PERMISSIONS_UNSAFE"

    )

    return path


# ==========================================
# 5. PERSISTENT LOCAL GUARD
# ==========================================

class PersistentRelockGuard:

    def __init__(self, directory):

        validate_guard_configuration()

        self.directory = validate_directory(
            directory
        )

        self.path = (

            self.directory

            / "guard_state.sqlite3"

        )

        self._initialize()


    def _validate_file(self):

        require(

            not self.path.is_symlink(),

            "GUARD_FILE_SYMLINK_REJECTED"

        )

        information = self.path.stat()

        require(

            stat.S_ISREG(information.st_mode),

            "GUARD_FILE_NOT_REGULAR"

        )

        require(

            information.st_uid == os.getuid(),

            "GUARD_FILE_OWNER_MISMATCH"

        )

        require(

            information.st_mode & 0o077 == 0,

            "GUARD_FILE_PERMISSIONS_UNSAFE"

        )

        require(

            information.st_nlink == 1,

            "GUARD_FILE_LINK_COUNT_UNSAFE"

        )


    def _connect(self):

        self._validate_file()

        connection = sqlite3.connect(

            str(self.path),

            timeout=3,

            isolation_level=None

        )

        try:

            connection.row_factory = (
                sqlite3.Row
            )

            connection.execute(

                "PRAGMA busy_timeout = 3000"

            )

            connection.execute(

                "PRAGMA synchronous = FULL"

            )

            return connection

        except Exception:

            connection.close()

            raise


    @contextmanager
    def _transaction(self):

        connection = self._connect()

        try:

            connection.execute(

                "BEGIN IMMEDIATE"

            )

            yield connection

            connection.execute("COMMIT")

        except BaseException:

            if connection.in_transaction:

                connection.execute(
                    "ROLLBACK"
                )

            raise

        finally:

            connection.close()


    def _initialize(self):

        flags = (

            os.O_CREAT

            | os.O_EXCL

            | os.O_WRONLY

            | os.O_NOFOLLOW

        )

        created = False

        try:

            descriptor = os.open(

                self.path,

                flags,

                0o600

            )

            os.close(descriptor)

            created = True

        except FileExistsError:

            pass

        self._validate_file()

        with self._transaction() as connection:

            if created:

                connection.execute(

                    """

                    CREATE TABLE guard_state (

                        id INTEGER PRIMARY KEY

                            CHECK (id = 1),

                        state TEXT NOT NULL,

                        guard_id TEXT,

                        issued_at REAL,

                        expires_at REAL,

                        consumed_at REAL,

                        relock_required_at REAL,

                        CHECK (

                            state IN (

                                'LOCKED',

                                'GUARD_ARMED',

                                'AUTHORIZATION_CONSUMED',

                                'RELOCK_REQUIRED',

                                'FAILED_LOCK_UNCONFIRMED'

                            )

                        )

                    )

                    """

                )

                connection.execute(

                    """

                    INSERT INTO guard_state (

                        id,

                        state

                    )

                    VALUES (1, 'LOCKED')

                    """

                )

            row = self._read(connection)

            require(

                row["state"] in (

                    STATE_LOCKED,

                    STATE_ARMED,

                    STATE_CONSUMED,

                    STATE_PENDING,

                    STATE_FAILED

                ),

                "UNKNOWN_GUARD_STATE"

            )


    def _read(self, connection):

        rows = connection.execute(

            """

            SELECT *

            FROM guard_state

            """

        ).fetchall()

        require(

            len(rows) == 1

            and rows[0]["id"] == 1,

            "INVALID_GUARD_STATE"

        )

        return rows[0]


    def snapshot(self):

        connection = self._connect()

        try:

            return dict(

                self._read(connection)

            )

        finally:

            connection.close()


# ==========================================
# 6. ARM LOCAL AUTHORIZATION
# ==========================================

    def arm(

        self,

        approval,

        duration=DEFAULT_AUTHORIZATION_SECONDS

    ):

        validate_guard_configuration()

        require(

            approval == LOCAL_APPROVAL_CODE,

            "INVALID_GUARD_APPROVAL"

        )

        require(

            type(duration) is int

            and 1 <= duration

            <= MAX_AUTHORIZATION_SECONDS,

            "INVALID_GUARD_DURATION"

        )

        with self._transaction() as connection:

            row = self._read(connection)

            require(

                row["state"] == STATE_LOCKED,

                "GUARD_NOT_AVAILABLE"

            )

            now = time.monotonic()

            guard_id = uuid.uuid4().hex

            expires_at = now + duration

            connection.execute(

                """

                UPDATE guard_state

                SET

                    state = ?,

                    guard_id = ?,

                    issued_at = ?,

                    expires_at = ?

                WHERE id = 1

                """,

                (

                    STATE_ARMED,

                    guard_id,

                    now,

                    expires_at

                )

            )

        return LocalAuthorization(

            approval=approval,

            guard_id=guard_id,

            issued_at=now,

            expires_at=expires_at

        )


# ==========================================
# 7. ATOMIC SINGLE USE CONSUMPTION
# ==========================================

    def consume(self, authorization):

        validate_guard_configuration()

        with self._transaction() as connection:

            validate_authorization(

                authorization

            )

            row = self._read(connection)

            require(

                row["state"] == STATE_ARMED,

                "GUARD_ALREADY_USED_OR_LOCKED"

            )

            require(

                row["guard_id"]

                == authorization.guard_id

                and row["issued_at"]

                == authorization.issued_at

                and row["expires_at"]

                == authorization.expires_at,

                "AUTHORIZATION_GUARD_MISMATCH"

            )

            now = time.monotonic()

            require(

                row["issued_at"] <= now

                and now < row["expires_at"],

                "GUARD_AUTHORIZATION_EXPIRED"

            )

            connection.execute(

                """

                UPDATE guard_state

                SET

                    state = ?,

                    consumed_at = ?

                WHERE id = 1

                """,

                (

                    STATE_CONSUMED,

                    now

                )

            )

        return True


# ==========================================
# 8. DEADLINE MONITOR
# ==========================================

    def poll(self):

        with self._transaction() as connection:

            row = self._read(connection)

            state = row["state"]

            if state not in (

                STATE_ARMED,

                STATE_CONSUMED

            ):

                return state

            now = time.monotonic()

            if (

                now < row["issued_at"]

                or now >= row["expires_at"]

            ):

                connection.execute(

                    """

                    UPDATE guard_state

                    SET

                        state = ?,

                        relock_required_at = ?

                    WHERE id = 1

                    """,

                    (

                        STATE_PENDING,

                        now

                    )

                )

                return STATE_PENDING

            return state


# ==========================================
# 9. NORMAL RELOCK REQUEST
# ==========================================

    def request_relock(self):

        with self._transaction() as connection:

            row = self._read(connection)

            if row["state"] in (

                STATE_PENDING,

                STATE_FAILED

            ):

                return row["state"]

            require(

                row["state"] in (

                    STATE_ARMED,

                    STATE_CONSUMED

                ),

                "INVALID_RELOCK_REQUEST"

            )

            connection.execute(

                """

                UPDATE guard_state

                SET

                    state = ?,

                    relock_required_at = ?

                WHERE id = 1

                """,

                (

                    STATE_PENDING,

                    time.monotonic()

                )

            )

        return STATE_PENDING


# ==========================================
# 10. FAIL CLOSED
# ==========================================

    def mark_relock_unconfirmed(self):

        with self._transaction() as connection:

            row = self._read(connection)

            require(

                row["state"] != STATE_LOCKED,

                "NO_ACTIVE_AUTHORIZATION"

            )

            connection.execute(

                """

                UPDATE guard_state

                SET state = ?

                WHERE id = 1

                """,

                (STATE_FAILED,)

            )

        return STATE_FAILED


# ==========================================
# 11. INDEPENDENT MONITOR LOOP
# ==========================================

    def monitor(self):

        validate_guard_configuration()

        started_at = time.monotonic()

        while True:

            state = self.poll()

            if state in (

                STATE_PENDING,

                STATE_FAILED

            ):

                return state

            if (

                time.monotonic() - started_at

                > MAX_AUTHORIZATION_SECONDS + 5

            ):

                raise GuardSafetyError(

                    "GUARD_MONITOR_TIMEOUT"

                )

            time.sleep(POLL_INTERVAL)


# ==========================================
# 12. DATABASE RELOCK HARD LOCK
# ==========================================

def execute_database_relock(*args, **kwargs):

    raise GuardSafetyError(

        "DATABASE_RELOCK_PENDING_INTEGRATION"

    )


def confirm_database_relock(*args, **kwargs):

    raise GuardSafetyError(

        "DATABASE_RELOCK_NOT_VERIFIED"

    )


def run_production_guard(*args, **kwargs):

    raise GuardSafetyError(

        "PRODUCTION_GUARD_HARD_LOCKED"

    )


# ==========================================
# 13. LOCAL PREPARATION SELF TEST
# ==========================================

def run_preflight():

    try:

        validate_guard_configuration()

        with tempfile.TemporaryDirectory(

            prefix="doge-guard-v15-"

        ) as directory:

            path = Path(directory).resolve()

            guard = PersistentRelockGuard(

                path

            )

            require(

                guard.snapshot()["state"]

                == STATE_LOCKED,

                "INITIAL_STATE_INVALID"

            )

            authorization = guard.arm(

                LOCAL_APPROVAL_CODE,

                duration=10

            )

            require(

                guard.snapshot()["state"]

                == STATE_ARMED,

                "GUARD_ARM_FAILED"

            )

            second_guard = (

                PersistentRelockGuard(path)

            )

            require(

                second_guard.consume(

                    authorization

                ) is True,

                "CONSUMPTION_FAILED"

            )

            require(

                guard.snapshot()["state"]

                == STATE_CONSUMED,

                "PERSISTENT_STATE_INVALID"

            )

            try:

                guard.consume(

                    authorization

                )

            except GuardSafetyError:

                pass

            else:

                raise GuardSafetyError(

                    "REPLAY_WAS_ACCEPTED"

                )

            require(

                guard.request_relock()

                == STATE_PENDING,

                "RELOCK_REQUEST_FAILED"

            )

            require(

                second_guard.poll()

                == STATE_PENDING,

                "RELOCK_STATE_NOT_PERSISTED"

            )

            require(

                guard.mark_relock_unconfirmed()

                == STATE_FAILED,

                "FAIL_CLOSED_STATE_FAILED"

            )

            try:

                second_guard.arm(

                    LOCAL_APPROVAL_CODE

                )

            except GuardSafetyError:

                pass

            else:

                raise GuardSafetyError(

                    "UNSAFE_REARM_ACCEPTED"

                )

        print(

            "PERSISTENT_GUARD_STATE_VERIFIED"

        )

        print(

            "ATOMIC_SINGLE_USE_VERIFIED"

        )

        print(

            "AUTHORIZATION_REPLAY_DENIED"

        )

        print(

            "RELOCK_REQUEST_PERSISTED"

        )

        print(

            "UNCONFIRMED_RELOCK_REARM_DENIED"

        )

        print(

            "LOCAL_TEMPORARY_STATE_REMOVED"

        )

        print(

            "DATABASE_RELOCK_NOT_YET_INTEGRATED"

        )

        print(

            "PRODUCTION_GUARD_HARD_LOCKED"

        )

        print(

            "PRODUCTION_DATABASE_CONNECTIONS_ZERO"

        )

        print(

            "REAL_MARKET_REQUESTS_ZERO"

        )

        print(

            "PRODUCTION_FINANCIAL_WRITES_ZERO"

        )

        print(

            "RELOCK_GUARD_V15_PREFLIGHT_SUCCESS"

        )

        return 0

    except Exception:

        print(

            "RELOCK_GUARD_V15_PREFLIGHT_FAILED"

        )

        return 1


if __name__ == "__main__":

    raise SystemExit(run_preflight())
