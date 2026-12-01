
"""
DOGE AI SCALPER PRO
Market Probe V1.0
OFFLINE SAFETY TESTS ONLY
"""

import math
import unittest

from unittest.mock import Mock, patch

import config
import market_connection as market


VERSION = "1.0"

REAL_MARKET_ENABLED = False

REAL_DATABASE_ENABLED = False

MAX_PROBE_REQUESTS = 1


# =====================================
# SAFETY CONFIGURATION
# =====================================

def validate_probe_configuration():

    if config.PAPER_TRADING is not True:
        raise RuntimeError("Paper mode required.")

    if config.LIVE_TRADING is not False:
        raise RuntimeError("Live trading forbidden.")

    if config.ENGINE_ENABLED is not False:
        raise RuntimeError("Engine must remain disabled.")

    if config.ENABLE_DATABASE_WRITES is not False:
        raise RuntimeError("Financial writes forbidden.")

    if REAL_MARKET_ENABLED is not False:
        raise RuntimeError("Real market access forbidden.")

    if REAL_DATABASE_ENABLED is not False:
        raise RuntimeError("Real database access forbidden.")

    return True


# =====================================
# OFFLINE PROBE
# =====================================

def simulate_probe(response=None, error=None):

    validate_probe_configuration()

    if response is None and error is None:
        raise ValueError("Mock response required.")

    if response is not None and error is not None:
        raise ValueError("Ambiguous mock input.")

    if response is not None:

        if not isinstance(response, Mock):
            raise TypeError("Mock responses only.")

    if error is not None:

        if not isinstance(error, Exception):
            raise TypeError("Invalid simulated error.")

    transport = Mock()

    if error is not None:
        transport.side_effect = error
    else:
        transport.return_value = response

    result = {
        "version": VERSION,
        "mode": "OFFLINE_SIMULATION",
        "status": "NOT_STARTED",
        "http_status": None,
        "retry_seconds": None,
        "requests": 0,
        "automatic_retry": False,
        "market_lock_required": True,
        "real_market_access": False,
        "real_database_access": False,
        "financial_writes": False,
    }

    try:

        reply = transport()

        status = reply.status_code

        if type(status) is not int:

            result["status"] = "INVALID_RESPONSE"

        else:

            result["http_status"] = status

            if status in (418, 429):

                default = (
                    market.DEFAULT_BAN_WAIT
                    if status == 418
                    else market.DEFAULT_RATE_WAIT
                )

                delay = market.retry_after_seconds(
                    reply,
                    default,
                )

                if not math.isfinite(delay):

                    raise ValueError(
                        "Invalid cooldown duration."
                    )

                result["retry_seconds"] = max(
                    1,
                    math.ceil(delay),
                )

                result["status"] = (
                    "MARKET_BLOCKED"
                )

            elif status == 200:

                data = reply.json()

                if isinstance(data, dict) and not data:

                    result["status"] = (
                        "MOCK_CONNECTION_OK"
                    )

                else:

                    result["status"] = (
                        "INVALID_RESPONSE"
                    )

            else:

                result["status"] = (
                    "UNEXPECTED_HTTP_STATUS"
                )

    except Exception:

        result["status"] = (
            "REQUEST_UNCERTAIN"
        )

    finally:

        result["requests"] = (
            transport.call_count
        )

    if result["requests"] > MAX_PROBE_REQUESTS:

        raise RuntimeError(
            "Probe request limit exceeded."
        )

    return result


# =====================================
# MOCK RESPONSE FACTORY
# =====================================

def mock_response(
    status=200,
    retry_after=None,
    payload=None,
):

    response = Mock()

    response.status_code = status

    response.headers = {}

    if retry_after is not None:

        response.headers["Retry-After"] = (
            str(retry_after)
        )

    response.json.return_value = (
        {} if payload is None else payload
    )

    return response


# =====================================
# OFFLINE SAFETY TESTS
# =====================================

