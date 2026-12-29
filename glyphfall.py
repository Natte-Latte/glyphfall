#!/usr/bin/env python3
"""
GLYPHFALL - a text-based RPG where the whole world is made of letters and numbers.

The world was written into being, one glyph at a time. Now something called
the Quiet is erasing it from the bottom up. Descend five floors of the Under-
script, grow stronger, and silence the Quiet before it silences everything.

Runs on Python 3.8+ with nothing to install:  python3 glyphfall.py
"""

import argparse
import os
import random
import sys
from collections import deque

VERSION = "1.0.0"

MAP_W, MAP_H = 60, 18
FINAL_DEPTH = 5
VIEW_RADIUS = 7
REGEN_EVERY = 8  # the player heals 1 HP every this many turns

WALL, FLOOR, STAIRS = "#", ".", ">"

# glyph: (name, hp, attack, defense, xp, first floor, last floor)
MONSTERS = {
    "r": ("rustmite", 4, 2, 0, 2, 1, 2),
    "s": ("sludgeling", 7, 2, 1, 3, 1, 3),
    "c": ("bramblecat", 9, 3, 1, 5, 2, 3),
    "e": ("echo wisp", 10, 5, 0, 6, 2, 4),
    "k": ("knotwyrm", 18, 7, 3, 10, 3, 5),
    "t": ("tombscribe", 24, 8, 4, 14, 4, 5),
    "x": ("hexling", 28, 10, 4, 18, 5, 5),
}
BOSS_GLYPH = "Q"
BOSS = ("the Quiet", 120, 14, 6, 60)

ITEMS = {
    "H": "healing herb",
    "W": "whetstone blade",
    "A": "ward-plate",
    "E": "elixir of ink",
}

DIRECTIONS = {
    "N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0),
    "NW": (-1, -1), "NE": (1, -1), "SW": (-1, 1), "SE": (1, 1),
}

KEYMAP = {
    "w": "N", "k": "N", "UP": "N", "8": "N",
    "s": "S", "j": "S", "DOWN": "S", "2": "S",
    "a": "W", "h": "W", "LEFT": "W", "4": "W",
    "d": "E", "l": "E", "RIGHT": "E", "6": "E",
    "y": "NW", "7": "NW", "u": "NE", "9": "NE",
    "b": "SW", "1": "SW", "n": "SE", "3": "SE",
    ".": "WAIT", "z": "WAIT", "5": "WAIT", " ": "WAIT",
    ">": "DESCEND", "x": "DESCEND",
    "e": "USE",
    "?": "HELP",
    "q": "QUIT", "Q": "QUIT", "ESC": "QUIT", "\x03": "QUIT",
}


class Creature:
    def __init__(self, glyph, name, hp, atk, df, xp=0, x=0, y=0):
        self.glyph, self.name = glyph, name
        self.hp = self.max_hp = hp
        self.atk, self.df, self.xp = atk, df, xp
        self.x, self.y = x, y


class Player(Creature):
    def __init__(self):
        super().__init__("@", "you", 22, 3, 0)
        self.level = 1
        self.xp = 0
        self.xp_next = 10
        self.gold = 0
        self.herbs = 1
        self.kills = 0


