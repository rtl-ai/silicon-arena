"""Board-side MicroPython adapter for the pinned upstream ttboard API.

Not yet tested on fabricated A0 silicon. Copy arena_a0.py, iris_model.py and this file to
the demo board, then call selftest() from the REPL after verifying the chip.
"""
from arena_a0 import NOP, dot_program, mlp_program, demo_model, run

PROJECT = "tt_um_rtl_ai_arena_a0"


class TTTransport:
    def __init__(self):
        from ttboard.demoboard import DemoBoard, RPMode
        tt = DemoBoard.get()
        if not tt.shuttle.has(PROJECT):
            raise RuntimeError("This chip does not contain SiliconArena A0")
        tt.mode = RPMode.ASIC_RP_CONTROL
        tt.uio_oe_pico.value = 0
        getattr(tt.shuttle, PROJECT).enable()
        tt.clock_project_stop()
        tt.pins.project_clk_driven_by_RP2(True)
        tt.clk(0)
        tt.ui_in.value = 0
        tt.uio_in.value = 0
        tt.uio_oe_pico.value = 7
        tt.reset_project(True)
        for _ in range(4):
            tt.clock_project_once(msDelay=1)
        tt.reset_project(False)
        self.tt = tt

    def exchange(self, op, data):
        self.tt.ui_in.value = data
        self.tt.uio_in.value = op
        self.tt.clock_project_once(msDelay=1)
        return int(self.tt.uo_out.value)

    def close(self):
        self.tt.ui_in.value = 0
        self.tt.uio_in.value = NOP
        self.tt.uio_oe_pico.value = 0
        self.tt.clock_project_stop()


def selftest():
    dev = TTTransport()
    try:
        result = run(dot_program([-128]*8, [-128]*8), dev.exchange)
        if result != 131072:
            raise RuntimeError("signed extreme failed")
        logits = run(mlp_program(*demo_model()), dev.exchange)
        print("A0 hardware self-test dot:", result, "MLP logits:", logits)
        from iris_model import HOLDOUT, classify_program
        correct = 0
        for x, y in HOLDOUT:
            _, prediction = run(classify_program(x), dev.exchange)
            correct += prediction == y
        if correct != 29:
            raise RuntimeError("Iris model classification failed")
        print("A0 Iris:", correct, "/", len(HOLDOUT))
        return logits
    finally:
        dev.close()
