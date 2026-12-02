
"""
DOGE AI SCALPER PRO
Probe Integration Tests V1.0
30 Offline Safety Tests
"""

import socket
import unittest

from uuid import uuid4
from threading import Event, Thread
from unittest.mock import Mock, patch, call

NETWORK_ATTEMPTS = []
GUARDS = []

TOKEN = str(uuid4())


# =====================================
# 1. NETWORK PROTECTION
# =====================================

def deny_network(*args, **kwargs):

    NETWORK_ATTEMPTS.append(
        "NETWORK_BLOCKED"
    )

    raise AssertionError(
        "Real network access forbidden."
    )


def setUpModule():

    global config
    global market_probe
    global probe_storage
    global probe_controller

    targets = [

        "socket.socket.connect",

        "socket.socket.connect_ex",

        "socket.create_connection",

        "socket.getaddrinfo",

        "requests.sessions.Session.request",

    ]

    try:

        for target in targets:

            guard = patch(
                target,
                side_effect=deny_network,
            )

            guard.start()

            GUARDS.append(guard)

        import config
        import market_probe
        import probe_storage
        import probe_controller

    except BaseException:

        for guard in reversed(GUARDS):

            guard.stop()

        GUARDS.clear()

        raise


def tearDownModule():

    try:

        if NETWORK_ATTEMPTS:

            raise AssertionError(
                "Network attempts detected."
            )

        print(
            "REAL NETWORK ATTEMPTS: ZERO"
        )

    finally:

        for guard in reversed(GUARDS):

            guard.stop()

        GUARDS.clear()


# =====================================
# 2. MOCK HELPERS
# =====================================

def mock_response(
    status=200,
    payload=None,
    headers=None,
):

    response = Mock()

    response.status_code = status

    response.headers = (
        headers
        if headers is not None
        else {}
    )

    response.json.return_value = (
        payload
        if payload is not None
        else {}
    )

    return response


def make_controller(*outcomes):

    transport = Mock(
        side_effect=list(outcomes)
    )

    controller = (
        probe_controller.OfflineProbeController(
            transport
        )
    )

    return controller, transport


# =====================================
# 3. CONFIGURATION TESTS
# =====================================

class ConfigurationTests(
    unittest.TestCase
):

    def test_01_safe_configuration(self):

        self.assertTrue(
            probe_controller
            .validate_configuration()
        )

    def test_02_live_trading_denied(self):

        with patch.object(
            config,
            "LIVE_TRADING",
            True,
        ):

            with self.assertRaises(
                RuntimeError
            ):

                probe_controller.validate_configuration()

    def test_03_engine_enabled_denied(self):

        with patch.object(
            config,
            "ENGINE_ENABLED",
            True,
        ):

            with self.assertRaises(
                RuntimeError
            ):

                probe_controller.validate_configuration()

    def test_04_financial_writes_denied(self):

        with patch.object(
            config,
            "ENABLE_DATABASE_WRITES",
            True,
        ):

            with self.assertRaises(
                RuntimeError
            ):

                probe_controller.validate_configuration()

    def test_05_real_database_denied(self):

        with patch.object(
            probe_storage,
            "REAL_DATABASE_ENABLED",
            True,
        ):

            with self.assertRaises(
                RuntimeError
            ):

                probe_controller.validate_configuration()

    def test_06_real_market_denied(self):

        with patch.object(
            probe_controller,
            "REAL_MARKET_ENABLED",
            True,
        ):

            with self.assertRaises(
                RuntimeError
            ):

                probe_controller.validate_configuration()


# =====================================
# 4. TOKEN AND RESULT VALIDATION
# =====================================

