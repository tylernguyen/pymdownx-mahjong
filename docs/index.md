---
icon: octicons/markdown-16
---

# PyMdown Mahjong

```mahjong
19p19s19m1234567Xz
```

PyMdown Mahjong is an extension for Python Markdown that aids writing Mahjong content. It's designed and tested for Zensical.

> [!warning] LLM Assistance
> This project was written with assistance from :simple-claude:{ .claude } Claude. If that's a deal-breaker for you, I understand.

## Features

- Inline Mahjong tiles and melds.
- Individual Mahjong hand (including melds), with discards and accompanying information.
- Complete board-state: multiple hands, discards, scores, dora, round, and seat information.
- Paifu (tenhou) replay, with support for additional notes.
- Customizable tile assets, tile backs, and background colors.

## Installation

> [!failure] Dependency
> Requires [SuperFences](https://facelessuser.github.io/pymdown-extensions/extensions/superfences/) :lucide-arrow-up-right: from PyMdown Extensions.

```bash
pip install pymdownx-mahjong
```

- Copy [mahjong.css :lucide-arrow-up-right:](https://github.com/tylernguyen/pymdownx-mahjong/releases) to `stylesheets/`.
- Copy [mahjong.js :lucide-arrow-up-right:](https://github.com/tylernguyen/pymdownx-mahjong/releases) to `javascripts/`.

=== ":simple-toml:{ .toml } `zensical.toml`"

    ```toml
    [project.markdown_extensions.pymdownx_mahjong]
    theme = "auto"
    tiles = "default"
    one_pin = "default"
    light_theme = "default"
    dark_theme = "default"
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

    #watch = ["pymdownx_mahjong"]
    ```

=== ":simple-yaml:{ .yaml } `mkdocs.yml`"

    ```yaml
    markdown_extensions:
      - pymdownx_mahjong:
          theme: auto
          tiles: default
          one_pin: default
          light_theme: default
          dark_theme: default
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
   
    #watch:
    #  - pymdownx_mahjong
    ```

## Configuration

| Key              | Type | Default     | Options                                                 | Description                                                         |
|------------------|------|-------------|---------------------------------------------------------|---------------------------------------------------------------------|
| enable_inline    | bool | `true`      | `true` `false`                                          | render `:1m:` and `` `mj:` `` inline syntax                         |
| theme            | str  | `auto`      | `auto` `light` `dark`                                   |                                                                     |
| light_theme      | str  | `default`   | `default` `antique` `moonstone` `limestone` `newsprint` | colors of light tiles; not used with `theme: dark`                  |
| dark_theme       | str  | `default`   | `default` `lacquer` `midnight` `obsidian` `gunmetal`    | colors of dark tiles; not used with `theme: light`                  |
| tiles            | str  | `default`   | `default` `vintage`                                     |                                                                     |
| one_pin          | str  | `default`   | `default` `turtle` `tiger`                              |                                                                     |
| closed_kan_style | str  | `outer`     | `outer` `inner`                                         | `outer`: back, front, front, back `inner`: front, back, back, front |
| tile_back_color  | str  | `#e7b246`   | CSS color                                               | color of tiles' backs, e.g. `#2e7d6b`                               |
| table_color      | str  | transparent | CSS color                                               | color of tablecloth, e.g. `#2b7a78`                                 |

Additionally, every `str` type option above can be declared per-page, and per-block.
