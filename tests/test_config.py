"""Integration invariants; run in the pinned ZMK build container (PyYAML included).

These are configuration regression checks, NOT a substitute for a firmware build
or physical keyboard/BLE/PMW3610 tests.
"""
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


class ConfigTests(unittest.TestCase):
    def test_keymap_preserves_lt_and_adds_delayed_layer_tap(self):
        keymap = text(ROOT / "config/charybdis.keymap")
        # Existing &lt definition must remain unchanged.
        lt_block = keymap.split("&lt {")[1].split("};")[0]
        self.assertIn("tapping-term-ms = <200>;", lt_block)
        self.assertIn('flavor = "balanced";', lt_block)
        self.assertIn("quick-tap-ms = <150>;", lt_block)
        self.assertIn("&lt 2 SPACE", keymap)
        # New 30ms delayed Layer-Tap behavior and 1-param tap macro.
        lt_tap_block = keymap.split("lt_tap: lt_tap {")[1].split("};")[0]
        for marker in (
            'compatible = "zmk,behavior-hold-tap";',
            "#binding-cells = <2>;",
            'flavor = "balanced";',
            "tapping-term-ms = <200>;",
            "quick-tap-ms = <150>;",
            "bindings = <&mo>, <&kp_tap>;",
            'display-name = "Layer-Tap (Delay)";',
        ):
            self.assertIn(marker, lt_tap_block)
        kp_tap_block = keymap.split("kp_tap: kp_tap {")[1].split("};")[0]
        for marker in (
            'compatible = "zmk,behavior-macro-one-param";',
            "#binding-cells = <1>;",
            "tap-ms = <30>;",
            "wait-ms = <0>;",
            "bindings = <&macro_param_1to1>, <&kp MACRO_PLACEHOLDER>;",
        ):
            self.assertIn(marker, kp_tap_block)

    def test_module_versions_are_pinned_and_old_driver_removed(self):
        manifest = yaml.safe_load(text(ROOT / "config/west.yml"))["manifest"]
        projects = {p["name"]: p for p in manifest["projects"]}
        self.assertEqual(set(projects), {
            "zmk", "zmk-feature-custom-settings", "zmk-feature-runtime-combo",
            "zmk-feature-runtime-macro",
            "zmk-module-runtime-input-processor", "zmk-module-settings-rpc",
            "zmk-module-ble-management",
            "zmk-feature-fast-keymap", "zmk-feature-runtime-tapdance",
            "zmk-feature-default-layer", "zmk-feature-os-detection",
            "zmk-feature-device-info",
            "zmk-feature-input-stream", "zmk-feature-kscan-diagnostics",
            "zmk-feature-watchdog", "zmk-module-devtool",
            "zmk-driver-pmw3610-with-custom-studio-rpc",
        })
        for p in projects.values():
            self.assertRegex(p["revision"], r"^[0-9a-f]{40}$")
            self.assertEqual(p["remote"], "cormoran")
        workflow = yaml.safe_load(text(ROOT / ".github/workflows/build.yml"))
        self.assertEqual(workflow["jobs"]["build"]["uses"].split("@")[-1], projects["zmk"]["revision"])

    def test_matrix_preserves_both_halves_and_central_usb_studio(self):
        matrix = yaml.safe_load(text(ROOT / "build.yaml"))["include"]
        self.assertEqual([e["shield"] for e in matrix], ["charybdis_left", "charybdis_right", "settings_reset"])
        self.assertTrue(all(e["board"] == "nice_nano@2.0.0//zmk" for e in matrix))
        self.assertEqual(matrix[1]["snippet"], "studio-rpc-usb-uart")
        self.assertNotIn("snippet", matrix[0])

    def test_studio_only_on_right_central(self):
        common = kconfig(ROOT / "config/charybdis.conf")
        left = kconfig(SHIELD / "charybdis_left.conf")
        right = kconfig(SHIELD / "charybdis_right.conf")
        self.assertNotIn("CONFIG_ZMK_STUDIO", common)
        self.assertEqual(left["CONFIG_ZMK_STUDIO"], "n")
        for name in ["ZMK_STUDIO", "ZMK_STUDIO_LOCKING",
                     "ZMK_STUDIO_LOCK_ON_DISCONNECT",
                     "ZMK_STUDIO_LOCK_BLE_DIRECT_ADVERTISING_ON_UNLOCK",
                     "ZMK_FAST_KEYMAP", "ZMK_FAST_KEYMAP_STUDIO_RPC",
                     "ZMK_FAST_KEYMAP_DEFAULT_LAYER",
                     "ZMK_RUNTIME_COMBO", "ZMK_RUNTIME_COMBO_STUDIO_RPC",
                     "ZMK_RUNTIME_MACRO", "ZMK_RUNTIME_MACRO_STUDIO_RPC",
                     "ZMK_RUNTIME_TAPDANCE", "ZMK_RUNTIME_TAPDANCE_STUDIO_RPC",
                     "ZMK_DEFAULT_LAYER", "ZMK_DEFAULT_LAYER_STUDIO_RPC",
                     "ZMK_DEFAULT_LAYER_OS_DETECTION",
                     "ZMK_OS_DETECTION", "ZMK_OS_DETECTION_STUDIO_RPC",
                     "ZMK_OS_DETECTION_USB", "ZMK_OS_DETECTION_BLE",
                     "ZMK_DEVICE_INFO", "ZMK_DEVICE_INFO_STUDIO_RPC",
                     "ZMK_CUSTOM_SETTINGS", "ZMK_CUSTOM_SETTINGS_STUDIO_RPC",
                     "ZMK_SETTINGS_RPC_STUDIO",
                     "ZMK_BLE_MANAGEMENT", "ZMK_BLE_MANAGEMENT_STUDIO_RPC",
                     "ZMK_RUNTIME_INPUT_PROCESSOR", "ZMK_RUNTIME_INPUT_PROCESSOR_STUDIO_RPC",
                     "ZMK_INPUT_STREAM_FEATURE", "ZMK_INPUT_STREAM_FEATURE_STUDIO_RPC",
                     "ZMK_KSCAN_DIAGNOSTICS_STUDIO_RPC",
                     "ZMK_WATCHDOG_STUDIO_RPC",
                     "ZMK_DEVTOOL", "ZMK_DEVTOOL_STUDIO_RPC",
                     "PMW3610", "ZMK_PMW3610_CUSTOM_SETTINGS",
                     "ZMK_PMW3610_STUDIO_RPC"]:
            self.assertEqual(right["CONFIG_" + name], "y", name)
        self.assertEqual(right["CONFIG_ZMK_RUNTIME_COMBO_MAX_COMBOS"], "16")
        self.assertGreaterEqual(int(right["CONFIG_MAIN_STACK_SIZE"]), 2048)
        self.assertGreaterEqual(int(right["CONFIG_ZMK_LOW_PRIORITY_THREAD_STACK_SIZE"]), 2048)
        self.assertGreaterEqual(int(right["CONFIG_ZMK_STUDIO_RPC_RX_BUF_SIZE"]), 128)
        defs = text(SHIELD / "Kconfig.defconfig")
        self.assertIn("config ZMK_SPLIT_ROLE_CENTRAL", defs)
        self.assertNotIn("ZMK_SPLIT_BLE_ROLE_CENTRAL", defs)

    def test_sensor_wiring_and_orientation(self):
        overlay = text(SHIELD / "charybdis_right.overlay")
        for value in ['NRF_PSEL(SPIM_SCK, 0, 8)', 'NRF_PSEL(SPIM_MOSI, 0, 17)',
                      'NRF_PSEL(SPIM_MISO, 0, 17)', '<&gpio0 20 GPIO_ACTIVE_LOW>',
                      '<&gpio0 6 (GPIO_ACTIVE_LOW | GPIO_PULL_UP)>',
                      'compatible = "cormoran,pmw3610"', 'cpi = <3000>', 'settings-id = "ball"']:
            self.assertIn(value, overlay)
        conf = kconfig(SHIELD / "charybdis_right.conf")
        self.assertEqual(conf["CONFIG_PMW3610_REPORT_INTERVAL_MIN"], "8")
        swap = conf["CONFIG_PMW3610_SWAP_XY"] == "y"
        invert_x = conf["CONFIG_PMW3610_INVERT_X"] == "y"
        invert_y = conf["CONFIG_PMW3610_INVERT_Y"] == "y"
        # Exhaustive sign/quadrant examples: old ORIENTATION_90 + INVERT_X.
        for raw_x in (-79, 0, 79):
            for raw_y in (-53, 0, 53):
                x, y = (raw_y, raw_x) if swap else (raw_x, raw_y)
                x = -x if invert_x else x
                y = -y if invert_y else y
                self.assertEqual((x, y), (-raw_y, -raw_x))

    def test_scroll_before_pointer_and_runtime_layer_default(self):
        overlay = text(SHIELD / "charybdis_right.overlay")
        self.assertRegex(overlay, r"input-processors\s*=\s*<&scroll_runtime_input_processor\s+&mouse_runtime_input_processor>")
        mouse = overlay.split("&mouse_runtime_input_processor {")[1].split("};")[0]
        scroll = overlay.split("&scroll_runtime_input_processor {")[1].split("};")[0]
        self.assertIn('scale-divisor = <4>', mouse)
        self.assertIn('scale-divisor = <70>', scroll)
        self.assertIn('active-layers = <0x00000002>', scroll)
        self.assertIn('xy-to-scroll-enabled;', scroll)
        self.assertIn('x-codes = <INPUT_REL_X>', scroll)
        self.assertIn('y-codes = <INPUT_REL_Y>', scroll)
        self.assertIn('y-invert;', scroll)
        self.assertNotIn('scroll-layers = <1>;', overlay)

    def test_physical_layout_selected(self):
        dtsi = text(SHIELD / "charybdis.dtsi")
        self.assertIn("zmk,physical-layout = &physical_layout_0;", dtsi)
        self.assertNotIn("matrix_transform0", dtsi)
        self.assertEqual(len(re.findall(r"<&key_physical_attrs\s", dtsi)), 41)

    def test_combo_listing_rpc_stack_has_headroom(self):
        right = kconfig(SHIELD / "charybdis_right.conf")
        # With 16 slots, GCC measured a 4192-byte MINIMUM call chain for
        # listing a populated combo. The old 4096-byte default is too small.
        self.assertGreaterEqual(
            int(right.get("CONFIG_ZMK_STUDIO_RPC_THREAD_STACK_SIZE", "0")),
            8192,
            "16-slot combo list needs explicit Studio RPC stack headroom",
        )

    def test_idle_battery_saving_and_encoder_configuration(self):
        common = kconfig(ROOT / "config/charybdis.conf")
        self.assertEqual(common["CONFIG_ZMK_RGB_UNDERGLOW"], "n")
        for option in ("WS2812_STRIP_SPI", "LED_STRIP",
                       "ZMK_RGB_UNDERGLOW_ON_START", "ZMK_RGB_UNDERGLOW_EFF_START"):
            self.assertNotIn("CONFIG_" + option, common)
        self.assertEqual(common["CONFIG_BT_CTLR_TX_PWR_PLUS_4"], "y")
        self.assertNotIn("CONFIG_BT_CTLR_TX_PWR_PLUS_8", common)
        self.assertEqual(common["CONFIG_ZMK_BATTERY_REPORT_INTERVAL"], "300")
        self.assertEqual(common["CONFIG_ZMK_SLEEP"], "y")
        self.assertIn("default EC11_TRIGGER_GLOBAL_THREAD", text(SHIELD / "Kconfig.defconfig"))
        dtsi = text(SHIELD / "charybdis.dtsi")
        self.assertEqual(dtsi.count('status = "disabled";'), 2)
        self.assertNotIn("zmk,underglow", dtsi)
        right = text(SHIELD / "charybdis_right.overlay")
        left = text(SHIELD / "charybdis_left.overlay")
        for overlay in (left, right):
            self.assertNotIn("&spi3", overlay)
            self.assertNotIn("ws2812", overlay)
        keymap = text(ROOT / "config/charybdis.keymap")
        # Ignore commented-out legacy keymap block when checking active &rgb_ug bindings.
        active_keymap = keymap.split("/*")[0]
        self.assertNotIn("&rgb_ug", active_keymap)
        self.assertNotIn("dt-bindings/zmk/rgb.h", active_keymap)

    def test_split_battery_proxy_enabled_on_right_central(self):
        common = kconfig(ROOT / "config/charybdis.conf")
        left = kconfig(SHIELD / "charybdis_left.conf")
        right = kconfig(SHIELD / "charybdis_right.conf")
        self.assertNotIn("CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING", common)
        self.assertNotIn("CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_PROXY", common)
        self.assertNotIn("CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING", left)
        self.assertNotIn("CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_PROXY", left)
        self.assertEqual(right["CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING"], "y")
        self.assertEqual(right["CONFIG_ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_PROXY"], "y")

    def test_keyboard_name_is_charybdis_mini(self):
        common = kconfig(ROOT / "config/charybdis.conf")
        expected = "Charybdis Mini"
        self.assertLessEqual(len(expected.encode("utf-8")), 16)
        self.assertEqual(common.get("CONFIG_ZMK_KEYBOARD_NAME"), f'"{expected}"')
        defs = text(SHIELD / "Kconfig.defconfig")
        self.assertRegex(defs, r'config ZMK_KEYBOARD_NAME\s+default "Charybdis Mini"')


if __name__ == "__main__":
    unittest.main()
