# Tile-001: one accelerator tile, described by one file

**Status: provisional (v0.1).** Every score is modelled. Nothing is synthesized, routed or measured, and the
cycle model has not been checked against RTL. No rank is official until that check is done.

The dot8 track asks for a smaller circuit. This track asks for a better machine around it: how many
multipliers, how much memory next to them, and in which order the data moves. The goal is a tile that is worth
building. Current scores: [tile/BOARD.md](../tile/BOARD.md). How to enter: [tile/README.md](../tile/README.md).

## Boards

A board is a named set of fixed conditions in `tile/boards/`. Every entry on a board gets the same clock, the same
channel, the same list of memories and ports, and the same work. Scores from different boards are never compared.

| Board | Where the weights live | Work | Numbers come from |
| --- | --- | --- | --- |
| `onchip` | All on the chip | A ternary recurrent model with 9.6M weights, one user | Public 45 nm figures |
| `dram` | One LPDDR5X-9600 x32 channel, 26.88 bytes per cycle | Dense 8B in 4 bits, ternary 8B, mixture of experts 20B | Public 45 nm figures |
| `shuttle` | Streamed through the pins, one byte in and one byte out per cycle | 16x8 weights that fit, and a 260K-parameter model that does not | SKY130 cells and macros |

- **onchip** is the first board to look at. With no memory channel in the way, the array, the buffers and the order
  of work decide the score.
- **dram** shows the other limit. Generating text reads almost every weight once per token, so the channel sets the
  speed. Reading a prompt reuses the weights, so the array sets it. The two phases are scored separately.
- **shuttle** is small enough to build. It is also where the model will be checked against RTL first.

Every constant sits in the board file with its source or the word "assumption". Changing one needs a new board
version, and all entries are scored again.

## What is scored

Exact answers are a pass condition, not a score. After that, these are reported side by side and never blended:

- **Time from prompt to answer** for one user: time to the first token, and time to the full answer.
- **Generated tokens per second**, where the board has a channel limit.
- **Energy per answer.** Unknown on `shuttle`: no public SKY130 numbers cover it, so the field is empty.
- **Total area**, memories included.

A design is on the front if no other design is at least as good on every ranked column and better on one.

## The machine

An entry fills in this machine. It cannot change how the machine works.

- **Array.** `tiles` tiles, each with `rows` rows of `lanes` lanes. Lanes come in groups of eight because each group is
  one exact dot8, the circuit from Inference-002. 4-bit and ternary weights are widened before they reach it.
- **Work split.** `Y = W x X`. The rows of `W` are split over the tiles. Inputs are broadcast to all tiles, which run in
  lockstep.
- **Blocks.** Work is cut into blocks of `block.rows` per tile, `block.cols` and `block.tokens`. The loop order is token
  batches, then rows, then columns.
- **Order inside a block.** `output_stationary` keeps a sum in the row until its columns are done, and reads weights
  every cycle. `weight_stationary` keeps a patch of weights in registers for all tokens, and updates the result
  buffer every cycle.
- **Buffers.** Weights, inputs and results each have a buffer made of `count` copies of one listed memory. Capacity
  sets how many blocks can be waiting (at most eight). Width sets how fast the array can be fed.
- **Results.** `acc_bits` is the width of the sums. `requant` lanes per tile turn sums back into 8 bits, one value per
  lane per cycle.
- **Drafts.** On `dram`, `draft_tokens` sets how many tokens a small model guesses before the large model checks them.

### Cycle rules

1. The channel serves requests in the order they are made. A load is requested when its buffer space is free. A
   result is requested when it is complete, and goes first on a tie. A load pays a fixed latency.
2. A block runs when its data has arrived, the array is free and a result slot is free.
3. A block takes as long as the slowest of the lanes, the weight reads, the input reads and the result updates,
   plus a fixed overhead. A single-port memory also stops the array while it is filled or drained.
4. On `dram` and `shuttle` every matrix multiply reads its inputs over the channel and writes its results back. On
   `onchip` nothing leaves: the weight buffer holds the whole model, and the input buffer holds all live state.
5. Each matrix multiply starts from an empty machine.

The judge checks after every multiply that it was not faster than its channel or its array allows.

### Weight formats

| Name | Weight | On the channel | In the buffer |
| --- | --- | --- | --- |
| `int8` | -128 to 127 | 8 bits | 8 bits |
| `q4g32` | -8 to 7, one 16-bit scale per 32 | 4.5 bits | 4.5 bits |
| `mx4g32` | -12 to 12 in 4-bit codes, one 8-bit scale per 32 | 4.25 bits | 4.25 bits |
| `t5g128` | -1, 0, 1, one 16-bit scale per 128 | 1.75 bits | 2.125 bits |

