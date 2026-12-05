# File: test_psycopg_local_v15.py
# Commit: Add isolated PostgreSQL psycopg integration V1.5
# Step 230.7.3.7.14.6.5.1

import os
import sys
import time

import psycopg
import probe_auth_local as auth


VERSION = "1.5"

REAL_AUTH_ENABLED = False
REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False

APPROVAL = "ALLOW_ISOLATED_PSYCOPG_V15"


def require(condition, label):

    if condition is not True:
        raise RuntimeError(label)


def validate_runtime():

    auth.validate_configuration()
    auth.validate_environment()

    require(
        auth.LOCAL_AUTH_ENABLED is False,
        "LOCAL_GATE_CHANGED"
    )

    require(
        all(flag is False for flag in (
            REAL_AUTH_ENABLED,
            REAL_MARKET_ENABLED,
            LIVE_TRADING_ENABLED,
            FINANCIAL_WRITES_ENABLED
        )),
        "UNSAFE_CONFIGURATION"
    )

    require(
        os.environ.get("DOGE_LOCAL_TEST_APPROVAL")
        == APPROVAL,
        "LOCAL_APPROVAL_REQUIRED"
    )

    interfaces = set(os.listdir("/sys/class/net"))

    require(
        interfaces == {"lo"},
        "NETWORK_ISOLATION_REQUIRED"
    )

    require(
        psycopg.pq.__impl__ == "binary",
        "BINARY_DRIVER_REQUIRED"
    )

    print("LOCAL_NETWORK_ISOLATION_VERIFIED")


def connection_parameters():

    return {
        "host": "localhost",
        "hostaddr": "127.0.0.1",
        "port": 55432,
        "dbname": "postgres",
        "user": "doge_probe_login",
        "password": "LOCAL_AUTH_V15_TEST_ONLY",
        "sslmode": "disable",
        "gssencmode": "disable",
        "connect_timeout": 10,
        "application_name": "doge_local_psycopg_test",
        "autocommit": True
    }


def admin_connection():

    return psycopg.connect(
        host="127.0.0.1",
        port=55432,
        dbname="postgres",
        user="postgres",
        password="LOCAL_ADMIN_V15_TEST_ONLY",
        sslmode="disable",
        gssencmode="disable",
        connect_timeout=10,
        autocommit=True
    )


def check_wallet_denied(cursor):

    cursor.execute("SAVEPOINT wallet_test")

    denied = False

    try:

        cursor.execute(
            "SELECT balance "
            "FROM public.test_wallet"
        )

    except psycopg.errors.InsufficientPrivilege:

        denied = True

    finally:

        cursor.execute(
            "ROLLBACK TO SAVEPOINT wallet_test"
        )

        cursor.execute(
            "RELEASE SAVEPOINT wallet_test"
        )

    require(
        denied,
        "WALLET_READ_NOT_DENIED"
    )


def inspect_connection(connection):

    with connection.cursor() as cursor:

        auth.begin_read_only(cursor)

        try:

            auth.check_database_identity(
                cursor,
                auth.LOCAL_LOGIN_ROLE
            )

            auth.check_role_attributes(
                cursor,
                auth.LOCAL_LOGIN_ROLE
            )

            auth.check_exact_membership(cursor)

            auth.check_transaction_security(cursor)

            check_wallet_denied(cursor)

            print("LOGIN_ROLE_VERIFIED")
            print("LOGIN_WALLET_ACCESS_DENIED")

            cursor.execute(
                "SET LOCAL ROLE doge_probe_worker"
            )

            auth.check_database_identity(
                cursor,
                auth.LOCAL_WORKER_ROLE
            )

            auth.check_role_attributes(
                cursor,
                auth.LOCAL_WORKER_ROLE
            )

            auth.check_exact_membership(cursor)

            auth.check_transaction_security(cursor)

            check_wallet_denied(cursor)

            print("WORKER_ROLE_VERIFIED")
            print("WORKER_WALLET_ACCESS_DENIED")
            print("MEMBERSHIP_GRANTOR_VERIFIED")
            print("TRANSACTION_TIMEOUTS_VERIFIED")
            print("READ_ONLY_TRANSACTION_VERIFIED")

            cursor.execute("RESET ROLE")

            auth.check_database_identity(
                cursor,
                auth.LOCAL_LOGIN_ROLE
            )

            print("ORIGINAL_ROLE_RESTORED")

        finally:

            cursor.execute("ROLLBACK")


def verify_session_closed(pid):

    deadline = time.monotonic() + 5

    with admin_connection() as connection:

        with connection.cursor() as cursor:

            while True:

                cursor.execute(
                    """
                    SELECT count(*)
                    FROM pg_catalog.pg_stat_activity
                    WHERE pid = %s
                    """,
                    (pid,)
                )

                if cursor.fetchone() == (0,):

                    print("SERVER_SESSION_CLOSED")
                    return

                require(
                    time.monotonic() < deadline,
                    "SERVER_SESSION_STILL_ACTIVE"
                )

                time.sleep(0.1)


def verify_wallet():

    with admin_connection() as connection:

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT count(*) = 1
                    AND min(balance) = 100
                    AND max(balance) = 100
                FROM public.test_wallet
                """
            )

            require(
                cursor.fetchone() == (True,),
                "LOCAL_WALLET_CHANGED"
            )

    print("LOCAL_WALLET_UNCHANGED")


def run():

    connection = None
    parameters = None

    try:

        validate_runtime()

        parameters = connection_parameters()

        connection = psycopg.connect(
            **parameters
        )

        parameters.clear()

        require(
            connection.closed is False,
            "CONNECTION_NOT_OPEN"
        )

        pid = connection.info.backend_pid

        require(
            type(pid) is int and pid > 0,
            "INVALID_BACKEND_PID"
        )

        print("REAL_LOCAL_PSYCOPG_CONNECTED")

        try:

            inspect_connection(connection)

        finally:

            auth.close_and_verify(connection)

        print("CLIENT_CONNECTION_CLOSED")

        verify_session_closed(pid)

        verify_wallet()

        print("LOCAL_PSYCOPG_INTEGRATION_SUCCESS")
        print("PRODUCTION_AUTHENTICATION_HARD_LOCKED")
        print("PRODUCTION_DATABASE_CONNECTIONS_ZERO")
        print("REAL_MARKET_REQUESTS_ZERO")
        print("REAL_TLS_TEST_PENDING")
        print("KEEP_ALL_CONNECTIONS_LOCKED")

        return 0

    except Exception as error:

        print(
            "LOCAL_INTEGRATION_FAILED:",
            type(error).__name__
        )

        return 1

    finally:

        if parameters is not None:

            parameters.clear()

        if connection is not None:

            if not connection.closed:

                connection.close()


if __name__ == "__main__":

    if sys.argv[1:] != ["--isolated-local"]:

        print("EXPLICIT_LOCAL_MODE_REQUIRED")

        raise SystemExit(1)

    raise SystemExit(run())
