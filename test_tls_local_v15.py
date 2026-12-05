# File: test_tls_local_v15.py
# Commit: Fix isolated TLS verification V1.5.1
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.6.5.1

import os
import sys
import time
import unittest

from pathlib import Path

import psycopg
import probe_auth_local as auth


# ==========================================
# 1. SECURITY CONFIGURATION
# ==========================================

VERSION = "1.5.1"

EXPECTED_TLS_TESTS = 8

PREVIOUS_TEST_COUNT = 60

TARGET_OFFLINE_TLS_COUNT = 68

REAL_AUTH_ENABLED = False

REAL_MARKET_ENABLED = False

LIVE_TRADING_ENABLED = False

FINANCIAL_WRITES_ENABLED = False

AUTOMATIC_RETRIES = False

APPROVAL = "ALLOW_ISOLATED_TLS_V15"

CERTIFICATE_DIRECTORY = Path("/certificates")

TRUSTED_CA = CERTIFICATE_DIRECTORY / "trusted-ca.crt"

UNTRUSTED_CA = CERTIFICATE_DIRECTORY / "untrusted-ca.crt"

MISSING_CA = CERTIFICATE_DIRECTORY / "missing-ca.crt"

VALID_PORT = 55432

EXPIRED_PORT = 55433


# ==========================================
# 2. SECURITY VALIDATION
# ==========================================

def require(condition, label):

    if condition is not True:

        raise RuntimeError(label)


def validate_runtime():

    auth.validate_configuration()

    auth.validate_environment()

    require(
        auth.LOCAL_AUTH_ENABLED is False,
        "LOCAL_AUTH_GATE_CHANGED"
    )

    require(
        all(flag is False for flag in (
            REAL_AUTH_ENABLED,
            REAL_MARKET_ENABLED,
            LIVE_TRADING_ENABLED,
            FINANCIAL_WRITES_ENABLED,
            AUTOMATIC_RETRIES
        )),
        "UNSAFE_CONFIGURATION"
    )

    require(
        os.environ.get("DOGE_TLS_TEST_APPROVAL")
        == APPROVAL,
        "TLS_APPROVAL_REQUIRED"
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
        TRUSTED_CA.is_file()
        and UNTRUSTED_CA.is_file()
        and not MISSING_CA.exists()
        and not MISSING_CA.is_symlink(),
        "CERTIFICATE_FIXTURES_INVALID"
    )

    auth.validate_root_certificate(TRUSTED_CA)

    auth.validate_root_certificate(UNTRUSTED_CA)

    require(
        TRUSTED_CA.read_bytes()
        != UNTRUSTED_CA.read_bytes(),
        "CERTIFICATE_AUTHORITIES_IDENTICAL"
    )


# ==========================================
# 3. FIXED CONNECTION PARAMETERS
# ==========================================

def parameters(certificate=TRUSTED_CA):

    result = auth.connection_parameters(
        certificate
    )

    require(
        result["host"] == "localhost"
        and result["hostaddr"] == "127.0.0.1"
        and result["port"] == VALID_PORT
        and result["sslmode"] == "verify-full"
        and result["gssencmode"] == "disable"
        and result["dbname"] == "postgres"
        and result["user"] == "doge_probe_login",
        "TLS_PARAMETERS_UNSAFE"
    )

    return result


# ==========================================
# 4. ACTUAL TLS CONNECTION
# ==========================================

def connect_valid():

    validate_runtime()

    config = parameters()

    try:

        return psycopg.connect(**config)

    finally:

        config.clear()


# ==========================================
# 5. SERVER SIDE TLS VERIFICATION
# ==========================================

def verify_server_tls(connection):

    auth.check_tls(connection)

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT ssl, version, cipher
            FROM pg_catalog.pg_stat_ssl
            WHERE pid = pg_backend_pid()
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
            "SERVER_TLS_NOT_VERIFIED"
        )

        # PostgreSQL inet::text may include /32.
        # host() returns the address without it.

        cursor.execute(
            """
            SELECT
                pg_catalog.host(
                    pg_catalog.inet_server_addr()
                ),
                pg_catalog.inet_server_port(),
                pg_catalog.current_database()
            """
        )

        endpoint = cursor.fetchone()

        require(
            endpoint == (
                "127.0.0.1",
                VALID_PORT,
                "postgres"
            ),
            "UNEXPECTED_DATABASE_ENDPOINT"
        )

    print("NORMALIZED_DATABASE_ENDPOINT_VERIFIED")


# ==========================================
# 6. EXPECTED CONNECTION REJECTION
# ==========================================

def expect_rejection(config, expected_messages):

    connection = None

    try:

        connection = psycopg.connect(**config)

    except psycopg.OperationalError as error:

        message = str(error).lower()

        require(
            any(
                expected.lower() in message
                for expected in expected_messages
            ),
            "UNEXPECTED_CONNECTION_FAILURE"
        )

        return

    finally:

        config.clear()

        if connection is not None:

            auth.close_and_verify(connection)

    raise RuntimeError(
        "UNSAFE_CONNECTION_ACCEPTED"
    )


