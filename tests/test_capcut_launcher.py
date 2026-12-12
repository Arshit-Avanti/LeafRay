"""Regression checks for the operator-authorized CapCut launcher."""

from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from leafray_worker.application_controller import ApplicationController
from leafray_worker.capcut_launcher import open_capcut
from leafray_worker.control_runtime import local_runtime


class CapCutLauncherTest(unittest.TestCase):
    def test_operator_and_location_are_required_before_preflight(self):
        with patch("leafray_stack.autonomous.proton_vpn.ProtonVpnController") as vpn, local_runtime() as trace:
            unauthorized = ApplicationController.launch_capcut(authorized=False, eligible=True)
            ineligible = ApplicationController.launch_capcut(authorized=True, eligible=False)
            self.assertEqual(unauthorized["reason"], "capcut_operator_authorization_required")
            self.assertEqual(ineligible["reason"], "capcut_actual_location_eligibility_unconfirmed")
            vpn.assert_not_called()
            self.assertEqual(trace.snapshot()["processes"], [])

    def test_unverified_vpn_prevents_launch(self):
        with (
            patch("leafray_stack.autonomous.proton_vpn.ProtonVpnController") as vpn,
            patch("leafray_worker.capcut_launcher.open_capcut") as launch,
        ):
            vpn.return_value.observe.return_value = SimpleNamespace(connected=False, note="tunnel_unavailable")
            result = ApplicationController.launch_capcut(authorized=True, eligible=True)
            self.assertEqual(result["reason"], "proton_preflight_failed")
            launch.assert_not_called()

    def test_window_can_belong_to_a_different_process_than_launcher(self):
        window = {"hwnd": 5, "pid": 20}
        with (
            patch("leafray_worker.capcut_launcher.capcut_executable", return_value=Path(__file__)),
            patch("leafray_worker.capcut_launcher._app_window", side_effect=[None, window, window]),
            patch("leafray_worker.capcut_launcher.launch_signed_capcut", return_value=SimpleNamespace(pid=10)),
            patch("leafray_worker.capcut_launcher.time.sleep"),
        ):
            self.assertEqual(open_capcut(), {"status": "ready", "launch_pid": 10, "window": window})

    def test_pid_without_a_window_is_not_success(self):
        with (
            patch("leafray_worker.capcut_launcher.capcut_executable", return_value=Path(__file__)),
            patch("leafray_worker.capcut_launcher._app_window", return_value=None),
            patch("leafray_worker.capcut_launcher.launch_signed_capcut",
                  return_value=SimpleNamespace(pid=10, poll=lambda: 0)),
        ):
            self.assertEqual(open_capcut(timeout_s=0)["reason"], "capcut_process_exited_without_ready_window")
