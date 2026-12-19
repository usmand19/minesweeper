# Minesweeper: Turn-Based Action Economy

A desktop Minesweeper variant built with Python and `pygame-ce`. Moving,
scanning, and revealing cost actions; coins fund the economy; every generated
board is checked by an omniscient planner and a concrete winning route is
replayed through the real game rules before the board is accepted.

## Quick start

Requires Python 3.11+.

```powershell
py -m pip install -r requirements.txt
py main.py
```

The game opens a resizable 1280x1000 window. The menu selects a grid size
(10x10, 20x20, 40x40) and difficulty (Easy, Medium, Hard), then START.

Run the tests with:

```powershell
py -m pytest -q
```

## Controls

| Input | Effect |
|---|---|
| Left-click MOVE, then a highlighted tile, then the same tile | Confirm a MOVE (green = free revisit, amber = costs 1 action) |
| BOUNCE, Backspace, or B | Free return to the previous adjacent visited square, including a diagonal step |
| Left-click SCAN | Scan the surrounding 3x3; first scan of a square costs 1, repeats are free |
| Left-click REVEAL | Open the surrounding 3x3 and cascade through empty tiles; costs 1 |
| Right-click a covered neighbour | Flag or unflag it (free in v1) |
| Arrow keys | Free one-step move to an already-visited tile in a 4-direction |
| Smiley | Start a fresh board with the current settings |
| Gear / Escape | Return to the menu (asks before abandoning an in-progress game) |
| Enter (menu) | Start the game |

Left-clicking the board without MOVE armed does nothing. All tunable numbers
and colours live at the top of `config.py`.

## Rules summary

- The player starts in the centre with 3 actions. Moving to a new tile costs 1
  (and collects a coin on that tile, if any). Moving to an adjacent visited
  tile is free, including diagonally; free revisits ignore flags on the line.
  BOUNCE (button, Backspace, or B) returns to the previous adjacent visited
  square for free.
- MOVE checks a straight-line supercover from the player to the target. The
  first unflagged mine on the line explodes; a flagged tile on the line blocks
  the move without spending an action.
- Revealed blank (zero-adjacent-mine) squares not yet stepped on are light
  grey, distinct from the pale-green traversed squares.
- SCAN stores the exact surrounding mine count for the current square
  permanently; repeat scans of the same square are free.
- REVEAL costs 1, skips flags, and loses if the initial 3x3 contains an
  unflagged mine. Its cascade opens only empty (zero-adjacent-mine) tiles
  within Chebyshev radius 2/4/8 on the 10/20/40 grids. Every coin it opens is
  collected.
- Coins are one action each and are hidden until collected.
- The warning banner shows `-` until the current square is scanned, then the
  exact count; its border pulses while the player stands on a warning square.
- Every board has a small warning icon on revealed tiles adjacent to mines;
  no numbers are used on tiles.
- Win by flagging every mine with no wrong flags. Placing the final flag at 0
  actions wins; otherwise 0 actions is only a loss if no sequence of free
  moves and free flags/unflags can still win.
- On loss the classic display reveals all mines, keeps correct flags, marks
  wrong flags with a red X, and shows the exploded mine on red.

## Board generation and solvability

Mines are exactly 10% of the grid and never touch the starting 3x3. Every mine
has a safe neighbour, and the safe region is 4-connected. Coins are placed on
safe tiles and never on the start.

A board is accepted only when the perfect-information planner produces a
concrete route that is replayed through the real `Board` methods, ends in a
win, and leaves at least `SPARE_ACTIONS_PER_MINE[difficulty] * mine_count`
actions:

| Difficulty | Spare actions per mine | 10x10 | 20x20 | 40x40 |
|---|---:|---:|---:|---:|
| Easy | 3 | 30 | 120 | 480 |
| Medium | 2 | 20 | 80 | 320 |
| Hard | 1 | 10 | 40 | 160 |

The planner is omniscient: it knows the mine and coin layout. This is an
existence guarantee, not a logical no-guess guarantee; the disabled
"No-guess mode (coming soon)" toggle is future work.

## Coin calibration

