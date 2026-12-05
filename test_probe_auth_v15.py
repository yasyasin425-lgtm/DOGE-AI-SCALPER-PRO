# File: test_probe_auth_v15.py
# Commit: Add twenty authentication security tests V1.5
# DOGE AI SCALPER PRO
# Step 230.7.3.7.14.6.4.3

"""
AUTHENTICATION SECURITY V1.5

Twenty additional preparation tests.
Preserves the forty original V1.4 tests.

No PostgreSQL connections.
No production credentials.
No market requests.
No production financial writes.
"""

import os
import io
import time
import unittest
import tempfile

from pathlib import Path
from dataclasses import replace
from contextlib import redirect_stdout
from unittest.mock import Mock, MagicMock, patch

import psycopg

import probe_auth_local as auth
import probe_relock_guard as guard


# ==========================================
# 1. CONFIGURATION
# ==========================================

VERSION = "1.5"

PREVIOUS_TEST_COUNT = 40
EXPECTED_TEST_COUNT = 20
TARGET_TOTAL_TEST_COUNT = 60

REAL_AUTH_ENABLED = False
REAL_MARKET_ENABLED = False
LIVE_TRADING_ENABLED = False
FINANCIAL_WRITES_ENABLED = False
AUTOMATIC_RETRIES = False


# ==========================================
# 2. SECURITY TEST SUITE
# ==========================================

