# Matrix Portal Tilt Games

[![Simulator test](https://github.com/Unixgod2000/matrixportal-tilt-games/actions/workflows/test.yml/badge.svg)](https://github.com/Unixgod2000/matrixportal-tilt-games/actions/workflows/test.yml)

Five arcade games you play by tilting a 64x32 LED panel. They run on an Adafruit Matrix Portal S3 as a single CircuitPython file, with no libraries to install.

| | |
| --- | --- |
| ![Marble Maze](docs/images/maze.png) | **Marble Maze**: roll the marble from the top-left corner into the hole. Every maze is random, and your time is shown at the end. |
| ![Breakout](docs/images/breakout.png) | **Breakout**: tilt to slide the paddle. Three balls, 32 bricks, and the ball speeds up as you go. |
| ![Snake](docs/images/snake.png) | **Snake**: tilt the way you want to turn. The edges wrap around. |
| ![Ski](docs/images/ski.png) | **Ski**: dodge the trees and stay on the course. Lean downhill for speed and a better medal. |
| ![Starfire](docs/images/starfire.png) | **Starfire**: a space shooter. Tilt to fly and **tap the panel to fire**. Every fourth wave is a boss. |

*Images are from the simulator. All five games have been played on a real panel.*

## Install

1. Assemble the board and panel: [docs/wiring.md](docs/wiring.md). The parts list and a 3D printed case are in [docs/hardware.md](docs/hardware.md).
2. Install [CircuitPython for the Matrix Portal S3](https://circuitpython.org/board/adafruit_matrixportal_s3/), version 8.2 or newer, if a `CIRCUITPY` drive doesn't appear when you connect the board.
3. Back up any `code.py` already on the `CIRCUITPY` drive.
4. Copy this repository's `code.py` to the top level of the drive. Marble Maze starts by itself.

## Controls

| Control | Action |
| --- | --- |
| Tilt | Move |
| Tap the panel | Fire (Starfire) |
| UP, short press | Next game |
| UP, hold 1 second | Set the current angle as level, so you don't have to play flat |
| DOWN | Restart, or get a new maze |

## Adjust it

Settings are at the top of `code.py`. These are the ones you are most likely to need:

| If | Change |
| --- | --- |
| Tilt works backwards | `X_SIGN`, `Y_SIGN` or `SWAP_XY` |
| Red and blue are swapped | `SWAP_RED_BLUE = True` |
| Taps are missed | Lower `TAP_THRESHOLD` |
| Tilting or bumps fire missiles | Raise `TAP_THRESHOLD` |
| You'd rather not tap | `AUTO_FIRE = True` |
| Mazes are too easy | `CELL = 4` or `3` |

## Troubleshooting

- **`No module named 'board'`**: the file is running on your computer. It has to be on the `CIRCUITPY` drive.
- **`CIRCUITPY` says it is full**: copy off anything you need, then run `import storage; storage.erase_filesystem()` in the board's serial console. This erases the drive and restarts the board, so the connection drops.
- **To see error messages**: open the board's serial console, for example with Thonny set to "CircuitPython (generic)".

## Develop

`simulate.py` plays the real `code.py` on a computer with fake hardware. It needs Python 3, plus Pillow if you want screenshots.

```
python3 simulate.py
python3 simulate.py --shots out
```

GitHub runs it on every push. [AGENTS.md](AGENTS.md) explains the design, the rules each game follows and how to add one. It is written for AI coding agents, and works just as well for people.

## Future enhancements

- **Sound effects:** the board has no speaker, so this needs a small add-on, either a piezo buzzer or an I2S amplifier and speaker. Ideas include wall knocks and rolling noise for the marble, missile and explosion sounds, and win tunes, with a setting to turn sound off. See [the wiring options](docs/wiring.md#ideas-for-adding-sound).
- **More games:** new ones will be added here over time.

## Credits and license

Copyright (C) 2026 Unixgod2000. Licensed under the [GNU General Public License v3.0](LICENSE).

[Maz-trix](https://github.com/Marius-450/Maz-trix) by Marius_450 is an earlier tilt maze for the Matrix Portal M4. No code was copied from it. The code was written with the help of Claude, an AI model.
