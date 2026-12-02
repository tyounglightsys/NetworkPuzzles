# Performance Review: CPU and Memory

Review of processing inefficiencies in NetworkPuzzles, ranked by impact.

## Measurements

- Loading all 102 puzzles (`puzzle.readPuzzle()`): **~0.3 s, ~18 MB** (tracemalloc).
- CLI profile of the largest solution (`tests/solutions/Level3_GrandCentralStation`):
  - `copy.deepcopy` was the top cost (~230k calls).
  - **~10,600 LogRecords** were created even though nothing was printed.

To reproduce:

```shell
uv run python -m cProfile -s tottime -m network_puzzles < tests/solutions/Level3_GrandCentralStation
```

The main cost is a timer that keeps working while the app is idle. Everything else only
matters while packets are moving or a command runs. Memory use is modest.

## Findings

### 1. The packet timer does full work while idle (CPU and battery, worst on Android)

- `Clock.schedule_interval(self._update_packets, ...)` in
  `src/network_puzzles/gui/__init__.py` (in `__init__`) runs **50 times a second on desktop
  and 25 on mobile**, whether or not anything is happening.
- Every tick calls `check_puzzle()` and `update_help()`. Between them they:
  - loop over every test,
  - remove and re-add the `HelpHighlight` widgets,
  - rebuild the tooltip text for every device.
- Changing widgets makes Kivy redo layout and redraw.

**Fix:**
- `GUI.redraw()` already calls both after each command, so in the timer they only need to
  run when packets were moving. For example, keep a `had_packets` flag and run them on the
  tick when the last packet finishes.
- Better still, start the interval when packets appear and cancel it when none are left.

### 2. Debug logging is never filtered (bug)

- Kivy attaches its handler to the root logger before
  `src/network_puzzles/__init__.py` calls `logging.basicConfig(level=...)`. Because a handler
  is already there, `basicConfig` does nothing.
- The root logger's effective level is `0` (NOTSET). So every `logging.debug(f"...")` builds
  its string and creates a LogRecord, even when nothing is printed.
- Most of these come from per-packet debug lines in `Puzzle.process_packets`.
- The `--verbose` and `--debug` flags don't really control anything either.

**Fix:**
- Add `logging.getLogger().setLevel(log_level)` after `basicConfig`.
- Use %-style arguments (`logging.debug("x=%s", x)`) instead of f-strings, which skips
  building the string for messages that are filtered out. Ruff rule `G004` finds the f-string
  ones.

### 3. `globalArpLookup` rebuilds the whole MAC table on every lookup

- `globalArpLookup()` in `src/network_puzzles/device.py` calls `buildGlobalMACList()` every
  time. That wraps every device in a `Device` object and parses its IPs.
- `devicename_from_mac()` does the same.
- The docstring of `buildGlobalMACList` already says it should only run when a puzzle loads,
  or when IPs or NICs change.

**Fix:** Keep a dirty flag. Set it on puzzle load and on IP or NIC changes, and rebuild the
table only when the flag is set.

### 4. Each tick, each packet redoes the same lookups

- `Packet.get_current_link()` does a linear search by name and builds a new `Link`. The
  endpoint lookups then rebuild `Nic` and `Device` objects.
- `Packet.apply_possible_damage()` wraps **every device** in a `Device` object, for every
  packet, every tick, just to find trees, microwaves and fluorescent lights.
- In a packet storm (more than 30 packets) this adds up quickly.

**Fix:**
- Cache the list of damage-causing devices whenever the puzzle changes.
- Keep dicts from `hostname` and `uniqueidentifier` to items, rebuilt when devices or links
  are added or removed. Use them instead of `_item_by_attrib` searches in hot paths.

### 5. The whole puzzle is deep-copied on every command (memory and CPU)

- `Parser.parse()` in `src/network_puzzles/parser.py` deep-copies `session.puzzle.json` for
  every user command, including read-only ones like `show`, `help` and `ping`.
- The undo list (`session.undolist`) is never trimmed, so memory grows for the whole
  session.
- The largest puzzle file is ~148 KB of JSON, and each copy is larger in memory.

**Fix:**
- Only store an undo copy for commands that change the puzzle.
- Cap the history, e.g. `collections.deque(maxlen=50)`.

### 6. GUI packet drawing (minor)

`PacketManager.update_packets()` in `src/network_puzzles/gui/packets.py` has three small
inefficiencies:

- `get_first_link_index()` calls `children.index()` once per link, which is quadratic.
- `get_gui_packet()` and `get_widget_by_hostname()` search linearly.
- It removes and re-adds every packet widget on every tick.

It's fine for a few packets and noticeable in storms.

**Fix:** Keep packet widgets in a dict by `hash_id`, and only re-add a widget when its draw
index actually changes.

