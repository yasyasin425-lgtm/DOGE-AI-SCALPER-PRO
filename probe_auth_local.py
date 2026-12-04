# File: probe_auth_local.py
# Commit: Add local authentication security V1.5
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.4.1

"""
AUTHENTICATION SECURITY V1.5

Local authentication preparation.

Production authentication remains disabled.
No market access.
No production financial writes.
No automatic retries.
"""

import os
import time
import threading
import stat

from pathlib import Path
from dataclasses import dataclass, field

import psycopg


# ==========================================
# 1. SECURITY CONFIGURATION
# ==========================================

VERSION = "1.5"

REAL_AUTH_ENABLED = False
RELOCK_MECHANISM_VERIFIED = False
REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False
AUTOMATIC_RETRIES = False

# Keep disabled until integration is ready.
LOCAL_AUTH_ENABLED = False

LOCAL_HOST = "localhost"
LOCAL_HOSTADDR = "127.0.0.1"
LOCAL_PORT = 55432
LOCAL_DATABASE = "postgres"

LOCAL_LOGIN_ROLE = "doge_probe_login"
LOCAL_WORKER_ROLE = "doge_probe_worker"
LOCAL_GRANTOR = "postgres"

LOCAL_APPROVAL_CODE = (
    "ALLOW_LOCAL_AUTH_V15"
)

LOCAL_PASSWORD = (
    "LOCAL_AUTH_V15_TEST_ONLY"
)

CONNECT_TIMEOUT = 10
STATEMENT_TIMEOUT = 10000
LOCK_TIMEOUT = 3000

IDLE_TRANSACTION_TIMEOUT = 15000
IDLE_SESSION_TIMEOUT = 20000
TRANSACTION_TIMEOUT = 30000

MAX_AUTHORIZATION_SECONDS = 120

FORBIDDEN_ENVIRONMENT = (

    "SUPABASE_URL",

    "SUPABASE_SERVICE_ROLE_KEY",

    "SUPABASE_URL_V2",

    "SUPABASE_SERVICE_ROLE_KEY_V2",

    "DOGE_PROBE_DB_PASSWORD",

    "DOGE_DB_TEST_APPROVAL",

    "DOGE_PAPER_ACTIVATION",

    "DOGE_MARKET_START",

    "DATABASE_URL",

)


# ==========================================
# 2. SECURITY ERRORS
# ==========================================

class LocalSafetyError(Exception):

    pass


def require(condition, label):

    if condition is not True:

        raise LocalSafetyError(label)


# ==========================================
# 3. CONFIGURATION VALIDATION
# ==========================================

def validate_configuration():

    require(

        REAL_AUTH_ENABLED is False

        and RELOCK_MECHANISM_VERIFIED is False

        and REAL_MARKET_ENABLED is False

        and LIVE_TRADING_ENABLED is False

        and FINANCIAL_WRITES_ENABLED is False

        and AUTOMATIC_RETRIES is False,

        "PRODUCTION_CONFIGURATION_UNSAFE"

    )

    require(

        LOCAL_HOST == "localhost"

        and LOCAL_HOSTADDR == "127.0.0.1"

        and LOCAL_PORT == 55432

        and LOCAL_DATABASE == "postgres",

        "LOCAL_ENDPOINT_CONFIGURATION_INVALID"

    )

    require(

        LOCAL_LOGIN_ROLE == "doge_probe_login"

        and LOCAL_WORKER_ROLE == "doge_probe_worker"

        and LOCAL_GRANTOR == "postgres",

        "LOCAL_ROLE_CONFIGURATION_INVALID"

    )


def validate_environment():

    require(

        not any(

            os.environ.get(name)

            for name in FORBIDDEN_ENVIRONMENT

        ),

        "PRODUCTION_CREDENTIALS_DETECTED"

    )

    require(

        not any(

            name.startswith("PG")

            for name in os.environ

        ),

        "LIBPQ_ENVIRONMENT_OVERRIDE_DETECTED"

    )