Coin density is calibrated per `(difficulty, grid_size)` in 1-percentage-point
steps, starting from `CALIBRATION_START` (the original provisional seeds) in
`config.py`. At each candidate percentage the generator runs the planner, then
validates `CALIBRATION_VALIDATION_BOARDS` boards (100 for the handover run)
and requires every one to pass. At runtime `generate_board` still retries up to
50 layouts and raises coins in 1% steps if a particular seed needs it, but the
settled percentages are chosen so the first layout almost always passes.

Re-run calibration with:

```powershell
py scripts/calibrate.py 100
```

### Settled coin percentages

| Difficulty | 10x10 | 20x20 | 40x40 |
|---|---:|---:|---:|
| Easy | 80% | 78% | 74% |
| Medium | 66% | 63% | 67% |
| Hard | 57% | 62% | 67% |

Each entry passed all 100 calibration validation boards (fixed validation seed
range) at that percentage, using 1-percentage-point steps. A board is accepted
only if the planner finds a route, every step is legal in the real `Board`
rules, the route ends in a win, and at least the spare-action target remains.

> **Note on coin density.** Meeting the spare-action targets (especially Easy's
> 480 leftover actions on 40x40) with the fixed 1-action coin value and 3x3
> REVEAL requires a high coin density. The settled values are much higher than
> the initial seeds. The board-generation guarantee is never relaxed: every
> accepted board has a replayed winning route meeting the spare target.
> If lower coin density is desired, the documented fallbacks are to lower the
> spare-action targets, raise `COIN_VALUE`, or strengthen REVEAL coin harvest.

## Testing

```powershell
py -m pytest -q
```

The suite covers:

- headless board rules, movement supercover, diagonal free revisits, bounce
  history, scan, reveal cascade, flags, win/loss precedence, zero-action free
  reach, area parameterisation, and clipping (`tests/test_board.py`);
- mine layout constraints, geometry helpers, coin placement/count formula, and
  fresh playable board output (`tests/test_generator.py`);
- planner routes replayed through a fresh `Board`, spare-action targets,
  determinism, and generated-board geometry (`tests/test_planner_replay.py`);
- dummy-video UI smoke tests: menu, start for every grid/difficulty (with
  layout recomputation for 20x20 and 40x40), hover help, MOVE/BOUNCE/SCAN/
  REVEAL, flags, arrows, gear confirmation, smiley reset, blank-revealed
  colour, 10/20/40 rendering, screenshots, and minimum-window scaling
  (`tests/test_ui_smoke.py`).

Screenshots are saved to `tests/screenshots/` by the UI test.

A separate handover validation run generates 100 boards per combination at the
settled coin percentages, checks geometry, replays each planner route through
a fresh `Board`, and checks the spare-action target and determinism:

```powershell
py scripts/validate.py 100
```

Its outcome is recorded below.

**Handover validation result (100 boards per combination, seeds 50000–50099):**
all 900 boards passed mine/coin geometry checks, planner route replay through
a fresh `Board`, the spare-action target, and the determinism spot check. No
board required a coin-percentage increase (`escalated=0` for all 9
combinations).

### What was not tested

- Real desktop window appearance/performance and a browser/WASM build (web
  packaging with `pygbag` is deferred; the main loop is async and asset paths
  are relative to keep that path open).
- Human playability and difficulty feel.
- Pixel-perfect fidelity to a classic Windows Minesweeper screenshot (none was
  supplied; the written description and the five `assets/*.png` sprites are the
  visual source of truth).
- Logical no-guess solvability; only the omniscient planner is implemented.
- Sound, save/load, leaderboards, and localization are out of scope.

## Project structure

```text
config.py         all tunable constants and COLORS palette
board.py          pure game rules (no pygame)
generator.py      mine/coin generation, validation, calibration
planner.py        perfect-information route planner
ui/theme.py       palette conversion, bevels, 7-segment LEDs, sprites
ui/widgets.py     buttons, options, smiley, gear
ui/app.py         menu, game screen, input, rendering
main.py           async entry point
scripts/calibrate.py  parallel 100-board calibration
scripts/validate.py   parallel 100-board route-replay validation
tests/            pytest suite and screenshots
assets/           coin, flag, mine, player, warning (32x32 PNGs)
```
