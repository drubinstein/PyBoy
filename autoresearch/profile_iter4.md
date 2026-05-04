# Iter 4 Profiling Report (C03)

**Date:** 2026-05-04
**Method:** Apple Instruments `xctrace record --template "CPU Profiler"` at 1 kHz sampling
**Why not cProfile:** cProfile is BLIND to the PyBoy hot path. Cython `cdef nogil` functions don't go through the Python frame machinery, so a 600-tick run reports `2 function calls in 0.000 seconds`. This explains why iter 1-3 were guessing — they had no profile data.
**Build trick:** Set `GITHUB_ACTIONS=1` during build to skip the `-s` (strip) linker flag in `setup.py:69`, so symbols survive for xctrace to read.
**Sample volume:** 24,340 samples over 11 s of a 20-round multi-ROM workload. 1,420 (5.8%) lie inside `PyBoy.tick()`. Analysis below filters to backtraces containing `__pyx_f_5pyboy_5pyboy_5PyBoy_tick`.

## Module-leaf-time breakdown (% of tick chain)

| Module | % leaf time |
|---|---|
| opcodes.so | 33.6 |
| mb.so | 27.0 |
| lcd.so | 17.9 |
| sound.so | 8.7 |
| cpu.so | 5.0 |
| timer.so | 2.0 |
| serial.so | 0.85 |
| libpython+pthread (mostly take_gil / PyGILState_Ensure) | 2.96 |

## Top leaf-time hot functions

| Rank | Function | % leaf | Notes |
|---|---|---|---|
| 1 | `Motherboard.getitem` (mb.pyx) | 13.4 | Memory-bus address decode is a long if/elif on the page |
| 2 | `LCD.tick` (lcd.pyx) | 11.8 | Higher than the entire CPU subsystem |
| 3 | `opcodes.execute_opcode` dispatch | 10.9 | 512-way if/elif at opcodes.py:5591 |
| 4 | `Motherboard.getitem_io_ports` | 4.5 | I/O port fast-path |
| 5 | `Motherboard.setitem` | 4.2 | |
| 6 | `Sound.tick` | 3.5 | |
| 7 | `CPU.fetch_and_execute` | 3.2 | Small leaf; second-highest INCLUSIVE (64% of stacks) |
| 8 | `Motherboard.tick` | 2.7 | Highest INCLUSIVE: 93.1% of tick stacks |
| 9 | `ToneChannel.tick` | 2.5 | |
| 10 | `Motherboard.setitem_io_ports` | 2.2 | |

Hot opcodes (called from inside `execute_opcode`): `LD_FA` (0xFA, LD A,(a16)), `LDH_F0` (0xF0), `LDH_E0` (0xE0), `CP_FE` (0xFE), `SUB_D6` (0xD6), `INC_24`, `JR_38`/`JR_30`/`JR_20`. The LDH and LD-from-absolute opcodes are hot because they exercise the memory bus path on every execution.

## Per-ROM (600 ticks)

| ROM | wall-time | fps |
|---|---|---|
| default_rom | 85.30 ms | 7,034 |
| cpu_instrs | 122.85 ms (slowest) | 4,884 |
| dmg_acid2 | 43.47 ms (fastest) | 13,804 |

cpu_instrs amplifies the opcode dispatch share (it exercises every opcode); dmg_acid2 amplifies LCD.tick (it sits in halt loops with PPU still ticking). All three share the same dominant 5 functions.

## Interpretation

Time in `PyBoy.tick()` distributes:
- ~60% Motherboard orchestration + memory bus (`mb.so` getitem/setitem are reached from inside almost every opcode handler via `cpu.fetch_and_execute → execute_opcode → LD/CP/JR`).
- ~30% PPU + sound + timer + CPU dispatch.

The dominant bottlenecks per leaf time are:
1. The 512-way if/elif in `opcodes.execute_opcode` (`opcodes.py:5591`).
2. `Motherboard.getitem`/`setitem` long if/elif chain over the GB memory map, called on every memory-touching opcode.
3. `LCD.tick` scanline dispatch.

Three prior iterations targeted compile flags / attribute caching / invariant hoisting — none of which touch any of these hot paths. With this profile, future iterations can be data-driven.

## Candidate hypotheses for iter 5+

| ID | Description | Expected payoff |
|---|---|---|
| **MB01** | Replace `Motherboard.getitem`/`setitem` if/elif chain with a 16-entry page-dispatch table indexed by `(i >> 12)`. #1 leaf func at 13.4%; surgical, well-scoped. | high |
| **O01b** | Replace 512-way if/elif in `opcodes.execute_opcode` with C function-pointer table (or computed-goto). Touches `opcodes_gen.py` + `opcodes.py`. 10.9% leaf, 49% inclusive. | high |
| **MB02** | Inline `getitem_io_ports`/`setitem_io_ports` (4.5%+2.2% leaf) into `LDH_E0`/`LDH_F0` opcode handlers, eliminating a function-call boundary on the most-common I/O ops. | medium |
| **L01b** | Refactor `LCD.tick` (lcd.pyx) at 11.8% leaf — this is heavier than the entire CPU subsystem. Sub-target: `Renderer.scanline_sprites` (1.5% leaf alone). Not a re-do of invalidated L01 (per-pixel hoisting); this is structural. | medium-high |
| **S01b** | Vectorize per-channel `Sound.tick`/`ToneChannel.tick`/`NoiseChannel.tick`/`WaveChannel.tick` — combined ~9% leaf. Single arithmetic update per call rather than iterating cycles. | medium |
| **C02b** | Move 0xCB-prefix branch out of `CPU.fetch_and_execute`'s hot path — let dispatch indices 0x100-0x1FF directly handle CB-prefixed opcodes. | low-medium |
| **G01** | GIL acquire/release shows up as 4.5% inside the tick chain (PyGILState_Ensure 2.25% + take_gil 1.69% + pthread_mutex_lock 0.6%). The `with cython.nogil:` block in `pyboy.py:613` re-acquires the GIL periodically for breakpoint handling — investigate a no-breakpoints fast-path that stays nogil end-to-end. | medium |

## Tooling lesson (durable)

cProfile is the wrong tool for PyBoy. Future profile iterations should use **xctrace** (proven; this run) or build temporary line-level instrumentation. Update `program.md` `Success heuristics` to reflect this so iter 5+ doesn't repeat C03 with cProfile.