Scales are exact integers here, up to 65,535. Real checkpoints use floating-point scales. The integer contract keeps
"the right answer" unambiguous, and it moves the same number of bytes.

### Exact answers

The judge runs the entry's own block sizes on real integers, with sums that wrap at `acc_bits`, and compares every
result with the plain definition. It then repeats this with the largest positive and negative values on the longest
row of the board. A sum that is one bit too narrow fails. The smallest widths that pass are 34 bits on `onchip`, 41
on `dram` and 23 on `shuttle`.

### Language model work

Only matrix shapes are used. No model is downloaded or run, and no accuracy is claimed.

- One user, one request: 1,024 prompt tokens and 256 generated on `dram`, 128 and 64 on `onchip`.
- The attention cache is read as 8-bit values at its average length.
- **Drafts.** A 1B-shaped model guesses `k` tokens and the large model checks them in one pass. Each guess is accepted
  with probability 0.6, so a round yields `1 + 0.6 + ... + 0.6^k` tokens
  ([equation 1](https://arxiv.org/abs/2211.17192)). The 0.6 is an assumption inside the published range.
- **Experts.** Each token calls 4 of 32 experts from a fixed, even routing list. Checking several tokens at once calls
  more experts, so more weights are read. Savings from drafts and experts therefore do not multiply. Real
  neighbouring tokens may share experts more often than this list does.

### Area and energy

Area adds up dot8s, adders, registers, scale multipliers, requantization, memories and a fixed control block per
tile. Energy adds up arithmetic, memory bits and channel bits. Both leave out the parts listed below.

## What the model leaves out

- Routing, clock tree, leakage, idle power, the DRAM controller and its PHY. Because leakage is missing, a slow
  design looks better on energy than it should.
- Wires that broadcast inputs to many tiles, and whether a large array can run at 1 GHz.
- Softmax, normalization and activation functions on `dram` and `shuttle`. On `onchip` they are charged as one more
  pass through the requantization lanes.
- How buffers are banked. Any word layout is assumed to be possible within the total width.

These gaps are the same for everyone, but they do not affect every design equally.

## How it will be checked against RTL

1. Write the `shuttle` baseline in RTL with counters for busy cycles and for each reason to wait.
2. Run the board's work in simulation. Every cycle count must equal the model exactly, and the wait reasons must add
   up to the total.
3. Repeat with other block sizes, both dataflows and at least one outside entry.
4. Synthesize the baseline and publish modelled area next to synthesized area.
5. Only then drop "provisional" from the `shuttle` board. `onchip` and `dram` follow with their own check.

If the RTL disagrees, the model changes, the board version goes up and every entry is scored again. Later, designs
on the front will be asked for RTL. The first version asks for one file only.

What has been checked so far: a second cycle model, written separately and stepping one clock at a time, gives the
same count on 400 random machines. A few cases are also worked out by hand in `tests/test_tile_judge.py`.

## Attacks tried on this judge

| Attack | Result |
| --- | --- |
| Keep one batch of inputs and receive the next one with no extra space | **Worked.** Fixed, and now a test |
| Sums one bit too narrow, hoping random data does not overflow | Rejected by the worst-case rows |
| Many small memories for capacity but not enough width | Slower, as it should be |
| Single-port memories filled while they are read | The array waits |
| Remove a memory or a requantization lane and look for a speed-up | None in 11,717 `onchip` pairs. 17 small cases, up to 0.5%, in 1,434 pairs on the other boards, from a different channel order |
| 37,101 `onchip`, 853 `dram` and 3,826 `shuttle` designs from a search | None beat its channel or its array |
| Drafts on the expert model to stack two savings | Slower than no drafts |
| Duplicate keys, floats, `NaN`, booleans, huge integers, deep nesting, wrong names | Rejected |
| One broken file among the merged entries | Listed as not scored; the board still builds |
| Pull request that also edits the judge, uses a link or copies a merged design | Rejected |
| Nearly identical designs to crowd the front | **Open.** Exact copies are rejected; small variations are not |
| A huge slow array for a better energy score | **Open.** Leakage is not modelled |

## Not in v0.1

- **A SKY130 board with weights in ROM.** This is the likely shape of a first small chip that holds its whole model. It
  needs a trained model and a second source for ROM density first.
- **A fixed ternary matrix with the fewest adders.** It fits the arena, but as a circuit challenge next to dot8: one
  file, an exact proof and one number to beat. It has no memory or schedule to choose, so it is not a tile task. Its
  result could later replace the `onchip` weight memory for models that never change.
- **Several channels, several chips and batches of users.**
