"""
DOGE AI SCALPER PRO
Persistent Market Safety Tests V1.0
NO REAL NETWORK REQUESTS
NO DATABASE WRITES
"""

import unittest

from unittest.mock import patch, Mock

import market_connection as mc


PATH = "/api/v3/klines"


class MarketSafetyTests(unittest.TestCase):

    def setUp(self):

        mc.LOCAL_HALT = False
        mc.BLOCKED_UNTIL = 0.0

        patches = {
            "http": patch.object(
                mc.SESSION, "get"
            ),
            "db": patch.object(
                mc, "request_db"
            ),
            "verify": patch.object(
                mc, "verify_market_access"
            ),
            "register": patch.object(
                mc, "register_market_block"
            ),
            "load": patch.object(
                mc, "load_market_safety"
            ),
        }

        for name, patcher in patches.items():

            setattr(
                self,
                name,
                patcher.start(),
            )

            self.addCleanup(
                patcher.stop
            )

        self.db.return_value = True

        self.load.return_value = {
            "provider": "Binance",
            "blocked": False,
            "manual_review_required": False,
            "request_in_progress": False,
            "request_token": None,
            "blocked_until": None,
            "reason": "TEST",
        }

    def response(
        self,
        status=200,
        data=None,
        retry=None,
    ):

        response = Mock()

        response.status_code = status

        response.headers = {}

        if retry is not None:

            response.headers[
                "Retry-After"
            ] = str(retry)

        response.json.return_value = data

        self.http.return_value = response

    # TEST 01

    def test_initial_lock(self):

        self.verify.side_effect = RuntimeError(
            "Persistent market lock active"
        )

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.http.assert_not_called()

    # TEST 02

    def test_database_unavailable(self):

        self.db.side_effect = RuntimeError(
            "Database unavailable"
        )

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.http.assert_not_called()

    # TEST 03

    def test_request_lock_denied(self):

        self.db.return_value = False

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.http.assert_not_called()

    # TEST 04

    def test_successful_request(self):

        data = [[1, 2, 3]]

        self.response(
            status=200,
            data=data,
        )

        result = mc.market_get(PATH)

        self.assertEqual(result, data)

        self.http.assert_called_once()

        self.assertEqual(
            self.db.call_count,
            2,
        )

        acquire = self.db.call_args_list[0]
        release = self.db.call_args_list[1]

        self.assertEqual(
            acquire.args[1],
            "rpc/acquire_market_request",
        )

        self.assertEqual(
            release.args[1],
            "rpc/release_market_request",
        )

        self.assertEqual(
            acquire.kwargs["payload"],
            release.kwargs["payload"],
        )

        self.assertFalse(mc.LOCAL_HALT)

    # TEST 05

    def test_http_418(self):

        self.response(
            status=418,
            data={},
            retry=3600,
        )

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.register.assert_called_once_with(
            418,
            3600,
        )

        self.assertTrue(mc.LOCAL_HALT)

        self.assertEqual(
            self.db.call_count,
            1,
        )

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.http.assert_called_once()

    # TEST 06

    def test_http_429(self):

        self.response(
            status=429,
            data={},
            retry=120,
        )

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.register.assert_called_once_with(
            429,
            120,
        )

        self.assertTrue(mc.LOCAL_HALT)

        self.assertEqual(
            self.db.call_count,
            1,
        )

    # TEST 07

    def test_failed_block_registration(self):

        self.response(
            status=418,
            data={},
        )

        self.register.side_effect = RuntimeError(
            "Unable to save block"
        )

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.assertTrue(mc.LOCAL_HALT)

        self.assertEqual(
            self.db.call_count,
            1,
        )

    # TEST 08

    def test_network_failure(self):

        self.http.side_effect = TimeoutError(
            "Request timeout"
        )

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.assertTrue(mc.LOCAL_HALT)

        self.assertEqual(
            self.db.call_count,
            1,
        )

    # TEST 09

    def test_invalid_response(self):

        self.response(
            status=200,
            data={},
        )

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.assertTrue(mc.LOCAL_HALT)

        self.assertEqual(
            self.db.call_count,
            1,
        )

    # TEST 10

    def test_release_failure(self):

        self.response(
            status=200,
            data=[[1, 2, 3]],
        )

        self.db.side_effect = [
            True,
            False,
        ]

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.assertTrue(mc.LOCAL_HALT)

    # TEST 11

    def test_restart_with_saved_block(self):

        mc.LOCAL_HALT = False
        mc.BLOCKED_UNTIL = 0.0

        self.load.return_value[
            "blocked"
        ] = True

        self.load.return_value[
            "manual_review_required"
        ] = True

        status = mc.connection_status()

        self.assertTrue(
            status["blocked"]
        )

        self.http.assert_not_called()

    # TEST 12

    def test_restart_with_request_lock(self):

        mc.LOCAL_HALT = False
        mc.BLOCKED_UNTIL = 0.0

        self.load.return_value[
            "request_in_progress"
        ] = True

        self.load.return_value[
            "request_token"
        ] = "saved-token"

        status = mc.connection_status()

        self.assertTrue(
            status["blocked"]
        )

        self.http.assert_not_called()

    # TEST 13

    def test_safety_status_unavailable(self):

        self.load.side_effect = RuntimeError(
            "Safety unavailable"
        )

        status = mc.connection_status()

        self.assertTrue(
            status["blocked"]
        )

        self.assertFalse(
            status["persistent_safety"]
        )

        self.http.assert_not_called()

    # TEST 14

    def test_unsupported_endpoint(self):

        with self.assertRaises(ValueError):

            mc.market_get(
                "/unsupported"
            )

        self.http.assert_not_called()

        self.db.assert_not_called()

    # TEST 15

    def test_unexpected_http_status(self):

        self.response(
            status=503,
            data={},
        )

        with self.assertRaises(
            mc.MarketCooldownError
        ):

            mc.market_get(PATH)

        self.assertTrue(mc.LOCAL_HALT)

        self.assertEqual(
            self.db.call_count,
            1,
        )


if __name__ == "__main__":

    unittest.main(
        verbosity=2
    )
