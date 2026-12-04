"""Exercise the exact custom_settings.c boot-load behavior validation path.

Compiles the production validation, value_from_storage, and commit-handler
bodies from firmware-fixes/src/custom_settings.c against minimal stubs to
verify that:
1. Boot-time NVS reverse-order loading (BEHAVIOR / BEHAVIOR_ID records arriving
   before behavior/local_id/<id>) does not drop valid persisted settings.
2. Commit-time validation (at cprio=1, after behavior_handle_set/commit) keeps
   resolvable behavior IDs and reverts genuinely invalid/stale ones to defaults.
3. Post-boot reloads (e.g., discard) still validate immediately and do not
   re-enter commit locking or re-raise the initialized event.
"""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def extract_function(source: str, signature_prefix: str) -> str:
    start = source.index(signature_prefix)
    brace = source.index("{", start)
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start : i + 1]
    raise AssertionError(f"Unbalanced braces for {signature_prefix}")


class CustomSettingsBehaviorBootLoadTests(unittest.TestCase):
    def test_handler_uses_commit_priority_after_behavior_handler(self):
        path = Path(os.environ.get(
            "CUSTOM_SETTINGS_UNDER_TEST",
            str(ROOT / "firmware-fixes/src/custom_settings.c"),
        ))
        source = path.read_text()
        match = re.search(
            r"SETTINGS_STATIC_HANDLER_DEFINE_WITH_CPRIO\(\s*custom_settings\s*,"
            r"\s*SETTINGS_SUBTREE\s*,\s*NULL\s*,\s*custom_settings_handle_set\s*,"
            r"\s*custom_settings_handle_commit\s*,\s*NULL\s*,\s*(\d+)\s*\)",
            source,
        )
        self.assertIsNotNone(match, "custom_settings must register with explicit cprio > 0")
        self.assertGreater(int(match.group(1)), 0)

    def test_deferred_boot_validation_survives_nvs_reverse_load_order(self):
        path = Path(os.environ.get(
            "CUSTOM_SETTINGS_UNDER_TEST",
            str(ROOT / "firmware-fixes/src/custom_settings.c"),
        ))
        source = path.read_text()

        extracted = "\n\n".join([
            extract_function(source, "static int decode_behavior_value("),
            extract_function(source, "static int validate_behavior_value("),
            extract_function(source, "static int value_type_validate("),
            extract_function(source, "static int validate_behavior_id_constraint("),
            extract_function(source, "static bool setting_uses_behavior_local_id("),
            extract_function(source, "static int validate_setting_internal("),
            extract_function(source, "int zmk_custom_setting_validate("),
            "static bool custom_settings_initialized;",
            extract_function(source, "static int value_from_storage("),
            extract_function(source, "static void validate_deferred_behavior_settings_locked("),
            extract_function(source, "static int custom_settings_handle_commit("),
        ])

        prelude = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define IS_ENABLED(x) x
#define CONFIG_ZMK_BEHAVIOR_LOCAL_IDS 1
#define CONFIG_ZMK_CUSTOM_SETTINGS_VALUE_MAX_SIZE 64
#define ZMK_CUSTOM_SETTING_ARRAY_NONE UINT32_MAX
#define ZMK_CUSTOM_SETTING_STATE_HAS_PERSISTENT (1u << 0)
#define ZMK_CUSTOM_SETTING_STATE_DIRTY (1u << 1)
#define K_FOREVER 0
#define __packed __attribute__((packed))
#define LOG_WRN(...) ((void)0)

typedef uint16_t zmk_behavior_local_id_t;

enum zmk_custom_setting_value_type {
    ZMK_CUSTOM_SETTING_VALUE_TYPE_INT32 = 1,
    ZMK_CUSTOM_SETTING_VALUE_TYPE_BOOL = 2,
    ZMK_CUSTOM_SETTING_VALUE_TYPE_BYTES = 3,
    ZMK_CUSTOM_SETTING_VALUE_TYPE_STRING = 4,
    ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR = 5,
};

enum zmk_custom_setting_constraint_type {
    ZMK_CUSTOM_SETTING_CONSTRAINT_NONE = 0,
    ZMK_CUSTOM_SETTING_CONSTRAINT_HID_USAGE = 1,
    ZMK_CUSTOM_SETTING_CONSTRAINT_LAYER_ID = 2,
    ZMK_CUSTOM_SETTING_CONSTRAINT_BEHAVIOR_ID = 3,
    ZMK_CUSTOM_SETTING_CONSTRAINT_RANGE = 4,
    ZMK_CUSTOM_SETTING_CONSTRAINT_OPTIONS = 5,
};

struct zmk_custom_setting_behavior_value {
    uint32_t behavior_id;
    uint32_t param1;
    uint32_t param2;
};

