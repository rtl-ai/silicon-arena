#!/usr/bin/env bash
# Explicit opt-in; no installation, spending, secrets, cloud services or recursive
# submodule fetch is performed here. Prepare Chipyard per its upstream docs first.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cy="$root/upstream/chipyard"
expected=0acc1e1de2d3284bcd4d876956932a013ffe1949
gemmini=8c3f9923a44a2fe2c7930587be297d6d4f8c09ca
test -f "$cy/env.sh" || { echo "Initialize pinned Chipyard and provision upstream dependencies first"; exit 2; }
test "$(git -C "$cy" rev-parse HEAD)" = "$expected"
test -d "$cy/generators/gemmini/software/gemmini-rocc-tests"
test "$(git -C "$cy/generators/gemmini" rev-parse HEAD)" = "$gemmini"
cd "$cy"
# Upstream env.sh requires a prepared conda/toolchain environment.
set +u
source env.sh
set -u
make -C generators/gemmini/software/libgemmini install
(cd generators/gemmini/software/gemmini-rocc-tests && ./build.sh)
make -C sims/verilator -j2 CONFIG=GemminiRocketConfig
binary="$cy/generators/gemmini/software/gemmini-rocc-tests/build/bareMetalC/template-baremetal"
test -f "$binary"
make -C sims/verilator CONFIG=GemminiRocketConfig run-binary BINARY="$binary"
echo "Upstream Gemmini reference simulation completed; inspect logs before accepting."