class ValidationTests(
    unittest.TestCase
):

    def test_07_valid_token(self):

        self.assertEqual(

            probe_storage.validate_token(
                TOKEN
            ),

            TOKEN,

        )

    def test_08_invalid_tokens(self):

        for token in [

            None,
            True,
            123,
            "",
            "invalid",
            "00000000-0000-0000-0000-000000000000",

        ]:

            with self.subTest(token=token):

                with self.assertRaises(
                    probe_storage.ProbeStorageError
                ):

                    probe_storage.validate_token(
                        token
                    )

    def test_09_wrong_token_denied(self):

        transport = Mock(
            return_value=TOKEN
        )

        storage = (
            probe_storage.OfflineProbeStorage(
                transport
            )
        )

        storage.grant()

        with self.assertRaises(
            probe_storage.ProbeStorageError
        ):

            storage.consume(
                str(uuid4())
            )

        self.assertEqual(
            transport.call_count,
            1,
        )

    def test_10_invalid_result_denied(self):

        with self.assertRaises(
            probe_storage.ProbeStorageError
        ):

            probe_storage.validate_result(
                {"result": "CONNECTION_OK"}
            )

    def test_11_invalid_status_denied(self):

        result = market_probe.ProbeResult(

            result="CONNECTION_OK",

            http_status=503,

        )

        with self.assertRaises(
            probe_storage.ProbeStorageError
        ):

            probe_storage.validate_result(
                result
            )

    def test_12_invalid_cooldown_denied(self):

        for delay in [

            None,
            True,
            0,
            -1,
            315360001,

        ]:

            with self.subTest(delay=delay):

                result = (
                    market_probe.ProbeResult(

                        result="MARKET_BLOCKED",

                        http_status=418,

                        retry_after_seconds=delay,

                    )
                )

                with self.assertRaises(
                    probe_storage.ProbeStorageError
                ):

                    probe_storage.validate_result(
                        result
                    )


# =====================================
# 5. INTEGRATED LIFECYCLE
# =====================================

class LifecycleTests(
    unittest.TestCase
):

    def test_13_successful_cycle(self):

        controller, transport = (
            make_controller(
                TOKEN,
                True,
                True,
            )
        )

        result = controller.run(
            response=mock_response()
        )

        self.assertEqual(
            result.status,
            "COMPLETED",
        )

        self.assertTrue(
            result.authorization_granted
        )

        self.assertTrue(
            result.authorization_consumed
        )

        self.assertTrue(
            result.result_saved
        )

        self.assertFalse(
            result.uncertain
        )

        self.assertEqual(
            result.requests,
            1,
        )

        self.assertEqual(

            transport.call_args_list,

            [

                call(

                    method="POST",

                    table="rpc/grant_market_probe",

                    payload={},

                    exact=True,

                ),

                call(

                    method="POST",

                    table="rpc/consume_market_probe",

                    payload={
                        "p_token": TOKEN,
                    },

                    exact=True,

                ),

                call(

                    method="POST",

                    table="rpc/finish_market_probe",

                    payload={

                        "p_token": TOKEN,

                        "p_http_status": 200,

                        "p_retry_after_seconds": None,

                        "p_result": "CONNECTION_OK",

                    },

                    exact=True,

                ),

            ],

        )

    def test_14_grant_denied(self):

        controller, transport = (
            make_controller(None)
        )

        result = controller.run(
            response=mock_response()
        )

        self.assertEqual(
            result.status,
            "GRANT_DENIED",
        )

        self.assertEqual(
            result.requests,
            0,
        )

        self.assertEqual(
            transport.call_count,
            1,
        )

    def test_15_consume_denied(self):

        controller, transport = (
            make_controller(
                TOKEN,
                False,
            )
        )

        result = controller.run(
            response=mock_response()
        )

        self.assertEqual(
            result.status,
            "CONSUME_DENIED",
        )

        self.assertEqual(
            result.requests,
            0,
        )

        self.assertEqual(
            transport.call_count,
            2,
        )

    def test_16_http_418(self):

        controller, transport = (
            make_controller(
                TOKEN,
                True,
                True,
            )
        )

        result = controller.run(

            response=mock_response(

                status=418,

                headers={
                    "Retry-After": "7200",
                },

            )

        )

        self.assertEqual(

            result.probe_result.result,

            "MARKET_BLOCKED",

        )

        self.assertEqual(

            result.probe_result
            .retry_after_seconds,

            7200,

        )

        self.assertEqual(
            result.requests,
            1,
        )

        self.assertTrue(
            result.result_saved
        )

        self.assertEqual(

            transport.call_args.kwargs[
                "payload"
            ]["p_http_status"],

            418,

        )

        self.assertEqual(
            transport.call_count,
            3,
        )

    def test_17_http_429(self):

        controller, transport = (
            make_controller(
                TOKEN,
                True,
                True,
            )
        )

        result = controller.run(

            response=mock_response(

                status=429,

                headers={
                    "Retry-After": "180",
                },

            )

        )

        self.assertEqual(

            result.probe_result.result,

            "MARKET_BLOCKED",

        )

        self.assertEqual(

            result.probe_result
            .retry_after_seconds,

            180,

        )

        self.assertEqual(
            result.requests,
            1,
        )

        self.assertTrue(
            result.result_saved
        )

        self.assertEqual(
            transport.call_count,
            3,
        )

    def test_18_invalid_response(self):

        controller, transport = (
            make_controller(
                TOKEN,
                True,
                True,
            )
        )

        result = controller.run(

            response=mock_response(
                payload=["invalid"]
            )

        )

        self.assertEqual(

            result.probe_result.result,

            "INVALID_RESPONSE",

        )

        self.assertTrue(
            result.result_saved
        )

        self.assertEqual(
            transport.call_count,
            3,
        )

    def test_19_http_503(self):

        controller, transport = (
            make_controller(
                TOKEN,
                True,
                True,
            )
        )

        result = controller.run(

            response=mock_response(
                status=503
            )

        )

        self.assertEqual(

            result.probe_result.result,

            "UNEXPECTED_HTTP_STATUS",

        )

        self.assertEqual(
            result.requests,
            1,
        )

        self.assertEqual(
            transport.call_count,
            3,
        )

    def test_20_market_timeout(self):

        controller, transport = (
            make_controller(
                TOKEN,
                True,
                True,
            )
        )

        result = controller.run(

            error=TimeoutError(
                "Mock timeout"
            )

        )

        self.assertEqual(

            result.status,

            "COMPLETED_UNCERTAIN",

        )

        self.assertTrue(
            result.uncertain
        )

        self.assertTrue(
            result.result_saved
        )

        self.assertEqual(
            result.requests,
            1,
        )

        self.assertEqual(
            transport.call_count,
            3,
        )


