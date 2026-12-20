#!/bin/bash
# Build cobfront (https://github.com/cobolverse/cobfront), the shared COBOL front
# end, at the commit pinned in tools/cobfront/Cargo.toml, into build/cobfront.
# cargo fetches the source; cobol2rust.py then finds
# build/cobfront/target/release/cobfront by itself.
#
#   tools/get-cobfront.sh           # the command-line tool
#   tools/get-cobfront.sh --wasm    # and the WebAssembly build (the playground)
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
pin="$root/tools/cobfront/Cargo.toml"
out="$root/build/cobfront"
# cargo fetches the pinned commit; its metadata says where the source is
src=$(cargo metadata --locked --format-version 1 --manifest-path "$pin" |
  python3 -c 'import json, os, sys
m = json.load(sys.stdin)
print(next(os.path.dirname(p["manifest_path"]) for p in m["packages"] if p["name"] == "cobfront"))')
cargo build --release --locked --manifest-path "$src/Cargo.toml" --target-dir "$out/target"
if [ "${1:-}" = "--wasm" ]; then
  rustup target list --installed | grep -q wasm32-unknown-unknown || rustup target add wasm32-unknown-unknown
  cargo build --release --locked --target wasm32-unknown-unknown \
    --manifest-path "$src/web/wasm/Cargo.toml" --target-dir "$out/web/wasm/target"
fi
