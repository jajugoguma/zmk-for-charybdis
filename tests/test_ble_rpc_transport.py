"""Run production BLE TX function bodies with a mocked GATT/ring buffer.

Checks framing bytes, ATT MTU limits and immediate submission-error retention.
Not a BLE radio, browser, NVS or physical-keyboard test.
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def function_body(source, name):
    import re
    match = re.search(r"(?:static\s+)?(?:\w+\s+)*" + name + r"\([^;]*?\)\s*\{", source)
    if not match:
        raise AssertionError("Function definition not found: " + name)
    start = match.start()
    opening = source.index("{", match.start())
    depth = 1
    pos = opening + 1
    while depth:
        depth += (source[pos] == "{") - (source[pos] == "}")
        pos += 1
    return source[start:pos]


class BleRpcTransportTests(unittest.TestCase):
    def test_mtu_submission_failures_and_order(self):
        source = Path(os.environ.get("GATT_TRANSPORT_UNDER_TEST", str(
            ROOT / "firmware-fixes/src/gatt_rpc_transport.c"))).read_text()
        selected = "\n".join(function_body(source, name) for name in (
            "get_notify_size_for_conn", "notif_rpc_tx_cb"))
        prelude = r'''
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include <errno.h>
#define MIN(a,b) ((a)<(b)?(a):(b))
#define K_NO_WAIT 0
#define LOG_WRN(...) ((void)0)
struct k_work { int dummy; };
struct bt_conn { int dummy; };
struct bt_conn_info { struct { struct { uint16_t tx_max_len; } *data_len; } le; };
struct ring_buf { uint8_t data[128]; uint32_t size; };
struct bt_gatt_indicate_params { uint8_t *data; uint16_t len; };
static struct bt_conn conn;
static struct ring_buf ring;
static uint8_t indicate_buffer[27], sent[128];
static struct bt_gatt_indicate_params rpc_indicate_params = {.data=indicate_buffer};
static uint16_t att_mtu;
static bool connected=true, handling_rx=true;
static int indicate_sem=1, submission_error, retries, unrefs, sent_size;
static struct bt_conn *zmk_ble_active_profile_conn(void) { return connected ? &conn : NULL; }
static struct ring_buf *zmk_rpc_get_tx_buf(void) { return &ring; }
static int bt_conn_get_info(struct bt_conn *c, struct bt_conn_info *info) {
    static typeof(*info->le.data_len) len={27}; info->le.data_len=&len; return 0;
}
static uint16_t bt_gatt_get_mtu(struct bt_conn *c) { return att_mtu; }
static void bt_conn_unref(struct bt_conn *c) { assert(c==&conn); unrefs++; }
static int k_sem_take(int *sem, int timeout) { if (!*sem) return -EBUSY; --*sem; return 0; }
static void k_sem_give(int *sem) { ++*sem; }
static uint32_t ring_buf_size_get(struct ring_buf *b) { return b->size; }
static void ring_buf_reset(struct ring_buf *b) { b->size=0; }
static uint32_t ring_buf_get_claim(struct ring_buf *b, uint8_t **out, uint32_t len) {
    *out=b->data; return MIN(b->size,len);
}
static int ring_buf_get_finish(struct ring_buf *b, uint32_t len) {
    assert(len<=b->size); memmove(b->data,b->data+len,b->size-len); b->size-=len; return 0;
}
static uint32_t ring_buf_peek(struct ring_buf *b, uint8_t *out, uint32_t len) {
    len=MIN(b->size,len); memcpy(out,b->data,len); return len;
}
static uint32_t ring_buf_get(struct ring_buf *b, uint8_t *out, uint32_t len) {
    len=MIN(b->size,len); if(out) memcpy(out,b->data,len); ring_buf_get_finish(b,len); return len;
}
static int bt_gatt_indicate(struct bt_conn *c, struct bt_gatt_indicate_params *p) {
    if(submission_error) return submission_error;
    if(p->len > att_mtu-3) return -ENOMEM;
    memcpy(sent+sent_size,p->data,p->len); sent_size+=p->len; return 0;
}
static void retry_gatt_tx(void) { retries++; }
'''
        main = r'''
static void setup(uint16_t mtu) {
    att_mtu=mtu; indicate_sem=1; submission_error=0; retries=unrefs=sent_size=0;
    connected=handling_rx=true; ring.size=40;
    for(unsigned i=0;i<ring.size;i++) ring.data[i]=(uint8_t)i;
}
int main(void) {
    setup(23); assert(get_notify_size_for_conn(&conn)==20);
    setup(65); assert(get_notify_size_for_conn(&conn)==27);
    setup(3); assert(get_notify_size_for_conn(&conn)==0);
    setup(23); submission_error=-ENOMEM; notif_rpc_tx_cb(NULL);
    assert(ring.size==40 && retries==1 && indicate_sem==1 && unrefs==1);
    submission_error=0; notif_rpc_tx_cb(NULL);
    assert(ring.size==20 && sent_size==20 && indicate_sem==0);
    k_sem_give(&indicate_sem); notif_rpc_tx_cb(NULL);
    assert(ring.size==0 && sent_size==40);
    for(int i=0;i<40;i++) assert(sent[i]==i);
    setup(65); notif_rpc_tx_cb(NULL);
    assert(ring.size==13 && sent_size==27);
    k_sem_give(&indicate_sem); notif_rpc_tx_cb(NULL);
    assert(ring.size==0 && sent_size==40);
    for(int i=0;i<40;i++) assert(sent[i]==i);
    setup(23); indicate_sem=0; notif_rpc_tx_cb(NULL);
    assert(ring.size==40 && sent_size==0 && unrefs==1);
    setup(23); submission_error=-EINVAL; notif_rpc_tx_cb(NULL);
    assert(ring.size==40 && retries==0 && indicate_sem==1);
    setup(3); notif_rpc_tx_cb(NULL);
    assert(ring.size==40 && sent_size==0 && unrefs==1);
    setup(23); handling_rx=false; notif_rpc_tx_cb(NULL);
    assert(ring.size==40 && sent_size==0);
    return 0;
}
'''
        cc = shutil.which("cc")
        if cc is None:
            self.fail("C compiler required")
        cache = Path.home() / ".hermes/cache/scratch/charybdis-dya-tests"
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            path = Path(tmp)
            (path / "transport.c").write_text(prelude + selected + main)
            built = subprocess.run([cc, "-std=gnu11", "-O0", str(path / "transport.c"),
                                    "-o", str(path / "transport")], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(path / "transport")], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