# =====================================
# 6. FAILURE HANDLING
# =====================================

class FailureTests(
    unittest.TestCase
):

    def test_21_grant_timeout(self):

        controller, transport = (
            make_controller(
                TimeoutError()
            )
        )

        result = controller.run(
            response=mock_response()
        )

        self.assertEqual(
            result.status,
            "GRANT_UNCERTAIN",
        )

        self.assertTrue(
            result.uncertain
        )

        self.assertEqual(
            result.requests,
            0,
        )

        self.assertEqual(
            transport.call_count,
            1,
        )

    def test_22_invalid_grant_response(self):

        controller, transport = (
            make_controller(True)
        )

        result = controller.run(
            response=mock_response()
        )

        self.assertEqual(
            result.status,
            "GRANT_UNCERTAIN",
        )

        self.assertEqual(
            result.requests,
            0,
        )

        self.assertEqual(
            transport.call_count,
            1,
        )

    def test_23_consume_timeout(self):

        controller, transport = (
            make_controller(
                TOKEN,
                TimeoutError(),
            )
        )

        result = controller.run(
            response=mock_response()
        )

        self.assertEqual(
            result.status,
            "CONSUME_UNCERTAIN",
        )

        self.assertTrue(
            result.uncertain
        )

        self.assertEqual(
            result.requests,
            0,
        )

        self.assertEqual(
            transport.call_count,
            2,
        )

    def test_24_invalid_consume_response(self):

        controller, transport = (
            make_controller(
                TOKEN,
                "true",
            )
        )

        result = controller.run(
            response=mock_response()
        )

        self.assertEqual(
            result.status,
            "CONSUME_UNCERTAIN",
        )

        self.assertEqual(
            result.requests,
            0,
        )

        self.assertEqual(
            transport.call_count,
            2,
        )

    def test_25_finish_timeout(self):

        controller, transport = (
            make_controller(
                TOKEN,
                True,
                TimeoutError(),
            )
        )

        result = controller.run(
            response=mock_response()
        )

        self.assertEqual(
            result.status,
            "FINISH_UNCERTAIN",
        )

        self.assertTrue(
            result.uncertain
        )

        self.assertFalse(
            result.result_saved
        )

        self.assertEqual(
            result.requests,
            1,
        )

        self.assertEqual(
            transport.call_count,
            3,
        )

    def test_26_finish_unconfirmed(self):

        controller, transport = (
            make_controller(
                TOKEN,
                True,
                False,
            )
        )

        result = controller.run(
            response=mock_response()
        )

        self.assertEqual(
            result.status,
            "FINISH_UNCONFIRMED",
        )

        self.assertTrue(
            result.uncertain
        )

        self.assertFalse(
            result.result_saved
        )

        self.assertEqual(
            transport.call_count,
            3,
        )


