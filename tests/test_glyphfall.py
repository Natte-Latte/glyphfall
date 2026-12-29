import os
import sys
import unittest
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import glyphfall as gf  # noqa: E402


def bot_command(g):
    """A simple automated player, used to check that games finish and can be won."""
    p = g.player
    if p.hp < p.max_hp * 0.45 and p.herbs > 0:
        return "USE"
    for m in g.monsters:
        dx, dy = m.x - p.x, m.y - p.y
        if max(abs(dx), abs(dy)) == 1:
            return next(k for k, v in gf.DIRECTIONS.items() if v == (dx, dy))
    if p.hp < p.max_hp * 0.6 and not any((m.x, m.y) in g.visible for m in g.monsters):
        return "WAIT"
    targets = {(m.x, m.y) for m in g.monsters} | set(g.items)
    if not targets and g.stairs:
        if (p.x, p.y) == g.stairs:
            return "DESCEND"
        targets = {g.stairs}
    start = (p.x, p.y)
    prev = {start: None}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        if cur in targets and cur != start:
            while prev[cur] != start:
                cur = prev[cur]
            d = (cur[0] - start[0], cur[1] - start[1])
            return next(k for k, v in gf.DIRECTIONS.items() if v == d)
        for dx, dy in gf.DIRECTIONS.values():
            nxt = (cur[0] + dx, cur[1] + dy)
            if nxt not in prev and g.walkable(*nxt):
                if g.monster_at(*nxt) and nxt not in targets:
                    continue
                prev[nxt] = cur
                queue.append(nxt)
    return "WAIT"


def play_bot_game(seed, max_turns=6000):
    g = gf.Game(seed)
    steps = 0
    while g.state == "playing" and steps < max_turns:
        g.step(bot_command(g))
        steps += 1
    return g


def reachable(g):
    start = (g.player.x, g.player.y)
    seen = {start}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for dx, dy in gf.DIRECTIONS.values():
            n = (x + dx, y + dy)
            if n not in seen and g.walkable(*n):
                seen.add(n)
                queue.append(n)
    return seen


class WorldTests(unittest.TestCase):
    def test_every_floor_is_connected(self):
        for seed in range(40):
            g = gf.Game(seed)
            for depth in range(1, gf.FINAL_DEPTH + 1):
                g.depth = depth
                g.new_floor()
                cells = reachable(g)
                floor = {(x, y) for y in range(gf.MAP_H) for x in range(gf.MAP_W) if g.walkable(x, y)}
                self.assertEqual(cells, floor, f"seed {seed} depth {depth}")
                for m in g.monsters:
                    self.assertIn((m.x, m.y), cells)
                for pos in g.items:
                    self.assertIn(pos, cells)
                if depth < gf.FINAL_DEPTH:
                    self.assertIn(g.stairs, cells)
                else:
                    self.assertIsNone(g.stairs)
                    self.assertEqual(sum(m.glyph == gf.BOSS_GLYPH for m in g.monsters), 1)

    def test_world_is_letters_numbers_and_ascii(self):
        g = gf.Game(1)
        for line in g.render(color=False):
            self.assertTrue(all(32 <= ord(c) < 127 for c in line), line)

    def test_same_seed_same_world(self):
        a, b = gf.Game(42), gf.Game(42)
        self.assertEqual(a.tiles, b.tiles)
        self.assertEqual(a.items, b.items)


class RulesTests(unittest.TestCase):
    def setUp(self):
        self.g = gf.Game(7)
        self.g.monsters.clear()
        self.g.items.clear()

    def place_monster(self, glyph="r"):
        p = self.g.player
        for dx, dy in gf.DIRECTIONS.values():
            if self.g.walkable(p.x + dx, p.y + dy):
                m = self.g._spawn(glyph, (p.x + dx, p.y + dy))
                return m, next(k for k, v in gf.DIRECTIONS.items() if v == (dx, dy))
        self.fail("no free neighbour")

    def test_attacking_kills_and_gives_xp(self):
        m, direction = self.place_monster("r")
        for _ in range(20):
            if m not in self.g.monsters:
                break
            self.g.step(direction)
        self.assertNotIn(m, self.g.monsters)
        self.assertEqual(self.g.player.kills, 1)
        self.assertGreater(self.g.player.xp, 0)

    def test_level_up(self):
        p = self.g.player
        self.g.gain_xp(p.xp_next)
        self.assertEqual(p.level, 2)
        self.assertEqual(p.max_hp, 27)

    def test_herb_heals(self):
        p = self.g.player
        p.hp = 5
        self.g.step("USE")
        self.assertGreater(p.hp, 5)
        self.assertEqual(p.herbs, 0)

    def test_gold_digit_scales_with_floor(self):
        p = self.g.player
        self.g.depth = 3
        self.g.items[(p.x, p.y)] = "7"
        self.g.pick_up()
        self.assertEqual(p.gold, 21)

    def test_walls_block_without_using_a_turn(self):
        p = self.g.player
        p.x, p.y = 0, 0
        self.g.try_move(-1, 0)
        self.assertEqual((p.x, p.y), (0, 0))

    def test_death_ends_game(self):
        p = self.g.player
        p.hp = 1
        p.df = -50
        m, _ = self.place_monster("x")
        for _ in range(20):
            self.g.step("WAIT")
        self.assertEqual(self.g.state, "dead")
        self.assertIn("hexling", self.g.death_cause)

    def test_descend_only_on_stairs(self):
        self.g.step("DESCEND")
        self.assertEqual(self.g.depth, 1)
        p = self.g.player
        p.x, p.y = self.g.stairs
        self.g.step("DESCEND")
        self.assertEqual(self.g.depth, 2)

    def test_killing_boss_wins(self):
        g = self.g
        g.depth = gf.FINAL_DEPTH
        g.new_floor()
        boss = next(m for m in g.monsters if m.glyph == gf.BOSS_GLYPH)
        g.kill(boss)
        self.assertEqual(g.state, "won")


class PlaythroughTests(unittest.TestCase):
    def test_games_finish_and_can_be_won(self):
        results = [play_bot_game(seed) for seed in range(30)]
        self.assertTrue(all(g.state in ("won", "dead") for g in results))
        self.assertGreater(sum(g.state == "won" for g in results), 0)


if __name__ == "__main__":
    unittest.main()
