"""Desktop simulator for Tilt Games. Runs the real code.py with fake hardware.

    python3 simulate.py                 smoke-test every game, print results
    python3 simulate.py --shots out     also save screenshots (needs Pillow)
    python3 simulate.py --seconds 300   longer runs (simulated seconds per game)
    python3 simulate.py --seed 7        different random mazes, courses and input

It catches crashes, out-of-range pixels, too many colors and broken button handling.
It can't tell you about real frame rate, brightness, tilt feel or tap sensitivity.
Input is random tilting and tapping, so don't expect good scores.
"""
# Copyright (C) 2026 Unixgod2000
# SPDX-License-Identifier: GPL-3.0-only
import argparse
import os
import random
import struct
import sys
import types

parser = argparse.ArgumentParser()
parser.add_argument("--code", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "code.py"))
parser.add_argument("--seconds", type=float, default=120)
parser.add_argument("--seed", type=int, default=1)
parser.add_argument("--shots", help="folder for screenshots")
args = parser.parse_args()

FRAME_COST = 0.004  # assumed seconds of work per sleep() call; a guess, not measured


class Finished(Exception):
    pass


class Bitmap:
    def __init__(self, width, height, value_count):
        self.width, self.height, self.value_count = width, height, value_count
        self.data = [0] * (width * height)

    def _index(self, key):
        x, y = key
        if not (isinstance(x, int) and isinstance(y, int)):
            raise TypeError("bitmap index must be int: %r" % (key,))
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError("pixel out of range: %r" % (key,))
        return y * self.width + x

    def __getitem__(self, key):
        return self.data[self._index(key)]

    def __setitem__(self, key, value):
        if not 0 <= value < self.value_count:
            raise ValueError("color index %d too big for this bitmap" % value)
        self.data[self._index(key)] = value

    def fill(self, value):
        self.data = [value] * len(self.data)


class Palette:
    def __init__(self, count):
        self.colors, self.clear = [0] * count, set()

    def __setitem__(self, index, color):
        self.colors[index] = color

    def make_transparent(self, index):
        self.clear.add(index)


class TileGrid:
    def __init__(self, bitmap, *, pixel_shader, width=1, height=1,
                 tile_width=None, tile_height=None, x=0, y=0):
        self.bitmap, self.palette, self.x, self.y = bitmap, pixel_shader, x, y
        self.tile_width = tile_width or bitmap.width
        self.tile_height = tile_height or bitmap.height
        self.tiles, self.hidden = [0] * width, False

    def __setitem__(self, index, tile):
        self.tiles[index] = tile


class Board:
    """The fake world: clock, tilt, taps and buttons."""

    def __init__(self, game_index):
        self.now = 0.0
        self.tilt = [0.0, 0.0]
        self.next_change = 0.0
        self.next_tap = 0.0
        # Press UP once per game to skip, then hold it to exercise "set level".
        # WHY 3 seconds apart: games ignore buttons during title screens, and
        # Starfire shows two in a row (its name, then "WAVE 1") for 2.2 seconds.
        self.up = [(0.5 + 3 * i, 0.6 + 3 * i) for i in range(game_index)]
        after = 0.5 + 3 * game_index
        self.up.append((after, after + 1.5))
        self.down = [(args.seconds / 2, args.seconds / 2 + 0.1)]
        self.end = after + args.seconds
        self.shots, self.last_shot = [], -9.0

    def sleep(self, seconds):
        self.now += seconds + FRAME_COST
        if self.now > self.end:
            raise Finished

    def read(self, register):
        if register == 0x39:  # CLICK_SRC
            if self.now >= self.next_tap:
                self.next_tap = self.now + random.uniform(0.15, 0.5)
                return b"\x50"
            return b"\x00"
        if self.now >= self.next_change:
            self.next_change = self.now + random.uniform(0.2, 0.9)
            self.tilt = [random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3)]
        held = self.up[-1][0] <= self.now <= self.up[-1][1]
        x, y = (0.0, 0.0) if held else self.tilt  # held still while setting level
        return struct.pack("<hhh", int(x * 16380), int(y * 16380), 16380)


def module(name, **members):
    mod = types.ModuleType(name)
    for key, value in members.items():
        setattr(mod, key, value)
    sys.modules[name] = mod


