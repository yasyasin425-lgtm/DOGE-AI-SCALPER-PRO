
"""
DOGE AI SCALPER PRO
Market Probe V2.0
Offline Safety Tests
"""

import unittest
import socket
import importlib

from unittest.mock import Mock, patch
from dataclasses import FrozenInstanceError


NETWORK_ATTEMPTS = []

GUARDS = []

probe = None

config = None


# =====================================
# 1. NETWORK PROTECTION
# =====================================

def deny_network(*args, **kwargs):

    NETWORK_ATTEMPTS.append(
        "NETWORK_ATTEMPT"
    )

    raise AssertionError(
        "Real network access forbidden."
    )


def setUpModule():

    global probe
    global config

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

        config = importlib.import_module(
            "config"
        )

        probe = importlib.import_module(
            "market_probe"
        )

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
            "REAL NETWORK ATTEMPTS: ZERO",
            flush=True,
        )

    finally:

        for guard in reversed(GUARDS):

            guard.stop()

        GUARDS.clear()


# =====================================
# 2. MOCK RESPONSE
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


# =====================================
# 3. CONFIGURATION TESTS
# =====================================

class ConfigurationTests(
    unittest.TestCase
):

    def test_01_safe_configuration(self):

        self.assertIs(
            probe.validate_configuration(),
            True,
        )

    def test_02_paper_required(self):

        with patch.object(
            config,
            "PAPER_TRADING",
            False,
        ):

            with self.assertRaises(
                probe.ProbeSafetyError
            ):

                probe.validate_configuration()

    def test_03_live_forbidden(self):

        with patch.object(
            config,
            "LIVE_TRADING",
            True,
        ):

            with self.assertRaises(
                probe.ProbeSafetyError
            ):

                probe.validate_configuration()

    def test_04_engine_forbidden(self):

        with patch.object(
            config,
            "ENGINE_ENABLED",
            True,
        ):

            with self.assertRaises(
                probe.ProbeSafetyError
            ):

                probe.validate_configuration()

    def test_05_writes_forbidden(self):

        with patch.object(
            config,
            "ENABLE_DATABASE_WRITES",
            True,
        ):

            with self.assertRaises(
                probe.ProbeSafetyError
            ):

                probe.validate_configuration()

    def test_06_real_market_forbidden(self):

        with patch.object(
            probe,
            "REAL_MARKET_ENABLED",
            True,
        ):

            with self.assertRaises(
                probe.ProbeSafetyError
            ):

                probe.validate_configuration()

    def test_07_real_database_forbidden(self):

        with patch.object(
            probe,
            "REAL_DATABASE_ENABLED",
            True,
        ):

            with self.assertRaises(
                probe.ProbeSafetyError
            ):

                probe.validate_configuration()

    def test_08_retries_forbidden(self):

        with patch.object(
            probe,
            "AUTOMATIC_RETRIES",
            True,
        ):

            with self.assertRaises(
                probe.ProbeSafetyError
            ):

                probe.validate_configuration()

    def test_09_market_lock_required(self):

        with patch.object(
            probe,
            "MARKET_LOCK_REQUIRED",
            False,
        ):

            with self.assertRaises(
                probe.ProbeSafetyError
            ):

                probe.validate_configuration()

    def test_10_request_limit(self):

        for value in (0, 2, True, 1.0):

            with self.subTest(value=value):

                with patch.object(
                    probe,
                    "MAX_PROBE_REQUESTS",
                    value,
                ):

                    with self.assertRaises(
                        probe.ProbeSafetyError
                    ):

                        probe.validate_configuration()


# =====================================
# 4. RESPONSE TESTS
# =====================================

