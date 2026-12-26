# Tilt Games for Adafruit Matrix Portal S3 + 64x32 HUB75 panel
# Marble Maze, Breakout, Snake, Downhill Ski and Starfire (space shooter)
# CircuitPython 8.2 or newer. Core modules only: nothing to copy into /lib.
#
#   UP, short press   = next game
#   UP, hold 1 second = treat the current holding angle as "level"
#   DOWN              = restart (a new maze in Marble Maze)
#
# Marble Maze: roll the marble from the top-left into the hole at bottom-right.
# Breakout:    tilt left/right to move the paddle. Three balls.
# Snake:       tilt the way you want to turn. The edges wrap around.
# Ski:         tilt left/right to steer, downhill to speed up, uphill to brake.
#              Miss the trees, stay between the edges, reach the finish line.
# Starfire:    tilt left/right to fly, tap the panel to fire. Three ships.
#              Catch the pink capsules for double and triple missiles.
#
# Maze prior art: Maz-trix by Marius_450 (MIT), https://github.com/Marius-450/Maz-trix
# No code was copied from it. It targets the older M4 board and calls display
# APIs that newer CircuitPython removed.
#
# ---------------------------------------------------------------- READ THIS FIRST
# Notes for whoever changes this next, human or AI. Comments marked WHY explain
# a decision; keep them in step with the code when you change that decision.
#
# WHY one file: installing is "copy code.py to CIRCUITPY". The owner asked for
#   native CircuitPython, so there are no libraries to match to a firmware version.
#   The accelerometer and text code below exist only to keep it that way.
# WHY no classes: each game is one play_*() function holding its state in locals,
#   so leaving a game discards its state and a restart is just another call.
#
# THE GAME CONTRACT (see GAMES at the bottom):
#   1. play_x() builds its scene, then sets display.root_group.
#   2. Its loop calls poll_buttons() every pass and returns NEXT_GAME or RESTART.
#   3. It moves things by dt (seconds since the last pass), clamped to 0.05.
#   4. It calls display.refresh() itself, because auto_refresh is off.
#   5. It ends with "return show_result(title, detail)".
#
# UNITS: positions are pixels, x right and y down. Speeds are px/s. Tilt is in g:
#   0.17 g is about 10 degrees, 0.5 g is 30 degrees.
#
# TESTED: the owner has played all five games on the real panel with these default
#   settings. Each game also ran to its endings in a desktop simulator (simulate.py
#   is a cleaned-up version). Frame rate has not been measured.
#
# Copyright (C) 2026 Unixgod2000
# SPDX-License-Identifier: GPL-3.0-only

import math
import random
import struct
import time

import board
import digitalio
import displayio
import framebufferio
import rgbmatrix
import terminalio

# ------------------------------------------------------------------ settings
# WHY everything tunable is here: the owner adjusts feel by editing this block and
# has to carry changes over to each new version. Don't rename settings casually.
WIDTH, HEIGHT = 64, 32

# --- Marble Maze
# Maze pitch in pixels (corridor + 1 px wall).
# 5 = 12x6 cells (default), 4 = 15x7 (harder), 3 = 21x10 (hardest, 1 px marble)
CELL = 5

# Tilt axes. These defaults match Adafruit's Pixel Dust (sand) demo:
# +X accelerates right, +Y accelerates down. Flip a sign if an axis is reversed.
# WHY that demo: the owner named the board's stock demo as the tilt reference. Its
# source passes raw X and Y straight to the simulation, so no signs change here.
SWAP_XY = False
X_SIGN = 1
Y_SIGN = 1

# Marble feel. Top speed under a steady tilt is about ACCEL * g / FRICTION, so raise
# ACCEL for a livelier marble and FRICTION for one that is easier to stop.
ACCEL = 130.0       # px/s^2 at 1 g. Higher = livelier
FRICTION = 1.4      # 1/s. Higher = stops sooner
MAX_SPEED = 38.0    # px/s
BOUNCE = 0.25       # speed kept after hitting a wall

# --- Breakout
PADDLE_SPEED = 170.0  # px/s at 1 g of tilt
BALL_SPEED = 24.0     # px/s at the start; rises as bricks break
BALLS = 3

# --- Snake
SNAKE_STEP = 0.18       # seconds per move at the start
SNAKE_FASTEST = 0.08    # seconds per move at top speed
SNAKE_TILT = 0.15       # g of tilt needed to turn, about 9 degrees

# --- Downhill Ski
# WHY medals use average speed, not seconds: they stay fair if SKI_LENGTH changes.
# A level panel earns bronze on purpose, so players must lean in to do better.
SKI_LENGTH = 700        # course length in pixels
SKI_SPEED = 20.0        # px/s with the panel level
SKI_MIN, SKI_MAX = 10.0, 36.0
SKI_LEAN = 60.0         # px/s gained per g of downhill tilt
SKI_TURN = 140.0        # sideways px/s per g of tilt
SKI_GOLD = 27.0         # average px/s needed for gold...
SKI_SILVER = 21.0       # ...and silver. Any other finish is bronze

# --- Starfire
# WHY 24: about 0.38 g after filtering. It began as an estimate and the owner confirmed
# that it works on the panel. Other cases or mounts may need a different value;
# PRINT_TAPS shows what registers.
TAP_THRESHOLD = 24      # 1-127, in steps of 0.016 g. Lower = lighter taps fire
PRINT_TAPS = False      # True prints each detected tap to the serial console
AUTO_FIRE = False       # True fires by itself, no tapping needed
SHIPS = 3
SHIP_TURN = 190.0       # sideways px/s per g of tilt
MISSILE_SPEED = 48.0    # px/s
MAX_VOLLEYS = 4         # taps' worth of missiles allowed on screen at once

# --- All games
# WHY a dead zone: sensor noise would otherwise make the marble creep on a flat table.
DEADZONE = 0.03     # g, about 2 degrees; ignores a not-quite-level table
HOLD_SECONDS = 1.0  # how long to hold UP to set level

MESSAGE_SECONDS = 6
PRINT_TILT = False  # True prints tilt readings to the serial console

# If red and blue are swapped on your panel, set this to True.
SWAP_RED_BLUE = False