# ==========================================
# 7. LOCAL ADMIN CONNECTION
# ==========================================

def admin_connection():

    validate_runtime()

    return psycopg.connect(
        host="localhost",
        hostaddr="127.0.0.1",
        port=VALID_PORT,
        dbname="postgres",
        user="postgres",
        password="LOCAL_ADMIN_V15_TEST_ONLY",
        sslmode="verify-full",
        sslrootcert=str(TRUSTED_CA),
        gssencmode="disable",
        connect_timeout=10,
        autocommit=True
    )


# ==========================================
# 8. VERIFY NO REMAINING SESSION
# ==========================================

def verify_session_closed(pid):

    require(
        type(pid) is int and pid > 0,
        "INVALID_BACKEND_PID"
    )

    deadline = time.monotonic() + 5

    with admin_connection() as connection:

        verify_server_tls(connection)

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

                    print(
                        "SERVER_SESSION_TERMINATION_VERIFIED"
                    )

                    return

                require(
                    time.monotonic() < deadline,
                    "SERVER_SESSION_STILL_ACTIVE"
                )

                time.sleep(0.1)


# ==========================================
# 9. EIGHT REAL TLS TESTS
# ==========================================

class LocalTLSTests(unittest.TestCase):

    def setUp(self):

        validate_runtime()

    # --------------------------------------
    # TEST 01
    # TRUSTED CERTIFICATE
    # --------------------------------------

    def test_01_trusted_certificate(self):

        connection = connect_valid()

        try:

            verify_server_tls(connection)

            auth.inspect_local_connection(
                connection
            )

        finally:

            auth.close_and_verify(connection)

        self.assertTrue(connection.closed)

        print(
            "TLS_01_TRUSTED_CERTIFICATE_ACCEPTED"
        )

    # --------------------------------------
    # TEST 02
    # UNTRUSTED CERTIFICATE AUTHORITY
    # --------------------------------------

    def test_02_untrusted_authority(self):

        config = parameters(UNTRUSTED_CA)

        expect_rejection(
            config,
            (
                "certificate verify failed",
                "unable to get local issuer",
                "self-signed certificate",
                "unknown ca"
            )
        )

        print(
            "TLS_02_UNTRUSTED_AUTHORITY_REJECTED"
        )

    # --------------------------------------
    # TEST 03
    # EXPIRED SERVER CERTIFICATE
    # --------------------------------------

    def test_03_expired_certificate(self):

        # The certificate generator independently
        # verifies expiration using OpenSSL.
        #
        # The PostgreSQL preparation script also
        # requires an expired certificate on 55433.
        #
        # libpq may return only a generic
        # certificate verification error.

        config = parameters()

        config["port"] = EXPIRED_PORT

        require(
            config["host"] == "localhost"
            and config["hostaddr"] == "127.0.0.1"
            and config["port"] == 55433
            and config["sslmode"] == "verify-full"
            and config["sslrootcert"]
            == str(TRUSTED_CA),
            "EXPIRED_TEST_PARAMETERS_UNSAFE"
        )

        expect_rejection(
            config,
            (
                "certificate has expired",
                "certificate expired",
                "certificate verify failed"
            )
        )

        print(
            "EXPIRED_ENDPOINT_TLS_REJECTION_VERIFIED"
        )

        print(
            "TLS_03_EXPIRED_CERTIFICATE_REJECTED"
        )

    # --------------------------------------
    # TEST 04
    # HOSTNAME MISMATCH
    # --------------------------------------

    def test_04_hostname_mismatch(self):

        config = parameters()

        config["host"] = "invalid.local"

        require(
            config["hostaddr"] == "127.0.0.1"
            and config["port"] == VALID_PORT
            and config["sslmode"] == "verify-full",
            "HOSTNAME_TEST_PARAMETERS_UNSAFE"
        )

        expect_rejection(
            config,
            (
                "does not match host name",
                "hostname mismatch",
                "does not match hostname"
            )
        )

        print(
            "TLS_04_HOSTNAME_MISMATCH_REJECTED"
        )

    # --------------------------------------
    # TEST 05
    # MISSING ROOT CERTIFICATE
    # --------------------------------------

    def test_05_missing_root_certificate(self):

        with self.assertRaises(
            auth.LocalSafetyError
        ):

            auth.connection_parameters(
                MISSING_CA
            )

        config = parameters()

        config["sslrootcert"] = str(
            MISSING_CA
        )

        expect_rejection(
            config,
            (
                "root certificate file",
                "no such file"
            )
        )

        print(
            "TLS_05_MISSING_ROOT_REJECTED"
        )

    # --------------------------------------
    # TEST 06
    # TLS DISABLED
    # --------------------------------------

    def test_06_tls_disabled(self):

        config = parameters()

        # Negative test only.
        # The isolated server must reject it.

        config["sslmode"] = "disable"

        expect_rejection(
            config,
            (
                "no encryption",
                "ssl off"
            )
        )

        print(
            "TLS_06_UNENCRYPTED_CONNECTION_REJECTED"
        )

    # --------------------------------------
    # TEST 07
    # NETWORK ISOLATION
    # --------------------------------------

    def test_07_network_isolation(self):

        self.assertEqual(
            set(os.listdir("/sys/class/net")),
            {"lo"}
        )

        config = parameters()

        try:

            self.assertEqual(
                config["hostaddr"],
                "127.0.0.1"
            )

            self.assertEqual(
                config["port"],
                VALID_PORT
            )

            self.assertEqual(
                config["sslmode"],
                "verify-full"
            )

        finally:

            config.clear()

        print(
            "TLS_07_NETWORK_ISOLATION_VERIFIED"
        )

    # --------------------------------------
    # TEST 08
    # CONNECTION AND SESSION CLEANUP
    # --------------------------------------

    def test_08_secure_connection_cleanup(self):

        connection = connect_valid()

        try:

            verify_server_tls(connection)

            pid = connection.info.backend_pid

            self.assertIsInstance(pid, int)

            self.assertGreater(pid, 0)

            with connection.cursor() as cursor:

                cursor.execute(
                    """
                    SELECT pg_catalog.pg_backend_pid()
                    """
                )

                self.assertEqual(
                    cursor.fetchone(),
                    (pid,)
                )

        finally:

            auth.close_and_verify(connection)

        self.assertTrue(connection.closed)

        verify_session_closed(pid)

        print(
            "TLS_08_SECURE_SESSION_CLOSED"
        )


