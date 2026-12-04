"""Regression checks for DYA Studio Group 2 and Group 3 extended subsystems."""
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


class DyaExtendedSubsystemsTests(unittest.TestCase):
    def test_group2_and_group3_modules_pinned_in_west_manifest(self):
        manifest = yaml.safe_load(text(ROOT / "config/west.yml"))["manifest"]
        projects = {p["name"]: p for p in manifest["projects"]}
        for name in (
            # Group 2
            "zmk-feature-fast-keymap",
            "zmk-feature-runtime-tapdance",
            "zmk-feature-default-layer",
            "zmk-feature-os-detection",
            "zmk-feature-device-info",
            # Group 3
            "zmk-feature-input-stream",
            "zmk-feature-kscan-diagnostics",
            "zmk-feature-watchdog",
            "zmk-module-devtool",
            "zmk-driver-pmw3610-with-custom-studio-rpc",
        ):
            self.assertIn(name, projects, f"{name} missing from config/west.yml")
            self.assertEqual(projects[name]["remote"], "cormoran")
            self.assertRegex(projects[name]["revision"], r"^[0-9a-f]{40}$")

    def test_group2_central_only_kconfig_and_dts_behaviors(self):
        common = kconfig(ROOT / "config/charybdis.conf")
        left = kconfig(SHIELD / "charybdis_left.conf")
        right = kconfig(SHIELD / "charybdis_right.conf")

        for opt in (
            "CONFIG_ZMK_FAST_KEYMAP",
            "CONFIG_ZMK_FAST_KEYMAP_STUDIO_RPC",
            "CONFIG_ZMK_FAST_KEYMAP_DEFAULT_LAYER",
            "CONFIG_ZMK_RUNTIME_TAPDANCE",
            "CONFIG_ZMK_RUNTIME_TAPDANCE_STUDIO_RPC",
            "CONFIG_ZMK_DEFAULT_LAYER",
            "CONFIG_ZMK_DEFAULT_LAYER_STUDIO_RPC",
            "CONFIG_ZMK_DEFAULT_LAYER_OS_DETECTION",
            "CONFIG_ZMK_OS_DETECTION",
            "CONFIG_ZMK_OS_DETECTION_STUDIO_RPC",
            "CONFIG_ZMK_OS_DETECTION_USB",
            "CONFIG_ZMK_OS_DETECTION_BLE",
            "CONFIG_ZMK_DEVICE_INFO",
            "CONFIG_ZMK_DEVICE_INFO_STUDIO_RPC",
        ):
            self.assertNotIn(opt, common, f"{opt} must not be in common config")
            self.assertNotEqual(left.get(opt), "y", f"{opt} must not be enabled on left")
            self.assertEqual(right.get(opt), "y", f"{opt} must be enabled on right")

        self.assertEqual(right.get("CONFIG_ZMK_DEFAULT_LAYER_MIN_INDEX"), "0")
        self.assertEqual(right.get("CONFIG_ZMK_DEFAULT_LAYER_MAX_INDEX"), "10")

        overlay = text(SHIELD / "charybdis_right.overlay")
        self.assertIn("#include <behaviors/runtime_tapdance.dtsi>", overlay)
        self.assertIn("#include <behaviors/default_layer.dtsi>", overlay)

    def test_group3_split_diagnostics_and_central_rpc_policy(self):
        common = kconfig(ROOT / "config/charybdis.conf")
        left = kconfig(SHIELD / "charybdis_left.conf")
        right = kconfig(SHIELD / "charybdis_right.conf")

        # Both halves participate in split relay for kscan diagnostics and watchdog.
        self.assertEqual(common.get("CONFIG_ZMK_KSCAN_DIAGNOSTICS"), "y")
        self.assertEqual(common.get("CONFIG_ZMK_WATCHDOG"), "y")
        self.assertGreaterEqual(int(common.get("CONFIG_ZMK_SPLIT_RELAY_EVENT_DATA_LEN", "0")), 256)

        # Studio RPC endpoints live strictly on the right/central half.
        for opt in (
            "CONFIG_ZMK_PMW3610_STUDIO_RPC",
            "CONFIG_ZMK_INPUT_STREAM_FEATURE",
            "CONFIG_ZMK_INPUT_STREAM_FEATURE_STUDIO_RPC",
            "CONFIG_ZMK_KSCAN_DIAGNOSTICS_STUDIO_RPC",
            "CONFIG_ZMK_WATCHDOG_STUDIO_RPC",
            "CONFIG_ZMK_DEVTOOL",
            "CONFIG_ZMK_DEVTOOL_STUDIO_RPC",
            "CONFIG_ZMK_DEVTOOL_LAYER_STATE",
        ):
            self.assertNotIn(opt, common, f"{opt} must not be in common config")
            self.assertNotEqual(left.get(opt), "y", f"{opt} must not be enabled on left")
            self.assertEqual(right.get(opt), "y", f"{opt} must be enabled on right")

        # Never enable dangerous watchdog fault injection in firmware builds.
        for cfg in (common, left, right):
            self.assertNotEqual(cfg.get("CONFIG_ZMK_WATCHDOG_TEST_INJECTION"), "y")


if __name__ == "__main__":
    unittest.main()
