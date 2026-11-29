
"""
DOGE AI SCALPER PRO
Cloud Writer V1 Safety Tests
PAPER TRADING ONLY
"""

import unittest
import config

from copy import deepcopy
from decimal import Decimal
from unittest.mock import patch

from cloud_writer import (
    build_event,
    commit_event,
)

D = Decimal


class TestCloudWriter(unittest.TestCase):

    def setUp(self):

        self.candle = 1800000000000
        self.entry_time = self.candle + 1000
        self.exit_time = self.entry_time + 30000

        self.state = {
            "balance": D("100"),
            "realized_pnl": D("0"),
            "position": None,
            "closed_trades": [],
            "trades": [],
            "day": "2027-01-15",
            "day_start_balance": D("100"),
            "daily_realized_pnl": D("0"),
        }

        self.position = {
            "entry": D("0.06"),
            "qty": D("100"),
            "cost": D("6"),
            "entry_fee": D("0.006"),
            "total_cost": D("6.006"),
            "stop": D("0.0598"),
            "target": D("0.061"),
            "execution_timestamp": self.entry_time,
            "signal_candle_time": self.candle,
            "paper_trading": True,
        }

    def entry_result(self):

        state = deepcopy(self.state)

        state["balance"] -= D("6.006")

        state["position"] = deepcopy(
            self.position
        )

        return {
            "state": state,
            "decision": {
                "action": "BUY",
                "reason": "Test entry",
            },
            "signals": [
                {
                    "candle_time": self.candle,
                    "signal": "BUY",
                    "price": D("0.06"),
                }
            ],
        }

    def exit_result(self):

        old = self.entry_result()["state"]

        state = deepcopy(old)

        trade = {
            "الدخول": D("0.06"),
            "الخروج": D("0.061"),
            "الكمية": D("100"),
            "رسوم الدخول": D("0.006"),
            "رسوم الخروج": D("0.0061"),
            "النتيجة USDT": D("0.0879"),
            "entry_execution_timestamp":
                self.entry_time,
            "exit_execution_timestamp":
                self.exit_time,
        }

        state["balance"] += D("6.0939")

        state["realized_pnl"] += D("0.0879")

        state["daily_realized_pnl"] += D("0.0879")

        state["position"] = None

        state["closed_trades"].append(trade)

        state["trades"] = deepcopy(
            state["closed_trades"]
        )

        result = {
            "state": state,
            "decision": {
                "action": "SELL",
                "reason": "Test exit",
            },
        }

        return old, result

    def event(self):

        return build_event(
            self.state,
            self.entry_result(),
            self.candle,
        )

    def enabled_mode(self):

        return patch.multiple(
            config,
            PAPER_TRADING=True,
            LIVE_TRADING=False,
            ENGINE_ENABLED=True,
            ENABLE_DATABASE_WRITES=True,
        )

    # =================================
    # EVENT PREPARATION TESTS
    # =================================

    def test_01_entry_event(self):

        event = self.event()

        self.assertEqual(
            event["p_event_type"],
            "ENTRY",
        )

        self.assertEqual(
            event["p_candle_time"],
            self.candle,
        )

        self.assertEqual(
            event["p_event_time"],
            self.entry_time,
        )

        self.assertEqual(
            event["p_state"]["balance"],
            D("93.994"),
        )

    def test_02_stable_entry_id(self):

        first = self.event()
        second = self.event()

        self.assertEqual(
            first["p_event_id"],
            second["p_event_id"],
        )

    def test_03_independent_exit(self):

        old, result = self.exit_result()

        event = build_event(old, result)

        self.assertEqual(
            event["p_event_type"],
            "EXIT",
        )

        self.assertIsNone(
            event["p_candle_time"]
        )

        self.assertEqual(
            event["p_signals"],
            [],
        )

        self.assertEqual(
            event["p_state"]["balance"],
            D("100.0879"),
        )

    def test_04_stable_exit_id(self):

        old, result = self.exit_result()

        first = build_event(old, result)

        second = build_event(old, result)

        self.assertEqual(
            first["p_event_id"],
            second["p_event_id"],
        )

    def test_05_signal_event(self):

        result = {
            "state": deepcopy(self.state),
            "decision": {
                "action": "HOLD",
                "reason": "No entry signal",
            },
            "signals": [],
        }

        event = build_event(
            self.state,
            result,
            self.candle,
        )

        self.assertEqual(
            event["p_event_type"],
            "SIGNAL",
        )

    def test_06_hold_open_position(self):

        old = self.entry_result()["state"]

        result = {
            "state": deepcopy(old),
            "decision": {
                "action": "HOLD",
                "reason": "Position monitored",
            },
        }

        self.assertIsNone(
            build_event(
                old,
                result,
                self.candle,
            )
        )

    def test_07_negative_balance(self):

        result = self.entry_result()

        result["state"]["balance"] = D("-1")

        with self.assertRaises(RuntimeError):

            build_event(
                self.state,
                result,
                self.candle,
            )

    def test_08_trade_history_protection(self):

        old = deepcopy(self.state)

        old["closed_trades"] = [
            {"test_trade": 1}
        ]

        result = self.entry_result()

        with self.assertRaises(RuntimeError):

            build_event(
                old,
                result,
                self.candle,
            )

    def test_09_signal_balance_protection(self):

        state = deepcopy(self.state)

        state["balance"] = D("999")

        result = {
            "state": state,
            "decision": {
                "action": "HOLD",
            },
        }

        with self.assertRaises(RuntimeError):

            build_event(
                self.state,
                result,
                self.candle,
            )

    def test_10_original_state_unchanged(self):

        original = deepcopy(self.state)

        self.event()

        self.assertEqual(
            self.state,
            original,
        )

    # =================================
    # WRITE PROTECTION TESTS
    # =================================

    def test_11_disabled_engine(self):

        with self.enabled_mode():

            with patch.object(
                config,
                "ENGINE_ENABLED",
                False,
            ):

                with patch(
                    "cloud_writer.request_db"
                ) as request:

                    with self.assertRaises(
                        RuntimeError
                    ):

                        commit_event(
                            self.event(),
                            enable_write=True,
                        )

                    request.assert_not_called()

    def test_12_live_trading_blocked(self):

        with self.enabled_mode():

            with patch.object(
                config,
                "LIVE_TRADING",
                True,
            ):

                with patch(
                    "cloud_writer.request_db"
                ) as request:

                    with self.assertRaises(
                        RuntimeError
                    ):

                        commit_event(
                            self.event(),
                            enable_write=True,
                        )

                    request.assert_not_called()

    def test_13_explicit_permission_required(self):

        with self.enabled_mode():

            with patch(
                "cloud_writer.request_db"
            ) as request:

                with self.assertRaises(
                    RuntimeError
                ):

                    commit_event(self.event())

                request.assert_not_called()

    def test_14_database_writes_disabled(self):

        with self.enabled_mode():

            with patch.object(
                config,
                "ENABLE_DATABASE_WRITES",
                False,
            ):

                with patch(
                    "cloud_writer.request_db"
                ) as request:

                    with self.assertRaises(
                        RuntimeError
                    ):

                        commit_event(
                            self.event(),
                            enable_write=True,
                        )

                    request.assert_not_called()

    # =================================
    # MOCK API TESTS
    # =================================

    def test_15_successful_commit(self):

        event = self.event()

        with self.enabled_mode():

            with patch(
                "cloud_writer.request_db",
                return_value=True,
            ) as request:

                result = commit_event(
                    event,
                    enable_write=True,
                )

                self.assertTrue(
                    result["saved"]
                )

                self.assertEqual(
                    result["status"],
                    "COMMITTED",
                )

                request.assert_called_once_with(
                    method="POST",
                    table="rpc/commit_engine_event",
                    payload=event,
                    exact=True,
                )

    def test_16_duplicate_commit(self):

        with self.enabled_mode():

            with patch(
                "cloud_writer.request_db",
                return_value=False,
            ):

                result = commit_event(
                    self.event(),
                    enable_write=True,
                )

                self.assertFalse(
                    result["saved"]
                )

                self.assertEqual(
                    result["status"],
                    "DUPLICATE_OR_OLD",
                )

    def test_17_connection_failure(self):

        event = self.event()

        original = deepcopy(event)

        with self.enabled_mode():

            with patch(
                "cloud_writer.request_db",
                side_effect=RuntimeError(
                    "Connection unavailable"
                ),
            ):

                with self.assertRaises(
                    RuntimeError
                ):

                    commit_event(
                        event,
                        enable_write=True,
                    )

        self.assertEqual(
            event,
            original,
        )

    def test_18_unexpected_response(self):

        with self.enabled_mode():

            with patch(
                "cloud_writer.request_db",
                return_value=None,
            ):

                with self.assertRaises(
                    RuntimeError
                ):

                    commit_event(
                        self.event(),
                        enable_write=True,
                    )

    def test_19_no_event(self):

        with self.enabled_mode():

            with patch(
                "cloud_writer.request_db"
            ) as request:

                result = commit_event(
                    None,
                    enable_write=True,
                )

                self.assertFalse(
                    result["saved"]
                )

                self.assertEqual(
                    result["status"],
                    "NO_EVENT",
                )

                request.assert_not_called()

    def test_20_paper_trading_required(self):

        with self.enabled_mode():

            with patch.object(
                config,
                "PAPER_TRADING",
                False,
            ):

                with patch(
                    "cloud_writer.request_db"
                ) as request:

                    with self.assertRaises(
                        RuntimeError
                    ):

                        commit_event(
                            self.event(),
                            enable_write=True,
                        )

                    request.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)
