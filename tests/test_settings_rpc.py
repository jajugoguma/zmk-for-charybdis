"""Regression checks for the DYA Studio Settings RPC (zmk__settings) integration."""
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
SHIELD = ROOT / "config/boards/shields/charybdis"


def text(path):
    return path.read_text(encoding="utf-8")


def kconfig(path):
    return dict(re.findall(r"^(CONFIG_[A-Z0-9_]+)=(.*)$", text(path), re.M))


class SettingsRpcTests(unittest.TestCase):
    def test_settings_rpc_module_is_pinned_in_west_manifest(self):
        manifest = yaml.safe_load(text(ROOT / "config/west.yml"))["manifest"]
        projects = {p["name"]: p for p in manifest["projects"]}
        self.assertIn("zmk-module-settings-rpc", projects)
        mod = projects["zmk-module-settings-rpc"]
        self.assertEqual(mod["remote"], "cormoran")
        self.assertRegex(mod["revision"], r"^[0-9a-f]{40}$")

    def test_settings_rpc_kconfig_split_sync_and_right_only_studio(self):
        common = kconfig(ROOT / "config/charybdis.conf")
        left = kconfig(SHIELD / "charybdis_left.conf")
        right = kconfig(SHIELD / "charybdis_right.conf")

        # Both halves need deep sleep + Settings RPC + split relay so idle/sleep
        # timeout changes propagate to and are reported by the peripheral half.
        for opt in ("CONFIG_ZMK_SLEEP", "CONFIG_ZMK_SETTINGS_RPC", "CONFIG_ZMK_SPLIT_RELAY_EVENT"):
            self.assertEqual(common.get(opt), "y", opt)
            self.assertNotEqual(left.get(opt), "n", opt)
            self.assertNotEqual(right.get(opt), "n", opt)

        # Studio RPC endpoint (zmk__settings) must only be enabled on central (right).
        self.assertNotIn("CONFIG_ZMK_SETTINGS_RPC_STUDIO", common)
        self.assertNotEqual(left.get("CONFIG_ZMK_SETTINGS_RPC_STUDIO"), "y")
        self.assertEqual(right.get("CONFIG_ZMK_SETTINGS_RPC_STUDIO"), "y")

        # Peripheral must stay free of USB HID and Studio.
        self.assertEqual(left.get("CONFIG_ZMK_USB"), "n")
        self.assertEqual(left.get("CONFIG_ZMK_STUDIO"), "n")

    def test_central_split_run_stack_has_relay_headroom(self):
        right = kconfig(SHIELD / "charybdis_right.conf")
        self.assertGreaterEqual(
            int(right.get("CONFIG_ZMK_SPLIT_BLE_CENTRAL_SPLIT_RUN_STACK_SIZE", "0")),
            768,
            "central split_run thread needs stack headroom for split relay events",
        )


if __name__ == "__main__":
    unittest.main()
