# Guide for AI agents and contributors

## Start here

Tilt Games is one CircuitPython file, `code.py`, that runs five tilt-controlled games on an Adafruit Matrix Portal S3 and a 64x32 LED panel. All five are finished, and the owner has played them all on the real panel.

Read in this order:

1. This document, for goals, structure and traps.
2. The header of `code.py`, titled READ THIS FIRST, then the settings block.
3. The `play_*` function you need to change. Comments marked **WHY** explain each decision.
4. `simulate.py`, which runs the real `code.py` on a computer without the hardware.

| File | Purpose |
| --- | --- |
| `code.py` | The complete program, annotated. Copy it to the board as is. |
| `simulate.py` | Desktop test runner with fake hardware. It never goes on the board. |
| `docs/` | Parts list, wiring and README images |
| `.github/workflows/test.yml` | Runs the simulator on every push |

### What has and hasn't been checked

| Item | Status |
| --- | --- |
| All five games on the panel, with default settings | Confirmed by the owner |
| All five games, their endings, game switching and set level | Passed in simulation |
| Display calls and pin names | Checked against the CircuitPython 11.0.1 source |
| Tap to fire at `TAP_THRESHOLD = 24` | Confirmed by the owner |
| Frame rate on the board | Never measured |
| CircuitPython version on the owner's board | Not confirmed; `boot_out.txt` on the board shows it |

## Requirements and hardware

The owner's requests set these limits. Keep to them unless the owner changes them.

- Stay in native CircuitPython. The code uses only modules built into the firmware, so `/lib` stays empty.
- Power up in Marble Maze with a new random maze: start in one corner, hole in the opposite corner.
- On a win, show the marble dropping, a congratulation and the time, then start a new maze.
- Match tilt directions to the board's stock demo. Adafruit's Pixel Dust demo was used as that reference.
- UP selects the next game. DOWN restarts the current one.
- Ski must have boundaries, trees, a finish line and a report of how the player did.
- The space shooter must fire when the player taps the panel.

| Part | Detail |
| --- | --- |
| Board | Adafruit Matrix Portal S3: ESP32-S3, 8 MB flash, 2 MB PSRAM |
| Panel | P2.5 HUB75, 64x32 pixels, plugged straight into the board |
| Accelerometer | LIS3DH on the board, I2C address `0x19` |
| Buttons | `BUTTON_UP` and `BUTTON_DOWN`, active low |
| Sound | None. The board has no speaker or analog audio output |
| Firmware | CircuitPython 8.2 or newer |

### Install

1. Connect the board by USB and find the `CIRCUITPY` drive.
2. Copy `code.py` to its top level. The board restarts and runs it.
3. To see errors, connect Thonny using "CircuitPython (generic)" and press Ctrl+D in the Shell. A good start prints `Tilt Games ready: 12x6 maze`.

Running `code.py` on a PC fails with `No module named 'board'`. That is expected; use `simulate.py` there.

If `CIRCUITPY` reports no free space, back it up and run `import storage; storage.erase_filesystem()` in the Shell. The connection drops as the board restarts, which is normal.

## How the code is organized

Shared services come first, then one section per game, then a short main loop that runs whichever game is selected.

| Section of `code.py` | What it provides |
| --- | --- |
| settings | Every value the owner may tune, grouped by game |
| display | Panel setup and the Marble Maze graphics |
| accelerometer | `read_tilt()`, `tapped()`, `set_level()` |
| buttons | `poll_buttons()` |
| text | `show_text()`, `show_result()`, `format_time()` |
| maze, breakout, snake, ski, starfire | One `play_*` function each, plus its helpers |
| main | The `GAMES` list and the loop |

### The game contract

Every game follows the same five rules:

1. Build the scene, then set `display.root_group`.
2. Call `poll_buttons()` on every pass, and return `NEXT_GAME` or `RESTART` when it reports one.
3. Move things by `dt`, the seconds since the last pass, clamped to 0.05.
4. Call `display.refresh()` after changing anything, because automatic refresh is off.
5. End with `return show_result(title, detail)`.

### Design decisions that affect everything

| Decision | Why |
| --- | --- |
| One file, no libraries | Installing is one copy, with no library versions to match to the firmware |
| Game state in local variables | Leaving or restarting a game clears it completely |
| Accelerometer read through raw registers | Avoids the only library the project would need |
| Pixels double as the collision map in Maze and Ski | What the player sees is exactly what they hit |
| Dark backgrounds | White panels draw a lot of current and wash out sprites |
| UP acts on release | Holding it for one second can then mean "set level" |

## The five games

UP cycles through them in this order.

| Game | Play | Ends with | Key decision |
| --- | --- | --- | --- |
| Marble Maze | Roll the marble to the hole | CONGRATS! and time | Each axis collides separately, so the marble slides along walls instead of sticking on corners |
| Breakout | Tilt moves the paddle; 3 balls, 32 bricks | CLEARED! or GAME OVER | Where the ball meets the paddle sets its angle, which gives the player aim |
| Snake | Tilt past about 9 degrees to turn | GAME OVER and score | Edges wrap, because walls end games too fast on a 32x16 grid |
| Ski | Steer, lean downhill for speed | Medal and time, or CRASH! / OFF TRACK and percent | Every course has a hidden tree-free lane, so it can always be finished |
| Starfire | Tilt to fly, tap to fire; 3 ships | GAME OVER and score | The accelerometer chip detects taps itself, so none are missed between frames |

