# Crossfire Map Difficulty Audit

An offline auditing tool for [Crossfire](https://crossfire.real-time.com/) map sources. It
reads every map in a [crossfire-maps](https://sourceforge.net/p/crossfire/crossfire-maps/)
checkout, works out what the server would consider each map's difficulty based on what is
actually standing on it, and compares that against the `difficulty` value the map's author
wrote into the header. The result is a single self-contained HTML report.

Map difficulty is not cosmetic. The value drives treasure generation, so a map whose header
overstates its contents over-rewards the player, and one that understates them
under-rewards. Across roughly 3,300 maps written by many hands over three decades, those
values were set by hand with no cross-checking. This tool produces the cross-check.

![The report's summary tiles, difficulty histograms, and divergence
chart](docs/report.png)

## What it measures

For every map the report records:

| Column | Meaning |
|---|---|
| declared | the `difficulty` header as written by the map's author |
| computed | what the server's own `calculate_difficulty()` would derive from the map's contents |
| Δ | declared minus computed, with declared clamped to the engine's ceiling of 25 |
| monsters | count of monsters and generators placed on the map |
| max lvl | the highest monster level present, ignoring zero-experience NPCs |
| top monster by exp | the single largest experience award on the map |

The computed figure is not a better answer than the author's — the server's own source
calls it guesswork and says a human value is preferable. It is a *screening* signal. A map
whose two numbers disagree sharply is a map worth a human looking at, which is what the
report is for: it turns "that dungeon feels wrong" into a review queue.

### Flags

| Flag | Meaning |
|---|---|
| `over` | declared exceeds computed by the threshold (default 5) — generates treasure richer than the contents justify |
| `under` | computed exceeds declared by the threshold — generates treasure poorer than the contents justify |
| `spike` | a monster at least 10 levels above the declared difficulty, and at least twice it |
| `unset` | no `difficulty` header at all, so the server falls back to its own estimate |
| `empty` | nothing on the map awards experience; reported but not judged |
| `ceiling` | declared above 25, past what the engine's estimate can reach |
| `ok` | within the threshold |

Two categories are deliberately reported but never judged. Maps carrying no experience
always compute to 1, so the comparison is meaningless — a shop's `difficulty 110` is
tuning treasure quality, not describing combat. And declared values above 25 cannot be
compared at all, because that is as high as the engine's estimate goes.

## Installation

Clone the repository. There is nothing to build and nothing to install.

### Requirements

- Python 3.8 or newer, standard library only — no third-party packages
- A checkout of the Crossfire **maps** (the tree being audited)
- A checkout of the Crossfire **arch** repository, for monster experience and level values
- The Crossfire **server** source, for `lib/config/exp_table`

The arch and server checkouts are read-only inputs; nothing is written to them.

## Usage

```sh
./difficulty_audit.py
```

With no arguments the script assumes the standard side-by-side developer layout —
`crossfire-maps`, `crossfire-arch` and `crossfire-server` as siblings — and resolves the
maps tree two levels above itself. Point it anywhere with the options:

```sh
./difficulty_audit.py \
    --mapdir    /path/to/crossfire-maps \
    --archdir   /path/to/crossfire-arch \
    --exp-table /path/to/crossfire-server/lib/config/exp_table \
    --output    difficulty_audit.html
```

| Option | Purpose |
|---|---|
| `-m`, `--mapdir` | map tree to audit |
| `-a`, `--archdir` | arch repository providing archetype stats |
| `-e`, `--exp-table` | server's `lib/config/exp_table` |
| `-o`, `--output` | HTML report path (default `difficulty_audit.html`) |
| `--csv` | also write the full data as CSV, for spreadsheets or scripts |
| `--delta` | divergence before a map is flagged (default 5) |
| `-q`, `--quiet` | suppress progress output |

A full run over ~3,300 maps takes about fifteen seconds and prints a one-line tally:

```
3282 maps, 5450 archetypes: ceiling 360, empty 217, ok 2136, over 475, spike 253, under 136, unset 1
```

### The report

`difficulty_audit.html` is standalone — no external libraries, no build step, no
server-side code. Open it directly, or serve the directory with any static web server. It
carries the full dataset inline (around 770 KB for the current map tree) and offers:

- summary tiles and log-scaled histograms of declared and computed difficulty
- a diverging chart of Δ across every map that can be compared
- a sortable, filterable table of all maps, with flag chips, a region selector and a search box
- a per-region rollup, and a table view of the chart data
- light and dark themes, following the reader's system setting

Regenerating is cheap, so the report is treated as a build artifact and is not committed
(see [.gitignore](.gitignore)). It embeds no absolute paths, so a generated copy is safe
to publish as-is — for example to GitHub Pages.

## How it works

The script replicates `calculate_difficulty()` from the server's `common/map.cpp` rather
than inventing a difficulty metric of its own, so the "computed" column is the number the
engine itself would use. Full detail, including the generator handling, the experience
table, and the known false positives, is in
**[docs/methodology.md](docs/methodology.md)**.

## Contributing

 * Contributions are welcome.
 * Pull requests are welcome.
 * Creating a fork on this code base is also welcome.

See [CONTRIBUTING.md](CONTRIBUTING.md) for what is useful and how the pieces fit together.

## Questions

I can be reached via [tannerrj GitHub Profile](https://github.com/tannerrj)

## License

This project is licensed under the GNU General Public License, version 2 (see
[LICENSE](LICENSE)), matching the licensing of the Crossfire project. The Crossfire map,
archetype and server sources it reads belong to the Crossfire project and carry their own
licensing.

## Crossfire Social Media Links

 * [BlueSky](https://bsky.app/profile/crossfireproject.bsky.social)
 * [Facebook](https://www.facebook.com/crossfireproject/)
 * [Mastodon](https://mastodon.social/@crossfiremrpg)
 * [X (Formerly Twitter)](https://twitter.com/crossfiremrpg/)
