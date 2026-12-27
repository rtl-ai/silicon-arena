#!/usr/bin/env bash
# Download only version-pinned, checksummed public tools and PDK files.
set -euo pipefail
dest="${1:?usage: setup_gc_eval.sh TOOL_DIRECTORY}"
mkdir -p "$dest"
cd "$dest"
fetch() {
  local url="$1" digest="$2" file="$3"
  if [[ ! -f "$file" ]]; then
    curl --fail --location --max-time 240 --retry 2 --output "$file.tmp" "$url"
    printf '%s  %s\n' "$digest" "$file.tmp" | sha256sum -c -
    mv "$file.tmp" "$file"
  fi
  printf '%s  %s\n' "$digest" "$file" | sha256sum -c -
}
ub=https://archive.ubuntu.com/ubuntu/pool/universe/y/yosys
fetch "$ub/yosys_0.33-5build2_amd64.deb" 94247f2157ec6ce63c6638326e419975d911ace5356b3dc276d1d8b36659efbd yosys.deb
fetch "$ub/yosys-abc_0.33-5build2_amd64.deb" 916ba59b6ca6dd1b6b927c7364357c2801ccb85db7eb3ca858ac9a856270fa44 yosys-abc.deb
fetch 'https://deb.debian.org/debian/pool/main/b/berkeley-abc/berkeley-abc_1.01+20221019git70cb339+dfsg-4_amd64.deb' 647287c7cfe518af90dbfea71316484aa0ca7cdac130450a1a17b9030a118e58 abc.deb
fetch 'https://github.com/The-OpenROAD-Project/OpenROAD/releases/download/26Q4-4911-gb6acd764df/openroad_26Q4-4911-gb6acd764df_amd64.deb' 95ae17bed5599601e8b5212aca6e972682f8b5ddec5188e4d54e089bbff02ffa openroad.deb
mkdir -p yosys-native abc-tool openroad-tool
dpkg-deb -x yosys.deb yosys-native
dpkg-deb -x yosys-abc.deb yosys-native
dpkg-deb -x abc.deb abc-tool
dpkg-deb -x openroad.deb openroad-tool
src=https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/ab3f839e9229a2276ae3d50084233c7431d7bd2b/flow/platforms/sky130hd
fetch "$src/lib/sky130_fd_sc_hd__tt_025C_1v80.lib" ec0e1067a35c8bf20b11e58d1e8ac53326067e4dac84a125cc1b917a3518d0d9 sky130hd.lib
fetch "$src/lef/sky130_fd_sc_hd.tlef" 8e99b4e8b016db0713029ebcae6b2cc2aedd9c2c49682e2f23521dd0b1a2085e sky130_fd_sc_hd.tlef
fetch "$src/lef/sky130_fd_sc_hd_merged.lef" 957ab0ab4e7a7ae260efd356ed39e5355f18331140f7797c609cd603b75554fe sky130_fd_sc_hd_merged.lef
