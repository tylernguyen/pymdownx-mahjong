---
icon: lucide/layout-grid
---

# Figures

Figures are written in a `mahjong` fenced code block, with options for additional information.

## Hand

=== "Render"
    ```mahjong
    5511122z [3333z] (444+4z>)
    draw: 2z
    ```

=== "Source"
    ````markdown
    ```mahjong
    5511122z [3333z] (444+4z>)
    draw: 2z
    ```
    ````

## Basic Figure

=== "Render"
    ```mahjong
    5511122z [3333z] (444+4z>)
    draw: 2z
    discards: 123456m123456p123456s567z
    round: S2-1
    remaining: 2
    score: 20000
    dora: 0m 0p 0s
    riichi: 1
    seat: east
    name: Tyler Nguyen
    title: Daisuushii Tsuuiisou
    ```

=== "Source"
    ````markdown
    ```mahjong
    5511122z [3333z] (444+4z>)
    draw: 2z
    discards: 123456m123456p123456s567z
    round: S2-1
    remaining: 2
    score: 20000
    dora: 0m 0p 0s
    riichi: 1
    seat: east
    name: Tyler Nguyen
    title: Daisuushii Tsuuiisou
    ```
    ````

| Key | Default | Description |
|---|---|---|
| `hand` |  | can be defined without the key |
| `dora` |  | dora indicator(s), rendered in a dead-wall block |
| `riichi` | `0` | the number of riichi sticks in the pot |
| `round` |  | round wind and hand number, e.g. `S2`, `South 2`, `南二` <br> followed by the honba, if any, e.g. `S2-1`, `南二-1` |
| `remaining` | counted on a full table | the number of live tiles remaining in the wall <br> `disabled` turns the count off |
| `seat` |  | the seat wind marker, e.g. `east`, `E`, `東` |
| `score` |  | on hover, shows its change from the starting score and, on a table, a card of its gap to each other player <br> loans: `7000(10000)` is 7000 after borrowing 10000, shown beside the delta on hover |
| `name` |  | the player's name, shown under the score |
| `starting_score` | `25000` | what every player in the figure started with |
| `title` |  | title for the rendered figure |

## Board-State Figure

=== "Render"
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
=== "Source"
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

To render a complete board state, `hand`, `draw`, `discards`, `seat`, `score`, and `name` can be prefixed with `kami.`, `shimo.`, and `toimen.`.

Other players' seat winds are automatically generated from any `seat`. Likewise, round wind marker placement is generated from `seat` and `round`.

A full table counts the tiles left in the wall from the discards, melds, and kans. Each called tile needs a `c` marker in the discard pile, or the figure reports an error. Write a number to set the count yourself, or `remaining: disabled` to leave it out.

### Sanma

=== "Render"
    ```mahjong
    players: 3
    round: E2
    dora: 1p
    hand: 23p456789s11z (555z>)
    kita: 2
    draw: 1p
    discards: 9m 1p t9p 7z 1s
    seat: south
    score: 41000
    shimo.score: 30000
    shimo.kita: 1
    shimo.discards: 9p 6z t1p 2s c5z
    kami.score: 34000
    kami.discards: 1m 2z t3s 8p 9s
    ```
=== "Source"
    ````markdown
    ```mahjong
    players: 3
    round: E2
    dora: 1p
    hand: 23p456789s11z (555z>)
    kita: 2
    draw: 1p
    discards: 9m 1p t9p 7z 1s
    seat: south
    score: 41000
    shimo.score: 30000
    shimo.kita: 1
    shimo.discards: 9p 6z t1p 2s c5z
    kami.score: 34000
    kami.discards: 1m 2z t3s 8p 9s
    ```
    ````

`players: 3` (or `sanma`, `三麻`) makes the figure three-player (sanma).

- `toimen.` options are invalid.
- `starting_score` defaults to `35000`.
- `kita` (or `shimo.kita`, `kami.kita`) sets the number of kita (nukidora).