def make_font():
    bitmap = Bitmap(6 * 128, 12, 2)
    try:
        from PIL import Image, ImageDraw, ImageFont
        for code in range(33, 127):
            image = Image.new("1", (6, 12))
            ImageDraw.Draw(image).text((0, 0), chr(code), 1, font=ImageFont.load_default())
            for y in range(12):
                for x in range(6):
                    if image.getpixel((x, y)):
                        bitmap[code * 6 + x, y] = 1
    except ImportError:
        pass  # text stays blank; only screenshots need it
    return types.SimpleNamespace(
        bitmap=bitmap, get_bounding_box=lambda: (6, 12),
        get_glyph=lambda code: types.SimpleNamespace(tile_index=code))


FONT = make_font()


def screenshot(group):
    from PIL import Image
    image = Image.new("RGB", (64, 32))
    for grid in group:
        if grid.hidden:
            continue
        for i, tile in enumerate(grid.tiles):
            for y in range(grid.tile_height):
                for x in range(grid.tile_width):
                    value = grid.bitmap[tile * grid.tile_width + x, y]
                    px, py = grid.x + i * grid.tile_width + x, grid.y + y
                    if value not in grid.palette.clear and 0 <= px < 64 and 0 <= py < 32:
                        color = grid.palette.colors[value]
                        image.putpixel((px, py), (color >> 16, color >> 8 & 255, color & 255))
    return image


def run(game_index):
    """Boot code.py, switch to one game and play it. Returns (log, world, globals)."""
    random.seed(args.seed)
    world, log = Board(game_index), []

    class Button:
        def __init__(self, pin):
            self.presses = getattr(world, pin)

        def switch_to_input(self, pull):
            pass

        @property
        def value(self):  # active low, like the real buttons
            return not any(a <= world.now < b for a, b in self.presses)

    class I2C:
        def try_lock(self):
            return True

        def unlock(self):
            pass

        def writeto(self, address, data):
            assert address == 0x19

        def writeto_then_readfrom(self, address, out, into):
            assert address == 0x19
            into[:] = world.read(out[0] & 0x7F)

    class Display:
        root_group = None

        def __init__(self, framebuffer, auto_refresh):
            pass

        def refresh(self):
            if args.shots and world.now - world.last_shot > 2:
                world.last_shot = world.now
                world.shots.append(screenshot(self.root_group))

    pins = {"MTX_" + p: p for p in "R1 G1 B1 R2 G2 B2 ADDRA ADDRB ADDRC ADDRD CLK LAT OE".split()}
    module("board", I2C=I2C, BUTTON_UP="up", BUTTON_DOWN="down", **pins)
    module("digitalio", DigitalInOut=Button, Pull=types.SimpleNamespace(UP=1))
    module("displayio", Bitmap=Bitmap, Palette=Palette, TileGrid=TileGrid,
           Group=type("Group", (list,), {}), release_displays=lambda: None)
    module("framebufferio", FramebufferDisplay=Display)
    module("rgbmatrix", RGBMatrix=lambda **kwargs: None)
    module("terminalio", FONT=FONT)
    real_time = sys.modules["time"]
    module("time", sleep=world.sleep, monotonic_ns=lambda: int(world.now * 1e9))

    space = {"__name__": "__main__", "print": lambda *a: log.append(" ".join(map(str, a)))}
    try:
        with open(args.code) as source:
            exec(compile(source.read(), "code.py", "exec"), space)
    except Finished:
        pass
    finally:
        sys.modules["time"] = real_time
    return log, world, space


def main():
    index, count = 0, 1
    while index < count:
        log, world, space = run(index)
        count = len(space["GAMES"])
        name = space["GAMES"][index][0]
        reached = index == 0 or "Game: " + name in log
        assert reached, "never reached %s: %s" % (name, log)
        assert any(line.startswith("level set") for line in log), "set level failed in " + name
        results = [l for l in log if not l.startswith(("Game:", "Tilt Games", "level set"))]
        print("ok  %-9s %3.0f s simulated  %s" % (name, args.seconds, "; ".join(results[:3])))
        if args.shots:
            os.makedirs(args.shots, exist_ok=True)
            for i, image in enumerate(world.shots):
                image.resize((512, 256), 0).save(
                    os.path.join(args.shots, "%s_%03d.png" % (name.lower(), i)))
        index += 1
    print("All %d games ran without errors." % count)


main()