# ==========================================
# 10. FINAL DATABASE VERIFICATION
# ==========================================

def verify_final_state():

    with admin_connection() as connection:

        verify_server_tls(connection)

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

            cursor.execute(
                """
                SELECT count(*)
                FROM pg_catalog.pg_stat_activity
                WHERE usename IN (
                    'doge_probe_login',
                    'doge_probe_worker'
                )
                """
            )

            require(
                cursor.fetchone() == (0,),
                "REMAINING_PROBE_SESSIONS"
            )

    print("LOCAL_WALLET_UNCHANGED")

    print("REMAINING_PROBE_SESSIONS: ZERO")


# ==========================================
# 11. VERIFY HARD LOCKED GATES
# ==========================================

def verify_hard_locks():

    for gate in (
        auth.run_production_authentication,
        auth.run_local_authentication
    ):

        try:

            gate()

        except auth.LocalSafetyError:

            continue

        raise RuntimeError(
            "AUTHENTICATION_GATE_NOT_LOCKED"
        )

    print(
        "PRODUCTION_AUTHENTICATION_HARD_LOCKED"
    )

    print(
        "LOCAL_AUTHENTICATION_HARD_LOCKED"
    )


# ==========================================
# 12. MAIN TEST RUNNER
# ==========================================

def run():

    try:

        validate_runtime()

        verify_hard_locks()

        print(
            "TLS_TEST_VERSION: " + VERSION
        )

        suite = (
            unittest.defaultTestLoader
            .loadTestsFromTestCase(
                LocalTLSTests
            )
        )

        require(
            suite.countTestCases()
            == EXPECTED_TLS_TESTS,
            "INVALID_TLS_TEST_COUNT"
        )

        result = unittest.TextTestRunner(
            verbosity=2
        ).run(suite)

        require(
            result.wasSuccessful()
            and result.testsRun
            == EXPECTED_TLS_TESTS
            and not result.skipped
            and not result.expectedFailures
            and not result.unexpectedSuccesses,
            "TLS_TESTS_FAILED"
        )

        verify_final_state()

        verify_hard_locks()

        print(
            "REAL_TLS_TESTS_PASSED: 8/8"
        )

        print(
            "TARGET_OFFLINE_TLS_COUNT: 68"
        )

        print(
            "PREVIOUS_REGRESSION_TESTS_NOT_RUN_HERE"
        )

        print(
            "TLS_ENDPOINT_NORMALIZATION_SUCCESS"
        )

        print(
            "TLS_CERTIFICATE_ERROR_COMPATIBILITY_SUCCESS"
        )

        print(
            "TLS_SESSION_CLEANUP_VERIFIED"
        )

        print(
            "PRODUCTION_DATABASE_CONNECTIONS: ZERO"
        )

        print(
            "PRODUCTION_FINANCIAL_WRITES: ZERO"
        )

        print(
            "REAL_MARKET_REQUESTS: ZERO"
        )

        print(
            "INDEPENDENT_RELOCK_INTEGRATION_PENDING"
        )

        print(
            "TRADING_ENGINE_NOT_STARTED"
        )

        print(
            "KEEP_ALL_CONNECTIONS_LOCKED"
        )

        print(
            "LOCAL_TLS_V15_TEST_SUCCESS"
        )

        return 0

    except Exception as error:

        print(
            "LOCAL_TLS_V15_TEST_FAILED:",
            type(error).__name__
        )

        return 1


# ==========================================
# 13. EXPLICIT LOCAL EXECUTION ONLY
# ==========================================

if __name__ == "__main__":

    if sys.argv[1:] != ["--isolated-tls"]:

        print(
            "EXPLICIT_TLS_TEST_MODE_REQUIRED"
        )

        raise SystemExit(1)

    raise SystemExit(run())
