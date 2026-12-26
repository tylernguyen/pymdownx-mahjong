"""Tenhou logs shared by the paifu tests."""

import json
import re
import urllib.parse

from pymdownx_mahjong.paifu import default_event

# M-League 2026-10-01, match 1, South 2: the dealer (seat 1) wins by tsumo. The step before the
# winning draw is the docs' "M-League 26-27 10/1" table.
EXAMPLE_LINK = "https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E5%8D%97%EF%BC%92%E5%B1%800%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B5%2C0%2C0%5D%2C%5B17300%2C23800%2C41000%2C17900%5D%2C%5B42%5D%2C%5B%5D%2C%5B42%2C31%2C31%2C32%2C33%2C36%2C25%2C25%2C26%2C27%2C47%2C11%2C18%5D%2C%5B41%2C39%2C16%2C34%2C13%2C37%2C31%2C18%2C34%2C45%2C17%2C27%2C26%5D%2C%5B11%2C60%2C41%2C42%2C47%2C13%2C25%2C%22r16%22%2C60%2C60%2C60%2C60%2C60%5D%2C%5B43%2C43%2C41%2C41%2C46%2C44%2C21%2C14%2C15%2C51%2C19%2C36%2C38%5D%2C%5B41%2C21%2C29%2C32%2C45%2C38%2C19%2C%22c161451%22%2C38%2C22%2C29%2C29%2C21%5D%2C%5B44%2C19%2C60%2C46%2C60%2C32%2C60%2C15%2C36%2C60%2C60%2C60%5D%2C%5B23%2C24%2C52%2C27%2C11%2C14%2C42%2C33%2C36%2C37%2C39%2C47%2C47%5D%2C%5B45%2C12%2C16%2C26%2C24%2C%2247p4747%22%2C12%2C11%2C14%2C46%2C%22c222324%22%2C28%2C44%5D%2C%5B11%2C42%2C39%2C45%2C33%2C16%2C14%2C24%2C11%2C60%2C14%2C60%2C60%5D%2C%5B35%2C39%2C21%2C22%2C25%2C26%2C28%2C31%2C43%2C46%2C12%2C13%2C14%5D%2C%5B12%2C43%2C28%2C29%2C22%2C32%2C16%2C%22c242526%22%2C33%2C45%2C15%2C13%2C53%5D%2C%5B39%2C31%2C46%2C12%2C35%2C60%2C60%2C28%2C13%2C60%2C14%2C28%2C29%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B-7000%2C19000%2C-6000%2C-6000%5D%2C%5B1%2C1%2C1%2C%22%E8%B7%B3%E6%BA%806000%E7%82%B9%22%5D%5D%5D%5D%7D"

EXAMPLE_NAMES = ("佐々木寿人", "渡辺太", "三浦智博", "竹内元太")
# The same players in romaji, as the docs' table names them.
EXAMPLE_ROMAJI = ("Hisato Sasaki", "Futoshi Watanabe", "Tomohiro Miura", "Genta Takeuchi")


def make_log(rounds, names=("A", "B", "C", "D"), title=("Test game",)):
    """A tenhou JSON log."""
    return {"title": list(title), "name": list(names), "rule": {"aka": 1}, "log": rounds}


def paifu_json(html):
    """The JSON a rendered viewer embeds for mahjong.js, as it is: each step after a round's first
    has only what changed."""
    return json.loads(re.search(r'class="mahjong-paifu-data">(.*?)</script>', html).group(1))


def paifu_data(html):
    """The JSON a rendered viewer embeds for mahjong.js, with every step in full."""
    data = paifu_json(html)
    for rnd in data["rounds"]:
        steps, before = [], {"s": [{}] * len(rnd["s"][0]["s"])}
        for change in rnd["s"]:
            seats = [{**seat, **diff} for seat, diff in zip(before["s"], change["s"], strict=True)]
            step = {**before, **change, "s": seats}
            # A draw's or discard's usual words are left out, for mahjong.js to write back.
            if "e" not in change and step["t"] in ("draw", "discard"):
                step["e"] = default_event(step, data["names"], data["tiles"])
            steps.append(step)
            before = step
        rnd["s"] = steps
    return data


def link_for(log):
    """A tenhou.net/6 link for a log."""
    return "https://tenhou.net/6/#json=" + urllib.parse.quote(json.dumps(log, ensure_ascii=False))


# East 1: seat 0 declares an ankan of 1m and a daiminkan of seat 3's 1s, seat 2 pons seat 1's 1p
# and adds a fourth, then seat 3 declares riichi with East and seat 0 rons it.
KAN_ROUND = [
    [0, 0, 0],
    [25000, 25000, 25000, 25000],
    [15, 16, 17, 18],
    [19],
    [11, 11, 11, 31, 31, 31, 41, 41, 12, 13, 14, 15, 16],
    [11, 19, "m31313131", 39],
    ["111111a11", 60, 0, 60],
    [12, 13, 14, 15, 16, 17, 18, 22, 23, 24, 25, 26, 27],
    [21, 22],
    [60, 60],
    [21, 21, 45, 32, 33, 34, 35, 36, 37, 42, 43, 44, 46],
    ["p212121", 21, 29],
    [45, "k21212121", 60],
    [32, 33, 34, 35, 36, 37, 38, 42, 43, 44, 46, 47, 47],
    [31, 41],
    [60, "r41"],
    ["和了", [12000, 0, 0, -12000], [0, 3, 0, "満貫12000点", "役牌 東(1飜)", "嶺上開花(1飜)"]],
]

# East 2, 1 honba, a riichi stick on the table: seat 1 declares riichi, seat 2 draws and
# discards, then the round ends in an exhaustive draw.
DRAW_ROUND = [
    [1, 1, 1],
    [20000, 31000, 25000, 23000],
    [21],
    [],
    [41, 41, 42, 42, 43, 43, 44, 44, 45, 45, 46, 46, 47],
    [],
    [],
    [11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 24],
    [19],
    ["r60"],
    [31, 32, 33, 34, 35, 36, 37, 38, 39, 25, 26, 27, 28],
    [29],
    [60],
    [11, 12, 13, 14, 15, 16, 17, 18, 31, 32, 33, 34, 35],
    [],
    [],
    ["流局", [-1500, 1500, 1500, -1500]],
]

# East 3: the dealer (seat 2) draws and declares nine terminals.
ABORT_ROUND = [
    [2, 0, 1],
    [20000, 30000, 26500, 22500],
    [22],
    [],
    [12, 13, 14, 15, 16, 17, 18, 21, 22, 23, 24, 25, 26],
    [],
    [],
    [12, 13, 14, 15, 16, 17, 18, 21, 22, 23, 24, 25, 26],
    [],
    [],
    [11, 19, 21, 29, 31, 39, 41, 42, 43, 44, 45, 46, 22],
    [47],
    [],
    [32, 33, 34, 35, 36, 37, 38, 27, 28, 32, 33, 34, 35],
    [],
    [],
    ["九種九牌"],
]


# East 3 again (one riichi stick left from earlier rounds): seats 2 and 3 declare riichi with the
# tile they draw, then the round ends in a draw with both tenpai.
RIICHI_ROUND = [list(entry) for entry in ABORT_ROUND]
for _seat, _tile in ((2, 47), (3, 11)):
    RIICHI_ROUND[5 + 3 * _seat], RIICHI_ROUND[6 + 3 * _seat] = [_tile], ["r60"]
RIICHI_ROUND[-1] = ["流局", [-1500, -1500, 1500, 1500]]
