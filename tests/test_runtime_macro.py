"""Regression checks for the DYA Studio runtime macro subsystem integration."""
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


class RuntimeMacroTests(unittest.TestCase):
    def test_runtime_macro_module_is_pinned_in_west_manifest(self):
        manifest = yaml.safe_load(text(ROOT / "config/west.yml"))["manifest"]
        projects = {p["name"]: p for p in manifest["projects"]}
        self.assertIn("zmk-feature-runtime-macro", projects)
        macro = projects["zmk-feature-runtime-macro"]
        self.assertEqual(macro["remote"], "cormoran")
        self.assertRegex(macro["revision"], r"^[0-9a-f]{40}$")

    def test_runtime_macro_kconfig_budget_and_right_only_scope(self):
        common = kconfig(ROOT / "config/charybdis.conf")
        left = kconfig(SHIELD / "charybdis_left.conf")
        right = kconfig(SHIELD / "charybdis_right.conf")

        for opt in ("CONFIG_ZMK_RUNTIME_MACRO", "CONFIG_ZMK_RUNTIME_MACRO_STUDIO_RPC"):
            self.assertNotIn(opt, common)
            self.assertNotEqual(left.get(opt), "y")
            self.assertEqual(right.get(opt), "y")

        count = int(right["CONFIG_ZMK_RUNTIME_MACRO_COUNT"])
        max_bytes = int(right["CONFIG_ZMK_RUNTIME_MACRO_MAX_BYTES"])
        pool_bytes = int(right["CONFIG_ZMK_RUNTIME_MACRO_POOL_BYTES"])
        large_max = int(right["CONFIG_ZMK_CUSTOM_SETTINGS_LARGE_VALUE_MAX_SIZE"])

        self.assertGreaterEqual(count, 1)
        self.assertLessEqual(count, 16)
        self.assertGreaterEqual(max_bytes, 64)
        self.assertGreaterEqual(large_max, max_bytes)
        self.assertGreaterEqual(pool_bytes, max_bytes)

        # Studio RPC buffers and stacks must cover runtime macro + combo + keyspace boot load.
        self.assertGreaterEqual(int(right["CONFIG_ZMK_STUDIO_RPC_RX_BUF_SIZE"]), 192)
        self.assertGreaterEqual(int(right["CONFIG_ZMK_STUDIO_RPC_TX_BUF_SIZE"]), 256)
        self.assertGreaterEqual(int(right["CONFIG_ZMK_STUDIO_RPC_THREAD_STACK_SIZE"]), 8192)
        self.assertGreaterEqual(int(right["CONFIG_MAIN_STACK_SIZE"]), 2048)
        self.assertGreaterEqual(int(right["CONFIG_ZMK_LOW_PRIORITY_THREAD_STACK_SIZE"]), 2048)

    def test_runtime_macro_behavior_dtsi_only_on_right_overlay(self):
        right_overlay = text(SHIELD / "charybdis_right.overlay")
        left_overlay = text(SHIELD / "charybdis_left.overlay")
        common_dtsi = text(SHIELD / "charybdis.dtsi")

        self.assertIn("#include <behaviors/runtime_macro.dtsi>", right_overlay)
        self.assertNotIn("runtime_macro.dtsi", left_overlay)
        self.assertNotIn("runtime_macro.dtsi", common_dtsi)

    def test_custom_settings_fix_keeps_keyspace_and_commit_ordering(self):
        src = text(ROOT / "firmware-fixes/src/custom_settings.c")
        self.assertIn("zmk_custom_setting_keyspace_of(", src)
        self.assertIn("SETTINGS_STATIC_HANDLER_DEFINE_WITH_CPRIO(custom_settings", src)
        self.assertIn("raise_zmk_custom_settings_initialized(", src)


if __name__ == "__main__":
    unittest.main()