class AuthenticationV15Tests(unittest.TestCase):

    def setUp(self):

        self.environment = patch.dict(
            os.environ,
            {},
            clear=True
        )

        self.environment.start()

        self.addCleanup(
            self.environment.stop
        )

        self.directory = (
            tempfile.TemporaryDirectory(
                prefix="doge-auth-v15-"
            )
        )

        self.addCleanup(
            self.directory.cleanup
        )

        self.path = Path(
            self.directory.name
        ).resolve()

        self.certificate = (
            self.path / "test-ca.crt"
        )

        self.certificate.write_text(
            "OFFLINE_CERTIFICATE_FIXTURE",
            encoding="utf-8"
        )

        self.certificate.chmod(0o600)


    def create_guard(self):

        return guard.PersistentRelockGuard(
            self.path
        )


    def create_authorization(self):

        now = time.monotonic()

        return auth.LocalAuthorization(

            approval=auth.LOCAL_APPROVAL_CODE,

            guard_id="offline-test-guard",

            issued_at=now,

            expires_at=now + 60

        )


    def create_connection(self):

        connection = MagicMock()

        cursor = MagicMock()

        connection.closed = False

        connection.pgconn.ssl_in_use = True

        connection.cursor.return_value \
            .__enter__.return_value = cursor

        state = {

            "role": auth.LOCAL_LOGIN_ROLE

        }

        def execute(query, params=None):

            normalized = " ".join(
                query.split()
            )

            if normalized == (
                "SET LOCAL ROLE doge_probe_worker"
            ):

                state["role"] = (
                    auth.LOCAL_WORKER_ROLE
                )

            elif normalized == "RESET ROLE":

                state["role"] = (
                    auth.LOCAL_LOGIN_ROLE
                )

            if normalized == (
                "SELECT current_user, "
                "session_user, current_database()"
            ):

                cursor.fetchone.return_value = (

                    state["role"],

                    auth.LOCAL_LOGIN_ROLE,

                    auth.LOCAL_DATABASE

                )

            else:

                cursor.fetchone.return_value = (
                    True,
                )

        def close():

            connection.closed = True

        cursor.execute.side_effect = execute

        connection.close.side_effect = close

        return connection, cursor


    # ======================================
    # TEST 41
    # ======================================

    def test_41_untrusted_grantor_rejected(self):

        cursor = MagicMock()

        cursor.fetchone.return_value = (
            False,
        )

        with self.assertRaisesRegex(

            auth.LocalSafetyError,

            "ROLE_MEMBERSHIP_OR_GRANTOR_UNSAFE"

        ):

            auth.check_exact_membership(
                cursor
            )

        query, params = (
            cursor.execute.call_args.args
        )

        self.assertIn(
            "m.grantor",
            query
        )

        self.assertIn(
            "grantor.rolname",
            query
        )

        self.assertEqual(
            params[2],
            "postgres"
        )


    # ======================================
    # TEST 42
    # ======================================

    def test_42_extra_membership_rejected(self):

        cursor = MagicMock()

        cursor.fetchone.return_value = (
            False,
        )

        with self.assertRaises(
            auth.LocalSafetyError
        ):

            auth.check_exact_membership(
                cursor
            )

        query = (
            cursor.execute.call_args.args[0]
        )

        self.assertIn(
            "count(*) = 1",
            query
        )

        self.assertIn(
            "NOT m.admin_option",
            query
        )

        self.assertIn(
            "NOT m.inherit_option",
            query
        )

        self.assertIn(
            "m.set_option",
            query
        )


    # ======================================
    # TEST 43
    # ======================================

    def test_43_transaction_timeout(self):

        cursor = MagicMock()

        auth.begin_read_only(cursor)

        queries = [

            call.args[0]

            for call in
            cursor.execute.call_args_list

        ]

        self.assertIn(

            "SET LOCAL transaction_timeout "
            "= '30s'",

            queries

        )

        cursor.fetchone.return_value = (
            False,
        )

        with self.assertRaises(
            auth.LocalSafetyError
        ):

            auth.check_transaction_security(
                cursor
            )

        self.assertIn(

            "transaction_timeout",

            cursor.execute.call_args.args[0]

        )


    # ======================================
    # TEST 44
    # ======================================

    def test_44_idle_session_timeout(self):

        cursor = MagicMock()

        auth.begin_read_only(cursor)

        queries = [

            call.args[0]

            for call in
            cursor.execute.call_args_list

        ]

        self.assertIn(

            "SET LOCAL idle_session_timeout "
            "= '20s'",

            queries

        )

        cursor.fetchone.return_value = (
            False,
        )

        with self.assertRaises(
            auth.LocalSafetyError
        ):

            auth.check_transaction_security(
                cursor
            )

        self.assertIn(

            "idle_session_timeout",

            cursor.execute.call_args.args[0]

        )


    # ======================================
    # TEST 45
    # ======================================

    def test_45_nonlocal_endpoint_rejected(self):

        with patch.object(

            auth,

            "LOCAL_HOSTADDR",

            "192.0.2.1"

        ):

            with self.assertRaises(
                auth.LocalSafetyError
            ):

                auth.connection_parameters(
                    self.certificate
                )


    # ======================================
    # TEST 46
    # ======================================

    def test_46_wrong_port_rejected(self):

        with patch.object(

            auth,

            "LOCAL_PORT",

            5432

        ):

            with self.assertRaises(
                auth.LocalSafetyError
            ):

                auth.connection_parameters(
                    self.certificate
                )


    # ======================================
    # TEST 47
    # ======================================

    def test_47_wrong_database_identity(self):

        cursor = MagicMock()

        cursor.fetchone.return_value = (

            auth.LOCAL_LOGIN_ROLE,

            auth.LOCAL_LOGIN_ROLE,

            "unexpected_database"

        )

        with self.assertRaisesRegex(

            auth.LocalSafetyError,

            "DATABASE_IDENTITY_MISMATCH"

        ):

            auth.check_database_identity(

                cursor,

                auth.LOCAL_LOGIN_ROLE

            )


    # ======================================
    # TEST 48
    # ======================================

    def test_48_missing_certificate(self):

        missing = (
            self.path / "missing-ca.crt"
        )

        with self.assertRaises(
            auth.LocalSafetyError
        ):

            auth.connection_parameters(
                missing
            )


    # ======================================
    # TEST 49
    # ======================================

    def test_49_tls_required(self):

        parameters = (
            auth.connection_parameters(
                self.certificate
            )
        )

        self.assertEqual(

            parameters["sslmode"],

            "verify-full"

        )

        self.assertEqual(

            parameters["gssencmode"],

            "disable"

        )

        connection = MagicMock()

        connection.pgconn.ssl_in_use = False

        with self.assertRaises(
            auth.LocalSafetyError
        ):

            auth.check_tls(connection)


    # ======================================
    # TEST 50
    # ======================================

    def test_50_environment_override(self):

        forbidden = (

            "PGHOST",

            "PGPORT",

            "PGSERVICE",

            "PGSSLMODE",

            "PGPASSWORD",

            "SUPABASE_URL",

            "SUPABASE_SERVICE_ROLE_KEY",

            "DATABASE_URL",

            "DOGE_PROBE_DB_PASSWORD"

        )

        for name in forbidden:

            with self.subTest(name=name):

                with patch.dict(

                    os.environ,

                    {name: "OFFLINE_FORBIDDEN"}

                ):

                    with self.assertRaises(
                        auth.LocalSafetyError
                    ):

                        auth.connection_parameters(
                            self.certificate
                        )


    # ======================================
    # TEST 51
    # ======================================

    def test_51_retries_remain_disabled(self):

        self.assertIs(

            auth.AUTOMATIC_RETRIES,

            False

        )

        with patch.object(

            auth,

            "AUTOMATIC_RETRIES",

            True

        ):

            with self.assertRaises(
                auth.LocalSafetyError
            ):

                auth.validate_configuration()


    # ======================================
    # TEST 52
    # ======================================

    def test_52_unarmed_guard_rejected(self):

        instance = self.create_guard()

        authorization = (
            self.create_authorization()
        )

        with self.assertRaises(
            guard.GuardSafetyError
        ):

            instance.consume(
                authorization
            )

        self.assertEqual(

            instance.snapshot()["state"],

            guard.STATE_LOCKED

        )


    # ======================================
    # TEST 53
    # ======================================

    def test_53_expired_authorization(self):

        instance = self.create_guard()

        authorization = instance.arm(

            auth.LOCAL_APPROVAL_CODE,

            duration=10

        )

        with patch.object(

            time,

            "monotonic",

            return_value=(
                authorization.expires_at + 1
            )

        ):

            with self.assertRaises(
                auth.LocalSafetyError
            ):

                instance.consume(
                    authorization
                )

            self.assertEqual(

                instance.poll(),

                guard.STATE_PENDING

            )


    # ======================================
    # TEST 54
    # ======================================

    def test_54_invalid_authorization(self):

        instance = self.create_guard()

        with self.assertRaises(
            guard.GuardSafetyError
        ):

            instance.arm(
                "INVALID_APPROVAL"
            )

        authorization = instance.arm(

            auth.LOCAL_APPROVAL_CODE,

            duration=60

        )

        forged = replace(

            authorization,

            guard_id="invalid-guard-id"

        )

        with self.assertRaises(
            guard.GuardSafetyError
        ):

            instance.consume(forged)

        self.assertEqual(

            instance.snapshot()["state"],

            guard.STATE_ARMED

        )


    # ======================================
    # TEST 55
    # ======================================

    def test_55_persistent_replay_denied(self):

        first = self.create_guard()

        authorization = first.arm(

            auth.LOCAL_APPROVAL_CODE,

            duration=60

        )

        second = self.create_guard()

        self.assertIs(

            first.consume(authorization),

            True

        )

        with self.assertRaises(
            guard.GuardSafetyError
        ):

            second.consume(authorization)

        self.assertEqual(

            second.snapshot()["state"],

            guard.STATE_CONSUMED

        )


    # ======================================
    # TEST 56
    # ======================================

    def test_56_query_failure_cleanup(self):

        connection, cursor = (
            self.create_connection()
        )

        with patch.object(

            auth,

            "check_database_identity",

            side_effect=RuntimeError(
                "OFFLINE_QUERY_FAILURE"
            )

        ):

            with self.assertRaises(
                RuntimeError
            ):

                try:

                    auth.inspect_local_connection(
                        connection
                    )

                finally:

                    auth.close_and_verify(
                        connection
                    )

        queries = [

            call.args[0]

            for call in
            cursor.execute.call_args_list

        ]

        self.assertIn(
            "ROLLBACK",
            queries
        )

        self.assertIs(
            connection.closed,
            True
        )

        connection.close.assert_called_once()


    # ======================================
    # TEST 57
    # ======================================

    def test_57_close_failure_rejected(self):

        connection = MagicMock()

        connection.closed = False

        connection.close.side_effect = (
            RuntimeError(
                "OFFLINE_CLOSE_FAILURE"
            )
        )

        with self.assertRaisesRegex(

            auth.LocalSafetyError,

            "CONNECTION_CLOSE_FAILED"

        ):

            auth.close_and_verify(
                connection
            )


    # ======================================
    # TEST 58
    # ======================================

    def test_58_unconfirmed_relock(self):

        instance = self.create_guard()

        instance.arm(

            auth.LOCAL_APPROVAL_CODE,

            duration=60

        )

        self.assertEqual(

            instance.request_relock(),

            guard.STATE_PENDING

        )

        with self.assertRaises(
            guard.GuardSafetyError
        ):

            guard.confirm_database_relock()

        self.assertEqual(

            instance.mark_relock_unconfirmed(),

            guard.STATE_FAILED

        )

        with self.assertRaises(
            guard.GuardSafetyError
        ):

            instance.arm(

                auth.LOCAL_APPROVAL_CODE

            )


    # ======================================
    # TEST 59
    # ======================================

    def test_59_secret_not_printed(self):

        secret = "OFFLINE_PRIVATE_TEST_SECRET"

        output = io.StringIO()

        with patch.object(

            auth,

            "validate_configuration",

            side_effect=RuntimeError(secret)

        ):

            with redirect_stdout(output):

                result = auth.run_preflight()

        self.assertEqual(
            result,
            1
        )

        self.assertNotIn(

            secret,

            output.getvalue()

        )

        self.assertIn(

            "LOCAL_AUTH_V15_PREFLIGHT_FAILED",

            output.getvalue()

        )


    # ======================================
    # TEST 60
    # ======================================

    def test_60_production_hard_locked(self):

        output = io.StringIO()

        with redirect_stdout(output):

            self.assertEqual(

                auth.run_preflight(),

                0

            )

            self.assertEqual(

                guard.run_preflight(),

                0

            )

        with self.assertRaises(
            auth.LocalSafetyError
        ):

            auth.run_production_authentication()

        with self.assertRaises(
            auth.LocalSafetyError
        ):

            auth.run_local_authentication()

        with self.assertRaises(
            guard.GuardSafetyError
        ):

            guard.run_production_guard()

        with self.assertRaises(
            guard.GuardSafetyError
        ):

            guard.execute_database_relock()

        self.assertIs(
            auth.REAL_AUTH_ENABLED,
            False
        )

        self.assertIs(
            auth.LOCAL_AUTH_ENABLED,
            False
        )

        self.assertIs(
            guard.DATABASE_RELOCK_ENABLED,
            False
        )