# ==========================================
# 4. CERTIFICATE VALIDATION
# ==========================================

def validate_root_certificate(certificate):

    try:

        path = Path(certificate)

        require(

            path.is_absolute(),

            "CERTIFICATE_PATH_NOT_ABSOLUTE"

        )

        require(

            not path.is_symlink(),

            "CERTIFICATE_SYMLINK_REJECTED"

        )

        information = path.stat()

        require(

            stat.S_ISREG(information.st_mode),

            "CERTIFICATE_NOT_REGULAR_FILE"

        )

        require(

            information.st_size > 0,

            "CERTIFICATE_EMPTY"

        )

        require(

            information.st_size <= 1048576,

            "CERTIFICATE_SIZE_INVALID"

        )

        require(

            not bool(

                information.st_mode

                & (stat.S_IWGRP | stat.S_IWOTH)

            ),

            "CERTIFICATE_PERMISSIONS_UNSAFE"

        )

        return str(path.resolve(strict=True))

    except LocalSafetyError:

        raise

    except Exception:

        raise LocalSafetyError(

            "CERTIFICATE_VALIDATION_FAILED"

        ) from None


# ==========================================
# 5. FIXED CONNECTION PARAMETERS
# ==========================================

def connection_parameters(certificate):

    validate_configuration()

    validate_environment()

    root_certificate = (
        validate_root_certificate(certificate)
    )

    return {

        "host": LOCAL_HOST,

        "hostaddr": LOCAL_HOSTADDR,

        "port": LOCAL_PORT,

        "dbname": LOCAL_DATABASE,

        "user": LOCAL_LOGIN_ROLE,

        "password": LOCAL_PASSWORD,

        "sslmode": "verify-full",

        "sslrootcert": root_certificate,

        "gssencmode": "disable",

        "connect_timeout": CONNECT_TIMEOUT,

        "application_name": (
            "doge_local_auth_v15"
        ),

        "autocommit": True,

    }


# ==========================================
# 6. SINGLE USE LOCAL AUTHORIZATION
# ==========================================

@dataclass(frozen=True)
class LocalAuthorization:

    approval: str = field(repr=False)

    guard_id: str

    issued_at: float

    expires_at: float


def validate_authorization(authorization):

    require(

        type(authorization)
        is LocalAuthorization,

        "INVALID_AUTHORIZATION_TYPE"

    )

    require(

        authorization.approval
        == LOCAL_APPROVAL_CODE,

        "INVALID_LOCAL_APPROVAL"

    )

    require(

        type(authorization.guard_id) is str

        and bool(authorization.guard_id)

        and len(authorization.guard_id) <= 128,

        "INVALID_GUARD_ID"

    )

    require(

        type(authorization.issued_at)
        in (int, float)

        and type(authorization.expires_at)
        in (int, float),

        "INVALID_AUTHORIZATION_TIME"

    )

    now = time.monotonic()

    require(

        authorization.issued_at <= now

        and now < authorization.expires_at

        and 0 < (

            authorization.expires_at

            - authorization.issued_at

        ) <= MAX_AUTHORIZATION_SECONDS,

        "AUTHORIZATION_EXPIRED_OR_INVALID"

    )


class SingleUseGate:

    def __init__(self):

        self._used = False

        self._lock = threading.Lock()

    @property
    def used(self):

        with self._lock:

            return self._used

    def consume(self, authorization):

        with self._lock:

            require(

                self._used is False,

                "AUTHORIZATION_ALREADY_USED"

            )

            validate_authorization(

                authorization

            )

            self._used = True


# ==========================================
# 7. DATABASE RESULT VALIDATION
# ==========================================

def scalar(cursor, query, params=None):

    cursor.execute(query, params)

    row = cursor.fetchone()

    require(

        row is not None

        and len(row) == 1,

        "INVALID_DATABASE_RESULT"

    )

    return row[0]