class MarketProbeTests(unittest.TestCase):

    def setUp(self):

        validate_probe_configuration()

        self.network = patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError(
                "Real network access forbidden."
            ),
        ).start()

        self.database = patch.object(
            market,
            "request_db",
            side_effect=AssertionError(
                "Real database access forbidden."
            ),
        ).start()

        self.addCleanup(patch.stopall)

    def tearDown(self):

        self.network.assert_not_called()

        self.database.assert_not_called()

        validate_probe_configuration()

    def check_safety(self, result):

        self.assertEqual(
            result["requests"],
            1,
        )

        self.assertFalse(
            result["automatic_retry"]
        )

        self.assertTrue(
            result["market_lock_required"]
        )

        self.assertFalse(
            result["real_market_access"]
        )

        self.assertFalse(
            result["real_database_access"]
        )

        self.assertFalse(
            result["financial_writes"]
        )

    def test_01_default_configuration(self):

        self.assertTrue(
            validate_probe_configuration()
        )

    def test_02_successful_mock_connection(self):

        result = simulate_probe(
            mock_response(200)
        )

        self.assertEqual(
            result["status"],
            "MOCK_CONNECTION_OK",
        )

        self.check_safety(result)

    def test_03_http_418(self):

        result = simulate_probe(
            mock_response(
                418,
                retry_after=3600,
            )
        )

        self.assertEqual(
            result["status"],
            "MARKET_BLOCKED",
        )

        self.assertEqual(
            result["retry_seconds"],
            3600,
        )

        self.check_safety(result)

    def test_04_http_429(self):

        result = simulate_probe(
            mock_response(
                429,
                retry_after=120,
            )
        )

        self.assertEqual(
            result["status"],
            "MARKET_BLOCKED",
        )

        self.assertEqual(
            result["retry_seconds"],
            120,
        )

        self.check_safety(result)

    def test_05_unknown_ban_duration(self):

        result = simulate_probe(
            mock_response(418)
        )

        self.assertEqual(
            result["status"],
            "MARKET_BLOCKED",
        )

        self.assertEqual(
            result["retry_seconds"],
            market.DEFAULT_BAN_WAIT,
        )

        self.check_safety(result)

    def test_06_unknown_rate_duration(self):

        result = simulate_probe(
            mock_response(429)
        )

        self.assertEqual(
            result["retry_seconds"],
            market.DEFAULT_RATE_WAIT,
        )

        self.check_safety(result)

    def test_07_server_error(self):

        result = simulate_probe(
            mock_response(503)
        )

        self.assertEqual(
            result["status"],
            "UNEXPECTED_HTTP_STATUS",
        )

        self.check_safety(result)

    def test_08_timeout(self):

        result = simulate_probe(
            error=TimeoutError(
                "Simulated timeout"
            )
        )

        self.assertEqual(
            result["status"],
            "REQUEST_UNCERTAIN",
        )

        self.check_safety(result)

    def test_09_invalid_response(self):

        result = simulate_probe(
            mock_response(
                200,
                payload=["invalid"],
            )
        )

        self.assertEqual(
            result["status"],
            "INVALID_RESPONSE",
        )

        self.check_safety(result)

    def test_10_invalid_json(self):

        response = mock_response(200)

        response.json.side_effect = (
            ValueError("Invalid JSON")
        )

        result = simulate_probe(response)

        self.assertEqual(
            result["status"],
            "REQUEST_UNCERTAIN",
        )

        self.check_safety(result)

    def test_11_live_mode_rejected(self):

        with patch.object(
            config,
            "LIVE_TRADING",
            True,
        ):

            with self.assertRaises(
                RuntimeError
            ):

                simulate_probe(
                    mock_response(200)
                )

    def test_12_enabled_engine_rejected(self):

        with patch.object(
            config,
            "ENGINE_ENABLED",
            True,
        ):

            with self.assertRaises(
                RuntimeError
            ):

                simulate_probe(
                    mock_response(200)
                )

    def test_13_database_writes_rejected(self):

        with patch.object(
            config,
            "ENABLE_DATABASE_WRITES",
            True,
        ):

            with self.assertRaises(
                RuntimeError
            ):

                simulate_probe(
                    mock_response(200)
                )

    def test_14_real_response_rejected(self):

        with self.assertRaises(TypeError):

            simulate_probe(
                response=object()
            )

    def test_15_missing_response_rejected(self):

        with self.assertRaises(ValueError):

            simulate_probe()


# =====================================
# MAIN
# =====================================

if __name__ == "__main__":

    validate_probe_configuration()

    print(
        "DOGE AI SCALPER PRO",
        flush=True,
    )

    print(
        "MARKET PROBE V1.0",
        flush=True,
    )

    print(
        "MODE: OFFLINE SIMULATION",
        flush=True,
    )

    print(
        "REAL MARKET ACCESS: DISABLED",
        flush=True,
    )

    print(
        "REAL DATABASE ACCESS: DISABLED",
        flush=True,
    )

    unittest.main(verbosity=2)
