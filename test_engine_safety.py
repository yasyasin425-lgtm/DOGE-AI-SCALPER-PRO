
"""
DOGE AI SCALPER PRO
Persistent Safety Tests V1.0
PAPER TRADING ONLY
"""

import unittest

from unittest.mock import patch

import requests
import engine_safety as safety


EVENT = {
    "p_event_id": "TEST-SIGNAL-1000",
    "p_event_type": "SIGNAL",
}

READY = {
    "halted": False,
    "halt_reason": None,
    "pending_event_id": None,
    "pending_event": None,
}

HALTED = {
    "halted": True,
    "halt_reason": "INITIAL_SETUP",
    "pending_event_id": None,
    "pending_event": None,
}

PENDING = {
    "halted": True,
    "halt_reason": "PENDING_COMMIT",
    "pending_event_id": EVENT["p_event_id"],
    "pending_event": EVENT,
}


class TestEngineSafety(unittest.TestCase):

    def setUp(self):

        guard = patch.object(
            safety,
            "validate_write_mode",
        )

        guard.start()

        self.addCleanup(guard.stop)


    def test_01_ready_engine(self):

        with patch.object(
            safety,
            "load_safety",
            return_value=READY,
        ):

            self.assertTrue(
                safety.verify_engine_ready()
            )


    def test_02_halted_engine(self):

        with patch.object(
            safety,
            "load_safety",
            return_value=HALTED,
        ):

            with self.assertRaises(RuntimeError):

                safety.verify_engine_ready()


    def test_03_pending_event_blocks_engine(self):

        with patch.object(
            safety,
            "load_safety",
            return_value=PENDING,
        ):

            with self.assertRaises(RuntimeError):

                safety.verify_engine_ready()


    def test_04_missing_safety_row(self):

        with patch.object(
            safety,
            "request_db",
            return_value=[],
        ):

            with self.assertRaises(RuntimeError):

                safety.load_safety()


    def test_05_invalid_safety_state(self):

        with patch.object(
            safety,
            "request_db",
            return_value=[
                {"halted": "invalid"}
            ],
        ):

            with self.assertRaises(RuntimeError):

                safety.load_safety()


    def test_06_reservation_success(self):

        with patch.object(
            safety,
            "request_db",
            return_value=True,
        ) as request:

            result = safety.reserve_event(
                EVENT,
                enable_write=True,
            )

        self.assertTrue(result)

        request.assert_called_once()


    def test_07_reservation_rejected(self):

        with patch.object(
            safety,
            "request_db",
            return_value=False,
        ):

            result = safety.reserve_event(
                EVENT,
                enable_write=True,
            )

        self.assertFalse(result)


    def test_08_successful_protected_commit(self):

        with patch.object(
            safety,
            "verify_engine_ready",
            return_value=True,
        ):

            with patch.object(
                safety,
                "reserve_event",
                return_value=True,
            ) as reserve:

                with patch.object(
                    safety,
                    "safe_commit",
                    return_value={
                        "saved": True,
                        "status": "COMMITTED",
                    },
                ) as commit:

                    with patch.object(
                        safety,
                        "release_event",
                        return_value=True,
                    ) as release:

                        result = safety.protected_commit(
                            EVENT,
                            enable_write=True,
                        )

        self.assertTrue(result["saved"])

        reserve.assert_called_once()
        commit.assert_called_once()
        release.assert_called_once()


    def test_09_uncertain_commit_retains_lock(self):

        with patch.object(
            safety,
            "verify_engine_ready",
            return_value=True,
        ):

            with patch.object(
                safety,
                "reserve_event",
                return_value=True,
            ):

                with patch.object(
                    safety,
                    "safe_commit",
                    return_value={
                        "saved": None,
                        "status": "COMMIT_UNCERTAIN",
                    },
                ):

                    with patch.object(
                        safety,
                        "release_event",
                    ) as release:

                        with self.assertRaises(
                            RuntimeError
                        ):

                            safety.protected_commit(
                                EVENT,
                                enable_write=True,
                            )

        release.assert_not_called()


    def test_10_failed_reservation_blocks_commit(self):

        with patch.object(
            safety,
            "verify_engine_ready",
            return_value=True,
        ):

            with patch.object(
                safety,
                "reserve_event",
                return_value=False,
            ):

                with patch.object(
                    safety,
                    "safe_commit",
                ) as commit:

                    with self.assertRaises(
                        RuntimeError
                    ):

                        safety.protected_commit(
                            EVENT,
                            enable_write=True,
                        )

        commit.assert_not_called()


    def test_11_restart_recovers_saved_event(self):

        with patch.object(
            safety,
            "load_safety",
            return_value=PENDING,
        ):

            with patch.object(
                safety,
                "reconcile_commit",
                return_value={
                    "saved": True,
                    "status": "RECOVERED_COMMIT",
                },
            ):

                with patch.object(
                    safety,
                    "release_event",
                    return_value=True,
                ):

                    with patch.object(
                        safety,
                        "verify_engine_ready",
                        return_value=True,
                    ):

                        result = safety.recover_pending_event(
                            enable_write=True
                        )

        self.assertEqual(
            result["status"],
            "PENDING_COMMIT_RECOVERED",
        )


    def test_12_unresolved_restart_retains_lock(self):

        with patch.object(
            safety,
            "load_safety",
            return_value=PENDING,
        ):

            with patch.object(
                safety,
                "reconcile_commit",
                return_value={"saved": None},
            ):

                with patch.object(
                    safety,
                    "release_event",
                ) as release:

                    with self.assertRaises(
                        RuntimeError
                    ):

                        safety.recover_pending_event(
                            enable_write=True
                        )

        release.assert_not_called()


    def test_13_initial_lock_requires_review(self):

        with patch.object(
            safety,
            "load_safety",
            return_value=HALTED,
        ):

            with self.assertRaises(RuntimeError):

                safety.recover_pending_event(
                    enable_write=True
                )


    def test_14_connection_failure_blocks_engine(self):

        with patch.object(
            safety,
            "load_safety",
            side_effect=requests.ConnectionError,
        ):

            with patch.object(
                safety,
                "reserve_event",
            ) as reserve:

                with self.assertRaises(
                    requests.ConnectionError
                ):

                    safety.protected_commit(
                        EVENT,
                        enable_write=True,
                    )

        reserve.assert_not_called()


    def test_15_write_permission_required(self):

        with patch.object(
            safety,
            "validate_write_mode",
            side_effect=RuntimeError(
                "Writes disabled."
            ),
        ):

            with patch.object(
                safety,
                "request_db",
            ) as request:

                with self.assertRaises(
                    RuntimeError
                ):

                    safety.reserve_event(
                        EVENT,
                        enable_write=False,
                    )

        request.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)