struct zmk_custom_setting_value {
    enum zmk_custom_setting_value_type type;
    size_t size;
    int32_t int32_value;
    bool bool_value;
    uint8_t bytes_value[CONFIG_ZMK_CUSTOM_SETTINGS_VALUE_MAX_SIZE];
    char string_value[CONFIG_ZMK_CUSTOM_SETTINGS_VALUE_MAX_SIZE + 1];
    struct zmk_custom_setting_behavior_value behavior_value;
};

struct zmk_custom_setting_behavior_storage {
    zmk_behavior_local_id_t behavior_id;
    uint32_t param1;
    uint32_t param2;
} __packed;
#define BEHAVIOR_VALUE_ENCODED_MAX_SIZE sizeof(struct zmk_custom_setting_behavior_storage)

struct zmk_custom_setting_constraint {
    enum zmk_custom_setting_constraint_type type;
    struct { struct zmk_custom_setting_value min; struct zmk_custom_setting_value max; } range;
    struct { const struct zmk_custom_setting_value *values; size_t count; } options;
};

struct zmk_custom_setting_array_state {
    uint32_t max_size;
    uint32_t size;
    struct zmk_custom_setting_value *values;
    const struct zmk_custom_setting_value *defaults;
    bool *has_persistent;
    bool *dirty;
};

struct zmk_custom_setting_state {
    uint32_t flags;
    int32_t int32_value;
    bool bool_value;
    struct zmk_custom_setting_behavior_value behavior;
};

struct zmk_custom_setting {
    const char *custom_subsystem_id;
    const char *key;
    const char *array_key;
    enum zmk_custom_setting_value_type value_type;
    uint32_t array_index;
    struct zmk_custom_setting_array_state *array_state;
    struct zmk_custom_setting_state *state;
    const struct zmk_custom_setting_constraint *constraints;
    size_t constraints_count;
    struct zmk_custom_setting_value default_value;
};

struct zmk_behavior_binding {
    const char *behavior_dev;
    uint32_t param1;
    uint32_t param2;
};

struct zmk_custom_settings_initialized { int dummy; };

static int custom_settings_lock;
static int lock_depth;
static int lock_calls;
static int init_event_count;
static bool behavior_table_loaded;
static struct zmk_custom_setting_value scratch_val;

static void k_mutex_lock(int *m, int timeout) { (void)m; (void)timeout; assert(lock_depth == 0); lock_depth++; lock_calls++; }
static void k_mutex_unlock(int *m) { (void)m; assert(lock_depth == 1); lock_depth--; }

static const char *zmk_behavior_find_behavior_name_from_local_id(zmk_behavior_local_id_t id) {
    if (!behavior_table_loaded) {
        return NULL;
    }
    if (id == 5) {
        return "key_press";
    }
    return NULL;
}

static int zmk_behavior_validate_binding(const struct zmk_behavior_binding *binding) {
    if (!binding || !binding->behavior_dev) {
        return -ENODEV;
    }
    return binding->param1 == 0xDEADu ? -EINVAL : 0;
}

static bool zmk_custom_setting_is_array(const struct zmk_custom_setting *s) { return s->array_state != NULL; }
static bool setting_uses_blob_store(const struct zmk_custom_setting *s) { (void)s; return false; }
static size_t setting_capacity(const struct zmk_custom_setting *s) { (void)s; return CONFIG_ZMK_CUSTOM_SETTINGS_VALUE_MAX_SIZE; }
static int blob_store_set_raw(const struct zmk_custom_setting *s, const void *d, size_t n) { (void)s; (void)d; (void)n; return 0; }
static void clear_temporary_locked(const struct zmk_custom_setting *s) { (void)s; }
static int validate_int32_value(const struct zmk_custom_setting_value *v, int32_t *out) {
    if (v->type != ZMK_CUSTOM_SETTING_VALUE_TYPE_INT32) return -EINVAL;
    *out = v->int32_value;
    return 0;
}
static int validate_hid_usage_constraint(const struct zmk_custom_setting_constraint *c, const struct zmk_custom_setting_value *v) { (void)c; (void)v; return 0; }
static int validate_layer_id_constraint(const struct zmk_custom_setting_value *v) { (void)v; return 0; }
static int compare_values(const struct zmk_custom_setting_value *a, const struct zmk_custom_setting_value *b) { (void)a; (void)b; return 0; }
static bool value_equals(const struct zmk_custom_setting_value *a, const struct zmk_custom_setting_value *b) { (void)a; (void)b; return true; }

static void copy_value(struct zmk_custom_setting_value *dst, const struct zmk_custom_setting_value *src) {
    *dst = *src;
}