# ==========================================
# 8. DATABASE IDENTITY
# ==========================================

def check_database_identity(

    cursor,

    expected_role

):

    require(

        expected_role in (

            LOCAL_LOGIN_ROLE,

            LOCAL_WORKER_ROLE

        ),

        "UNEXPECTED_ROLE_REQUEST"

    )

    cursor.execute(

        """

        SELECT

            current_user,

            session_user,

            current_database()

        """

    )

    require(

        cursor.fetchone() == (

            expected_role,

            LOCAL_LOGIN_ROLE,

            LOCAL_DATABASE

        ),

        "DATABASE_IDENTITY_MISMATCH"

    )

    require(

        scalar(

            cursor,

            """

            SELECT current_setting(

                'server_version_num'

            )::integer

            BETWEEN 170000 AND 179999

            """

        ),

        "DATABASE_VERSION_MISMATCH"

    )


# ==========================================
# 9. ROLE ATTRIBUTES
# ==========================================

def check_role_attributes(

    cursor,

    expected_role

):

    require(

        expected_role in (

            LOCAL_LOGIN_ROLE,

            LOCAL_WORKER_ROLE

        ),

        "UNEXPECTED_ROLE_REQUEST"

    )

    expected_login = (

        expected_role == LOCAL_LOGIN_ROLE

    )

    expected_limit = (

        1 if expected_login else 0

    )

    require(

        scalar(

            cursor,

            """

            SELECT

                NOT rolsuper

                AND NOT rolcreaterole

                AND NOT rolcreatedb

                AND NOT rolreplication

                AND NOT rolbypassrls

                AND NOT rolinherit

                AND rolcanlogin = %s

                AND rolconnlimit = %s

            FROM pg_catalog.pg_roles

            WHERE rolname = current_user

            """,

            (

                expected_login,

                expected_limit

            )

        ),

        "ROLE_ATTRIBUTES_UNSAFE"

    )


# ==========================================
# 10. EXACT MEMBERSHIP AND GRANTOR
# ==========================================

def check_exact_membership(cursor):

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

                        AND grantor.rolname = %s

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

            JOIN pg_catalog.pg_roles grantor

                ON grantor.oid = m.grantor

            WHERE member.rolname IN (%s, %s)

            """,

            (

                LOCAL_LOGIN_ROLE,

                LOCAL_WORKER_ROLE,

                LOCAL_GRANTOR,

                LOCAL_LOGIN_ROLE,

                LOCAL_WORKER_ROLE

            )

        ),

        "ROLE_MEMBERSHIP_OR_GRANTOR_UNSAFE"

    )


# ==========================================
# 11. READ ONLY TRANSACTION
# ==========================================

def begin_read_only(cursor):

    cursor.execute(

        "BEGIN READ ONLY"

    )

    cursor.execute(

        "SET LOCAL search_path TO ''"

    )

    cursor.execute(

        "SET LOCAL statement_timeout = '10s'"

    )

    cursor.execute(

        "SET LOCAL lock_timeout = '3s'"

    )

    cursor.execute(

        "SET LOCAL "

        "idle_in_transaction_session_timeout "

        "= '15s'"

    )

    cursor.execute(

        "SET LOCAL idle_session_timeout = '20s'"

    )

    cursor.execute(

        "SET LOCAL transaction_timeout = '30s'"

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

                AND current_schemas(false)

                    = ARRAY[]::name[]

                AND current_setting(

                    'statement_timeout'

                )::interval

                    = interval '10 seconds'

                AND current_setting(

                    'lock_timeout'

                )::interval

                    = interval '3 seconds'

                AND current_setting(

                    'idle_in_transaction_session_timeout'

                )::interval

                    = interval '15 seconds'

                AND current_setting(

                    'idle_session_timeout'

                )::interval

                    = interval '20 seconds'

                AND current_setting(

                    'transaction_timeout'

                )::interval

                    = interval '30 seconds'

            """

        ),

        "TRANSACTION_SECURITY_UNSAFE"

    )


