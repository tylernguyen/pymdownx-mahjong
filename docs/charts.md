---
icon: lucide/chart-line
---

# Charts

## Recent Performance Chart

=== "Render"
    ```mahjong
    tenhou-user: nguyen
    lobby: 上級
    recent: 30
    ```

=== "Source"
    ````markdown
    ```mahjong
    tenhou-user: nguyen
    lobby: 上級
    recent: 30
    ```
    ````

## Point History Chart

=== "Render"
    ```mahjong
    tenhou-user: nguyen
    rank-history:
    ```

=== "Source"
    ````markdown
    ```mahjong
    tenhou-user: nguyen
    rank-history:
    ```
    ````

Render informational charts that display performance over time.

| Key | Default | Description |
|---|---|---|
| `title` | `<name> · Tenhou` | title for the card; `""` hides it |
| `tenhou-user` |  | tenhou name |
| `lobby` | all | `ippan`, `一般` <br> `joukyuu`, `上級` <br> `tokujou`, `特上` <br> `houou`, `鳳凰` |
| `length` | `hanchan` | `hanchan`, `東南` <br> `tonpuu`, `east`, `東風` <br> `all` |
| `players` | `4` | `4`, `yonma`, `四麻` <br> `3`, `sanma`, `三麻` |
| `recent` | 7 days | shows recent games' placements and scores <br> `1`-`100` (games) or time, e.g. `3 days`, `2 weeks`, `1 month`  |
| `rank-history` | all time | shows rank point history over time <br> accepts time, e.g. `3 months`, `1 year`|
| `date-start` | all time | first day counted, e.g. `2026-11-01` (UTC) |
| `date-end` | today | last day counted (UTC), e.g. `2026-12-17` <br> this freezes the card, keeping its data in `.pymdownx-mahjong/nodocchi/` |


Additionally, you can render multiple charts within one card.

=== "Render"
    ```mahjong
    tenhou-user: nguyen
    recent: 30
    rank-history:
    ```

=== "Source"
    ````markdown
    ```mahjong
    tenhou-user: nguyen
    recent: 30
    rank-history:
    ```
    ````