### Details worth knowing

- **Maze timer:** it starts when the marble first moves, not when the maze appears.
- **Ski medals:** they depend on average speed, so they stay fair if the course length changes. A level panel earns bronze on purpose.
- **Ski scrolling:** the canvas is a 32-row ring buffer shown twice. Moving down one pixel draws only one new row.
- **Starfire waves:** they never end. Difficulty stops rising at wave 10, and every fourth wave is a boss.
- **Starfire taps:** only knocks straight into the panel count, and slow tilting is filtered out. The board can't tell where the panel was tapped.
- **Names and artwork:** Starfire is an original game in the style the owner asked for. It uses no names or sprites from Galaxiga or Galaga.

### Prior art

[Maz-trix](https://github.com/Marius-450/Maz-trix) is a similar maze game for the older Matrix Portal M4, under the MIT license. It was reviewed but no code was copied. This project is licensed under GPL-3.0.

## Making changes

Most requests need either a settings change or one new `play_*` function.

### Add a game

1. Copy this skeleton above the main section and fill it in.
2. Add one line to `GAMES`. Names can be up to 10 characters.
3. Put its tunable values in the settings block, under their own heading.
4. Run `simulate.py`. It picks up new entries in `GAMES` by itself.
5. Update the documentation in the same commit: the header of `code.py`, the game list and screenshot in `README.md`, and the games table in this file. The owner wants this repository kept current as games are added.

```python
my_group = displayio.Group()
my_group.append(displayio.TileGrid(canvas, pixel_shader=canvas_palette))


def play_mygame():
    canvas.fill(0)
    display.root_group = my_group
    score = 0
    last_ns = time.monotonic_ns()
    while True:
        action = poll_buttons()
        if action in (NEXT_GAME, RESTART):
            return action
        now = time.monotonic_ns()
        dt = min((now - last_ns) / 1000000000, 0.05)
        last_ns = now

        tilt_x, tilt_y = read_tilt()  # in g; right and down are positive
        # Update the game and draw on canvas here. When it ends:
        #     return show_result("GAME OVER", "SCORE %d" % score)

        display.refresh()
        time.sleep(0.005)
```

### Tune the feel

| Complaint | Change |
| --- | --- |
| Controls run backwards | `X_SIGN`, `Y_SIGN` or `SWAP_XY` |
| Red and blue are swapped | `SWAP_RED_BLUE` |
| Marble too slow or too slippery | Raise `ACCEL`, or raise `FRICTION` |
| Mazes too easy | `CELL` = 4 or 3 |
| Taps are missed | Lower `TAP_THRESHOLD` toward 14 |
| Tilting or bumps fire missiles | Raise `TAP_THRESHOLD` toward 40 |
| Skier feels sluggish | Raise `SKI_TURN` |

### Traps

- Nothing appears until `display.refresh()` runs.
- Color channels below `0x10` stay dark at 4-bit depth.
- To add a canvas color, extend the palette, both sizes of 11 and the color name list together.
- In Ski, green and orange pixels count as trees, and blue and red as out of bounds. Don't use them for scenery.
- Ski's scrolling and collisions both assume the 32-row canvas. A taller panel needs changes there, plus `MTX_ADDRE` for 64 rows.
- The built-in font fits 10 characters on a line.
- Use `time.monotonic_ns()`. The plain `time.monotonic()` loses precision after the board has run for hours.
- `displayio.release_displays()` is deprecated in CircuitPython 11. The replacement is in a comment beside it.
- The level set with UP is not saved and returns to flat at power-up. Buttons are ignored during the short title screens.
- The owner may have edited the settings on the board. Ask before replacing the file, or list what to carry over.

## Testing and open items

Run the simulator after every change. It needs Python 3, plus Pillow for screenshots.

```
python3 simulate.py
python3 simulate.py --shots out --seed 7
```

It starts the real `code.py`, switches to each game, sets the level, restarts and plays with random tilts and taps. It catches crashes, out-of-range pixels, bad color numbers and broken buttons. It can't judge real speed, brightness, tilt feel or tap strength, so those need the owner and the panel.

Earlier tests used bots that play properly. They solved 240 of 240 random mazes at default and harder sizes, and finished 59 of 59 ski runs. `simulate.py` does not include those bots.

### Open items

- [ ] Measure the frame rate, starting with Starfire; it redraws everything each frame, so it is the heaviest game
- [ ] Confirm the CircuitPython version on the board

### Future enhancement: sound

The owner wants audio output as a future enhancement. It hasn't been started, and the owner hasn't chosen between the options below. Any version should have a setting to turn sound off, and the games must still run with no sound hardware attached.

The wiring below has not been tested.

| Option | Wiring | Gives |
| --- | --- | --- |
| Passive piezo buzzer | A3 and GND | Beeps and simple tunes through `pwmio` |
| MAX98357A amplifier and speaker | A2 (BCLK), A3 (LRC), A4 (DIN), 3V, GND | Rolling noise and effects through `audiobusio` |

A bare speaker must not be connected straight to a pin, because it draws more current than the pin can supply.
