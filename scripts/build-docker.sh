#!/usr/bin/env bash
# Build without installing Zephyr/SDK or changing anything on the keyboard.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
TARGET=${1:-all}
case "$TARGET" in
  all|right|left|settings_reset) ;;
  *) printf 'Usage: %s [all|right|left|settings_reset]\n' "$0" >&2; exit 2 ;;
esac
WORKSPACE=${WORKSPACE:-"$ROOT/.build-workspace"}
IMAGE=${IMAGE:-zmkfirmware/zmk-build-arm@sha256:edb1c953438c6f720ddb79c3762f3972013b7fbbaf4fff3592fc869983e7afc5}
UPDATE=${UPDATE:-1}
BUILD_JOBS=${BUILD_JOBS:-2}
mkdir -p "$WORKSPACE" "$ROOT/dist"
WORKSPACE=$(cd -- "$WORKSPACE" && pwd)
docker run --rm \
  -v "$WORKSPACE:/workspace" \
  -v "$ROOT:/workspace/config" \
  -w /workspace \
  -e ZEPHYR_BASE=/workspace/zephyr -e PYTHONDONTWRITEBYTECODE=1 \
  -e TARGET="$TARGET" -e UPDATE="$UPDATE" -e BUILD_JOBS="$BUILD_JOBS" \
  "$IMAGE" bash -euo pipefail -c '
    if [[ ! -f .west/config ]]; then
      west init -l config --mf config/west.yml
    fi
    if [[ "$UPDATE" == 1 ]]; then
      west update --narrow -o=--depth=1
    fi
    west zephyr-export
    python3 -m unittest discover -s config/tests -v
    targets=("$TARGET")
    [[ "$TARGET" != all ]] || targets=(left right settings_reset)
    for target in "${targets[@]}"; do
      shield="charybdis_$target"
      snippets=()
      if [[ "$target" == right ]]; then
        snippets=(-S studio-rpc-usb-uart)
      elif [[ "$target" == settings_reset ]]; then
        shield=settings_reset
      fi
      west build -p always -s zmk/app -d "build/$target" -o="-j$BUILD_JOBS" \
        -b nice_nano@2.0.0//zmk "${snippets[@]}" -- \
        -DSHIELD="$shield" -DZMK_CONFIG=/workspace/config/config \
        -DZMK_EXTRA_MODULES=/workspace/config
      cp "build/$target/zephyr/zmk.uf2" "/workspace/config/dist/$shield.uf2"
    done
    if [[ "$TARGET" == all ]]; then
      python3 config/scripts/verify-build.py --workspace /workspace --dist /workspace/config/dist
    fi
    cd /workspace/config/dist
    sha256sum ./*.uf2 > SHA256SUMS
  '