# ==========================================
# 3. OFFLINE EXECUTION
# ==========================================

def run_offline_tests():

    try:

        auth.validate_configuration()

        auth.validate_environment()

        guard.validate_guard_configuration()

        if any((

            REAL_AUTH_ENABLED,

            REAL_MARKET_ENABLED,

            LIVE_TRADING_ENABLED,

            FINANCIAL_WRITES_ENABLED,

            AUTOMATIC_RETRIES

        )):

            raise RuntimeError(
                "UNSAFE_TEST_CONFIGURATION"
            )

    except Exception:

        print(
            "V15_TEST_ENVIRONMENT_REJECTED"
        )

        return 1

    suite = (

        unittest.defaultTestLoader

        .loadTestsFromTestCase(

            AuthenticationV15Tests

        )

    )

    with patch.object(

        psycopg,

        "connect",

        side_effect=RuntimeError(

            "REAL_CONNECTION_FORBIDDEN"

        )

    ) as real_connect:

        result = unittest.TextTestRunner(

            verbosity=2

        ).run(suite)

        if real_connect.call_count != 0:

            print(

                "REAL_CONNECTION_ATTEMPT_DETECTED"

            )

            return 1

    if not result.wasSuccessful():

        print(
            "V15_OFFLINE_TESTS_FAILED"
        )

        return 1

    if result.testsRun != EXPECTED_TEST_COUNT:

        print(
            "UNEXPECTED_TEST_COUNT"
        )

        return 1

    if result.skipped or result.expectedFailures:

        print(
            "INCOMPLETE_TEST_EXECUTION"
        )

        return 1

    print(
        "AUTH_SECURITY_VERSION: 1.5"
    )

    print(
        "V15_NEW_OFFLINE_TESTS_PASSED: 20/20"
    )

    print(
        "V14_REGRESSION_TESTS_NOT_RUN_HERE"
    )

    print(
        "TARGET_COMBINED_TEST_COUNT: 60"
    )

    print(
        "PSYCOPG_CONNECTION_ATTEMPTS: ZERO"
    )

    print(
        "PRODUCTION_AUTHENTICATION_HARD_LOCKED"
    )

    print(
        "LOCAL_AUTHENTICATION_HARD_LOCKED"
    )

    print(
        "DATABASE_RELOCK_PENDING_INTEGRATION"
    )

    print(
        "REAL_TLS_TEST_PENDING"
    )

    print(
        "REAL_MARKET_REQUESTS: ZERO"
    )

    print(
        "PRODUCTION_FINANCIAL_WRITES: ZERO"
    )

    print(
        "TRADING_ENGINE_NOT_STARTED"
    )

    print(
        "V15_OFFLINE_PREPARATION_SUCCESS"
    )

    return 0


if __name__ == "__main__":

    raise SystemExit(
        run_offline_tests()
    )