class ResponseTests(
    unittest.TestCase
):

    def test_11_success(self):

        result = probe.classify_response(
            mock_response()
        )

        self.assertEqual(
            result.result,
            "CONNECTION_OK",
        )

        self.assertEqual(
            result.http_status,
            200,
        )

    def test_12_http_418(self):

        result = probe.classify_response(

            mock_response(
                status=418,
                headers={
                    "Retry-After": "7200"
                },
            )

        )

        self.assertEqual(
            result.result,
            "MARKET_BLOCKED",
        )

        self.assertEqual(
            result.retry_after_seconds,
            7200,
        )

    def test_13_http_429(self):

        result = probe.classify_response(

            mock_response(
                status=429,
                headers={
                    "Retry-After": "180"
                },
            )

        )

        self.assertEqual(
            result.result,
            "MARKET_BLOCKED",
        )

        self.assertEqual(
            result.retry_after_seconds,
            180,
        )

    def test_14_unknown_ban_duration(self):

        result = probe.classify_response(
            mock_response(status=418)
        )

        self.assertEqual(
            result.retry_after_seconds,
            3600,
        )

    def test_15_unknown_rate_duration(self):

        result = probe.classify_response(
            mock_response(status=429)
        )

        self.assertEqual(
            result.retry_after_seconds,
            120,
        )

    def test_16_short_retry_delay(self):

        result = probe.classify_response(

            mock_response(
                status=418,
                headers={
                    "Retry-After": "1"
                },
            )

        )

        self.assertEqual(
            result.retry_after_seconds,
            3600,
        )

    def test_17_invalid_retry_delay(self):

        result = probe.classify_response(

            mock_response(
                status=429,
                headers={
                    "Retry-After": "invalid"
                },
            )

        )

        self.assertEqual(
            result.retry_after_seconds,
            120,
        )

    def test_18_excessive_retry_delay(self):

        response = mock_response(

            status=418,

            headers={
                "Retry-After": "315360001"
            },

        )

        with self.assertRaises(
            probe.ProbeSafetyError
        ):

            probe.classify_response(
                response
            )

    def test_19_server_error(self):

        result = probe.classify_response(
            mock_response(status=503)
        )

        self.assertEqual(
            result.result,
            "UNEXPECTED_HTTP_STATUS",
        )

    def test_20_invalid_payload(self):

        for payload in (
            [],
            {"unexpected": True},
            "invalid",
            123,
        ):

            with self.subTest(
                payload=payload
            ):

                result = (
                    probe.classify_response(
                        mock_response(
                            payload=payload
                        )
                    )
                )

                self.assertEqual(
                    result.result,
                    "INVALID_RESPONSE",
                )

    def test_21_invalid_json(self):

        response = mock_response()

        response.json.side_effect = (
            ValueError("Invalid JSON")
        )

        result = probe.classify_response(
            response
        )

        self.assertEqual(
            result.result,
            "INVALID_RESPONSE",
        )

    def test_22_invalid_http_status(self):

        for status in (
            True,
            "200",
            99,
            600,
        ):

            with self.subTest(
                status=status
            ):

                result = (
                    probe.classify_response(
                        mock_response(
                            status=status
                        )
                    )
                )

                self.assertEqual(
                    result.result,
                    "REQUEST_UNCERTAIN",
                )


# =====================================
# 5. SINGLE REQUEST TESTS
# =====================================

class SingleRequestTests(
    unittest.TestCase
):

    def test_23_single_request(self):

        instance = (
            probe.OfflineMarketProbe()
        )

        result = instance.run(
            response=mock_response()
        )

        self.assertEqual(
            result.result,
            "CONNECTION_OK",
        )

        self.assertEqual(
            instance.requests,
            1,
        )

        self.assertIs(
            instance.consumed,
            True,
        )

        self.assertIs(
            result.automatic_retry,
            False,
        )

    def test_24_duplicate_request(self):

        instance = (
            probe.OfflineMarketProbe()
        )

        instance.run(
            response=mock_response()
        )

        with self.assertRaises(
            probe.ProbeSafetyError
        ):

            instance.run(
                response=mock_response()
            )

        self.assertEqual(
            instance.requests,
            1,
        )

    def test_25_timeout_no_retry(self):

        instance = (
            probe.OfflineMarketProbe()
        )

        result = instance.run(
            error=TimeoutError()
        )

        self.assertEqual(
            result.result,
            "REQUEST_UNCERTAIN",
        )

        self.assertEqual(
            instance.requests,
            1,
        )

        with self.assertRaises(
            probe.ProbeSafetyError
        ):

            instance.run(
                response=mock_response()
            )

    def test_26_invalid_outcome(self):

        instance = (
            probe.OfflineMarketProbe()
        )

        with self.assertRaises(
            probe.ProbeSafetyError
        ):

            instance.run()

        with self.assertRaises(
            probe.ProbeSafetyError
        ):

            instance.run(
                response=mock_response(),
                error=TimeoutError(),
            )

        with self.assertRaises(
            probe.ProbeSafetyError
        ):

            instance.run(
                error="invalid"
            )

        self.assertEqual(
            instance.requests,
            0,
        )

    def test_27_real_object_rejected(self):

        instance = (
            probe.OfflineMarketProbe()
        )

        with self.assertRaises(
            probe.ProbeSafetyError
        ):

            instance.run(
                response=object()
            )

        self.assertEqual(
            instance.requests,
            0,
        )

    def test_28_result_immutable(self):

        result = (
            probe.OfflineMarketProbe()
            .run(response=mock_response())
        )

        with self.assertRaises(
            FrozenInstanceError
        ):

            result.financial_writes = True

    def test_29_real_probe_disabled(self):

        with self.assertRaises(
            probe.ProbeSafetyError
        ):

            probe.run_real_probe()

    def test_30_final_safety_status(self):

        status = probe.probe_status()

        forbidden = [

            "real_market_enabled",

            "real_database_enabled",

            "engine_enabled",

            "live_trading",

            "financial_writes",

            "automatic_retries",

            "real_probe_ready",

        ]

        for key in forbidden:

            self.assertIs(
                status[key],
                False,
            )

        self.assertIs(
            status["market_lock_required"],
            True,
        )

        self.assertIs(
            status["authorization_required"],
            True,
        )

        self.assertEqual(
            status["max_requests"],
            1,
        )


if __name__ == "__main__":

    unittest.main(
        verbosity=2
    )
