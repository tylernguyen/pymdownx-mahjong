---
icon: octicons/markdown-16
---

# PyMdown Mahjong

```mahjong
19p19s19m1234567Xz
```

> [!warning] LLM Assistance
> This project was written with assistance from :simple-claude:{ .claude } Claude. If that's a deal-breaker for you, I understand.

## Purpose

PyMdown Mahjong is an extension for Python Markdown that aids writing Mahjong content. Designed and tested for Zensical, the extension offers:

- Inline rendering of individual Mahjong tiles and melds.
- Figure rendering of a __complete__ game state: multiple hands, discards, scores, dora, round, and seat information.
- Figure rendering of an individual Mahjong hand (including melds), with discards and accompanying information.
- Adaptive tile assets, with customizations for tile back and background color. 

## Installation

> [!warning] Dependency
> [SuperFences](https://facelessuser.github.io/pymdown-extensions/extensions/superfences/) :lucide-arrow-up-right: from PyMdown Extensions.

```bash
pip install pymdownx-mahjong
```

- Copy [mahjong.css :lucide-arrow-up-right:](https://github.com/tylernguyen/pymdownx-mahjong/releases) to `stylesheets/`.
- Copy [mahjong.js :lucide-arrow-up-right:](https://github.com/tylernguyen/pymdownx-mahjong/releases) to `javascripts/`.

=== "`zensical.toml`"

    ```toml
    [project.markdown_extensions.pymdownx_mahjong]
    theme = "auto"
    closed_kan_style = "outer"
    tile_back_color = "#e7b246"
    table_color = ""
    [project.markdown_extensions.pymdownx.superfences]
    custom_fences = [
      { name = "mahjong", class = "mahjong", format = "pymdownx_mahjong.superfences_formatter" }
    ]

    [project]
    extra_css = ["stylesheets/mahjong.css"]
    extra_javascript = ["javascripts/mahjong.js"]
    ```

=== "`mkdocs.yml`"

    ```yaml
    markdown_extensions:
      - pymdownx_mahjong:
          theme: auto
          closed_kan_style: outer
          tile_back_color: "#e7b246"
          table_color: ""
      - pymdownx.superfences:
          custom_fences:
            - name: mahjong
              class: mahjong
              validator: !!python/name:pymdownx_mahjong.superfences_validator
              format: !!python/name:pymdownx_mahjong.superfences_formatter

    extra_css:
      - stylesheets/mahjong.css

    extra_javascript:
      - javascripts/mahjong.js
    ```


> [!note]
> Register `pymdownx_mahjong` alongside SuperFences even if you only use fenced blocks. The extension supplies the fence's `theme`, `closed_kan_style`, `tile_back_color` and `table_color`, and emits each tile's artwork once per page. Without it, every block embeds its own copy, producing duplicate element IDs.

### Configuration

| Key              | Type | Options         | Default | Description                                                         |
|------------------|------|-----------------|---------|---------------------------------------------------------------------|
| theme            | str  | `auto` `light` `dark` | `auto` |  |
| enable_inline    | bool | `true` `false`  | `true`  | render `:1m:` and `` `mj:` `` inline syntax |
| closed_kan_style | str  | `outer` `inner` | `outer` | `outer`: back, front, front, back `inner`: front, back, back, front |
| tile_back_color  | str  | CSS color       | `#e7b246` | color of tiles' backs, e.g. `#2e7d6b` |
| table_color      | str  | CSS color       | transparent | color of tablecloth, e.g. `#2b7a78` |


## Basic Syntax

### Tile Syntax

The extension uses standard MPSZ notation, and extends on it with the __Xz__ notation for an unknown tile.

| Syntax | Tile                 | Render   |
| -------- | -------------------- | -------------- |
| `1m`, `2m`, ...  | Manzu        | :1m: :2m: :3m: |
| `1p`, `2p`, ...  | Pinzu        | :1p: :2p: :3p: |
| `1s`, `2s`, ...  | Souzu        | :1s: :2s: :3s: |
| `0m` `0p` `0s`   | Akadora      | :0m: :0p: :0s: |
| `1z`     | Ton / East           | :1z:           |
| `2z`     | Nan / South          | :2z:           |
| `3z`     | Sha / West           | :3z:           |
| `4z`     | Pei / North          | :4z:           |
| `5z`     | Haku / White Dragon  | :5z:           |
| `6z`     | Hatsu / Green Dragon | :6z:           |
| `7z`     | Chun / Red Dragon    | :7z:           |
| `Xz`     | Unknown              | :Xz:           |

### Meld Syntax

- Parenthesis `()` for open melds. `<` `^` `>` to indicate direction of meld.
- Brackets `[]` for closed melds.
- `+` in a Pon to indicate an added Kan.

| Syntax                              | Description | Render                                       |
|-------------------------------------|-------------|----------------------------------------------|
| `(046m<)` `(978p<)`                 | Chi         | `mj:(046m<)` `mj:(978p<)`                    |
| `(550m<)` `(505p^)` `(055s>)`       | Pon         | `mj:(550m<)` `mj:(505p^)` `mj:(055s>)`       |
| `[5555m]` `[0555p]`                 | Closed Kan  | `mj:[5555m]` `mj:[0555p]`                    |
| `(555+0m<)` `(550+5p^)` `(550+5s>)` | Added Kan   | `mj:(555+0m<)` `mj:(550+5p^)` `mj:(550+5s>)` |

### Discard Syntax

Add `discards:` to a block to render a discard pile above the hand.

| Syntax | Title                         | Example |
| ------ | ----------------------------- | ------- |
| `r`    | Riichi marker (sideway)       | `r1m`   |
| `t`    | Tsumogiri (dimmed)            | `t1m`   |
| `c`    | Called by another player      | `c1m`   |

Syntax can be combined, `rt5p` is tsumogiri riichi, `cr5p` is a riichi tile that has been called.

Every discard after the riichi tile is tsumogiri, so it's dimmed without needing `t`.

Discards can be single-line or formatted into multi-indented lines for easier reference.

````markdown
```mahjong
discards: 4z 9m t9p 6z t5z 2s t9m 5m 6s tc2p t9p t9p 1m 9m 4m 5z
```
````

````markdown
```mahjong
discards: 
  4z 9m t9p 6z t5z 2s
  t9m 5m 6s tc2p t9p t9p
  1m 9m 4m 5z
```
````

## Inline Syntax

Render tiles inline individually by using their shortname, e.g. `:1p:` will render as :1p:.

Additionally, you can render tile groups or entire hand inline using the prefix `mj:`. 

``mj:(123m<)(111z^) 456789m`` will render `mj:(123m<)(111z^) 456789m`.

## Figure Syntax

Figures are written in a `mahjong` fenced code block, with additional options to convey info.

- default hand can be written without an option but also accepts `hand` as an option.
- `dora`: renders dora indicator(s) as a dead-wall block.
- `riichi`: indicate number of riichi sticks in the pot.
- `round`: round wind and hand number, e.g. `S2`. Can include the honba instead of a `honba` option, e.g. `S2-1`.
- `honba`: if honba info is not written in round, this can explicitly set it
- `remaining`: indicate live tiles remaining in the wall. A full table render counts them automatically; `disabled` turns the count off.
- `seat` and `score`: wind marker and score. Score shows delta from starting on hover, and on a table a card of its gap to each other player. It also supports loans, `7000(10000)` is 7000 after borrowing 10000. The loan shows beside the delta on hover.
- `name`: the player's name, shown under the score.
- `starting_score`: what every player in the figure started with, `25000` by default.
- `title`: title for the rendered figure.

````markdown
```mahjong
5511122z [3333z] (444+4z>)
draw: 2z
discards: 123456m123456p123456s567z
round: S2
remaining: 2
score: 20000
dora: 0m 0p 0s
riichi: 1
honba: 1
seat: east
title: Daisuushii Tsuuiisou
```
````

```mahjong
5511122z [3333z] (444+4z>)
draw: 2z
discards: 123456m123456p123456s567z
round: S2
remaining: 2
score: 20000
dora: 0m 0p 0s
riichi: 1
honba: 1
seat: east
title: Daisuushii Tsuuiisou
```

### Additional Figure Syntax

To render a complete board-state, `hand`, `draw`, `discards`, `seat`, `score`, and `name` can be affixed with `kami.`, `shimo.`, and `toimen.`;

Other players' seat wind are automatically generated from any `seat`. Likewise, round wind marker placement is generated from `seat` and `round`.

A full table counts the tiles left in the wall from the discards, melds, and kans. Each called tile needs a `c` marker in the discard pile, or the figure reports an error. Write a number to set the count yourself, or `remaining: disabled` to leave it out.

````markdown
```mahjong
title: M-League 26-27 10/1 Table A, Match 1
round: S2
dora: 2z
hand: 11p888s11133z (640m<)
draw: 1p
discards: 
  4z 9m t9p 6z t5z 2s
  t9m 5m 6s tc2p t9p t9p
seat: east
score: 23800
name: Futoshi Watanabe
riichi: 1
honba: 0
shimo.score: 41000
shimo.name: Tomohiro Miura
shimo.hand: (234p<) (777z^)
shimo.discards: 
  1m 2z 9s 5z 3s 6m
  4m c4p 1m t6z 4m t8p
  t4z
toimen.score: 17900
toimen.name: Genta Takeuchi
toimen.hand: (456p<)
toimen.discards: 
  9s 1s 6z 2m 5s t2s
  t6m 8p 3m t5z 4m 8p
  9p
kami.score: 16300
kami.name: Hisato Sasaki
kami.discards: 
  1m t9s 1z 2z c7z 3m
  5p rc6m rt4s t5z t7m t7p
  t6p
```
````

```mahjong
title: M-League 26-27 10/1 Table A, Match 1
round: S2
dora: 2z
hand: 11p888s11133z (640m<)
draw: 1p
discards: 
  4z 9m t9p 6z t5z 2s
  t9m 5m 6s tc2p t9p t9p
seat: east
score: 23800
name: Futoshi Watanabe
riichi: 1
honba: 0
shimo.score: 41000
shimo.name: Tomohiro Miura
shimo.hand: (234p<) (777z^)
shimo.discards: 
  1m 2z 9s 5z 3s 6m
  4m c4p 1m t6z 4m t8p
  t4z
toimen.score: 17900
toimen.name: Genta Takeuchi
toimen.hand: (456p<)
toimen.discards: 
  9s 1s 6z 2m 5s t2s
  t6m 8p 3m t5z 4m 8p
  9p
kami.score: 16300
kami.name: Hisato Sasaki
kami.discards: 
  1m t9s 1z 2z c7z 3m
  5p rc6m rt4s t5z t7m t7p
  t6p
```

## Paifu Viewer Syntax

| Key | Default | Description |
|---|---|---|
| `paifu` |  | tenhou log link (`https://tenhou.net/0/?log=...`) <br> tenhou /5/ or /6/ json link(s), (`https://tenhou.net/5/?json=...`) |
| `pov` | `0` <br> tenhou's `tw` | `0`-`3` (`0` is the E1 dealer) <br> player's name (from `names` or the log) |
| `round` | `E1` or earliest | round shown first, e.g. `E1`, `South 2`, `南二-1` |
| `open` | `true` | whether other hands are shown/hidden |
| `tsumogiri` | `true` | whether tsumogiri discards are marked (dimmed) |
| `title` | the log's title | title for the rendered figure; `""` hides it |
| `names` | the log's names | for overriding the log' player names, comma-separated in seat order |

### Notes

Notes live below `---` within the block, and are marked by their corresponding round and step.

```text
E1 1: Good luck, have fun!.
南二 105: Futoshi Watanabe (oya) haneman tsumo,
    taking the lead.
```

- The round can be written as the round menu shows it (`南二`, `南二-1` for 1 honba) or in English (`S2`, `South 2`, `S2-1`).
- The round can be left out when the log has only one (`63: ...`).
- An indented line continues the note above it.
- Notes take inline Markdown: **bold**, links, and inline tiles like `:6m:`.

````markdown
```mahjong
paifu:
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
  https://tenhou.net/5/#json=%7B%22title%22...
pov: 1
names: Hisato Sasaki, Futoshi Watanabe, Tomohiro Miura, Genta Takeuchi
---
E1 1: Good luck, have fun!.
南二 105: Futoshi Watanabe (oya) haneman tsumo,
    taking the lead.
```
````

```mahjong
paifu:
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E6%9D%B1%EF%BC%91%E5%B1%800%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B0%2C0%2C0%5D%2C%5B25000%2C25000%2C25000%2C25000%5D%2C%5B39%5D%2C%5B39%5D%2C%5B16%2C16%2C17%2C18%2C42%2C21%2C23%2C25%2C27%2C28%2C47%2C32%2C34%5D%2C%5B36%2C39%2C12%2C43%2C31%2C51%2C18%2C21%2C47%2C29%2C23%2C47%2C27%2C36%2C17%2C45%2C41%2C19%5D%2C%5B42%2C60%2C60%2C60%2C47%2C31%2C32%2C18%2C60%2C34%2C36%2C60%2C23%2C60%2C%22r23%22%2C60%2C60%2C60%5D%2C%5B12%2C13%2C14%2C15%2C45%2C31%2C32%2C33%2C35%2C35%2C37%2C21%2C27%5D%2C%5B31%2C34%2C44%2C13%2C29%2C24%2C43%2C19%2C38%2C38%2C22%2C42%2C38%2C24%2C44%2C37%2C11%2C26%5D%2C%5B21%2C45%2C60%2C27%2C60%2C60%2C60%2C60%2C35%2C60%2C60%2C32%2C60%2C60%2C42%2C44%2C%22r37%22%2C60%5D%2C%5B22%2C23%2C25%2C24%2C26%2C33%2C34%2C36%2C38%2C14%2C15%2C41%2C42%5D%2C%5B11%2C29%2C31%2C28%2C46%2C39%2C18%2C46%2C36%2C12%2C17%2C%22c323334%22%2C23%2C%22c242526%22%2C26%2C33%2C45%5D%2C%5B41%2C11%2C29%2C42%2C60%2C60%2C60%2C28%2C31%2C60%2C60%2C38%2C60%2C46%2C23%2C22%2C60%5D%2C%5B24%2C52%2C27%2C28%2C29%2C32%2C53%2C37%2C11%2C13%2C16%2C21%2C19%5D%2C%5B46%2C43%2C22%2C41%2C47%2C43%2C32%2C45%2C28%2C44%2C15%2C41%2C%22c232452%22%2C12%2C18%2C37%2C44%5D%2C%5B19%2C21%2C46%2C60%2C22%2C47%2C16%2C60%2C60%2C60%2C32%2C60%2C32%2C15%2C60%2C60%2C60%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B5900%2C-4900%2C0%2C0%5D%2C%5B0%2C1%2C0%2C%2240%E7%AC%A62%E9%A3%9C3900%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E6%9D%B1%EF%BC%91%E5%B1%801%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B0%2C1%2C0%5D%2C%5B29900%2C20100%2C25000%2C25000%5D%2C%5B24%5D%2C%5B37%5D%2C%5B13%2C16%2C32%2C33%2C34%2C36%2C37%2C22%2C27%2C27%2C27%2C29%2C42%5D%2C%5B34%2C44%2C43%2C38%2C26%2C37%2C32%2C44%2C14%2C11%2C13%2C34%2C13%5D%2C%5B42%2C60%2C60%2C22%2C29%2C13%2C16%2C60%2C37%2C14%2C60%2C11%2C60%5D%2C%5B11%2C14%2C14%2C51%2C17%2C45%2C45%2C32%2C33%2C35%2C25%2C26%2C26%5D%2C%5B34%2C27%2C43%2C12%2C41%2C44%2C36%2C41%2C19%2C29%2C42%2C31%5D%2C%5B11%2C17%2C60%2C14%2C12%2C60%2C26%2C60%2C60%2C60%2C60%2C%22r41%22%5D%2C%5B21%2C22%2C23%2C23%2C52%2C29%2C33%2C37%2C39%2C18%2C41%2C45%2C47%5D%2C%5B31%2C35%2C28%2C12%2C24%2C18%2C33%2C17%2C21%2C46%2C32%2C11%5D%2C%5B29%2C41%2C60%2C47%2C45%2C12%2C33%2C60%2C60%2C60%2C%22r39%22%2C60%5D%2C%5B41%2C15%2C16%2C16%2C17%2C18%2C19%2C42%2C47%2C24%2C25%2C28%2C29%5D%2C%5B43%2C19%2C47%2C26%2C38%2C15%2C47%2C45%2C15%2C12%2C38%2C35%5D%2C%5B41%2C47%2C60%2C42%2C60%2C18%2C43%2C60%2C47%2C60%2C28%2C17%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B-8300%2C10300%2C-1000%2C0%5D%2C%5B1%2C0%2C1%2C%22%E6%BA%80%E8%B2%AB8000%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E6%9D%B1%EF%BC%92%E5%B1%800%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B1%2C0%2C0%5D%2C%5B21600%2C29400%2C24000%2C25000%5D%2C%5B27%5D%2C%5B23%5D%2C%5B42%2C43%2C46%2C47%2C27%2C28%2C29%2C15%2C17%2C18%2C19%2C34%2C36%5D%2C%5B37%2C16%2C17%2C42%2C39%2C37%5D%2C%5B43%2C47%2C46%2C%22r34%22%2C60%2C60%5D%2C%5B21%2C24%2C24%2C25%2C29%2C11%2C51%2C16%2C17%2C38%2C39%2C45%2C44%5D%2C%5B21%2C34%2C41%2C41%2C38%2C35%2C22%5D%2C%5B44%2C45%2C11%2C29%2C34%2C39%2C60%5D%2C%5B46%2C11%2C15%2C14%2C33%2C33%2C37%2C39%2C44%2C23%2C25%2C26%2C27%5D%2C%5B19%2C23%2C16%2C29%2C21%2C11%2C12%5D%2C%5B11%2C19%2C44%2C46%2C29%2C60%2C39%5D%2C%5B22%2C24%2C25%2C26%2C27%2C28%2C47%2C11%2C14%2C14%2C17%2C35%2C53%5D%2C%5B29%2C13%2C44%2C19%2C31%2C35%2C12%5D%2C%5B11%2C47%2C60%2C14%2C60%2C22%2C%22r35%22%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B4900%2C0%2C0%2C-3900%5D%2C%5B0%2C3%2C0%2C%2230%E7%AC%A63%E9%A3%9C3900%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E6%9D%B1%EF%BC%93%E5%B1%800%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B2%2C0%2C0%5D%2C%5B25500%2C29400%2C24000%2C21100%5D%2C%5B44%5D%2C%5B29%5D%2C%5B11%2C11%2C12%2C18%2C41%2C23%2C24%2C46%2C46%2C15%2C16%2C31%2C28%5D%2C%5B36%2C11%2C42%2C45%2C39%2C12%2C14%2C19%2C32%2C42%2C39%5D%2C%5B31%2C28%2C60%2C18%2C60%2C36%2C45%2C60%2C60%2C60%2C41%5D%2C%5B31%2C22%2C25%2C28%2C29%2C36%2C37%2C38%2C41%2C43%2C45%2C47%2C17%5D%2C%5B16%2C47%2C27%2C28%2C13%2C17%2C17%2C23%2C24%2C18%2C16%5D%2C%5B43%2C31%2C22%2C60%2C60%2C25%2C45%2C60%2C60%2C%22r41%22%2C60%5D%2C%5B14%2C15%2C15%2C53%2C36%2C37%2C38%2C11%2C43%2C42%2C47%2C23%2C27%5D%2C%5B26%2C16%2C47%2C41%2C12%2C22%2C32%2C35%2C12%2C45%2C24%2C%22c161415%22%5D%2C%5B42%2C43%2C11%2C23%2C60%2C60%2C60%2C41%2C60%2C60%2C60%2C47%5D%2C%5B22%2C24%2C26%2C42%2C13%2C13%2C13%2C19%2C33%2C33%2C34%2C39%2C31%5D%2C%5B21%2C38%2C28%2C14%2C51%2C37%2C25%2C34%2C14%2C17%2C46%5D%2C%5B19%2C21%2C39%2C38%2C33%2C60%2C31%2C60%2C22%2C28%2C42%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B0%2C3600%2C-2600%2C0%5D%2C%5B1%2C2%2C1%2C%2240%E7%AC%A62%E9%A3%9C2600%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E6%9D%B1%EF%BC%94%E5%B1%800%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B3%2C0%2C0%5D%2C%5B25500%2C32000%2C21400%2C21100%5D%2C%5B15%5D%2C%5B37%5D%2C%5B21%2C21%2C25%2C27%2C29%2C18%2C18%2C19%2C32%2C33%2C47%2C41%2C38%5D%2C%5B22%2C31%2C33%2C36%2C11%2C21%2C11%2C45%2C24%2C47%5D%2C%5B47%2C41%2C18%2C22%2C60%2C33%2C60%2C25%2C36%2C38%5D%2C%5B12%2C13%2C14%2C19%2C44%2C44%2C23%2C28%2C42%2C35%2C38%2C38%2C39%5D%2C%5B25%2C29%2C17%2C22%2C11%2C32%2C53%2C46%2C17%2C31%5D%2C%5B42%2C19%2C29%2C28%2C25%2C35%2C13%2C12%2C23%2C38%5D%2C%5B31%2C32%2C33%2C36%2C11%2C12%2C13%2C15%2C16%2C26%2C27%2C42%2C47%5D%2C%5B43%2C37%2C52%2C17%2C33%2C38%2C12%2C36%2C51%2C24%5D%2C%5B47%2C43%2C42%2C36%2C60%2C37%2C12%2C60%2C%22r38%22%2C60%5D%2C%5B16%2C17%2C43%2C43%2C44%2C41%2C45%2C23%2C23%2C28%2C34%2C34%2C34%5D%2C%5B13%2C27%2C45%2C13%2C43%2C12%2C18%2C25%2C23%2C19%2C26%5D%2C%5B44%2C45%2C60%2C41%2C13%2C13%2C%22r12%22%2C60%2C60%2C60%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B-2600%2C-2600%2C-3600%2C9800%5D%2C%5B3%2C3%2C3%2C%2240%E7%AC%A63%E9%A3%9C2600%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E6%9D%B1%EF%BC%94%E5%B1%801%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B3%2C1%2C0%5D%2C%5B22900%2C29400%2C17800%2C29900%5D%2C%5B45%5D%2C%5B23%5D%2C%5B47%2C26%2C26%2C27%2C28%2C41%2C41%2C35%2C36%2C12%2C16%2C19%2C19%5D%2C%5B43%2C38%2C27%2C39%2C13%2C25%2C22%2C29%2C43%2C23%2C53%2C28%2C13%2C21%5D%2C%5B60%2C47%2C12%2C38%2C60%2C39%2C16%2C60%2C22%2C43%2C19%2C19%2C27%2C27%5D%2C%5B22%2C24%2C52%2C25%2C28%2C11%2C14%2C44%2C45%2C47%2C34%2C36%2C38%5D%2C%5B17%2C21%2C31%2C19%2C12%2C45%2C17%2C18%2C35%2C22%2C26%2C32%2C18%2C39%5D%2C%5B11%2C44%2C60%2C45%2C28%2C21%2C22%2C17%2C24%2C47%2C19%2C22%2C17%2C32%5D%2C%5B32%2C36%2C21%2C25%2C41%2C44%2C46%2C47%2C11%2C11%2C14%2C15%2C18%5D%2C%5B43%2C23%2C51%2C13%2C41%2C23%2C17%2C42%2C29%2C15%2C%22c191718%22%2C11%2C44%2C46%5D%2C%5B21%2C32%2C43%2C47%2C36%2C25%2C23%2C23%2C42%2C44%2C46%2C29%2C60%2C60%5D%2C%5B14%2C19%2C26%2C27%2C37%2C39%2C31%2C31%2C32%2C34%2C42%2C44%2C21%5D%2C%5B36%2C37%2C24%2C38%2C42%2C22%2C33%2C24%2C35%2C47%2C46%2C31%2C17%2C32%2C28%5D%2C%5B21%2C19%2C60%2C42%2C60%2C60%2C14%2C60%2C%22r44%22%2C60%2C60%2C60%2C60%2C60%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B-1400%2C-1400%2C-1400%2C5200%5D%2C%5B3%2C3%2C3%2C%2220%E7%AC%A63%E9%A3%9C1300%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E6%9D%B1%EF%BC%94%E5%B1%802%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B3%2C2%2C0%5D%2C%5B21500%2C28000%2C16400%2C34100%5D%2C%5B31%2C27%2C33%5D%2C%5B24%2C25%2C46%5D%2C%5B26%2C28%2C28%2C14%2C17%2C19%2C32%2C33%2C35%2C39%2C39%2C39%2C38%5D%2C%5B23%2C33%2C22%2C43%2C28%2C39%2C25%2C41%2C37%2C19%2C45%2C32%2C26%2C36%2C21%5D%2C%5B38%2C23%2C60%2C60%2C14%2C%22393939a39%22%2C35%2C60%2C60%2C60%2C60%2C19%2C17%2C60%2C60%5D%2C%5B11%2C13%2C51%2C17%2C18%2C18%2C22%2C52%2C27%2C36%2C37%2C42%2C42%5D%2C%5B13%2C42%2C31%2C38%2C34%2C12%2C24%2C36%2C15%2C37%2C27%2C29%2C43%2C34%5D%2C%5B22%2C11%2C60%2C13%2C60%2C60%2C27%2C60%2C18%2C13%2C18%2C17%2C60%2C38%5D%2C%5B47%2C47%2C33%2C34%2C36%2C15%2C15%2C16%2C16%2C18%2C21%2C26%2C29%5D%2C%5B47%2C32%2C21%2C45%2C19%2C35%2C46%2C16%2C14%2C38%2C18%2C22%2C47%2C12%2C37%5D%2C%5B29%2C21%2C60%2C60%2C60%2C26%2C60%2C%22r18%22%2C60%2C60%2C60%2C60%2C%22474747a47%22%2C60%5D%2C%5B46%2C46%2C34%2C53%2C29%2C43%2C45%2C11%2C13%2C14%2C31%2C23%2C24%5D%2C%5B24%2C14%2C43%2C41%2C17%2C25%2C32%2C27%2C44%2C38%2C41%2C41%2C44%2C23%5D%2C%5B43%2C45%2C60%2C31%2C29%2C41%2C60%2C60%2C46%2C14%2C38%2C13%2C46%2C14%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B-4200%2C-4200%2C17600%2C-8200%5D%2C%5B2%2C2%2C2%2C%22%E5%80%8D%E6%BA%804000-8000%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E5%8D%97%EF%BC%91%E5%B1%800%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B4%2C0%2C0%5D%2C%5B17300%2C23800%2C33000%2C25900%5D%2C%5B15%2C22%5D%2C%5B33%2C36%5D%2C%5B13%2C16%2C18%2C19%2C22%2C27%2C29%2C42%2C43%2C47%2C36%2C31%2C31%5D%2C%5B23%2C18%2C33%2C38%2C37%2C41%2C44%2C42%2C24%2C21%2C28%2C27%2C19%2C42%2C44%2C26%2C24%5D%2C%5B43%2C19%2C47%2C42%2C13%2C60%2C60%2C60%2C18%2C60%2C31%2C60%2C60%2C60%2C60%2C31%2C33%5D%2C%5B44%2C11%2C11%2C14%2C46%2C33%2C34%2C34%2C38%2C39%2C21%2C27%2C29%5D%2C%5B52%2C21%2C45%2C18%2C27%2C25%2C22%2C47%2C17%2C12%2C41%2C16%2C46%2C14%2C23%2C17%2C16%5D%2C%5B44%2C46%2C60%2C60%2C14%2C29%2C38%2C60%2C60%2C21%2C27%2C21%2C25%2C52%2C12%2C46%2C33%5D%2C%5B32%2C32%2C32%2C34%2C53%2C36%2C38%2C39%2C39%2C17%2C17%2C45%2C41%5D%2C%5B24%2C29%2C13%2C21%2C28%2C16%2C15%2C31%2C51%2C46%2C25%2C42%2C45%2C32%2C12%2C33%2C18%2C43%5D%2C%5B41%2C60%2C45%2C60%2C60%2C17%2C38%2C60%2C%22r24%22%2C60%2C60%2C60%2C60%2C%22323232a32%22%2C60%2C60%2C60%2C60%5D%2C%5B11%2C12%2C13%2C14%2C19%2C41%2C22%2C23%2C26%2C28%2C29%2C35%2C37%5D%2C%5B43%2C31%2C28%2C44%2C46%2C47%2C24%2C19%2C37%2C26%2C35%2C43%2C13%2C12%2C36%2C35%2C14%5D%2C%5B19%2C60%2C29%2C41%2C11%2C43%2C47%2C60%2C28%2C28%2C46%2C44%2C24%2C12%2C12%2C43%2C60%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B0%2C0%2C9000%2C-8000%5D%2C%5B2%2C3%2C2%2C%22%E6%BA%80%E8%B2%AB8000%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E5%8D%97%EF%BC%92%E5%B1%800%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B5%2C0%2C0%5D%2C%5B17300%2C23800%2C41000%2C17900%5D%2C%5B42%5D%2C%5B%5D%2C%5B42%2C31%2C31%2C32%2C33%2C36%2C25%2C25%2C26%2C27%2C47%2C11%2C18%5D%2C%5B41%2C39%2C16%2C34%2C13%2C37%2C31%2C18%2C34%2C45%2C17%2C27%2C26%5D%2C%5B11%2C60%2C41%2C42%2C47%2C13%2C25%2C%22r16%22%2C60%2C60%2C60%2C60%2C60%5D%2C%5B43%2C43%2C41%2C41%2C46%2C44%2C21%2C14%2C15%2C51%2C19%2C36%2C38%5D%2C%5B41%2C21%2C29%2C32%2C45%2C38%2C19%2C%22c161451%22%2C38%2C22%2C29%2C29%2C21%5D%2C%5B44%2C19%2C60%2C46%2C60%2C32%2C60%2C15%2C36%2C60%2C60%2C60%5D%2C%5B23%2C24%2C52%2C27%2C11%2C14%2C42%2C33%2C36%2C37%2C39%2C47%2C47%5D%2C%5B45%2C12%2C16%2C26%2C24%2C%2247p4747%22%2C12%2C11%2C14%2C46%2C%22c222324%22%2C28%2C44%5D%2C%5B11%2C42%2C39%2C45%2C33%2C16%2C14%2C24%2C11%2C60%2C14%2C60%2C60%5D%2C%5B35%2C39%2C21%2C22%2C25%2C26%2C28%2C31%2C43%2C46%2C12%2C13%2C14%5D%2C%5B12%2C43%2C28%2C29%2C22%2C32%2C16%2C%22c242526%22%2C33%2C45%2C15%2C13%2C53%5D%2C%5B39%2C31%2C46%2C12%2C35%2C60%2C60%2C28%2C13%2C60%2C14%2C28%2C29%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B-7000%2C19000%2C-6000%2C-6000%5D%2C%5B1%2C1%2C1%2C%22%E8%B7%B3%E6%BA%806000%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E5%8D%97%EF%BC%92%E5%B1%801%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B5%2C1%2C0%5D%2C%5B10300%2C42800%2C35000%2C11900%5D%2C%5B23%5D%2C%5B%5D%2C%5B23%2C27%2C11%2C11%2C16%2C18%2C35%2C37%2C39%2C39%2C42%2C46%2C47%5D%2C%5B41%2C47%2C19%2C32%2C37%2C22%2C21%2C35%2C13%2C21%2C18%2C43%2C33%2C19%2C24%2C26%2C26%5D%2C%5B60%2C42%2C60%2C60%2C27%2C16%2C18%2C23%2C46%2C13%2C11%2C11%2C43%2C39%2C39%2C47%2C47%5D%2C%5B21%2C25%2C26%2C27%2C28%2C31%2C37%2C42%2C45%2C46%2C16%2C17%2C19%5D%2C%5B43%2C27%2C13%2C38%2C39%2C36%2C45%2C24%2C38%2C29%2C18%2C29%2C22%2C17%2C17%2C37%2C42%2C31%5D%2C%5B42%2C46%2C45%2C21%2C31%2C43%2C60%2C19%2C28%2C60%2C13%2C60%2C39%2C26%2C60%2C17%2C60%2C60%5D%2C%5B12%2C12%2C14%2C18%2C32%2C34%2C34%2C22%2C25%2C27%2C41%2C46%2C47%5D%2C%5B36%2C44%2C36%2C21%2C12%2C11%2C53%2C43%2C38%2C34%2C31%2C19%2C29%2C33%2C42%2C31%2C16%2C35%5D%2C%5B41%2C60%2C18%2C60%2C22%2C60%2C47%2C60%2C46%2C12%2C12%2C12%2C32%2C29%2C60%2C60%2C31%2C36%5D%2C%5B41%2C41%2C23%2C25%2C26%2C11%2C12%2C14%2C14%2C45%2C44%2C33%2C34%5D%2C%5B24%2C46%2C23%2C43%2C28%2C32%2C14%2C22%2C44%2C13%2C39%2C32%2C45%2C17%2C15%2C15%2C36%5D%2C%5B44%2C11%2C46%2C60%2C45%2C28%2C23%2C%22r12%22%2C60%2C60%2C60%2C60%2C60%2C60%2C60%2C60%2C60%5D%2C%5B%22%E6%B5%81%E5%B1%80%22%2C%5B-1000%2C-1000%2C-1000%2C2000%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E5%8D%97%EF%BC%93%E5%B1%802%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B6%2C2%2C1%5D%2C%5B9300%2C41800%2C34000%2C13900%5D%2C%5B44%5D%2C%5B%5D%2C%5B32%2C33%2C37%2C39%2C41%2C16%2C17%2C17%2C18%2C19%2C14%2C14%2C43%5D%2C%5B23%2C13%2C47%2C32%2C35%2C27%2C39%2C18%2C51%2C43%2C32%2C12%2C38%2C33%2C29%2C12%2C25%5D%2C%5B43%2C23%2C60%2C60%2C13%2C60%2C60%2C41%2C18%2C60%2C60%2C60%2C%22r35%22%2C60%2C60%2C60%2C60%5D%2C%5B47%2C43%2C16%2C17%2C21%2C23%2C52%2C26%2C26%2C27%2C29%2C31%2C44%5D%2C%5B26%2C17%2C23%2C47%2C42%2C%22c275226%22%2C23%2C42%2C%22c181617%22%2C28%2C35%2C44%2C24%2C36%2C34%2C28%5D%2C%5B44%2C31%2C29%2C17%2C60%2C26%2C43%2C60%2C23%2C21%2C47%2C60%2C23%2C23%2C47%2C24%5D%2C%5B11%2C11%2C11%2C14%2C18%2C31%2C37%2C37%2C41%2C45%2C24%2C24%2C27%5D%2C%5B44%2C39%2C19%2C18%2C46%2C38%2C24%2C33%2C26%2C15%2C21%2C12%2C13%2C22%2C19%2C22%2C36%5D%2C%5B60%2C31%2C45%2C39%2C14%2C19%2C46%2C60%2C41%2C60%2C60%2C60%2C60%2C60%2C38%2C60%2C60%5D%2C%5B21%2C22%2C29%2C42%2C11%2C13%2C13%2C15%2C15%2C16%2C33%2C39%2C43%5D%2C%5B25%2C12%2C29%2C45%2C%22c141315%22%2C46%2C16%2C31%2C14%2C%22c151416%22%2C47%2C19%2C22%2C21%2C34%2C35%2C34%5D%2C%5B39%2C29%2C60%2C25%2C33%2C22%2C21%2C60%2C42%2C43%2C45%2C47%2C60%2C60%2C13%2C60%2C12%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B-3600%2C4600%2C0%2C0%5D%2C%5B1%2C0%2C1%2C%2230%E7%AC%A62%E9%A3%9C2000%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E5%8D%97%EF%BC%94%E5%B1%800%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B7%2C0%2C0%5D%2C%5B5700%2C46400%2C34000%2C13900%5D%2C%5B17%5D%2C%5B%5D%2C%5B12%2C14%2C16%2C17%2C18%2C44%2C44%2C46%2C21%2C32%2C33%2C45%2C39%5D%2C%5B19%2C32%2C12%2C17%2C43%2C41%2C35%2C38%2C15%5D%2C%5B39%2C21%2C32%2C45%2C60%2C60%2C60%2C60%2C46%5D%2C%5B15%2C15%2C18%2C18%2C23%2C25%2C27%2C27%2C32%2C33%2C35%2C36%2C38%5D%2C%5B22%2C16%2C33%2C45%2C28%2C47%2C51%2C37%5D%2C%5B38%2C15%2C60%2C27%2C25%2C35%2C36%2C60%5D%2C%5B34%2C35%2C36%2C37%2C37%2C38%2C39%2C47%2C13%2C18%2C43%2C21%2C24%5D%2C%5B25%2C34%2C47%2C31%2C28%2C44%2C34%2C11%5D%2C%5B21%2C43%2C13%2C18%2C60%2C60%2C25%2C24%5D%2C%5B41%2C41%2C24%2C24%2C27%2C11%2C13%2C14%2C14%2C17%2C46%2C36%2C45%5D%2C%5B28%2C29%2C39%2C12%2C29%2C53%2C%224141p41%22%2C22%2C37%5D%2C%5B45%2C46%2C60%2C36%2C60%2C17%2C53%2C60%2C60%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B0%2C0%2C-1500%2C1500%5D%2C%5B3%2C2%2C3%2C%2230%E7%AC%A61%E9%A3%9C1500%E7%82%B9%22%5D%5D%5D%5D%7D
  https://tenhou.net/5/#json=%7B%22title%22%3A%5B%22M%E3%83%AA%E3%83%BC%E3%82%B0%2F2026%E3%83%AC%E3%82%AE%E3%83%A5%E3%83%A9%E3%83%BC%E3%82%B7%E3%83%BC%E3%82%BA%E3%83%B3%2F10%E6%9C%881%E6%97%A5%22%2C%22%E7%AC%AC1%E8%A9%A6%E5%90%88%2F%E5%8D%97%EF%BC%94%E5%B1%801%E6%9C%AC%E5%A0%B4%22%5D%2C%22name%22%3A%5B%22%E4%BD%90%E3%80%85%E6%9C%A8%E5%AF%BF%E4%BA%BA%22%2C%22%E6%B8%A1%E8%BE%BA%E5%A4%AA%22%2C%22%E4%B8%89%E6%B5%A6%E6%99%BA%E5%8D%9A%22%2C%22%E7%AB%B9%E5%86%85%E5%85%83%E5%A4%AA%22%5D%2C%22rule%22%3A%7B%22aka%22%3A1%7D%2C%22log%22%3A%5B%5B%5B7%2C1%2C0%5D%2C%5B5700%2C46400%2C32500%2C15400%5D%2C%5B42%5D%2C%5B%5D%2C%5B11%2C17%2C32%2C24%2C24%2C26%2C41%2C43%2C37%2C37%2C38%2C42%2C21%5D%2C%5B45%2C24%2C43%2C33%2C45%2C12%2C42%2C43%5D%2C%5B21%2C11%2C41%2C45%2C60%2C60%2C17%2C26%5D%2C%5B23%2C26%2C27%2C28%2C44%2C12%2C14%2C15%2C16%2C19%2C32%2C36%2C38%5D%2C%5B23%2C12%2C27%2C28%2C44%2C%22p121212%22%2C52%2C36%5D%2C%5B19%2C32%2C44%2C27%2C28%2C44%2C60%2C38%5D%2C%5B22%2C22%2C22%2C25%2C31%2C33%2C33%2C34%2C34%2C43%2C11%2C14%2C45%5D%2C%5B16%2C29%2C36%2C11%2C13%2C47%2C32%2C42%5D%2C%5B11%2C60%2C31%2C60%2C45%2C16%2C47%2C36%5D%2C%5B44%2C45%2C21%2C23%2C24%2C26%2C28%2C28%2C32%2C34%2C13%2C17%2C18%5D%2C%5B51%2C14%2C17%2C16%2C18%2C31%2C46%2C41%5D%2C%5B44%2C45%2C21%2C26%2C34%2C32%2C31%2C46%5D%2C%5B%22%E5%92%8C%E4%BA%86%22%2C%5B0%2C1300%2C-1300%2C0%5D%2C%5B1%2C2%2C1%2C%2230%E7%AC%A61%E9%A3%9C1000%E7%82%B9%22%5D%5D%5D%5D%7D
round: S2
pov: 1
names: Hisato Sasaki, Futoshi Watanabe, Tomohiro Miura, Genta Takeuchi
---
E1 1: Good luck, have fun!.
南二 105: Futoshi Watanabe (oya) haneman tsumo,
    taking the lead.
```

## Charts

Render some informational charts, for displaying performance over time.

| Key | Default | Description |
|---|---|---|
| `title` | `<name> · Tenhou` | title for the card; `""` hides it |
| `tenhou-user` |  | tenhou name |
| `lobby` | all | `ippan`, `一般` <br> `joukyuu`, `上級` <br> `tokujou`, `特上` <br> `houou`, `鳳凰` |
| `length` | `hanchan` | `hanchan`, `東南` <br> `tonpuu`, `east`, `東風` <br> `all` |
| `players` | `4` | `4`, `yonma`, `四麻` <br> `3`, `sanma`, `三麻`
| `recent` | 7 days | shows recent games' placements and scores <br> `1`-`100` (games) or time, e.g. `3 days`, `2 weeks`, `1 month`  |
| `rank-history` | all time | shows rank point history over time <br> accepts time, e.g. `3 months`, `1 year`|
| `date-start` | all time | first day counted, e.g. `2026-11-01` (UTC) |
| `date-end` | today | last day counted (UTC), e.g. `2026-12-17` <br> this freezes the card keeps data in `.pymdownx-mahjong/nodocchi/` |

````markdown
```mahjong
tenhou-user: nguyen
lobby: 上級
recent: 30
```
````

```mahjong
tenhou-user: nguyen
lobby: 上級
recent: 30
```

````markdown
```mahjong
tenhou-user: nguyen
rank-history:
```
````

```mahjong
tenhou-user: nguyen
rank-history:
```

````markdown
```mahjong
tenhou-user: nguyen
recent: 30
rank-history:
```
````

```mahjong
tenhou-user: nguyen
recent: 30
rank-history:
```