# Colors. At 4-bit depth each channel needs at least 0x10 to light up.
# WHY dark backgrounds everywhere: 2,048 white LEDs draw a lot of current, and
# sprites wash out against them. That is why the ski slope is black, not white.
WALL_COLOR = 0x0030A0
RIM_COLOR = 0xFF5000
MARBLE_COLOR = 0xFFFFFF

# ------------------------------------------------------------------- display
# Frees the matrix pins if an earlier run still holds them. Deprecated in
# CircuitPython 11 but still present in 11.0.1. When a later version removes it, use:
#   if supervisor.runtime.display: supervisor.runtime.display.deinit()
displayio.release_displays()

_top = [board.MTX_R1, board.MTX_G1, board.MTX_B1]
_bottom = [board.MTX_R2, board.MTX_G2, board.MTX_B2]
if SWAP_RED_BLUE:
    _top.reverse()
    _bottom.reverse()

# WHY four address pins: a 32-row panel scans 16 row pairs (A-D). A 64-row panel
# also needs MTX_ADDRE. WHY bit_depth 4: enough color for flat sprites, and lighter
# on memory and refresh time than 5 or 6.
matrix = rgbmatrix.RGBMatrix(
    width=WIDTH,
    height=HEIGHT,
    bit_depth=4,
    rgb_pins=_top + _bottom,
    addr_pins=[board.MTX_ADDRA, board.MTX_ADDRB, board.MTX_ADDRC, board.MTX_ADDRD],
    clock_pin=board.MTX_CLK,
    latch_pin=board.MTX_LAT,
    output_enable_pin=board.MTX_OE,
)
# WHY auto_refresh is off: a frame appears only when it is complete, so nothing
# flickers half-drawn. The cost is that every visible change needs refresh().
display = framebufferio.FramebufferDisplay(matrix, auto_refresh=False)

# --- Marble Maze graphics
# WHY the bitmap is also the collision map: the marble tests the same pixels the
# player sees, so the picture and the physics can't disagree.
# Values stored in the board bitmap
FLOOR, WALL, RIM = 0, 1, 2

board_bitmap = displayio.Bitmap(WIDTH, HEIGHT, 4)
board_palette = displayio.Palette(4)
board_palette[FLOOR] = 0x000000
board_palette[WALL] = WALL_COLOR
board_palette[RIM] = RIM_COLOR

# Everything below follows from CELL. Leftover pixels are split to center the maze.
CORRIDOR = CELL - 1
COLS = (WIDTH - 1) // CELL
ROWS = (HEIGHT - 1) // CELL
OFF_X = (WIDTH - (COLS * CELL + 1)) // 2
OFF_Y = (HEIGHT - (ROWS * CELL + 1)) // 2
MARBLE = 2 if CORRIDOR >= 3 else 1

marble_bitmap = displayio.Bitmap(MARBLE, MARBLE, 2)
marble_bitmap.fill(1)
marble_palette = displayio.Palette(2)
marble_palette[0] = 0x000000
marble_palette.make_transparent(0)
marble_palette[1] = MARBLE_COLOR
marble_tile = displayio.TileGrid(marble_bitmap, pixel_shader=marble_palette)

game_group = displayio.Group()
game_group.append(displayio.TileGrid(board_bitmap, pixel_shader=board_palette))
game_group.append(marble_tile)

# ------------------------------------------------------------- accelerometer
# WHY raw registers instead of adafruit_lis3dh: it removes the only library this
# project would need. Values follow the LIS3DH datasheet and Adafruit's driver.
# 0x19 is this board's address; most breakout boards use 0x18.
LIS3DH_ADDRESS = 0x19
i2c = board.I2C()
_accel_buffer = bytearray(6)


def accel_transfer(out, into=None):
    while not i2c.try_lock():
        pass
    try:
        if into is None:
            i2c.writeto(LIS3DH_ADDRESS, out)
        else:
            i2c.writeto_then_readfrom(LIS3DH_ADDRESS, out, into)
    finally:
        i2c.unlock()


accel_transfer(bytes((0x20, 0x77)))  # CTRL1: 400 Hz, X/Y/Z enabled
accel_transfer(bytes((0x23, 0x88)))  # CTRL4: +/-2 g, high resolution, block update

# The chip detects taps in hardware, so a tap between two frames isn't missed.
# Only Z (straight into the panel) counts, and a high-pass filter removes
# gravity and slow tilting from the tap detector.
accel_transfer(bytes((0x21, 0x04)))  # CTRL2: high-pass filter for taps only
accel_transfer(bytes((0x38, 0x10)))  # CLICK_CFG: single tap on Z
accel_transfer(bytes((0x3A, 0x80 | TAP_THRESHOLD)))  # CLICK_THS, latched until read
accel_transfer(bytes((0x3B, 16)))    # TIME_LIMIT: a tap is shorter than 40 ms
accel_transfer(bytes((0x3C, 20)))    # TIME_LATENCY: ignore 50 ms of ringing after
_tap_buffer = bytearray(1)


def tapped():
    """True if the panel was tapped since the last call."""
    accel_transfer(b"\x39", _tap_buffer)  # CLICK_SRC; reading it clears the latch
    if _tap_buffer[0] & 0x40:
        if PRINT_TAPS:
            print("tap")
        return True
    return False


level_x = 0.0
level_y = 0.0


def raw_tilt():
    """Acceleration in g along the screen's right (+x) and down (+y) axes."""
    accel_transfer(b"\xa8", _accel_buffer)  # 0x28 with auto-increment
    # 16380 counts per g is the +/-2 g scale, the same divider Adafruit's driver uses
    ax, ay, _ = struct.unpack("<hhh", _accel_buffer)
    if SWAP_XY:
        ax, ay = ay, ax
    return ax * X_SIGN / 16380, ay * Y_SIGN / 16380


def read_tilt():
    tx, ty = raw_tilt()
    tx -= level_x
    ty -= level_y
    if PRINT_TILT:
        print("tilt x=%.2f y=%.2f g" % (tx, ty))
    if abs(tx) < DEADZONE:
        tx = 0.0
    if abs(ty) < DEADZONE:
        ty = 0.0
    return tx, ty