# ==========================================
# 12. TLS CONNECTION VERIFICATION
# ==========================================

def check_tls(connection):

    require(

        connection.pgconn.ssl_in_use is True,

        "TLS_CONNECTION_NOT_VERIFIED"

    )


# ==========================================
# 13. CONNECTION INSPECTION
# ==========================================

def inspect_local_connection(connection):

    check_tls(connection)

    with connection.cursor() as cursor:

        begin_read_only(cursor)

        try:

            check_transaction_security(

                cursor

            )

            check_database_identity(

                cursor,

                LOCAL_LOGIN_ROLE

            )

            check_role_attributes(

                cursor,

                LOCAL_LOGIN_ROLE

            )

            check_exact_membership(

                cursor

            )

            cursor.execute(

                "SET LOCAL ROLE doge_probe_worker"

            )

            check_database_identity(

                cursor,

                LOCAL_WORKER_ROLE

            )

            check_role_attributes(

                cursor,

                LOCAL_WORKER_ROLE

            )

            check_exact_membership(

                cursor

            )

            check_transaction_security(

                cursor

            )

            cursor.execute(

                "RESET ROLE"

            )

            check_database_identity(

                cursor,

                LOCAL_LOGIN_ROLE

            )

        finally:

            cursor.execute("ROLLBACK")


# ==========================================
# 14. CONNECTION CLEANUP
# ==========================================

def close_and_verify(connection):

    try:

        if not connection.closed:

            connection.close()

        require(

            connection.closed is True,

            "CONNECTION_CLOSE_UNCONFIRMED"

        )

    except LocalSafetyError:

        raise

    except Exception:

        raise LocalSafetyError(

            "CONNECTION_CLOSE_FAILED"

        ) from None


# ==========================================
# 15. HARD LOCKED AUTHENTICATION GATES
# ==========================================

def run_production_authentication(*args, **kwargs):

    raise LocalSafetyError(

        "PRODUCTION_AUTHENTICATION_HARD_LOCKED"

    )


def run_local_authentication(*args, **kwargs):

    validate_configuration()

    validate_environment()

    # No real connection path exists yet.
    # Independent guard integration required.

    raise LocalSafetyError(

        "LOCAL_AUTHENTICATION_PENDING_GUARD"

    )


# ==========================================
# 16. PREPARATION PREFLIGHT
# ==========================================

def run_preflight():

    try:

        validate_configuration()

        validate_environment()

        require(

            LOCAL_AUTH_ENABLED is False,

            "LOCAL_AUTH_MUST_REMAIN_DISABLED"

        )

        print(

            "AUTH_SECURITY_V1_5_PREPARATION"

        )

        print(

            "LOCAL_ENDPOINT_CONFIGURATION_SAFE"

        )

        print(

            "TLS_VERIFY_FULL_CONFIGURED"

        )

        print(

            "SINGLE_USE_GATE_PREPARED"

        )

        print(

            "MEMBERSHIP_GRANTOR_CHECK_PREPARED"

        )

        print(

            "TRANSACTION_TIMEOUT_CHECK_PREPARED"

        )

        print(

            "LOCAL_AUTHENTICATION_HARD_LOCKED"

        )

        print(

            "PRODUCTION_AUTHENTICATION_HARD_LOCKED"

        )

        print(

            "REAL_DATABASE_CONNECTIONS_ZERO"

        )

        print(

            "REAL_MARKET_REQUESTS_ZERO"

        )

        print(

            "FINANCIAL_WRITES_ZERO"

        )

        print(

            "LOCAL_AUTH_V15_PREFLIGHT_SUCCESS"

        )

        return 0

    except Exception:

        print(

            "LOCAL_AUTH_V15_PREFLIGHT_FAILED"

        )

        return 1


if __name__ == "__main__":

    raise SystemExit(run_preflight())
