#!/usr/bin/env bash
# 相簿 HDR AVIF 預覽解碼用 Google libultrahdr v2.0.2。編譯產物只供本服務使用。
set -euo pipefail
dest=${1:?missing output directory}
rev=e5f5a022fe96fc4dc2ee35c19f733a50df807abe
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
git -c advice.detachedHead=false clone -q --depth 1 -b v2.0.2 https://github.com/google/libultrahdr.git "$work/src"
test "$(git -C "$work/src" rev-parse HEAD)" = "$rev"
cmake -S "$work/src" -B "$work/build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
  -DUHDR_WRITE_ISO=ON -DUHDR_WRITE_XMP=ON -DUHDR_BUILD_EXAMPLES=ON
cmake --build "$work/build" --target ultrahdr_app --parallel 2
install -d "$dest"
install -m 644 "$work/src/LICENSE" "$dest/libultrahdr-LICENSE"
install -m 755 "$work/build/ultrahdr_app" "$dest/ultrahdr_app-2.0.2"
