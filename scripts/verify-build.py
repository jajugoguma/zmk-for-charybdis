#!/usr/bin/env python3
"""Validate compiled feature flags and UF2 structure; no device is flashed."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct


def check(condition, message):
    if not condition:
        raise SystemExit("FAIL: " + message)


def read_config(path):
    return dict(re.findall(r"^(CONFIG_\w+)=(.*)$", path.read_text(), re.M))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--dist", type=Path, required=True)
    args = parser.parse_args()
    configs = {}
    artifacts = {}
    for half in ("left", "right"):
        config = read_config(args.workspace / f"build/{half}/zephyr/.config")
        configs[half] = config
        check(config.get("CONFIG_ZMK_SPLIT_BLE") == "y", half + " BLE split")
        check(config.get("CONFIG_ZMK_RGB_UNDERGLOW") != "y", half + " RGB disabled")
        check(config.get("CONFIG_WS2812_STRIP_SPI") != "y", half + " WS2812 LED driver disabled")
        check(config.get("CONFIG_LED_STRIP") != "y", half + " LED strip disabled")
        check(config.get("CONFIG_BT_CTLR_TX_PWR_DBM") == "4", half + " BLE TX power +4 dBm")
        check(config.get("CONFIG_ZMK_BATTERY_REPORT_INTERVAL") == "300", half + " battery report interval 300s")
        check(config.get("CONFIG_ZMK_BOARD_COMPAT") == "y", half + " ZMK board variant")
        check(config.get("CONFIG_ZMK_KEYBOARD_NAME") == '"Charybdis Mini"', half + " keyboard name")
        check(config.get("CONFIG_ZMK_SLEEP") == "y", half + " deep sleep")
        check(config.get("CONFIG_ZMK_SETTINGS_RPC") == "y", half + " settings RPC")
        check(config.get("CONFIG_ZMK_SPLIT_RELAY_EVENT") == "y", half + " split relay event")
        check(int(config.get("CONFIG_ZMK_SPLIT_RELAY_EVENT_DATA_LEN", "0")) >= 256,
              half + " split relay payload ceiling >= 256")
        check(config.get("CONFIG_ZMK_KSCAN_DIAGNOSTICS") == "y", half + " kscan diagnostics")
        check(config.get("CONFIG_ZMK_KSCAN_DIAGNOSTICS_SPLIT") == "y", half + " kscan diagnostics split")
        check(config.get("CONFIG_ZMK_WATCHDOG") == "y", half + " watchdog")
        check(config.get("CONFIG_ZMK_WATCHDOG_SPLIT_RELAY") == "y", half + " watchdog split relay")
        check(config.get("CONFIG_ZMK_WATCHDOG_TEST_INJECTION") != "y", half + " watchdog test injection disabled")
    right = configs["right"]
    check(right.get("CONFIG_BT_DEVICE_NAME") == '"Charybdis Mini"', "right BT device name")
    for option in ("ZMK_STUDIO", "ZMK_STUDIO_RPC", "ZMK_SPLIT_ROLE_CENTRAL",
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
                   "ZMK_RUNTIME_INPUT_PROCESSOR", "ZMK_RUNTIME_INPUT_PROCESSOR_STUDIO_RPC",
                   "ZMK_CUSTOM_SETTINGS", "ZMK_CUSTOM_SETTINGS_STUDIO_RPC",
                   "ZMK_CUSTOM_SETTINGS_LARGE_VALUES", "ZMK_CUSTOM_SETTINGS_KEYSPACE",
                   "ZMK_CUSTOM_SETTINGS_ARRAY",
                   "ZMK_SETTINGS_RPC", "ZMK_SETTINGS_RPC_STUDIO",
                   "ZMK_BLE_MANAGEMENT", "ZMK_BLE_MANAGEMENT_STUDIO_RPC",
                   "ZMK_INPUT_STREAM_FEATURE", "ZMK_INPUT_STREAM_FEATURE_STUDIO_RPC",
                   "ZMK_KSCAN_DIAGNOSTICS", "ZMK_KSCAN_DIAGNOSTICS_STUDIO_RPC",
                   "ZMK_WATCHDOG", "ZMK_WATCHDOG_STUDIO_RPC",
                   "ZMK_DEVTOOL", "ZMK_DEVTOOL_STUDIO_RPC",
                   "ZMK_DEVTOOL_LAYER_STATE",
                   "PMW3610", "ZMK_PMW3610_CUSTOM_SETTINGS",
                   "ZMK_PMW3610_STUDIO_RPC"):
        check(right.get("CONFIG_" + option) == "y", "right " + option)
    check(right.get("CONFIG_ZMK_RUNTIME_COMBO_MAX_COMBOS") == "16", "combo capacity")
    check(int(right["CONFIG_ZMK_RUNTIME_MACRO_COUNT"]) >= 8, "macro count capacity")
    check(int(right["CONFIG_ZMK_RUNTIME_MACRO_MAX_BYTES"]) >= 256, "macro max bytes")
    check(int(right["CONFIG_ZMK_CUSTOM_SETTINGS_LARGE_VALUE_MAX_SIZE"]) >= int(right["CONFIG_ZMK_RUNTIME_MACRO_MAX_BYTES"]),
          "custom settings large value max size covers macro max bytes")
    check(int(right["CONFIG_ZMK_RUNTIME_MACRO_POOL_BYTES"]) >= int(right["CONFIG_ZMK_RUNTIME_MACRO_MAX_BYTES"]),
          "macro pool covers at least one max-size macro")
    check(int(right["CONFIG_ZMK_STUDIO_RPC_THREAD_STACK_SIZE"]) >= 8192, "populated combo listing RPC stack headroom")
    check(int(right["CONFIG_ZMK_SPLIT_BLE_CENTRAL_SPLIT_RUN_STACK_SIZE"]) >= 768,
          "central split_run stack headroom for relay events")
    ble_profile_count = int(right["CONFIG_BT_MAX_PAIRED"]) - int(right["CONFIG_ZMK_SPLIT_BLE_CENTRAL_PERIPHERALS"])
    check(1 <= ble_profile_count <= 5,
          "BLE profile count fits ble_management.options max_count:5")
    check(int(right["CONFIG_ZMK_STUDIO_RPC_TX_BUF_SIZE"]) >= 512,
          "Studio RPC TX buffer fits 5-profile GetProfilesResponse")
    check(right.get("CONFIG_ZEPHYR_CHARYBDIS_DYA_FIXES_MODULE") == "y", "local combo RPC fix module enabled")
    check(int(right["CONFIG_ZMK_STUDIO_RPC_CUSTOM_SUBSYSTEM_REQUEST_PAYLOAD_MAX_BYTES"]) >= 256,
          "combo/macro/custom RPC payload capacity")
    check(right.get("CONFIG_ZMK_PMW3610_STUDIO_RPC") == "y", "PMW3610 Studio RPC enabled")
    check(right.get("CONFIG_ZMK_DEFAULT_LAYER_MIN_INDEX") == "0", "default layer min index")
    check(right.get("CONFIG_ZMK_DEFAULT_LAYER_MAX_INDEX") == "10", "default layer max index")
    check(right.get("CONFIG_ZMK_STUDIO_LOCKING") == "y", "Studio locking enabled")
    check(right.get("CONFIG_ZMK_STUDIO_LOCK_ON_DISCONNECT") == "y", "Studio lock on disconnect enabled")
    check(right.get("CONFIG_ZMK_STUDIO_LOCK_BLE_DIRECT_ADVERTISING_ON_UNLOCK") == "y",
          "Studio BLE directed advertising on unlock enabled")
    check(int(right.get("CONFIG_ZMK_STUDIO_LOCK_IDLE_TIMEOUT_SEC", "0")) > 0,
          "Studio lock idle timeout configured")
    for option in ("ZMK_STUDIO", "ZMK_SPLIT_ROLE_CENTRAL",
                   "ZMK_FAST_KEYMAP", "ZMK_FAST_KEYMAP_STUDIO_RPC",
                   "ZMK_RUNTIME_COMBO",
                   "ZMK_RUNTIME_MACRO", "ZMK_RUNTIME_MACRO_STUDIO_RPC",
                   "ZMK_RUNTIME_TAPDANCE", "ZMK_RUNTIME_TAPDANCE_STUDIO_RPC",
                   "ZMK_DEFAULT_LAYER", "ZMK_DEFAULT_LAYER_STUDIO_RPC",
                   "ZMK_OS_DETECTION", "ZMK_OS_DETECTION_STUDIO_RPC",
                   "ZMK_DEVICE_INFO", "ZMK_DEVICE_INFO_STUDIO_RPC",
                   "ZMK_SETTINGS_RPC_STUDIO",
                   "ZMK_BLE_MANAGEMENT", "ZMK_BLE_MANAGEMENT_STUDIO_RPC",
                   "ZMK_INPUT_STREAM_FEATURE", "ZMK_INPUT_STREAM_FEATURE_STUDIO_RPC",
                   "ZMK_KSCAN_DIAGNOSTICS_STUDIO_RPC",
                   "ZMK_WATCHDOG_STUDIO_RPC",
                   "ZMK_DEVTOOL", "ZMK_DEVTOOL_STUDIO_RPC",
                   "ZMK_PMW3610_STUDIO_RPC",
                   "ZMK_RUNTIME_INPUT_PROCESSOR"):
        check(configs["left"].get("CONFIG_" + option) != "y", "left excludes " + option)
    for half in ("left", "right"):
        for option in ("ZMK_BATTERY", "ZMK_BATTERY_NRF_VDDH", "ZMK_BATTERY_REPORTING", "BT_BAS"):
            check(configs[half].get("CONFIG_" + option) == "y", half + " " + option)
    for option in ("ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING",
                   "ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_PROXY",
                   "BT_GATT_CLIENT"):
        check(right.get("CONFIG_" + option) == "y", "right " + option)
    for option in ("ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_FETCHING",
                   "ZMK_SPLIT_BLE_CENTRAL_BATTERY_LEVEL_PROXY"):
        check(configs["left"].get("CONFIG_" + option) != "y", "left excludes " + option)
    commands = json.loads((args.workspace / "build/right/compile_commands.json").read_text())
    handlers = [entry["file"] for entry in commands if entry["file"].endswith("/runtime_combo_handler.c")]
    check(len(handlers) == 1 and handlers[0].endswith("/firmware-fixes/src/runtime_combo_handler.c"),
          "only the notification-guarded combo RPC handler is compiled")
    macro_handlers = [entry["file"] for entry in commands if entry["file"].endswith("/runtime_macro_handler.c")]
    check(len(macro_handlers) == 1, "runtime macro RPC handler is compiled")
    settings_handlers = [entry["file"] for entry in commands if entry["file"].endswith("/settings_rpc_handler.c")]
    check(len(settings_handlers) == 1, "settings RPC handler is compiled")
    ble_mgmt_handlers = [entry["file"] for entry in commands if entry["file"].endswith("/ble_management_handler.c")]
    check(len(ble_mgmt_handlers) == 1, "BLE management RPC handler is compiled")
    for suffix, label in (
        ("/fast_keymap_handler.c", "fast keymap RPC handler"),
        ("/runtime_tapdance_handler.c", "runtime tap-dance RPC handler"),
        ("/default_layer_handler.c", "default layer RPC handler"),
        ("/os_detection_handler.c", "OS detection RPC handler"),
        ("/device_info_handler.c", "device info RPC handler"),
        ("/pmw3610_handler.c", "PMW3610 Studio RPC handler"),
        ("/input_stream_handler.c", "input stream RPC handler"),
        ("/kscan_diagnostics_handler.c", "kscan diagnostics RPC handler"),
        ("/watchdog_handler.c", "watchdog RPC handler"),
        ("/devtool_handler.c", "devtool RPC handler"),
    ):
        found = [entry["file"] for entry in commands if entry["file"].endswith(suffix)]
        check(len(found) == 1, label + " is compiled")
    custom_settings_sources = [entry["file"] for entry in commands if entry["file"].endswith("/custom_settings.c")]
    check(len(custom_settings_sources) == 1 and custom_settings_sources[0].endswith("/firmware-fixes/src/custom_settings.c"),
          "only the boot-order-safe custom_settings core is compiled")
    gatt_sources = [entry["file"] for entry in commands if entry["file"].endswith("/gatt_rpc_transport.c")]
    check(len(gatt_sources) == 1 and gatt_sources[0].endswith("/firmware-fixes/src/gatt_rpc_transport.c"),
          "only the ATT-safe BLE RPC transport is compiled")
    bas_proxy_sources = [entry["file"] for entry in commands if entry["file"].endswith("/central_bas_proxy.c")]
    check(len(bas_proxy_sources) == 1, "central BAS proxy is compiled")
    dts = (args.workspace / "build/right/zephyr/zephyr.dts").read_text()
    for marker in ('compatible = "cormoran,pmw3610";', 'cpi = < 0xbb8 >;',
                   'settings-id = "ball";', 'processor-label = "pointer";',
                   'processor-label = "scroll";', 'scale-divisor = < 0x46 >;',
                   'active-layers = < 0x2 >;',
                   'input-processors = < &scroll_runtime_input_processor &mouse_runtime_input_processor >;',
                   'compatible = "cormoran,zmk-behavior-runtime-macro";',
                   'compatible = "cormoran,zmk-behavior-runtime-tapdance";',
                   'compatible = "zmk,behavior-default-layer";',
                   'lt_tap: lt_tap {',
                   'bindings = < &mo >, < &kp_tap >;',
                   'display-name = "Layer-Tap (Delay)";',
                   'kp_tap: kp_tap {',
                   'compatible = "zmk,behavior-macro-one-param";',
                   'tap-ms = < 0x1e >;',
                   'wait-ms = < 0x0 >;',
                   'bindings = < &macro_param_1to1 >, < &kp 0x0 >;'):
        check(marker in dts, "compiled DT " + marker)
    for name in ("charybdis_left", "charybdis_right", "settings_reset"):
        path = args.dist / (name + ".uf2")
        data = path.read_bytes()
        check(len(data) > 0 and len(data) % 512 == 0, name + " UF2 length")
        addresses = []
        for i in range(len(data) // 512):
            fields = struct.unpack_from("<8I", data, i * 512)
            check(fields[:2] == (0x0A324655, 0x9E5D5157), name + " magic")
            check(fields[2] & 0x2000, name + " family flag")
            check(fields[4] == 256, name + " payload size")
            check(fields[5:7] == (i, len(data) // 512), name + " block sequence")
            check(fields[7] == 0xADA52840, name + " nRF52840 family")
            check(struct.unpack_from("<I", data, i * 512 + 508)[0] == 0x0AB16F30, name + " final magic")
            addresses.append(fields[3])
        check(addresses == list(range(0x26000, 0x26000 + len(addresses) * 256, 256)), name + " flash address range")
        check(max(addresses) + 256 < 0xEC000, name + " excludes settings/bootloader")
        artifacts[path.name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    print(json.dumps({"result": "PASS", "checks": ["compiled feature flags", "compiled trackball devicetree", "UF2 blocks, family, address bounds"], "artifacts": artifacts}, indent=2))


if __name__ == "__main__":
    main()