static void state_flag_set(const struct zmk_custom_setting *s, uint32_t flag, bool on) {
    if (on) s->state->flags |= flag;
    else s->state->flags &= ~flag;
}

static bool setting_has_persistent_value(const struct zmk_custom_setting *s) {
    if (zmk_custom_setting_is_array(s)) {
        return s->array_state->has_persistent[s->array_index];
    }
    return (s->state->flags & ZMK_CUSTOM_SETTING_STATE_HAS_PERSISTENT) != 0;
}

static void set_setting_has_persistent_value(const struct zmk_custom_setting *s, bool v) {
    if (zmk_custom_setting_is_array(s)) {
        s->array_state->has_persistent[s->array_index] = v;
    } else {
        state_flag_set(s, ZMK_CUSTOM_SETTING_STATE_HAS_PERSISTENT, v);
    }
}

static void set_setting_dirty(const struct zmk_custom_setting *s, bool v) {
    if (zmk_custom_setting_is_array(s)) {
        s->array_state->dirty[s->array_index] = v;
    } else {
        state_flag_set(s, ZMK_CUSTOM_SETTING_STATE_DIRTY, v);
    }
}

static void apply_scalar_default_locked(const struct zmk_custom_setting *s) {
    s->state->int32_value = s->default_value.int32_value;
    s->state->bool_value = s->default_value.bool_value;
    s->state->behavior = s->default_value.behavior_value;
}

static const struct zmk_custom_setting_value *memory_value_locked(const struct zmk_custom_setting *s) {
    scratch_val = (struct zmk_custom_setting_value){.type = s->value_type};
    if (s->value_type == ZMK_CUSTOM_SETTING_VALUE_TYPE_INT32) {
        scratch_val.int32_value = s->state->int32_value;
    } else if (s->value_type == ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR) {
        scratch_val.behavior_value = s->state->behavior;
    }
    return &scratch_val;
}

static int store_memory_value_locked(const struct zmk_custom_setting *s, const struct zmk_custom_setting_value *v) {
    if (zmk_custom_setting_is_array(s)) {
        s->array_state->values[s->array_index] = *v;
    } else if (s->value_type == ZMK_CUSTOM_SETTING_VALUE_TYPE_INT32) {
        s->state->int32_value = v->int32_value;
    } else if (s->value_type == ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR) {
        s->state->behavior = v->behavior_value;
    }
    return 0;
}

static void raise_zmk_custom_settings_initialized(struct zmk_custom_settings_initialized ev) {
    (void)ev;
    init_event_count++;
}

static const struct zmk_custom_setting *registry[3];
static size_t registry_count;
#define ZMK_CUSTOM_SETTING_FOREACH(var) \
    for (size_t _i = 0; _i < registry_count; _i++) \
        for (const struct zmk_custom_setting *var = registry[_i]; var != NULL; var = NULL)
'''

        main = r'''
