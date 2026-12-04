"""Exercise the exact combo RPC dispatch body with test-only C handlers.

This checks suppression/cleanup on decode, success, error and unknown request
paths. It does NOT emulate USB/BLE, protobuf decoding or physical hardware.
"""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ComboRpcGuardTests(unittest.TestCase):
    def test_notification_suppression_covers_all_dispatch_paths(self):
        path = Path(os.environ.get(
            "COMBO_RPC_HANDLER_UNDER_TEST",
            str(ROOT / "firmware-fixes/src/runtime_combo_handler.c"),
        ))
        source = path.read_text()
        marker = "static bool runtime_combo_rpc_handle_request("
        body = source[source.rindex(marker):]
        tags = re.findall(r"case (\w+):", body)
        members = sorted(set(re.findall(r"req\.request_type\.(\w+)", body)))
        calls = re.findall(r"ret = (handle_\w+)\(([^;]+)\);", body)
        definitions = []
        for func, args in calls:
            params = "const void *arg, Response *resp" if "," in args else "Response *resp"
            definitions.append(
                f"static int {func}({params}) {{ assert(depth == 1); calls++; return handler_rc; }}"
            )
        prelude = r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <errno.h>
static int depth, begins, ends, calls, handler_rc, selected_tag;
static bool decode_ok;
typedef struct { int error; } Response;
typedef struct { int dummy; } pb_callback_t;
typedef struct { int dummy; } pb_istream_t;
typedef struct { struct { uint8_t bytes[512]; size_t size; } payload; } zmk_custom_CallRequest;
static Response response;
static void zmk_custom_settings_notify_suppress_begin(void) { depth++; begins++; }
static void zmk_custom_settings_notify_suppress_end(void) { assert(depth == 1); depth--; ends++; }
static pb_istream_t pb_istream_from_buffer(const void *p, size_t n) { return (pb_istream_t){0}; }
static void set_error(Response *r, const char *s) { r->error = -999; }
static void set_errno_error(Response *r, const char *s, int e) { r->error = e; }
#define LOG_WRN(...) ((void)0)
#define PB_GET_ERROR(s) "test decode failure"
#define cormoran_runtime_combo_Request_init_zero {0}
#define cormoran_runtime_combo_Request_fields NULL
#define ZMK_RPC_CUSTOM_SUBSYSTEM_RESPONSE_BUFFER_ALLOCATE(...) (&response)
typedef Response cormoran_runtime_combo_Response;
'''
        request = (
            "typedef struct { int which_request_type; union {"
            + "".join("int " + m + ";" for m in members)
            + "} request_type; } cormoran_runtime_combo_Request;\n"
        )
        decoder = r'''
static bool pb_decode(pb_istream_t *s, const void *fields, cormoran_runtime_combo_Request *r) {
    r->which_request_type = selected_tag;
    return decode_ok;
}
'''
        enums = "enum {" + ",".join(f"{tag}={i+1}" for i, tag in enumerate(tags)) + "};\n"
        main = r'''
static void reset_case(void) {
    depth=begins=ends=calls=0;
    response.error=0;
}
int main(void) {
    zmk_custom_CallRequest raw={0}; pb_callback_t cb={0};
    decode_ok=false;
    reset_case();
    assert(runtime_combo_rpc_handle_request(&raw,&cb));
    assert(depth==0 && begins==0 && ends==0 && calls==0 && response.error==-999);
    decode_ok=true;
    for (int tag=1; tag<=TAG_COUNT; tag++) {
        for (int err=0; err<2; err++) {
            reset_case(); selected_tag=tag; handler_rc=err ? -EIO : 0;
            assert(runtime_combo_rpc_handle_request(&raw,&cb));
            assert(depth==0 && begins==1 && ends==1 && calls==1);
            assert(response.error==handler_rc);
        }
    }
    reset_case(); selected_tag=999; handler_rc=0;
    assert(runtime_combo_rpc_handle_request(&raw,&cb));
    assert(depth==0 && begins==1 && ends==1 && calls==0 && response.error==-ENOTSUP);
    return 0;
}
'''.replace("TAG_COUNT", str(len(tags)))
        cc = shutil.which("cc")
        if cc is None:
            self.fail("C compiler required for the dispatch regression test")
        cache = Path.home() / ".cache/charybdis-dya-tests"
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            tmp = Path(tmp)
            test_source = tmp / "dispatch.c"
            test_source.write_text(prelude + request + decoder + enums + "\n".join(definitions) + "\n" + body + "\n" + main)
            compiled = subprocess.run(
                [cc, "-std=c11", "-O0", str(test_source), "-o", str(tmp / "dispatch")],
                capture_output=True, text=True,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            result = subprocess.run([str(tmp / "dispatch")], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
