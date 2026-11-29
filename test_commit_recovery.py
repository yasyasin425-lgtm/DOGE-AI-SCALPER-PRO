
"""
DOGE AI SCALPER PRO
Commit Recovery Tests V1.0
PAPER TRADING ONLY
"""

import unittest
import requests

from copy import deepcopy
from unittest.mock import patch

import commit_recovery as recovery


EVENT = {
    "p_event_id": "DOGEUSDT:SIGNAL:1000",
    "p_event_type": "SIGNAL",
    "p_event_time": 2000,
    "p_candle_time": 1000,
    "p_payload": {
        "paper_trading": True,
        "live_trading": False,
    },
}


SAVED_EVENT = {
    "event_id": EVENT["p_event_id"],
    "event_type": EVENT["p_event_type"],
    "event_time": EVENT["p_event_time"],
    "candle_time": EVENT["p_candle_time"],
    "payload": EVENT["p_payload"],
}


class TestCommitRecovery(unittest.TestCase):

    def setUp(self):

        self.event = deepcopy(EVENT)

        self.saved = deepcopy(SAVED_EVENT)

        self.guard = patch.object(
            recovery,
            "validate_write_mode",
        )

        self.guard.start()

        self.addCleanup(self.guard.stop)

        self.delay = patch.object(
            recovery.time,
            "sleep",
        )

        self.delay.start()

        self.addCleanup(self.delay.stop)


    def test_01_successful_commit(self):

        with patch.object(
            recovery,
            "commit_event",
            return_value={
                "saved": True,
                "status": "COMMITTED",
            },
        ) as commit:

            result = recovery.safe_commit(
                self.event,
                enable_write=True,
            )

            self.assertTrue(result["saved"])

            self.assertEqual(
                result["status"],
                "COMMITTED",
            )

            commit.assert_called_once()


    def test_02_timeout_after_commit(self):

        with patch.object(
            recovery,
            "commit_event",
            side_effect=requests.Timeout,
        ) as commit:

            with patch.object(
                recovery,
                "find_saved_event",
                return_value=self.saved,
            ):

                with patch.object(
                    recovery,
                    "load_state_exact",
                    return_value={"balance": 100},
                ):

                    result = recovery.safe_commit(
                        self.event,
                        enable_write=True,
                    )

        self.assertTrue(result["saved"])

        self.assertEqual(
            result["status"],
            "RECOVERED_COMMIT",
        )

        self.assertFalse(
            result["retry_allowed"]
        )

        commit.assert_called_once()


    def test_03_event_not_found(self):

        with patch.object(
            recovery,
            "find_saved_event",
            return_value=None,
        ) as lookup:

            result = recovery.reconcile_commit(
                self.event
            )

        self.assertIsNone(result["saved"])

        self.assertTrue(
            result["halt_required"]
        )

        self.assertEqual(
            lookup.call_count,
            recovery.MAX_RECOVERY_ATTEMPTS,
        )


    def test_04_database_unavailable(self):

        with patch.object(
            recovery,
            "find_saved_event",
            side_effect=requests.ConnectionError,
        ):

            result = recovery.reconcile_commit(
                self.event
            )

        self.assertEqual(
            result["status"],
            "COMMIT_UNCERTAIN",
        )

        self.assertTrue(
            result["halt_required"]
        )


    def test_05_event_mismatch(self):

        self.saved["event_type"] = "ENTRY"

        with patch.object(
            recovery,
            "find_saved_event",
            return_value=self.saved,
        ):

            with patch.object(
                recovery,
                "load_state_exact",
            ) as load:

                result = recovery.reconcile_commit(
                    self.event
                )

        self.assertTrue(
            result["halt_required"]
        )

        load.assert_not_called()


    def test_06_duplicate_recovery(self):

        with patch.object(
            recovery,
            "commit_event",
            return_value={
                "saved": False,
                "status": "DUPLICATE_OR_OLD",
            },
        ) as commit:

            with patch.object(
                recovery,
                "find_saved_event",
                return_value=self.saved,
            ):

                with patch.object(
                    recovery,
                    "load_state_exact",
                    return_value={"balance": 100},
                ):

                    result = recovery.safe_commit(
                        self.event,
                        enable_write=True,
                    )

        self.assertEqual(
            result["status"],
            "RECOVERED_COMMIT",
        )

        commit.assert_called_once()


    def test_07_no_event(self):

        with patch.object(
            recovery,
            "commit_event",
        ) as commit:

            result = recovery.safe_commit(
                None,
                enable_write=True,
            )

        self.assertEqual(
            result["status"],
            "NO_EVENT",
        )

        commit.assert_not_called()


    def test_08_no_automatic_resend(self):

        with patch.object(
            recovery,
            "commit_event",
            side_effect=requests.Timeout,
        ) as commit:

            with patch.object(
                recovery,
                "find_saved_event",
                return_value=None,
            ):

                result = recovery.safe_commit(
                    self.event,
                    enable_write=True,
                )

        commit.assert_called_once()

        self.assertFalse(
            result["retry_allowed"]
        )

        self.assertTrue(
            result["halt_required"]
        )


    def test_09_delayed_confirmation(self):

        with patch.object(
            recovery,
            "find_saved_event",
            side_effect=[
                None,
                None,
                self.saved,
            ],
        ) as lookup:

            with patch.object(
                recovery,
                "load_state_exact",
                return_value={"balance": 100},
            ):

                result = recovery.reconcile_commit(
                    self.event
                )

        self.assertTrue(result["saved"])

        self.assertEqual(
            lookup.call_count,
            3,
        )


    def test_10_wallet_read_failure(self):

        with patch.object(
            recovery,
            "find_saved_event",
            return_value=self.saved,
        ):

            with patch.object(
                recovery,
                "load_state_exact",
                side_effect=requests.Timeout,
            ):

                result = recovery.reconcile_commit(
                    self.event
                )

        self.assertTrue(
            result["halt_required"]
        )

        self.assertIsNone(result["state"])


    def test_11_original_event_unchanged(self):

        original = deepcopy(self.event)

        with patch.object(
            recovery,
            "find_saved_event",
            return_value=None,
        ):

            recovery.reconcile_commit(
                self.event
            )

        self.assertEqual(
            self.event,
            original,
        )


    def test_12_write_permission_required(self):

        with patch.object(
            recovery,
            "validate_write_mode",
            side_effect=RuntimeError(
                "Writes disabled."
            ),
        ):

            with patch.object(
                recovery,
                "commit_event",
            ) as commit:

                with self.assertRaises(
                    RuntimeError
                ):

                    recovery.safe_commit(
                        self.event,
                        enable_write=False,
                    )

        commit.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)