int main(void) {
    /* 3-slot BEHAVIOR array mimicking runtime_combo_behaviors */
    struct zmk_custom_setting_value arr_values[3] = {
        {.type = ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR},
        {.type = ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR},
        {.type = ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR},
    };
    const struct zmk_custom_setting_value arr_defaults[3] = {
        {.type = ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR},
        {.type = ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR},
        {.type = ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR},
    };
    bool arr_has_pers[3] = {false, false, false};
    bool arr_dirty[3] = {false, false, false};
    struct zmk_custom_setting_array_state arr_state = {
        .max_size = 3,
        .size = 3,
        .values = arr_values,
        .defaults = arr_defaults,
        .has_persistent = arr_has_pers,
        .dirty = arr_dirty,
    };
    struct zmk_custom_setting arr_desc = {
        .custom_subsystem_id = "cormoran__runtime_combo",
        .array_key = "behaviors",
        .value_type = ZMK_CUSTOM_SETTING_VALUE_TYPE_BEHAVIOR,
        .array_index = ZMK_CUSTOM_SETTING_ARRAY_NONE,
        .array_state = &arr_state,
    };
    struct zmk_custom_setting view0 = arr_desc; view0.array_index = 0;
    struct zmk_custom_setting view1 = arr_desc; view1.array_index = 1;
    struct zmk_custom_setting view2 = arr_desc; view2.array_index = 2;

    /* Scalar BEHAVIOR_ID-constrained INT32 settings (one valid, one stale) */
    const struct zmk_custom_setting_constraint bid_constraint = {
        .type = ZMK_CUSTOM_SETTING_CONSTRAINT_BEHAVIOR_ID,
    };
    struct zmk_custom_setting_state s_ok_state = {.int32_value = 0};
    struct zmk_custom_setting s_ok = {
        .custom_subsystem_id = "test",
        .key = "bid_ok",
        .value_type = ZMK_CUSTOM_SETTING_VALUE_TYPE_INT32,
        .state = &s_ok_state,
        .constraints = &bid_constraint,
        .constraints_count = 1,
        .default_value = {.type = ZMK_CUSTOM_SETTING_VALUE_TYPE_INT32, .int32_value = 0},
    };
    struct zmk_custom_setting_state s_bad_state = {.int32_value = 0};
    struct zmk_custom_setting s_bad = {
        .custom_subsystem_id = "test",
        .key = "bid_bad",
        .value_type = ZMK_CUSTOM_SETTING_VALUE_TYPE_INT32,
        .state = &s_bad_state,
        .constraints = &bid_constraint,
        .constraints_count = 1,
        .default_value = {.type = ZMK_CUSTOM_SETTING_VALUE_TYPE_INT32, .int32_value = 0},
    };

    registry[0] = &arr_desc;
    registry[1] = &s_ok;
    registry[2] = &s_bad;
    registry_count = 3;

    /* Phase 1: NVS reverse-order boot load BEFORE behavior/local_id/<id> loads */
    behavior_table_loaded = false;
    custom_settings_initialized = false;

    struct zmk_custom_setting_behavior_storage b_valid = {.behavior_id = 5, .param1 = 0x070004, .param2 = 0};
    struct zmk_custom_setting_behavior_storage b_stale = {.behavior_id = 99, .param1 = 0x070005, .param2 = 0};
    struct zmk_custom_setting_behavior_storage b_bad_param = {.behavior_id = 5, .param1 = 0xDEADu, .param2 = 0};
    struct zmk_custom_setting_behavior_storage b_oob = {.behavior_id = UINT16_MAX, .param1 = 0, .param2 = 0};

    assert(value_from_storage(&view0, &b_valid, sizeof(b_valid)) == 0);
    assert(value_from_storage(&view1, &b_stale, sizeof(b_stale)) == 0);
    assert(value_from_storage(&view2, &b_bad_param, sizeof(b_bad_param)) == 0);
    assert(value_from_storage(&view0, &b_oob, sizeof(b_oob)) == -ERANGE);

    int32_t id_ok = 5, id_bad = 88;
    assert(value_from_storage(&s_ok, &id_ok, sizeof(id_ok)) == 0);
    assert(value_from_storage(&s_bad, &id_bad, sizeof(id_bad)) == 0);

    /* Phase 2: behavior/local_id/<id> finishes loading, then commit runs at cprio=1 */
    behavior_table_loaded = true;
    assert(custom_settings_handle_commit() == 0);
    assert(custom_settings_initialized == true);
    assert(init_event_count == 1);
    assert(lock_calls == 1 && lock_depth == 0);

    /* Valid slot 0 survived! */
    assert(arr_has_pers[0] == true);
    assert(arr_values[0].behavior_value.behavior_id == 5);
    assert(arr_values[0].behavior_value.param1 == 0x070004);

    /* Genuinely stale slot 1 and invalid-param slot 2 were reverted to default */
    assert(arr_has_pers[1] == false && arr_dirty[1] == false);
    assert(arr_values[1].behavior_value.behavior_id == 0);
    assert(arr_has_pers[2] == false && arr_dirty[2] == false);
    assert(arr_values[2].behavior_value.behavior_id == 0);

    /* Scalar BEHAVIOR_ID settings: valid kept, stale reverted */
    assert(setting_has_persistent_value(&s_ok) && s_ok_state.int32_value == 5);
    assert(!setting_has_persistent_value(&s_bad) && s_bad_state.int32_value == 0);

    /* Phase 3: Post-boot discard reload validates immediately and commit is a no-op */
    assert(value_from_storage(&view1, &b_stale, sizeof(b_stale)) == -EINVAL);
    assert(value_from_storage(&view1, &b_valid, sizeof(b_valid)) == 0);
    assert(arr_values[1].behavior_value.behavior_id == 5);

    assert(custom_settings_handle_commit() == 0);
    assert(init_event_count == 1);
    assert(lock_calls == 1);

    return 0;
}
'''

        cc = shutil.which("cc")
        if cc is None:
            self.fail("C compiler required for custom_settings boot-load regression test")
        cache = Path.home() / ".cache/charybdis-dya-tests"
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            tmp = Path(tmp)
            test_source = tmp / "boot_load.c"
            test_source.write_text(prelude + "\n" + extracted + "\n" + main)
            compiled = subprocess.run(
                [cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O0",
                 str(test_source), "-o", str(tmp / "boot_load")],
                capture_output=True, text=True,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            result = subprocess.run([str(tmp / "boot_load")], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