# WHY subtracting an offset is enough: play stays within modest angles of the holding
# position. It isn't a true 3D rotation, so controls get weaker near vertical.
# The level is not saved: every power-up starts from flat.
def set_level():
    """Average a few readings and use them as the new zero."""
    global level_x, level_y
    sx = sy = 0.0
    for _ in range(16):
        tx, ty = raw_tilt()
        sx += tx
        sy += ty
        time.sleep(0.01)
    level_x = sx / 16
    level_y = sy / 16
    print("level set: x=%.2f y=%.2f g" % (level_x, level_y))


# ------------------------------------------------------------------- buttons
def make_button(pin):
    button = digitalio.DigitalInOut(pin)
    button.switch_to_input(pull=digitalio.Pull.UP)
    return button


button_up = make_button(board.BUTTON_UP)
button_down = make_button(board.BUTTON_DOWN)


# WHY UP does two jobs: there are only two user buttons. A short press acts on release,
# so that holding it can mean "set level" instead.
NEXT_GAME, RESTART, LEVELED = 1, 2, 3


def wait_release(button):
    time.sleep(0.02)
    while not button.value:
        time.sleep(0.01)
    time.sleep(0.02)


# This blocks while a button is held, which pauses the game. Games that show a time
# must check for LEVELED and move their start time forward by the pause.
def poll_buttons():
    """Returns NEXT_GAME, RESTART, LEVELED or None."""
    if not button_down.value:
        wait_release(button_down)
        return RESTART
    if not button_up.value:
        pressed_ns = time.monotonic_ns()
        time.sleep(0.02)
        while not button_up.value:
            if time.monotonic_ns() - pressed_ns > HOLD_SECONDS * 1000000000:
                previous = display.root_group
                show_text("LEVEL", "SET")
                set_level()
                wait_release(button_up)
                time.sleep(0.4)
                display.root_group = previous
                display.refresh()
                return LEVELED
            time.sleep(0.01)
        time.sleep(0.02)
        return NEXT_GAME
    return None


# ---------------------------------------------------------------------- text
# WHY not adafruit_display_text: again, no libraries. The built-in font is 6 px wide,
# so a line fits 10 characters. Two lines fit, at y=3 and y=17.
def text_line(text, y, palette):
    """One centered line using CircuitPython's built-in font."""
    font = terminalio.FONT
    box = font.get_bounding_box()
    grid = displayio.TileGrid(
        font.bitmap,
        pixel_shader=palette,
        width=len(text),
        height=1,
        tile_width=box[0],
        tile_height=box[1],
        x=(WIDTH - len(text) * box[0]) // 2,
        y=y,
    )
    for i, char in enumerate(text):
        grid[i] = font.get_glyph(ord(char)).tile_index
    return grid


