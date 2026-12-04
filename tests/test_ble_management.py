"""Regression checks for the DYA Studio Connection (cormoran_ble) integration."""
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


class BleManagementTests(unittest.TestCase):
    def test_ble_management_module_is_pinned_in_west_manifest(self):
        manifest = yaml.safe_load(text(ROOT / "config/west.yml"))["manifest"]
        projects = {p["name"]: p for p in manifest["projects"]}
        self.assertIn("zmk-module-ble-management", projects)
        mod = projects["zmk-module-ble-management"]
        self.assertEqual(mod["remote"], "cormoran")
        self.assertRegex(mod["revision"], r"^[0-9a-f]{40}$")

    def test_ble_management_kconfig_is_central_right_only(self):
        common = kconfig(ROOT / "config/charybdis.conf")
        left = kconfig(SHIELD / "charybdis_left.conf")
        right = kconfig(SHIELD / "charybdis_right.conf")

        for opt in ("CONFIG_ZMK_BLE_MANAGEMENT", "CONFIG_ZMK_BLE_MANAGEMENT_STUDIO_RPC"):
            self.assertNotIn(opt, common, f"{opt} must not be in common config")
            self.assertNotEqual(left.get(opt), "y", f"{opt} must not be enabled on peripheral")
            self.assertEqual(right.get(opt), "y", f"{opt} must be enabled on central")

        # Peripheral must remain free of USB HID and Studio.
        self.assertEqual(left.get("CONFIG_ZMK_USB"), "n")
        self.assertEqual(left.get("CONFIG_ZMK_STUDIO"), "n")

    def test_rpc_buffer_and_stack_headroom_for_ble_profiles(self):
        right = kconfig(SHIELD / "charybdis_right.conf")
        # 5-profile GetProfilesResponse (~360 B encoded) + Studio framing needs >= 512 B TX buffer.
        self.assertGreaterEqual(int(right.get("CONFIG_ZMK_STUDIO_RPC_TX_BUF_SIZE", "0")), 512)
        self.assertGreaterEqual(int(right.get("CONFIG_ZMK_STUDIO_RPC_RX_BUF_SIZE", "0")), 512)
        self.assertGreaterEqual(int(right.get("CONFIG_ZMK_STUDIO_RPC_THREAD_STACK_SIZE", "0")), 8192)


if __name__ == "__main__":
    unittest.main()
