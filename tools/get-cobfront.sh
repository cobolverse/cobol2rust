#!/bin/bash
# Fetch cobfront (https://github.com/iladin/cobfront), the shared COBOL front
# end, at the commit in tools/cobfront.rev, and build it into build/cobfront.
# cobol2rust.py finds build/cobfront/target/release/cobfront by itself.
#
#   tools/get-cobfront.sh           # the command-line tool
#   tools/get-cobfront.sh --wasm    # and the WebAssembly build (the playground)
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
rev=$(tr -d '[:space:]' < "$root/tools/cobfront.rev")
dir="$root/build/cobfront"
if [ ! -d "$dir/.git" ]; then
  git clone -q https://github.com/iladin/cobfront "$dir"
fi
if ! git -C "$dir" cat-file -e "$rev^{commit}" 2>/dev/null; then
  git -C "$dir" fetch -q origin "$rev" || git -C "$dir" fetch -q origin '+refs/heads/*:refs/remotes/origin/*'
fi
git -C "$dir" -c advice.detachedHead=false checkout -q "$rev"
cargo build --release --manifest-path "$dir/Cargo.toml"
if [ "${1:-}" = "--wasm" ]; then
  rustup target list --installed | grep -q wasm32-unknown-unknown || rustup target add wasm32-unknown-unknown
  cargo build --release --target wasm32-unknown-unknown --manifest-path "$dir/web/wasm/Cargo.toml"
fi