def format_time(ms):
    tenths = ms // 100
    return "%d:%02d.%d" % (tenths // 600, tenths // 10 % 60, tenths % 10)


title_palette = displayio.Palette(2)
title_palette[0] = 0x000000
detail_palette = displayio.Palette(2)
detail_palette[0] = 0x000000
detail_palette[1] = 0xFFFFFF


def show_text(title, detail=None):
    group = displayio.Group()
    group.append(text_line(title, 3 if detail else 10, title_palette))
    if detail:
        group.append(text_line(detail, 17, detail_palette))
    title_palette[1] = 0x00C0FF
    display.root_group = group
    display.refresh()


def show_result(title, detail):
    """Color-cycling result screen. A button press ends it early."""
    show_text(title, detail)
    colors = (0xFF0000, 0xFF8000, 0xFFFF00, 0x00FF00, 0x0080FF, 0xC000FF)
    for i in range(int(MESSAGE_SECONDS / 0.02)):
        if i % 10 == 0:
            title_palette[1] = colors[i // 10 % len(colors)]
            display.refresh()
        action = poll_buttons()
        if action in (NEXT_GAME, RESTART):
            return action
        time.sleep(0.02)
    return None


# ---------------------------------------------------------------------- maze
def cell_origin(col, row):
    """Top-left corridor pixel of a cell."""
    return OFF_X + col * CELL + 1, OFF_Y + row * CELL + 1


def fill_rect(x0, y0, w, h, value):
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            board_bitmap[x, y] = value


# WHY depth-first: it makes long winding corridors, which suit a rolling marble, and
# any two cells are always connected, so the far corner can always be reached.
# WHY an explicit stack: recursion this deep would overflow CircuitPython's stack.
def build_maze():
    """Depth-first maze: every cell is reachable, with exactly one route."""
    board_bitmap.fill(FLOOR)
    fill_rect(OFF_X, OFF_Y, COLS * CELL + 1, ROWS * CELL + 1, WALL)

    visited = bytearray(COLS * ROWS)
    visited[0] = 1
    x, y = cell_origin(0, 0)
    fill_rect(x, y, CORRIDOR, CORRIDOR, FLOOR)
    stack = [(0, 0)]
    while stack:
        col, row = stack[-1]
        choices = []
        for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c, r = col + dc, row + dr
            if 0 <= c < COLS and 0 <= r < ROWS and not visited[r * COLS + c]:
                choices.append((dc, dr))
        if not choices:
            stack.pop()
            continue
        dc, dr = random.choice(choices)
        x, y = cell_origin(col, row)
        # Carve the neighbor plus the 1 px wall between the two cells
        fill_rect(x + dc, y + dr, CORRIDOR, CORRIDOR, FLOOR)
        fill_rect(x + dc * CELL, y + dr * CELL, CORRIDOR, CORRIDOR, FLOOR)
        visited[(row + dr) * COLS + col + dc] = 1
        stack.append((col + dc, row + dr))

    # The hole: an orange rim (corners off, so it looks round) with a dark center
    hx, hy = cell_origin(COLS - 1, ROWS - 1)
    last = CORRIDOR - 1
    for y in range(CORRIDOR):
        for x in range(CORRIDOR):
            corner = x in (0, last) and y in (0, last)
            edge = x in (0, last) or y in (0, last)
            if CORRIDOR == 2 or (edge and not corner):
                board_bitmap[hx + x, hy + y] = RIM


def blocked(x, y):
    """Would a marble with its top-left at pixel (x, y) overlap a wall?"""
    for yy in range(y, y + MARBLE):
        for xx in range(x, x + MARBLE):
            if board_bitmap[xx, yy] == WALL:
                return True
    return False


# --------------------------------------------------------------------- scenes
def show_marble(x, y):
    marble_tile.x = x
    marble_tile.y = y


def drop_marble(x, y, hole_x, hole_y):
    """Slide onto the hole, then sink out of sight."""
    show_marble(x, y)
    display.refresh()
    time.sleep(0.08)
    show_marble(hole_x, hole_y)
    display.refresh()
    time.sleep(0.12)
    for color in (0xA0A0A0, 0x606060, 0x303030, 0x101010):
        marble_palette[1] = color
        display.refresh()
        time.sleep(0.11)
    marble_tile.hidden = True
    for _ in range(3):
        board_palette[RIM] = 0xFFFFFF
        display.refresh()
        time.sleep(0.08)
        board_palette[RIM] = RIM_COLOR
        display.refresh()
        time.sleep(0.08)


# WHY each axis moves and collides separately: a marble pushed diagonally into a wall
# slides along it and drops into the next opening, as a real one does. Resolving both
# axes together makes it stick on corners.
def play_maze():
    """Play one maze. Like every game, returns NEXT_GAME to switch games."""
    build_maze()
    inset = (CORRIDOR - MARBLE) // 2
    x, y = cell_origin(0, 0)
    pos = [float(x + inset), float(y + inset)]  # marble's top-left, sub-pixel
    vel = [0.0, 0.0]
    pixel = [x + inset, y + inset]
    x, y = cell_origin(COLS - 1, ROWS - 1)
    hole_x, hole_y = x + inset, y + inset
    # Squared px from the hole's center. WHY 2: a marble resting in the cell's corner is
    # one pixel off on both axes, and it should still fall in.
    reach = 2 if CORRIDOR >= 3 else 0

    marble_palette[1] = MARBLE_COLOR
    marble_tile.hidden = False
    show_marble(pixel[0], pixel[1])
    display.root_group = game_group
    display.refresh()

    start_ns = None  # the clock starts when the marble first moves
    last_ns = time.monotonic_ns()
    while True:
        action = poll_buttons()
        if action in (NEXT_GAME, RESTART):
            return action
        if action == LEVELED:
            vel[0] = vel[1] = 0.0
            if start_ns is not None:  # don't charge the pause to the player
                start_ns += time.monotonic_ns() - last_ns
            last_ns = time.monotonic_ns()

        now = time.monotonic_ns()
        dt = min((now - last_ns) / 1000000000, 0.05)
        last_ns = now

        tilt = read_tilt()
        damping = max(0.0, 1.0 - FRICTION * dt)
        for axis in (0, 1):
            v = (vel[axis] + tilt[axis] * ACCEL * dt) * damping
            vel[axis] = max(-MAX_SPEED, min(MAX_SPEED, v))

        # Move in steps under 1 px so the marble can't jump through a wall
        distance = max(abs(vel[0]), abs(vel[1])) * dt
        steps = int(distance / 0.5) + 1
        moved = False
        for _ in range(steps):
            for axis in (0, 1):
                target = pos[axis] + vel[axis] * dt / steps
                new_pixel = math.floor(target + 0.5)
                if new_pixel != pixel[axis]:
                    old_pixel = pixel[axis]
                    pixel[axis] = new_pixel
                    if blocked(pixel[0], pixel[1]):
                        pixel[axis] = old_pixel
                        pos[axis] = float(old_pixel)
                        vel[axis] = -vel[axis] * BOUNCE
                        continue
                    moved = True
                pos[axis] = target

            dx, dy = pixel[0] - hole_x, pixel[1] - hole_y
            if dx * dx + dy * dy <= reach:
                elapsed = (time.monotonic_ns() - (start_ns or now)) // 1000000
                drop_marble(pixel[0], pixel[1], hole_x, hole_y)
                print("Solved in", format_time(elapsed))
                return show_result("CONGRATS!", format_time(elapsed))

        if moved:
            if start_ns is None:
                start_ns = now
            show_marble(pixel[0], pixel[1])
            display.refresh()
        time.sleep(0.005)


# ------------------------------------------------ shared by all but Marble Maze
# WHY shared: only one game runs at a time. Each game must clear or redraw the canvas
# when it starts. To add a color, extend the palette, both 11s and the range below.
canvas = displayio.Bitmap(WIDTH, HEIGHT, 11)
canvas_palette = displayio.Palette(11)
for index, color in enumerate((
    0x000000, 0xFF0000, 0xFF6000, 0xE0C000, 0x00C000, 0xFFFFFF, 0x001050, 0x90FF90,
    0x303030, 0x00C0FF, 0xFF00C0,
)):
    canvas_palette[index] = color
RED, ORANGE, YELLOW, GREEN, WHITE, BLUE, PALE, GRAY, CYAN, PINK = range(1, 11)


def solid_tile(w, h, color):
    bitmap = displayio.Bitmap(w, h, 1)
    palette = displayio.Palette(1)
    palette[0] = color
    return displayio.TileGrid(bitmap, pixel_shader=palette)


def paint(x0, y0, w, h, color):
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            canvas[x, y] = color


# ------------------------------------------------------------------ breakout
# Bricks stay on the canvas and are erased when hit; only the ball and paddle move,
# so they are tiles and most frames redraw very little.
BRICK_COLS, BRICK_ROWS = 8, 4
BRICK_W, BRICK_H = 8, 3  # pitch; each brick is drawn 7x2
BRICK_TOP = 1
PADDLE_W, PADDLE_Y = 11, 30
BALL = 2

paddle_tile = solid_tile(PADDLE_W, 2, 0x00C0FF)
ball_tile = solid_tile(BALL, BALL, 0xFFFFFF)
breakout_group = displayio.Group()
breakout_group.append(displayio.TileGrid(canvas, pixel_shader=canvas_palette))
breakout_group.append(paddle_tile)
breakout_group.append(ball_tile)


def brick_at(bricks, x, y):
    """Index of a live brick touching a ball whose top-left is (x, y), or -1."""
    for yy in (y, y + BALL - 1):
        row, line = divmod(yy - BRICK_TOP, BRICK_H)
        if 0 <= row < BRICK_ROWS and line < 2:
            for xx in (x, x + BALL - 1):
                col, offset = divmod(xx, BRICK_W)
                index = row * BRICK_COLS + col
                if offset < 7 and 0 <= col < BRICK_COLS and bricks[index]:
                    return index
    return -1


def play_breakout():
    bricks = bytearray([1] * (BRICK_COLS * BRICK_ROWS))
    left = len(bricks)
    canvas.fill(0)
    for row in range(BRICK_ROWS):
        for col in range(BRICK_COLS):
            paint(col * BRICK_W, BRICK_TOP + row * BRICK_H, 7, 2, row + 1)
    display.root_group = breakout_group

    paddle = (WIDTH - PADDLE_W) / 2
    balls = BALLS
    speed = BALL_SPEED
    pos = [0.0, 0.0]
    vel = [0.0, 0.0]
    launch_ns = time.monotonic_ns() + 1500000000  # ball waits on the paddle
    last_ns = time.monotonic_ns()
    while True:
        action = poll_buttons()
        if action in (NEXT_GAME, RESTART):
            return action
        now = time.monotonic_ns()
        dt = min((now - last_ns) / 1000000000, 0.05)
        last_ns = now

        paddle += read_tilt()[0] * PADDLE_SPEED * dt
        paddle = max(0.0, min(float(WIDTH - PADDLE_W), paddle))

        if launch_ns is not None:
            pos[0] = paddle + (PADDLE_W - BALL) / 2
            pos[1] = float(PADDLE_Y - BALL)
            if now >= launch_ns:
                launch_ns = None
                vel[0] = speed * random.choice((-0.5, 0.5))
                vel[1] = -speed * 0.866
        else:
            steps = int(speed * dt / 0.5) + 1
            for _ in range(steps):
                for axis in (0, 1):
                    old = pos[axis]
                    pos[axis] = old + vel[axis] * dt / steps
                    x, y = math.floor(pos[0]), math.floor(pos[1])
                    hit = brick_at(bricks, x, y)
                    if hit >= 0:
                        bricks[hit] = 0
                        left -= 1
                        row, col = divmod(hit, BRICK_COLS)
                        paint(col * BRICK_W, BRICK_TOP + row * BRICK_H, 7, 2, 0)
                        faster = (speed + 0.6) / speed
                        speed += 0.6
                        vel[0] *= faster
                        vel[1] *= faster
                    if hit >= 0 or y < 0 or x < 0 or x > WIDTH - BALL:
                        pos[axis] = old
                        vel[axis] = -vel[axis]
                # Where the ball meets the paddle sets its new angle. WHY: it gives the
                # player aim. The 0.8 limit keeps the ball from ever going near-sideways.
                if vel[1] > 0 and PADDLE_Y - BALL <= pos[1] < PADDLE_Y:
                    offset = pos[0] + BALL / 2 - (paddle + PADDLE_W / 2)
                    reach = (PADDLE_W + BALL) / 2
                    if abs(offset) < reach:
                        vel[0] = speed * 0.8 * offset / reach
                        vel[1] = -math.sqrt(speed * speed - vel[0] * vel[0])
            broken = len(bricks) - left
            if left == 0:
                return show_result("CLEARED!", "%d BALLS" % balls if balls > 1 else "1 BALL")
            if pos[1] >= HEIGHT:
                balls -= 1
                if balls == 0:
                    return show_result("GAME OVER", "%d/%d" % (broken, len(bricks)))
                launch_ns = now + 1500000000

        paddle_tile.x = int(paddle)
        paddle_tile.y = PADDLE_Y
        ball_tile.x = math.floor(pos[0])
        ball_tile.y = math.floor(pos[1])
        display.refresh()
        time.sleep(0.005)


# --------------------------------------------------------------------- snake
# WHY the edges wrap: the grid is only 32x16, so walls would end games too quickly.
# WHY incremental drawing: only the head, neck and tail change on each move.
GRID_W, GRID_H = WIDTH // 2, HEIGHT // 2  # each snake segment is 2x2 pixels

snake_group = displayio.Group()
snake_group.append(displayio.TileGrid(canvas, pixel_shader=canvas_palette))


def paint_cell(cell, color):
    paint(cell[0] * 2, cell[1] * 2, 2, 2, color)


def place_food(snake):
    while True:
        food = (random.randrange(GRID_W), random.randrange(GRID_H))
        if food not in snake:
            paint_cell(food, RED)
            return food


def play_snake():
    canvas.fill(0)
    snake = [(8 + i, GRID_H // 2) for i in range(4)]  # tail first, head last
    for cell in snake:
        paint_cell(cell, GREEN)
    paint_cell(snake[-1], PALE)
    food = place_food(snake)
    heading = turn = (1, 0)
    score = 0
    step = SNAKE_STEP
    display.root_group = snake_group
    display.refresh()

    next_ns = time.monotonic_ns() + 1000000000
    while True:
        action = poll_buttons()
        if action in (NEXT_GAME, RESTART):
            return action
        tx, ty = read_tilt()
        if max(abs(tx), abs(ty)) > SNAKE_TILT:
            if abs(tx) > abs(ty):
                wanted = (1 if tx > 0 else -1, 0)
            else:
                wanted = (0, 1 if ty > 0 else -1)
            if wanted != (-heading[0], -heading[1]):  # no U-turns
                turn = wanted
        now = time.monotonic_ns()
        if now < next_ns:
            time.sleep(0.005)
            continue
        next_ns = now + int(step * 1000000000)

        heading = turn
        head = ((snake[-1][0] + heading[0]) % GRID_W, (snake[-1][1] + heading[1]) % GRID_H)
        ate = head == food
        if not ate:
            paint_cell(snake.pop(0), 0)
        if head in snake:
            paint_cell(head, WHITE)
            display.refresh()
            time.sleep(0.8)
            return show_result("GAME OVER", "SCORE %d" % score)
        paint_cell(snake[-1], GREEN)
        snake.append(head)
        paint_cell(head, PALE)
        if ate:
            score += 1
            step = max(SNAKE_FASTEST, step - 0.004)
            food = place_food(snake)
        display.refresh()


# ----------------------------------------------------------------------- ski
# WHY collisions read canvas pixels: the course is drawn once per row, so whatever the
# player sees is what they hit. Colors therefore carry meaning: GREEN and ORANGE are
# tree, BLUE and RED are out of bounds. Don't reuse them for harmless scenery here.
# WHY the skier is near the top: it leaves 23 rows of warning below.
SKIER_Y = 6  # skier's top row on screen; the course scrolls up past it
SKIER_SHAPE = (".#.", "###", "#.#")
SKIER_PIXELS = [
    (x, y) for y, line in enumerate(SKIER_SHAPE) for x, c in enumerate(line) if c == "#"
]
TREE_SHAPE = (".G.", "GGG", "GGG", ".T.")
TREE_COLORS = {"G": GREEN, "T": ORANGE}

skier_bitmap = displayio.Bitmap(3, 3, 3)
for sx, sy in SKIER_PIXELS:
    skier_bitmap[sx, sy] = 2 if sy == 0 else 1
skier_palette = displayio.Palette(3)
skier_palette.make_transparent(0)
skier_palette[1] = 0xFF00C0
skier_palette[2] = 0xFFFFFF
skier_tile = displayio.TileGrid(skier_bitmap, pixel_shader=skier_palette)

# The canvas is a 32-row ring buffer shown twice, so scrolling one pixel only
# means drawing one new row and moving two tiles.
slope_a = displayio.TileGrid(canvas, pixel_shader=canvas_palette)
slope_b = displayio.TileGrid(canvas, pixel_shader=canvas_palette)
ski_group = displayio.Group()
ski_group.append(slope_a)
ski_group.append(slope_b)
ski_group.append(skier_tile)


def drift(value, target, step):
    return max(value - step, min(value + step, target))


# Generated whole, before the run, so every tree can be checked against the clear lane.
# WHY drift is limited to 0.35 + 0.3 px per row: at top speed the lane then moves about
# 23 px/s sideways, well under the skier's 40 px/s limit, so it can always be followed.
def build_course():
    """Returns (left edges, right edges, clear lane, trees by row)."""
    total = SKI_LENGTH + HEIGHT + 8
    lefts, rights, lane = bytearray(total), bytearray(total), bytearray(total)
    center = center_goal = WIDTH / 2
    offset = offset_goal = 0.0
    for row in range(total):
        width = 38 - 12 * min(row, SKI_LENGTH) // SKI_LENGTH  # narrows as you go
        half = width // 2
        if row > 24 and center == center_goal:
            center_goal = float(random.randint(half + 2, WIDTH - half - 2))
        if row > 24 and offset == offset_goal:
            offset_goal = float(random.randint(4 - half, half - 4))
        center = max(half + 2, min(WIDTH - half - 2, drift(center, center_goal, 0.35)))
        offset = max(4 - half, min(half - 4, drift(offset, offset_goal, 0.3)))
        lefts[row] = int(center) - half
        rights[row] = int(center) + half
        lane[row] = int(center + offset)

    # Trees may go anywhere except on the lane, so there is always a way down
    trees = {}
    row = 34
    while row < SKI_LENGTH - 10:
        for _ in range(2):
            x = random.randint(lefts[row] + 1, rights[row] - 4)
            if all(abs(x + 1 - lane[row + k]) >= 5 for k in (-3, 0, 3, 6)):
                trees.setdefault(row, []).append(x)
        row += random.randint(5, 9) - 2 * row // SKI_LENGTH
    return lefts, rights, lane, trees


def draw_course_row(course, row):
    lefts, rights, _, trees = course
    y = row % HEIGHT
    left, right = lefts[row], rights[row]
    for x in range(WIDTH):
        canvas[x, y] = 0 if left <= x < right else BLUE
    if row % 4 == 0:  # course markers along both edges
        canvas[left - 1, y] = RED
        canvas[right, y] = RED
    if 0 <= row - SKI_LENGTH < 3:  # checkered finish line
        for x in range(left, right):
            canvas[x, y] = WHITE if (x // 2 + row) % 2 else RED
    for k in range(4):
        for tree_x in trees.get(row - k, ()):
            for i, c in enumerate(TREE_SHAPE[k]):
                if c != "." and left <= tree_x + i < right:
                    canvas[tree_x + i, y] = TREE_COLORS[c]


def show_slope(top):
    slope_a.y = -(top % HEIGHT)
    slope_b.y = slope_a.y + HEIGHT


def ski_collision(x, top):
    """What the skier is touching: "CRASH!", "OFF TRACK" or None."""
    for dx, dy in SKIER_PIXELS:
        value = canvas[x + dx, (top + SKIER_Y + dy) % HEIGHT]
        if value in (GREEN, ORANGE):
            return "CRASH!"
        if value in (BLUE, RED):
            return "OFF TRACK"
    return None


def play_ski():
    course = build_course()
    for row in range(HEIGHT):
        draw_course_row(course, row)
    top = 0  # course row at the top of the screen
    scroll = 0.0
    speed = 0.0
    turn = 0.0
    pos = WIDTH / 2 - 1.5
    skier_tile.x = int(pos)
    skier_tile.y = SKIER_Y
    skier_tile.hidden = False
    show_slope(top)
    display.root_group = ski_group
    display.refresh()

    start_ns = time.monotonic_ns() + 1500000000  # a moment to look downhill
    last_ns = time.monotonic_ns()
    finish_top = SKI_LENGTH - SKIER_Y - 2  # skis touch the finish line
    while True:
        action = poll_buttons()
        if action in (NEXT_GAME, RESTART):
            return action
        now = time.monotonic_ns()
        if action == LEVELED:
            start_ns += now - last_ns
            last_ns = now
        dt = min((now - last_ns) / 1000000000, 0.05)
        last_ns = now
        if now < start_ns:
            time.sleep(0.005)
            continue

        tx, ty = read_tilt()
        ease = min(1.0, 6 * dt)  # skis take a moment to respond
        target = max(SKI_MIN, min(SKI_MAX, SKI_SPEED + ty * SKI_LEAN))
        speed += (target - speed) * ease
        target = max(-40.0, min(40.0, tx * SKI_TURN))
        turn += (target - turn) * ease
        pos = max(0.0, min(WIDTH - 3.0, pos + turn * dt))
        x = int(pos)

        scroll += speed * dt
        crash = ski_collision(x, top)
        while scroll >= 1 and not crash:
            scroll -= 1
            # Leave ski tracks in the row the skis are about to pass
            y = (top + SKIER_Y + 2) % HEIGHT
            canvas[x, y] = GRAY
            canvas[x + 2, y] = GRAY
            top += 1
            draw_course_row(course, top + HEIGHT - 1)
            if top >= finish_top:
                break
            crash = ski_collision(x, top)

        skier_tile.x = x
        show_slope(top)
        display.refresh()

        if crash:
            for _ in range(4):
                skier_tile.hidden = not skier_tile.hidden
                display.refresh()
                time.sleep(0.15)
            percent = 100 * top // finish_top
            print("Ski:", crash, "at %d%%" % percent)
            return show_result(crash, "%d%% DOWN" % percent)
        if top >= finish_top:
            elapsed = (now - start_ns) // 1000000
            average = finish_top * 1000 / elapsed
            if average >= SKI_GOLD:
                medal = "GOLD!"
            elif average >= SKI_SILVER:
                medal = "SILVER!"
            else:
                medal = "BRONZE!"
            print("Ski:", medal, format_time(elapsed))
            time.sleep(0.5)
            return show_result(medal, format_time(elapsed))
        time.sleep(0.005)


# ------------------------------------------------------------------ starfire
def shape_pixels(*lines):
    return [(x, y) for y, line in enumerate(lines) for x, c in enumerate(line) if c == "#"]


SHIP = shape_pixels("..#..", ".###.", "#####")
ALIEN_FRAMES = (
    shape_pixels("#...#", ".###.", "..#.."),
    shape_pixels(".#.#.", "#####", "..#.."),
)
CAPSULE = shape_pixels("###", "#.#", "###")
BOSS = shape_pixels(
    "...#######...",
    ".###.###.###.",
    "#############",
    "##.#######.##",
    "#...#...#...#",
)
BOSS_W, BOSS_H = 13, 5
ALIEN_COLORS = (PINK, YELLOW, GREEN)
ALIEN_COLS = 5
SHIP_Y = 27
IN_FORMATION, DIVING, RETURNING = 0, 1, 2

space_group = displayio.Group()
space_group.append(displayio.TileGrid(canvas, pixel_shader=canvas_palette))


def draw_shape(pixels, x, y, color):
    x = int(x)
    y = math.floor(y)
    for dx, dy in pixels:
        if 0 <= y + dy < HEIGHT and 0 <= x + dx < WIDTH:
            canvas[x + dx, y + dy] = color


# Waves never end. Difficulty rises through "pace" in play_starfire, capped at wave 10.
def new_wave(wave):
    """Returns (aliens, boss health). Every fourth wave is a boss."""
    if wave % 4 == 0:
        return [], 10 + 2 * wave
    rows = 2 if wave == 1 else 3
    # Each alien is [col, row, x, y, state]; they fly in from above the screen
    return [
        [col, row, 9.5 + col * 10, -4.0 - 5 * (rows - row) - col, RETURNING]
        for row in range(rows) for col in range(ALIEN_COLS)
    ], 0


# WHY a full redraw every frame, unlike the other games: nearly everything moves. It is
# a few hundred pixel writes. If the panel feels slow, look here first.
# WHY plain lists instead of objects: less allocation, so fewer garbage pauses.
def play_starfire():
    score = 0
    ships = SHIPS
    wave = 0
    weapon = 1  # missiles per tap, up to 3
    ship_x = (WIDTH - 5) / 2
    glide = 0.0
    aliens, boss = [], 0
    boss_full = 1
    boss_x, boss_y = 0.0, 0.0
    missiles = []  # [x, y, sideways speed]
    bombs = []     # [x, y]
    capsules = []  # [x, y]
    blasts = []    # [x, y, age]
    stars = [[random.randrange(WIDTH), random.random() * HEIGHT, random.choice((3, 6))]
             for _ in range(10)]
    clock = 0.0
    safe_until = 0.0  # the new ship can't be hit before this
    next_shot = 0.0
    last_ns = time.monotonic_ns()

    while True:
        if not aliens and boss <= 0 and not blasts:
            wave += 1
            aliens, boss = new_wave(wave)
            boss_full = max(1, boss)
            boss_y = -6.0
            missiles, bombs = [], []
            show_text("BOSS!" if boss else "WAVE %d" % wave)
            time.sleep(1.0)
            tapped()  # forget taps made during the title
            display.root_group = space_group
            last_ns = time.monotonic_ns()

        action = poll_buttons()
        if action in (NEXT_GAME, RESTART):
            return action
        now = time.monotonic_ns()
        dt = min((now - last_ns) / 1000000000, 0.05)
        last_ns = now
        clock += dt

        # Ship. Easing also hides the small jolt that each tap gives the sensor
        target = max(-45.0, min(45.0, read_tilt()[0] * SHIP_TURN))
        glide += (target - glide) * min(1.0, 8 * dt)
        ship_x = max(0.0, min(WIDTH - 5.0, ship_x + glide * dt))

        fire = tapped()
        if AUTO_FIRE and clock >= next_shot:
            fire = True
            next_shot = clock + 0.3
        # WHY a cap on volleys: it rewards aiming over frantic tapping
        if fire and len(missiles) + weapon <= MAX_VOLLEYS * weapon:
            if weapon != 2:
                missiles.append([ship_x + 2, SHIP_Y - 1.0, 0.0])
            if weapon >= 2:
                spread = 0.0 if weapon == 2 else 9.0
                missiles.append([ship_x, float(SHIP_Y), -spread])
                missiles.append([ship_x + 4, float(SHIP_Y), spread])

        # Aliens sway in formation, and now and then one dives at the ship
        pace = min(wave, 10)
        sway = 8 * math.sin(clock * 0.9)
        divers = 0
        for alien in aliens:
            col, row, x, y, state = alien
            home_x = 9.5 + col * 10 + sway
            home_y = 1.0 + row * 5
            if state == IN_FORMATION:
                alien[2], alien[3] = home_x, home_y
            elif state == DIVING:
                divers += 1
                chase = max(-1.0, min(1.0, (ship_x - x) / 6))
                alien[2] = max(0.0, min(WIDTH - 5.0, x + chase * (9 + pace) * dt))
                alien[3] = y + (15 + 1.5 * pace) * dt
                if alien[3] > HEIGHT:  # missed: go around and rejoin from the top
                    alien[3] = -4.0
                    alien[4] = RETURNING
            else:
                alien[2] = home_x
                alien[3] = y + 16 * dt
                if alien[3] >= home_y:
                    alien[4] = IN_FORMATION
        if aliens and divers < 1 + pace // 3 and random.random() < (0.35 + 0.1 * pace) * dt:
            alien = random.choice(aliens)
            if alien[4] == IN_FORMATION:
                alien[4] = DIVING

        if boss > 0:
            boss_y = min(2.0, boss_y + 8 * dt)
            boss_x = (WIDTH - BOSS_W) / 2 * (1 + math.sin(clock * 0.8))

        # Bombs
        if len(bombs) < min(5, 1 + pace // 2) and random.random() < (0.5 + 0.12 * pace) * dt:
            if boss > 0:
                bombs.append([boss_x + random.choice((0, 6, 12)), boss_y + BOSS_H])
            elif aliens:
                alien = random.choice(aliens)
                if 0 <= alien[3] < 18:
                    bombs.append([alien[2] + 2, alien[3] + 3])
        for bomb in bombs:
            bomb[1] += (15 + pace) * dt
        for capsule in capsules:
            capsule[1] += 11 * dt

        # Missiles
        flying = []
        for missile in missiles:
            missile[0] += missile[2] * dt
            missile[1] -= MISSILE_SPEED * dt
            x, y, _ = missile
            if y < -1 or not 0 <= x < WIDTH:
                continue
            hit = False
            for alien in aliens:
                if -1 < x - alien[2] < 5 and -2 < y - alien[3] < 3:
                    hit = True
                    aliens.remove(alien)
                    score += 20 if alien[4] == DIVING else 10
                    blasts.append([alien[2] + 2, alien[3] + 1, 0.0])
                    if weapon < 3 and not capsules and random.random() < 0.15:
                        capsules.append([alien[2] + 1, alien[3]])
                    break
            if not hit and boss > 0 and -1 < x - boss_x < BOSS_W and y < boss_y + BOSS_H:
                hit = True
                boss -= 1
                if boss <= 0:
                    score += 250
                    bombs = []
                    for dx in (2, 6, 10):
                        blasts.append([boss_x + dx, boss_y + 2, 0.0])
                    capsules.append([boss_x + 5, boss_y + 2])
            if not hit:
                flying.append(missile)
        missiles = flying

        # What reached the ship?
        struck = False
        for bomb in bombs:
            if -1 < bomb[0] - ship_x < 5 and SHIP_Y - 1 < bomb[1] < SHIP_Y + 3:
                struck = True
        for alien in aliens:
            if abs(alien[2] - ship_x) < 4 and SHIP_Y - 2 < alien[3] < SHIP_Y + 3:
                struck = True
        for capsule in capsules:
            if -3 < capsule[0] - ship_x < 5 and SHIP_Y - 3 < capsule[1] < SHIP_Y + 3:
                weapon = min(3, weapon + 1)
                capsule[1] = float(HEIGHT)
                score += 50
        bombs = [bomb for bomb in bombs if bomb[1] < HEIGHT]
        capsules = [capsule for capsule in capsules if capsule[1] < HEIGHT]
        lost = struck and clock >= safe_until
        if lost:
            ships -= 1
            weapon = max(1, weapon - 1)
            safe_until = clock + 2.5
            bombs = []
            blasts.append([ship_x + 2, SHIP_Y + 1, 0.0])

        # Draw the frame
        canvas.fill(0)
        for star in stars:
            star[1] = (star[1] + star[2] * dt) % HEIGHT
            canvas[star[0], int(star[1])] = GRAY
        frame = ALIEN_FRAMES[int(clock * 3) % 2]
        for alien in aliens:
            draw_shape(frame, alien[2], alien[3], RED if alien[4] == DIVING else ALIEN_COLORS[alien[1]])
        if boss > 0:
            draw_shape(BOSS, boss_x, boss_y, RED)
            for x in range(math.ceil(WIDTH * boss / boss_full)):
                canvas[x, 0] = ORANGE
        for x, y in capsules:
            draw_shape(CAPSULE, x, y, PINK)
        for x, y in bombs:
            draw_shape(((0, 0), (0, 1)), x, y, ORANGE)
        for x, y, _ in missiles:
            draw_shape(((0, 0), (0, 1)), x, y, WHITE)
        for blast in blasts:
            blast[2] += dt
            r = 1 + int(blast[2] * 8)
            color = YELLOW if r < 3 else ORANGE
            draw_shape(((-r, 0), (r, 0), (0, -r), (0, r), (-r, -r), (r, r), (-r, r), (r, -r)),
                       blast[0], blast[1], color)
        blasts = [blast for blast in blasts if blast[2] < 0.4]
        if ships and (clock >= safe_until or int(clock * 8) % 2):
            draw_shape(SHIP, ship_x, SHIP_Y, CYAN)
        for i in range(ships - 1):  # spare ships, bottom left
            canvas[1 + i * 2, HEIGHT - 1] = CYAN
        display.refresh()

        if lost and ships == 0:
            time.sleep(1.0)
            print("Starfire: wave %d, score %d" % (wave, score))
            return show_result("GAME OVER", "SCORE %d" % score if score < 10000 else str(score))
        time.sleep(0.003)


# ----------------------------------------------------------------------- main
# To add a game: write a play function that returns NEXT_GAME when
# poll_buttons() does, then list it here (names up to 10 characters).
# WHY Marble Maze is first: it is the original request and must come up at power-on.
GAMES = (
    ("MAZE", play_maze),
    ("BREAKOUT", play_breakout),
    ("SNAKE", play_snake),
    ("SKI", play_ski),
    ("STARFIRE", play_starfire),
)

print("Tilt Games ready: %dx%d maze" % (COLS, ROWS))
game = 0
while True:
    if GAMES[game][1]() == NEXT_GAME:
        game = (game + 1) % len(GAMES)
        print("Game:", GAMES[game][0])
        show_text(GAMES[game][0])
        time.sleep(1.2)