# =====================================
# 7. SINGLE USE AND CONCURRENCY
# =====================================

class SingleUseTests(
    unittest.TestCase
):

    def test_27_duplicate_cycle_denied(self):

        controller, transport = (
            make_controller(
                TOKEN,
                True,
                True,
            )
        )

        controller.run(
            response=mock_response()
        )

        with self.assertRaises(
            probe_controller.ProbeControllerError
        ):

            controller.run(
                response=mock_response()
            )

        self.assertEqual(
            controller.requests,
            1,
        )

        self.assertEqual(
            transport.call_count,
            3,
        )

    def test_28_concurrent_cycle_denied(self):

        entered = Event()

        release = Event()

        results = []

        errors = []

        def transport_call(**kwargs):

            table = kwargs["table"]

            if table == "rpc/grant_market_probe":

                entered.set()

                if not release.wait(5):

                    raise TimeoutError()

                return TOKEN

            if table in (

                "rpc/consume_market_probe",

                "rpc/finish_market_probe",

            ):

                return True

            raise AssertionError(
                "Unexpected operation."
            )

        transport = Mock(
            side_effect=transport_call
        )

        controller = (
            probe_controller.OfflineProbeController(
                transport
            )
        )

        def worker():

            try:

                results.append(

                    controller.run(
                        response=mock_response()
                    )

                )

            except BaseException as exc:

                errors.append(exc)

        thread = Thread(
            target=worker,
            daemon=True,
        )

        thread.start()

        try:

            self.assertTrue(
                entered.wait(5)
            )

            with self.assertRaises(
                probe_controller.ProbeControllerError
            ):

                controller.run(
                    response=mock_response()
                )

        finally:

            release.set()

            thread.join(6)

        self.assertFalse(
            thread.is_alive()
        )

        self.assertEqual(
            errors,
            [],
        )

        self.assertEqual(
            len(results),
            1,
        )

        self.assertEqual(
            results[0].status,
            "COMPLETED",
        )

        self.assertEqual(
            controller.requests,
            1,
        )

        self.assertEqual(
            transport.call_count,
            3,
        )

    def test_29_revoked_token_denied(self):

        transport = Mock(

            side_effect=[
                TOKEN,
                True,
            ]

        )

        storage = (
            probe_storage.OfflineProbeStorage(
                transport
            )
        )

        token = storage.grant()

        self.assertTrue(
            storage.revoke()
        )

        with self.assertRaises(
            probe_storage.ProbeStorageError
        ):

            storage.consume(token)

        self.assertEqual(
            transport.call_count,
            2,
        )

    def test_30_real_access_disabled(self):

        with self.assertRaises(
            probe_controller.ProbeControllerError
        ):

            probe_controller.run_real_controller()

        with self.assertRaises(
            probe_storage.ProbeStorageError
        ):

            probe_storage.create_real_storage()

        status = (
            probe_controller.controller_status()
        )

        self.assertFalse(
            status["real_market_enabled"]
        )

        self.assertFalse(
            status["real_database_enabled"]
        )

        self.assertFalse(
            status["financial_writes"]
        )

        self.assertFalse(
            status["automatic_retries"]
        )

        self.assertTrue(
            status["market_lock_required"]
        )

        self.assertFalse(
            status["real_controller_ready"]
        )


if __name__ == "__main__":

    unittest.main(
        verbosity=2
    )
