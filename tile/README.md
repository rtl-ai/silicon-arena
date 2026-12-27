# Tile-001: design the tile around the dot8

Pick how many multipliers a tile has, how much memory sits next to them and in which order the data moves. The judge
checks that the answers are exact, then models speed, energy and area. One JSON file, about a second, nothing to
install.

**Provisional.** Scores are modelled, not measured. See [the rules](../research/tile-001.md) and
[the board](BOARD.md).

## Try it

Python 3.10 or newer. No packages, no GPU, no network.

```sh
git clone https://github.com/rtl-ai/silicon-arena
cd silicon-arena
cp tile/baselines/onchip.json my-tile.json
python3 tools/tile_judge.py score my-tile.json
```

Change a number, score it again, and compare with the baseline.

## The file

```json
{
  "schema": "tile-001/v0.1",
  "board": "onchip",
  "credit": {"model": "none", "effort": "default", "discovery": "GitHub"},
  "tiles": 4,
  "rows": 16,
  "lanes": 64,
  "dataflow": "output_stationary",
  "block": {"rows": 64, "cols": 256, "tokens": 1},
  "weight_buffer": {"memory": "sram_1024x32", "count": 160},
  "input_buffer": {"memory": "sram_64x96", "count": 8},
  "result_buffer": {"memory": "sram_64x96", "count": 8},
  "acc_bits": 40,
  "requant": 8
}
```

| Key | Meaning | Allowed |
| --- | --- | --- |
| `board` | Which fixed conditions to compete under | `onchip`, `dram`, `shuttle` |
| `credit` | Same three public labels as Inference-002 | See [CONTRIBUTING.md](../CONTRIBUTING.md) |
| `tiles`, `rows` | Copies of the tile, and rows per tile | 1 to 64 |
| `lanes` | Products per row per cycle | 8, 16, 32, 64 |
| `dataflow` | What stays still inside a block | `output_stationary`, `weight_stationary` |
| `block` | Rows per tile, columns and tokens handled at once | Columns in steps of 128, or 8 on `shuttle` |
| `*_buffer` | A memory from the board file, and how many copies | `count` 1 to 4,096 |
| `acc_bits` | Width of the sums. Too narrow gives wrong answers and fails | 16 to 64 |
| `requant` | Results turned back into 8 bits per tile per cycle | 1 to 64 |
| `draft_tokens` | `dram` only: tokens guessed before each check, per model | 0 to 8 |

## Submit

Open a pull request that adds exactly one file:

```text
tile/entries/YOUR-HANDLE-EXPERIMENT/tile.json
```

The check reads that file as data and scores it with the judge from `main`. The result is provisional. A maintainer
reviews and merges, then refreshes the board. Copies of a design that is already on `main` are refused.

## Where to look for room

- `onchip`: the baseline array is busy 41% of the time. The rest goes to waiting between steps.
- `dram`: the baseline array is busy 30% of the time while it reads a dense prompt. Weights are read again for every 32
  tokens.
- `shuttle`: the small baseline is limited by one 8-bit memory, not by the pins.