### 7. Window resizing redraws the whole puzzle on every resize event

`Window.bind(on_resize=self.draw_puzzle)` fires many times during a drag-resize.

**Fix:** Wrap it so it redraws once after the resizing stops:
`Clock.create_trigger(self.draw_puzzle, 0.1)`.

### 8. Startup (low priority)

- All 102 puzzle files are fully parsed and kept in memory (`session.puzzlelist`) just to
  show the list.
- It's fine on desktop.

**Fix (if Android startup feels slow):** Read only the list fields (name, level, sortorder,
title) at startup, and load a full puzzle file when it's chosen.

## Suggested order

1. **#2**: it's one line and makes the other timings honest.
2. **#1**: the biggest win for idle CPU and battery.
3. **#3** and **#5**.
4. Profile again with the CLI command above, and profile the GUI with a storm puzzle such as
   `Level0_NetworkLoop`.
5. **#4**, **#6**, **#7**, **#8** as needed.

## How to Run This Analysis

Run all commands from the repo root. Tools run with `uvx` or `uv run --with` are installed
temporarily, so `pyproject.toml` doesn't change. Use `uv add --dev <tool>` to keep one.

### 1. Find hot spots by searching the code

```shell
# Timers, deep copies, file loading, and repeated rebuilds
grep -rn "Clock\.\|deepcopy\|json\.load\|buildGlobalMACList" src/network_puzzles

# Logging that uses f-strings (Ruff rule G004)
uv run ruff check --select G004 src
```

### 2. Profile CPU in the CLI

cProfile is built in, so nothing needs installing:

```shell
uv run python -m cProfile -s tottime -m network_puzzles < tests/solutions/Level3_GrandCentralStation | head -40
```

- `-s tottime` sorts by time spent inside each function.
- `-s cumtime` includes the functions it calls, which shows which high-level step is slow.
- `ncalls` is often the most telling column. Very large counts (for example 230,000
  `deepcopy` calls) point to work repeated in a loop.

Graphical view of the same profile:

```shell
uv run python -m cProfile -o prof.out -m network_puzzles < tests/solutions/Level3_GrandCentralStation
uvx snakeviz prof.out      # opens an interactive chart in the browser
```

Easier-to-read call tree:

```shell
uv run --with pyinstrument pyinstrument -m network_puzzles < tests/solutions/Level3_GrandCentralStation
```

### 3. Profile the running GUI

cProfile doesn't suit an interactive app well. [py-spy](https://github.com/benfred/py-spy)
samples a running process without changing the code:

```shell
# Record while you use the app, then close it; opens as a flame graph
uvx py-spy record -o gui-profile.svg -- .venv/bin/python src/main.py

# Live "top"-style view of the running app
uvx py-spy top -- .venv/bin/python src/main.py
```

- **Idle cost:** load a puzzle and do nothing for 20 seconds. Anything that shows up besides
  Kivy's event loop is wasted work, such as `_update_packets` or `update_help`.
- **Packet storm cost:** load `Level0_NetworkLoop` and start a ping.
- On Linux, attaching to a process that's already running (`py-spy top --pid <PID>`) may need
  `sudo`. Starting the app through py-spy, as above, usually doesn't.

A simpler check is to watch the app's CPU percentage in `htop` (or Task Manager on Windows)
while it sits idle. It should be near 0%.

### 4. Measure memory

```shell
uv run python -c "
import time, tracemalloc
tracemalloc.start()
t = time.perf_counter()
from network_puzzles import puzzle
puzzle.readPuzzle()
cur, peak = tracemalloc.get_traced_memory()
print(f'{time.perf_counter()-t:.3f}s  current {cur/1e6:.1f} MB  peak {peak/1e6:.1f} MB')
"
```

To find where the memory goes, take a snapshot and print the top lines:

```python
snap = tracemalloc.take_snapshot()
for stat in snap.statistics("lineno")[:10]:
    print(stat)
```

To check undo-list growth, run a long command sequence and print the size of the history
(for example with `len(session.undolist)`, or `tracemalloc` before and after).

### 5. Check whether logging is actually filtered

```shell
uv run python -c "
import logging
from network_puzzles import session
print(logging.getLogger().getEffectiveLevel())"
```

The levels are 10 = DEBUG, 20 = INFO, 30 = WARNING and 50 = CRITICAL. A result of `0` means
nothing is filtered at the logger, which is the bug described in finding #2.

### Workflow tips

- Profile the same input before and after a change, and compare `tottime` and `ncalls` for
  the function you changed.
- Run each measurement 2–3 times. The first run includes import and disk-cache warm-up.
- Add `prof.out` and `*.svg` profile output to `.gitignore`, or write them outside the repo.
