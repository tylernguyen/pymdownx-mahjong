---
icon: lucide/file-code-corner
---

# Syntax

## Tile Syntax

The extension uses standard MPSZ notation, and extends it with the __Xz__ notation for an unknown tile.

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

## Meld Syntax

- Parentheses `()` for open melds. `<` `^` `>` to indicate the direction of the meld.
- Brackets `[]` for closed melds.
- `+` in a Pon to indicate an added Kan.

| Syntax                              | Description | Render                                       |
|-------------------------------------|-------------|----------------------------------------------|
| `(046m<)` `(978p<)`                 | Chi         | `mj:(046m<)` `mj:(978p<)`                    |
| `(550m<)` `(505p^)` `(055s>)`       | Pon         | `mj:(550m<)` `mj:(505p^)` `mj:(055s>)`       |
| `[5555m]` `[0555p]`                 | Closed Kan  | `mj:[5555m]` `mj:[0555p]`                    |
| `(555+0m<)` `(550+5p^)` `(550+5s>)` | Added Kan   | `mj:(555+0m<)` `mj:(550+5p^)` `mj:(550+5s>)` |

## Inline Syntax

Render tiles inline individually by using their shortname, e.g. `:1p:` will render as :1p:.

Additionally, you can render tile groups or an entire hand inline using the prefix `mj:`. 

``mj:(123m<)(111z^) 456789m`` will render `mj:(123m<)(111z^) 456789m`.

## Discard Syntax

| Syntax | Description                   | Example |
| ------ | ----------------------------- | ------- |
| `r`    | Riichi marker (sideways)      | `r1m`   |
| `t`    | Tsumogiri (dimmed)            | `t1m`   |
| `c`    | Called by another player      | `c1m`   |

Markers can be combined: `rt5p` is a tsumogiri riichi, and `cr5p` is a riichi tile that has been called.

Every discard after the riichi tile is tsumogiri, so it's dimmed without needing `t`.

A discard pile has one riichi tile. If it's called, the next discard can be marked `r` too, e.g. `rc6m rt4s`.

Discards can be written on a single line, or split across indented lines for easier reference.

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
