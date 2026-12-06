"""A0 ABI v1. No CPU fallback: every dot goes through the supplied transport.

Pure Python, also usable by MicroPython on the Tiny Tapeout demo board.
A program yields (command, byte), and receives the sampled output byte.
"""
NOP, LOAD_A, LOAD_B, MAC, READ, CLEAR, STATUS = range(7)
MAX_K = 4096


def _int8(v):
    if type(v) is not int or not -128 <= v <= 127:
        raise ValueError("expected signed INT8")
    return v & 255


def dot_program(a, b):
    if not 0 < len(a) == len(b) <= MAX_K:
        raise ValueError("equal vector lengths, 1..4096 required")
    aa = [_int8(x) for x in a]
    bb = [_int8(x) for x in b]
    yield CLEAR, 0
    if (yield STATUS, 0) != 1:
        raise RuntimeError("A0 ABI/status mismatch after clear")
    for start in range(0, len(aa), 8):
        for v in aa[start:start+8] + [0]*max(0, start+8-len(aa)):
            yield LOAD_A, v
        for v in bb[start:start+8] + [0]*max(0, start+8-len(bb)):
            yield LOAD_B, v
        if (yield STATUS, 0) != 65:
            raise RuntimeError("A0 operands not ready")
        yield MAC, 0
        if (yield STATUS, 0) != 1:
            raise RuntimeError("A0 MAC failed")
    value = 0
    for i in range(4):
        byte = yield READ, i
        if type(byte) is not int or not 0 <= byte <= 255:
            raise RuntimeError("invalid transport byte")
        value |= byte << (8*i)
    return value - (1 << 32) if value & (1 << 31) else value


def gemv_program(weights, x):
    outputs = []
    for row in weights:
        outputs.append((yield from dot_program(x, row)))
    return outputs


def mlp_program(x, w1, b1, w2, b2, shift=3):
    if len(w1) != len(b1) or len(w2) != len(b2) or not 0 <= shift <= 31:
        raise ValueError("invalid model dimensions or shift")
    first = yield from gemv_program(w1, x)
    # Explicit host-side bias, arithmetic right shift, ReLU and saturation.
    hidden = [min(127, max(0, (v+b) >> shift)) for v,b in zip(first,b1)]
    second = yield from gemv_program(w2, hidden)
    return [v+b for v,b in zip(second,b2)]


def run(program, exchange):
    """Execute on a real or simulated byte transport, never evaluate products here."""
    reply = None
    while True:
        try:
            op, data = program.send(reply)
        except StopIteration as done:
            return done.args[0]
        reply = exchange(op, data)


def demo_model():
    # Small synthetic quantized MLP, not a trained model or accuracy benchmark.
    x = [7,-3,12,1,-5,6,-8,9,2,4,-6,3,1]
    w1 = [[((i*7+j*3+2)%15)-7 for j in range(13)] for i in range(5)]
    w2 = [[((i*5+j*2+1)%11)-5 for j in range(5)] for i in range(3)]
    return x,w1,[1,-2,3,4,-5],w2,[3,-1,2]