class Game:
    def __init__(self, seed=None):
        self.seed = seed if seed is not None else random.randrange(1_000_000)
        self.rng = random.Random(self.seed)
        self.player = Player()
        self.depth = 1
        self.turn = 0
        self.state = "playing"  # playing, won, dead, quit
        self.death_cause = ""
        self.messages = []
        self.boss_summoned = False
        self.new_floor()
        self.msg("You wake in the Underscript. Everything here is written in glyphs.")
        self.msg("Find the > on each floor and go down. Press ? for help.")

    # ------------------------------------------------------------------ world
    def new_floor(self):
        rng = self.rng
        self.tiles = [[WALL] * MAP_W for _ in range(MAP_H)]
        self.monsters = []
        self.items = {}
        self.seen = set()
        self.visible = set()
        self.stairs = None

        rooms = []
        for _ in range(400):
            if len(rooms) >= 9:
                break
            w, h = rng.randint(5, 12), rng.randint(3, 6)
            x, y = rng.randint(1, MAP_W - w - 2), rng.randint(1, MAP_H - h - 2)
            if any(x - 1 <= ox + ow and ox - 1 <= x + w and
                   y - 1 <= oy + oh and oy - 1 <= y + h for ox, oy, ow, oh in rooms):
                continue
            for yy in range(y, y + h):
                for xx in range(x, x + w):
                    self.tiles[yy][xx] = FLOOR
            if rooms:
                self._corridor(self._center(rooms[-1]), self._center((x, y, w, h)))
            rooms.append((x, y, w, h))
        self.rooms = rooms

        self.player.x, self.player.y = self._center(rooms[0])
        last = self._center(rooms[-1])
        if self.depth < FINAL_DEPTH:
            self.stairs = last
            self.tiles[last[1]][last[0]] = STAIRS
        else:
            name, hp, atk, df, xp = BOSS
            self.monsters.append(Creature(BOSS_GLYPH, name, hp, atk, df, xp, *last))

        kinds = [g for g, m in MONSTERS.items() if m[5] <= self.depth <= m[6]]
        for _ in range(5 + self.depth * 2):
            pos = self._free_cell(rooms[1:])
            if pos:
                self._spawn(rng.choice(kinds), pos)

        loot = ["H"] * rng.randint(1, 3)
        loot += [str(rng.randint(1, 9)) for _ in range(rng.randint(4, 7))]
        if rng.random() < 0.7 or self.depth in (2, 4):
            loot.append("W")
        if rng.random() < 0.6 or self.depth == 3:
            loot.append("A")
        if self.depth >= 3 and rng.random() < 0.5:
            loot.append("E")
        for item in loot:
            pos = self._free_cell(rooms)
            if pos:
                self.items[pos] = item
        self.compute_fov()

    @staticmethod
    def _center(room):
        x, y, w, h = room
        return x + w // 2, y + h // 2

    def _corridor(self, a, b):
        (x1, y1), (x2, y2) = a, b
        if self.rng.random() < 0.5:
            self._hline(x1, x2, y1)
            self._vline(y1, y2, x2)
        else:
            self._vline(y1, y2, x1)
            self._hline(x1, x2, y2)

    def _hline(self, x1, x2, y):
        for x in range(min(x1, x2), max(x1, x2) + 1):
            self.tiles[y][x] = FLOOR

    def _vline(self, y1, y2, x):
        for y in range(min(y1, y2), max(y1, y2) + 1):
            self.tiles[y][x] = FLOOR

    def _free_cell(self, rooms):
        for _ in range(100):
            x, y, w, h = self.rng.choice(rooms)
            pos = (self.rng.randrange(x, x + w), self.rng.randrange(y, y + h))
            if (self.tiles[pos[1]][pos[0]] == FLOOR and pos not in self.items
                    and pos != (self.player.x, self.player.y)
                    and not self.monster_at(*pos)):
                return pos
        return None

    def _spawn(self, glyph, pos):
        name, hp, atk, df, xp, _, _ = MONSTERS[glyph]
        m = Creature(glyph, name, hp, atk, df, xp, *pos)
        self.monsters.append(m)
        return m

    def monster_at(self, x, y):
        for m in self.monsters:
            if m.x == x and m.y == y:
                return m
        return None

    def walkable(self, x, y):
        return 0 <= x < MAP_W and 0 <= y < MAP_H and self.tiles[y][x] != WALL

    # ------------------------------------------------------------- visibility
    def _line_clear(self, x0, y0, x1, y1):
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        x, y = x0, y0
        while (x, y) != (x1, y1):
            if (x, y) != (x0, y0) and self.tiles[y][x] == WALL:
                return False
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy
        return True

    def compute_fov(self):
        px, py, r = self.player.x, self.player.y, VIEW_RADIUS
        vis = set()
        for y in range(max(0, py - r), min(MAP_H, py + r + 1)):
            for x in range(max(0, px - r), min(MAP_W, px + r + 1)):
                if (x - px) ** 2 + (y - py) ** 2 <= r * r + r and self._line_clear(px, py, x, y):
                    vis.add((x, y))
        self.visible = vis
        self.seen |= vis

    # ---------------------------------------------------------------- actions
    def msg(self, text):
        self.messages.append(text)
        del self.messages[:-50]

    def step(self, cmd):
        """Run one player command. Monsters act if the command took a turn."""
        if self.state != "playing":
            return
        acted = False
        if cmd in DIRECTIONS:
            acted = self.try_move(*DIRECTIONS[cmd])
        elif cmd == "WAIT":
            acted = True
        elif cmd == "USE":
            acted = self.use_herb()
        elif cmd == "DESCEND":
            self.descend()
            return
        if acted and self.state == "playing":
            self.turn += 1
            self.monsters_act()
            p = self.player
            if self.turn % REGEN_EVERY == 0 and p.hp < p.max_hp and self.state == "playing":
                p.hp += 1
        self.compute_fov()

    def try_move(self, dx, dy):
        p = self.player
        nx, ny = p.x + dx, p.y + dy
        target = self.monster_at(nx, ny)
        if target:
            self.attack(p, target)
            return True
        if not self.walkable(nx, ny):
            self.msg("A wall of #s blocks the way.")
            return False
        p.x, p.y = nx, ny
        self.pick_up()
        if (nx, ny) == self.stairs:
            self.msg("Stairs lead down. Press > to descend.")
        return True

    def pick_up(self):
        p = self.player
        item = self.items.pop((p.x, p.y), None)
        if item is None:
            return
        if item.isdigit():
            amount = int(item) * self.depth
            p.gold += amount
            self.msg(f"You gather the {item} into your purse: +{amount} gold.")
        elif item == "H":
            p.herbs += 1
            self.msg("You pick up a healing herb (H). Press e to eat one.")
        elif item == "W":
            p.atk += 2
            self.msg(f"A whetstone blade (W)! Attack is now {p.atk}.")
        elif item == "A":
            p.df += 1
            self.msg(f"Ward-plate (A) clicks into place. Defense is now {p.df}.")
        elif item == "E":
            p.max_hp += 5
            p.hp = p.max_hp
            self.msg(f"You drink the elixir of ink (E). Max HP {p.max_hp}, fully healed.")

    def use_herb(self):
        p = self.player
        if p.herbs <= 0:
            self.msg("You have no herbs.")
            return False
        if p.hp >= p.max_hp:
            self.msg("You are already at full health.")
            return False
        p.herbs -= 1
        healed = min(p.max_hp - p.hp, 10 + p.level * 2)
        p.hp += healed
        self.msg(f"You eat a herb and recover {healed} HP.")
        return True

    def descend(self):
        if (self.player.x, self.player.y) != self.stairs:
            self.msg("There are no stairs here.")
            return
        self.depth += 1
        self.new_floor()
        if self.depth == FINAL_DEPTH:
            self.msg("Floor 5. The air is silent. Somewhere below the text, the Quiet waits (Q).")
        else:
            self.msg(f"You descend to floor {self.depth}. The glyphs grow stranger.")

    def attack(self, att, dfn):
        rng = self.rng
        player_attacking = att is self.player
        if rng.random() < 0.1:
            self.msg(f"You miss the {dfn.name}." if player_attacking else f"The {att.name} misses you.")
            return
        dmg = max(1, att.atk + rng.randint(-1, 2) - dfn.df)
        dfn.hp -= dmg
        if player_attacking:
            self.msg(f"You hit the {dfn.name} ({dfn.glyph}) for {dmg}.")
        else:
            self.msg(f"The {att.name} ({att.glyph}) hits you for {dmg}.")
        if dfn.hp <= 0:
            if player_attacking:
                self.kill(dfn)
            else:
                dfn.hp = 0
                self.state = "dead"
                who = att.name if att.glyph == BOSS_GLYPH else ("an " if att.name[0] in "aeiou" else "a ") + att.name
                self.death_cause = f"erased by {who} on floor {self.depth}"
                self.msg("Your glyph fades from the page...")

    def kill(self, m):
        p = self.player
        self.monsters.remove(m)
        p.kills += 1
        if m.glyph == BOSS_GLYPH:
            self.msg("The Quiet unravels into blank space. The world keeps its words.")
            self.state = "won"
            return
        self.msg(f"The {m.name} dissolves into loose letters. +{m.xp} XP.")
        if self.rng.random() < 0.35 and (m.x, m.y) not in self.items and (m.x, m.y) != self.stairs:
            self.items[(m.x, m.y)] = str(self.rng.randint(1, 9))
        self.gain_xp(m.xp)

    def gain_xp(self, amount):
        p = self.player
        p.xp += amount
        while p.xp >= p.xp_next:
            p.xp -= p.xp_next
            p.level += 1
            p.xp_next = 10 + (p.level - 1) * 14
            p.max_hp += 5
            p.atk += 1
            if p.level % 2 == 0:
                p.df += 1
            p.hp = min(p.max_hp, p.hp + p.max_hp // 3)
            self.msg(f"Level up! You are now level {p.level}.")

    def monsters_act(self):
        p = self.player
        for m in list(self.monsters):
            if self.state != "playing":
                return
            dist = max(abs(m.x - p.x), abs(m.y - p.y))
            if dist == 1:
                self.attack(m, p)
                continue
            if dist <= 8 and (m.x, m.y) in self.visible:
                self._step_toward(m, p.x, p.y)
            elif self.rng.random() < 0.3:
                dx, dy = self.rng.choice(list(DIRECTIONS.values()))
                self._try_monster_move(m, m.x + dx, m.y + dy)
        boss = next((m for m in self.monsters if m.glyph == BOSS_GLYPH), None)
        if boss and not self.boss_summoned and boss.hp <= boss.max_hp // 2:
            self.boss_summoned = True
            self.msg("The Quiet shrieks without sound. Two knotwyrms (k) uncoil from the margins!")
            spawned = 0
            for dx, dy in self.rng.sample(list(DIRECTIONS.values()), 8):
                x, y = boss.x + dx, boss.y + dy
                if spawned < 2 and self.walkable(x, y) and not self.monster_at(x, y) and (x, y) != (p.x, p.y):
                    self._spawn("k", (x, y))
                    spawned += 1

    def _step_toward(self, m, tx, ty):
        best, best_d = None, max(abs(m.x - tx), abs(m.y - ty))
        for dx, dy in DIRECTIONS.values():
            nx, ny = m.x + dx, m.y + dy
            d = max(abs(nx - tx), abs(ny - ty)) + 0.01 * (abs(nx - tx) + abs(ny - ty))
            if d < best_d and self.walkable(nx, ny) and not self.monster_at(nx, ny) and (nx, ny) != (tx, ty):
                best, best_d = (nx, ny), d
        if best:
            m.x, m.y = best

    def _try_monster_move(self, m, x, y):
        if self.walkable(x, y) and not self.monster_at(x, y) and (x, y) != (self.player.x, self.player.y):
            m.x, m.y = x, y

    def score(self):
        p = self.player
        return p.gold + p.kills * 10 + self.depth * 100 + (1000 if self.state == "won" else 0)

    # -------------------------------------------------------------- rendering
    def render(self, color=True):
        p = self.player

        def paint(ch, code):
            return f"\x1b[{code}m{ch}\x1b[0m" if color and code else ch

        lines = []
        title = f" GLYPHFALL   Floor {self.depth}/{FINAL_DEPTH}   Turn {self.turn}   Seed {self.seed}"
        lines.append(paint(title, "1;37"))
        for y in range(MAP_H):
            row = []
            for x in range(MAP_W):
                pos = (x, y)
                if pos == (p.x, p.y):
                    row.append(paint("@", "1;97"))
                elif pos in self.visible:
                    m = self.monster_at(x, y)
                    if m:
                        row.append(paint(m.glyph, "1;95" if m.glyph == BOSS_GLYPH else "1;31"))
                    elif pos in self.items:
                        it = self.items[pos]
                        code = "1;33" if it.isdigit() else {"H": "1;32", "E": "1;34"}.get(it, "1;36")
                        row.append(paint(it, code))
                    else:
                        t = self.tiles[y][x]
                        row.append(paint(t, {"#": "37", ".": "90", ">": "1;93"}[t]))
                elif pos in self.seen:
                    row.append(paint(self.tiles[y][x], "2;90"))
                else:
                    row.append(" ")
            lines.append("".join(row))
        filled = round(10 * p.hp / p.max_hp)
        bar = "=" * filled + " " * (10 - filled)
        lines.append(
            f" HP {p.hp:>3}/{p.max_hp:<3}[{bar}]  Lv {p.level}  XP {p.xp}/{p.xp_next}  "
            f"Atk {p.atk}  Def {p.df}  Herbs {p.herbs}  Gold {p.gold}")
        for m in self.messages[-3:]:
            lines.append(" " + m)
        while len(lines) < MAP_H + 5:
            lines.append("")
        return lines


HELP_TEXT = """
 GLYPHFALL - how to play

 Move        w a s d  or  h j k l  or  arrow keys  or  numpad 8 4 2 6
 Diagonals   y u b n  or  numpad 7 9 1 3
 Attack      walk into a monster
 Eat herb    e        (heals you)
 Descend     >        (while standing on the stairs)
 Wait        .  or  z  or  space
 Help        ?
 Quit        q

 The world
   @  you                     #  wall            >  stairs down
   lowercase letters are monsters (r s c e k t x)
   Q  the Quiet, the boss waiting on floor 5
   digits 1-9 are gold: the number is how much (times the floor)
   H  healing herb   W  whetstone blade (+2 attack)
   A  ward-plate (+1 defense)   E  elixir of ink (+5 max HP, full heal)

 Defeat the Quiet on floor 5 to win. You heal slowly over time,
 and you level up from experience. Good luck.
"""

TITLE_TEXT = r"""

        ####   #     #   #  ####   #  #  ####   ###   #     #
       #       #      # #   #   #  #  #  #     #   #  #     #
       #  ##   #       #    ####   ####  ###   #####  #     #
       #   #   #       #    #      #  #  #     #   #  #     #
        ###    #####   #    #      #  #  #     #   #  ##### #####

          The world was written one glyph at a time.
          Now the Quiet is erasing it from the bottom up.

          Go down five floors. Silence the Quiet.

                  Press any key to begin  (? for help)
"""


# ------------------------------------------------------------------ terminal
def read_key():
    """Read one keypress without waiting for Enter."""
    if os.name == "nt":
        import msvcrt
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            return {"H": "UP", "P": "DOWN", "K": "LEFT", "M": "RIGHT"}.get(msvcrt.getwch(), "")
        return "ESC" if ch == "\x1b" else ch
    import select
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = os.read(fd, 1).decode(errors="ignore")
        if ch == "\x1b":
            if select.select([fd], [], [], 0.05)[0]:
                seq = os.read(fd, 2).decode(errors="ignore")
                return {"[A": "UP", "[B": "DOWN", "[C": "RIGHT", "[D": "LEFT"}.get(seq, "")
            return "ESC"
        return ch
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def draw(lines, live):
    if live:
        sys.stdout.write("\x1b[H" + "".join(line + "\x1b[K\n" for line in lines) + "\x1b[J")
    else:
        sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()


def play_live(game, color):
    sys.stdout.write("\x1b[?25l\x1b[2J")
    try:
        draw(TITLE_TEXT.splitlines(), True)
        if read_key() == "?":
            draw(HELP_TEXT.splitlines() + ["", " Press any key to start."], True)
            read_key()
        sys.stdout.write("\x1b[2J")
        while game.state == "playing":
            draw(game.render(color), True)
            key = read_key()
            cmd = KEYMAP.get(key) or KEYMAP.get(key.lower(), None)
            if cmd == "QUIT":
                draw(game.render(color) + [" Really quit? (y/n)"], True)
                if read_key().lower() == "y":
                    game.state = "quit"
            elif cmd == "HELP":
                sys.stdout.write("\x1b[2J")
                draw(HELP_TEXT.splitlines() + ["", " Press any key to return."], True)
                read_key()
                sys.stdout.write("\x1b[2J")
            elif cmd:
                game.step(cmd)
        draw(game.render(color), True)
    finally:
        sys.stdout.write("\x1b[?25h\n")
        sys.stdout.flush()


def play_lines(game, color):
    """Fallback mode: type commands and press Enter. 'dddd' moves right 4 times."""
    print(TITLE_TEXT)
    print(HELP_TEXT)
    print(" Line mode: type one or more command keys, then press Enter.\n")
    while game.state == "playing":
        draw(game.render(color), False)
        try:
            line = input(" > ")
        except EOFError:
            game.state = "quit"
            break
        for key in line.strip() or ".":
            cmd = KEYMAP.get(key)
            if cmd == "QUIT":
                game.state = "quit"
            elif cmd == "HELP":
                print(HELP_TEXT)
            elif cmd:
                game.step(cmd)
            if game.state != "playing":
                break
    draw(game.render(color), False)


def main(argv=None):
    parser = argparse.ArgumentParser(description="GLYPHFALL: a text-based RPG made of letters and numbers.")
    parser.add_argument("--seed", type=int, help="play a specific world (same seed, same dungeon)")
    parser.add_argument("--no-color", action="store_true", help="plain text, no colors")
    parser.add_argument("--line", action="store_true", help="type commands and press Enter instead of single keys")
    parser.add_argument("--version", action="version", version=f"Glyphfall {VERSION}")
    args = parser.parse_args(argv)

    if os.name == "nt":
        os.system("")  # turns on ANSI escape codes in the Windows console
    game = Game(args.seed)
    color = not args.no_color
    if args.line or not sys.stdin.isatty():
        play_lines(game, color)
    else:
        play_live(game, color)

    print()
    if game.state == "won":
        print(" You silenced the Quiet. The world keeps its words. YOU WIN!")
    elif game.state == "dead":
        print(f" You were {game.death_cause}.")
    else:
        print(" You set down the quill for now.")
    p = game.player
    print(f" Level {p.level}, {p.kills} monsters defeated, {p.gold} gold, reached floor {game.depth}.")
    print(f" Final score: {game.score()}   (seed {game.seed})\n")


if __name__ == "__main__":
    main()
