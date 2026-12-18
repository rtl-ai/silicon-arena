"""Replay both universal obligations and require concrete counterexamples."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path


HERE = Path(__file__).resolve().parent
RTL = HERE.parent / "gradient_accumulator.sv"
RTL_SHA256 = "d9a2da107f51b7935020c57bf0ac5bbc4b8b5d14603b8dc4acdaaf60e2aef805"
PINS = {
    "yowasp-yosys": "0.33.0.0.post574",
    "yowasp-runtime": "1.96",
    "wasmtime": "47.0.1",
}
MUTATIONS = {
    "add": ("activation * gradient", "activation + gradient"),
    "unsigned": ("{{16{product[15]}}, product}", "{16'b0, product}"),
    "priority": ("reset || clear", "(reset || clear) && !enable"),
    "drop_clear": ("reset || clear", "reset"),
    "hold": ("else if (enable)", "else"),
    "floor": ("total + extended",
              "(total == 32'sh80000000 && extended < 0) ? total : total + extended"),
    "clip": ("total + extended",
             "(total == 32'sh7fffffff && extended > 0) ? total : total + extended"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prepare(work, rtl):
    if sha(rtl) != RTL_SHA256:
        raise ValueError("reference hash mismatch (use the upstream LF file)")
    source = rtl.decode("ascii")
    (work / "proof.sv").write_bytes((HERE / "proof.sv").read_bytes())
    designs = {"reference": source}
    for name, (old, new) in MUTATIONS.items():
        if source.count(old) != 1:
            raise ValueError(f"ambiguous mutation {name}")
        designs[name] = source.replace(old, new)
    commands = [
        "read_verilog -sv reference.sv proof.sv",
        "prep -top product_lemma -flatten",
        "check -assert",
        "sat -timeout 15 -set-def-inputs -prove ok 1 -verify",
    ]
    for name, design in designs.items():
        (work / f"{name}.sv").write_bytes(design.encode("ascii"))
        result = ("-verify" if name == "reference" else
                  f"-falsify -show trace -dump_json {name}.json")
        commands.extend([
            "design -reset",
            f"read_verilog -sv {name}.sv proof.sv",
            "prep -top step_lemma -flatten",
            "dffunmap",
            "check -assert",
            "sat -timeout 5 -seq 2 -set-def-inputs -set-init-def "
            "-prove-skip 1 -prove ok 1 " + result,
        ])
    (work / "verify.ys").write_bytes(("\n".join(commands) + "\n").encode("ascii"))


def signed(value, width):
    sign = 1 << (width - 1)
    return ((value + sign) % (2 * sign)) - sign


def replay(name, model):
    # WaveJSON omits repeated values. The final data word is the last frame.
    traces = [s for s in model["signal"] if s["name"] == "trace"]
    if len(traces) != 1:
        raise ValueError(f"missing or ambiguous trace for {name}")
    bits = traces[0]["data"][-1]
    if not re.fullmatch("[01]{115}", bits):
        raise ValueError(f"undefined or incomplete trace for {name}")
    word = int(bits, 2)
    prior = signed(word >> 83, 32)
    reset, clear, enable = ((word >> k) & 1 for k in (82, 81, 80))
    x, y = signed(word >> 72, 8), signed(word >> 64, 8)
    expected, observed = signed(word >> 32, 32), signed(word, 32)
    delta = x * y
    spec = 0 if reset or clear else signed(prior + enable * delta, 32)

    # Independently identify the effect of the intended fault.
    if name == "add":
        delta = x + y
    if name == "unsigned":
        delta &= 65535
    stop = (reset or (clear and name != "drop_clear")) and not (
        name == "priority" and enable)
    stuck = ((name == "clip" and prior == 2**31 - 1 and delta > 0)
             or (name == "floor" and prior == -(2**31) and delta < 0))
    update = (enable or name == "hold") and not stuck
    faulty = 0 if stop else signed(prior + update * delta, 32)
    if expected != spec or observed != faulty or observed == expected:
        raise ValueError(f"counterexample for {name} did not replay")
    return dict(prior=prior, reset=reset, clear=clear, enable=enable,
                activation=x, gradient=y, expected=expected, observed=observed)


def verify(work):
    # A single process keeps all queries serial and shares the WASM load.
    run = subprocess.run(
        [sys.executable, "-I", "-B", "-c",
         "from yowasp_yosys import run_yosys; "
         "raise SystemExit(run_yosys(['-s', 'verify.ys']))"],
        cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", timeout=30)
    outcomes = re.findall(r"^SAT proof finished - (.+)$", run.stdout, re.M)
    required = (["no model found: SUCCESS!"] * 2 +
                ["model found: FAIL!"] * len(MUTATIONS))
    if run.returncode or outcomes != required:
        raise RuntimeError(f"incomplete proof or controls {outcomes}\n{run.stdout[-1800:]}")
    counterexamples = {}
    for name in MUTATIONS:
        model = json.loads((work / f"{name}.json").read_text(encoding="utf-8"))
        counterexamples[name] = replay(name, model)
    return {
        "rtl_sha256": RTL_SHA256,
        "harness_sha256": sha((work / "proof.sv").read_bytes()),
        "script_sha256": sha((work / "verify.ys").read_bytes()),
        "tools": {pkg: version(pkg) for pkg in PINS},
        "product_mismatch": "UNSAT",
        "single_edge_mismatch": "UNSAT",
        "replayed_sat_counterexamples": counterexamples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rtl", type=Path, default=RTL)
    args = parser.parse_args()
    for pkg, pin in PINS.items():
        if version(pkg) != pin:
            raise ValueError(f"requires {pkg}=={pin}")
    with tempfile.TemporaryDirectory(prefix="training-04-") as tmp:
        work = Path(tmp)
        prepare(work, args.rtl.read_bytes())
        print(json.dumps(verify(work), indent=2))


if __name__ == "__main__":
    main()
