# GLYPHFALL

A text-based RPG where the whole world is made of letters and numbers.

The world was written into being one glyph at a time. Now something called **the Quiet** is erasing it from the bottom up. Go down five floors of the Underscript, grow stronger, and silence the Quiet before it silences everything.

```
 GLYPHFALL   Floor 2/5   Turn 193   Seed 11

     ####  ##########
   ....... #........#     ###########
   .......##........#     #..........#
   .................#######..........##
   ....................................
   .......#################..........#
    ......                #..........#
    ######                ######.##      ###.#
                      ######## #.#      .......
            ###########......###.#######.......
      ....................>............@.2.....
      ...........................#######c......
      .......#####################      .......
        #####                            ####

 HP  21/27 [========  ]  Lv 2  XP 19/24  Atk 4  Def 1  Herbs 2  Gold 61
 You hit the rustmite (r) for 6.
 The rustmite dissolves into loose letters. +2 XP.
 Stairs lead down. Press > to descend.
```

## Play in your browser

`index.html` is a browser version of the same game, with on-screen arrow buttons for phones and tablets and keyboard controls on a computer. Open it in any browser, no install needed. If the repo is public, GitHub Pages can serve it: in the repo's Settings, open Pages and pick the `main` branch.

## How to run it in a terminal

You need Python 3.8 or newer. Nothing else to install.

```bash
git clone https://github.com/Natte-Latte/glyphfall.git
cd glyphfall
python3 glyphfall.py
```

On Windows, use `python glyphfall.py` in Windows Terminal or PowerShell.

Options:

| Option | What it does |
| --- | --- |
| `--seed 1234` | Play a specific world. The same seed always builds the same dungeon. |
| `--no-color` | Plain text with no colors. |
| `--line` | Type commands and press Enter, instead of single key presses. `dddd` moves right four times. Useful if your terminal doesn't pass single keys through. |

## How to play

| Action | Keys |
| --- | --- |
| Move | `w a s d`, `h j k l`, arrow keys, or numpad `8 4 2 6` |
| Move diagonally | `y u b n`, or numpad `7 9 1 3` |
| Attack | Walk into a monster |
| Eat a healing herb | `e` |
| Go down stairs | `>` while standing on `>` |
| Wait a turn | `.`, `z` or space |
| Help | `?` |
| Quit | `q` |

### The world

| Glyph | Meaning |
| --- | --- |
| `@` | You |
| `#` | Wall |
| `.` | Floor |
| `>` | Stairs down |
| `1`-`9` | Gold. The digit is how much, multiplied by the floor number |
| `H` | Healing herb. Carried, eat it with `e` |
| `W` | Whetstone blade, +2 attack |
| `A` | Ward-plate, +1 defense |
| `E` | Elixir of ink, +5 max HP and a full heal |
| `r s c e k t x` | Monsters: rustmite, sludgeling, bramblecat, echo wisp, knotwyrm, tombscribe, hexling |
| `Q` | The Quiet, waiting on floor 5 |

### Rules

- You only see what's within your sight. Places you've already seen stay on the map, dimmed.
- Monsters that spot you will chase you. Deeper floors have tougher monsters.
- Defeating monsters gives experience. Leveling up raises your max HP and attack, and every second level your defense.
- You heal 1 HP every 8 turns, and herbs heal more the higher your level.
- Defeat the Quiet on floor 5 to win. If your HP reaches 0, the game is over.
- Your score counts gold, monsters defeated, the deepest floor you reached, and a big bonus for winning.

Tip: the Quiet calls for help when it's badly hurt, so go into that fight with herbs in your pocket.

## Running the tests

```bash
python3 -m unittest discover -s tests
```

The tests check that every floor is fully connected, that the rules work, and that a simple automated player can finish and win games.
