# SPDX-License-Identifier: MIT
import random
import sys
from pathlib import Path
import cocotb
from cocotb.triggers import Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "software"))
from arena_a0 import (NOP, LOAD_A, LOAD_B, MAC, READ, CLEAR, STATUS,
                      dot_program, gemv_program, mlp_program, demo_model)


async def exchange(d, cmd, byte=0):
    d.clk.value = 0
    d.ui_in.value = byte
    d.uio_in.value = cmd
    await Timer(5, unit="us")
    d.clk.value = 1
    await Timer(5, unit="us")
    out = int(d.uo_out.value)
    d.clk.value = 0
    await Timer(5, unit="us")
    return out


async def run(d, program):
    reply = None
    while True:
        try:
            op, data = program.send(reply)
        except StopIteration as done:
            return done.value
        reply = await exchange(d, op, data)


async def reset(d):
    d.ena.value = 1
    d.rst_n.value = 0
    d.clk.value = 0
    d.ui_in.value = 0
    d.uio_in.value = 0
    await exchange(d, NOP)
    d.rst_n.value = 1
    assert await exchange(d, STATUS) == 1
    assert int(d.uio_oe.value) == 0


def golden(a,b):
    return sum(x*y for x,y in zip(a,b))


@cocotb.test()
async def test_protocol(d):
    await reset(d)
    await exchange(d, MAC)  # incomplete operands must not update accumulator
    assert await exchange(d, STATUS) == 129
    assert await exchange(d, READ, 0) == 0
    await exchange(d, CLEAR)
    for i in range(9):
        await exchange(d, LOAD_A, i)
    assert await exchange(d, STATUS) == 129
    await exchange(d, CLEAR)
    await exchange(d, 7)
    assert await exchange(d, STATUS) == 129
    await reset(d)
    assert await run(d, dot_program([-128]*8, [-128]*8)) == 131072
    await exchange(d, MAC)
    assert await exchange(d, STATUS) == 129
    assert await exchange(d, READ, 2) == 2
    await exchange(d, CLEAR)
    d.ena.value = 0
    await exchange(d, MAC)
    assert await exchange(d, STATUS) == 0
    d.ena.value = 1
    assert await exchange(d, STATUS) == 1
    await reset(d)
    assert await exchange(d, READ, 2) == 0


@cocotb.test()
async def test_signed_vectors_and_gemv(d):
    await reset(d)
    rng = random.Random(20261202)
    vectors = [([-128]*8,[-128]*8),([-128]*8,[127]*8),
               ([127]*17,[-128]*17),([0],[127])]
    for n in (1,7,8,9,13,16,17,64,129):
        for _ in range(6):
            vectors.append(([rng.randint(-128,127) for _ in range(n)],
                            [rng.randint(-128,127) for _ in range(n)]))
    for a,b in vectors:
        assert await run(d, dot_program(a,b)) == golden(a,b)
    x = [rng.randint(-128,127) for _ in range(19)]
    weights = [[rng.randint(-128,127) for _ in x] for _ in range(7)]
    assert await run(d, gemv_program(weights,x)) == [golden(row,x) for row in weights]
    d._log.info("A0 PIN-LEVEL PASS: %d independent dot cases and 7 GEMV rows", len(vectors))


@cocotb.test()
async def test_quantized_mlp(d):
    await reset(d)
    x,w1,b1,w2,b2 = demo_model()
    h = [min(127,max(0,(golden(row,x)+bias)//8)) for row,bias in zip(w1,b1)]
    expected = [golden(row,h)+bias for row,bias in zip(w2,b2)]
    got = await run(d, mlp_program(x,w1,b1,w2,b2))
    assert got == expected
    d._log.info("A0 MLP PASS: logits=%s; dot operations executed through hardware pins, no CPU fallback", got)


@cocotb.test()
async def test_trained_iris_classifier(d):
    from iris_model import WEIGHTS, BIAS, HOLDOUT, classify_program
    await reset(d)
    correct = 0
    for x, y in HOLDOUT:
        reference = [golden(row,x)+bias for row,bias in zip(WEIGHTS,BIAS)]
        logits, prediction = await run(d, classify_program(x))
        assert logits == reference
        assert prediction == max(range(3), key=lambda i: reference[i])
        correct += prediction == y
    assert correct == 29
    d._log.info("A0 IRIS PASS: %d/%d held-out classifications; 90 hardware dot products; all logits equal independent golden", correct,len(HOLDOUT))
