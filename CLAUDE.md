# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A two-file, dependency-free auditing tool for Crossfire map sources. `difficulty_audit.py`
(stdlib-only Python 3) scans a crossfire-maps checkout and writes a single self-contained
HTML report by substituting a JSON payload into `difficulty_audit.tpl.html`. There is no
build step, no linter, no test suite, and no package manager.

The generated `difficulty_audit.html` is a build artifact and is gitignored, as is any
`--csv` output.

## Running it

```sh
./difficulty_audit.py --csv audit.csv
```

Defaults assume the maps, arch and server checkouts are siblings; on this machine that is
`/Users/leaf/Documents/cf-devel/`, with the script's own home being
`crossfire-crossfire-maps/editor/scripts/` (this repository is a standalone copy of the
same two files). Override with `--mapdir`, `--archdir` and `--exp-table`. A full run is
about fifteen seconds over ~3,300 maps.

To view the report, serve the directory — `python3 -m http.server` — rather than opening
the file directly, so the browser treats it normally.

## Architecture

`difficulty_audit.py` runs in four phases:

- **`load_archetypes()`** parses every `Object` block in every `.arc` file of the arch
  repository into `{archname: {field: value}}`, keeping only the fields in `ARCH_FIELDS`.
  Multi-line blocks (`BLOCKS`: msg/lore/maplore/anim) are skipped in both arch and map
  parsing — this is load-bearing, since random-map exits carry a `difficulty` parameter
  inside a `msg` block that would otherwise be mistaken for a map header.
- **`load_levels()`** parses the server's `lib/config/exp_table` the way the server does,
  producing a 1-indexed `levels[]` where `levels[1] == 0`.
- **`parse_map()`** returns `(header, objects)` for a file whose first line is `arch map`,
  where `objects` holds **top-level objects only**. Inventory is tracked with a stack and
  discarded, matching the server's `FOR_MAP_PREPARE`, which walks only each square's object
  list.
- **`analyse()`** replicates `calculate_difficulty()` from the server's `common/map.cpp`
  verbatim, including the generator rule (spawn experience × 8 when unlimited or
  `generator_limit >= 16`, else × `limit/2`) and the scaling
  `pow(total_exp, 1.75) / (w*h+1)`, walking `levels[1..24]` and falling through to 25.

Field resolution is always "map override if present, else archetype value" (`_field()`).
Do not change this to read the archetype first — map files routinely override `exp`,
`level` and even `monster`.

### Classification

`classify()` is where judgement lives, and most of it exists to suppress false positives
that the naive version produced in bulk. Before loosening any of it, read
`docs/methodology.md`, which records why each rule is there:

- declared values are clamped to `ENGINE_CEILING` (25) for Δ, because the engine's estimate
  cannot exceed it; maps above it get a `ceiling` flag rather than a fake divergence
- maps with `total_exp == 0` get no Δ at all and are flagged `empty`, not judged — the
  engine returns 1 for all of them, and a shop's high difficulty is deliberate treasure
  tuning
- zero-experience monsters (shopkeepers, guards) are excluded from `max_level` and the
  `top` list, so they cannot trip the spike test, but still count in `monsters`

### The template

`difficulty_audit.tpl.html` is plain HTML/CSS/JS with a single `/*__DATA__*/{}` marker that
`build_html()` replaces with the JSON payload. Row keys are deliberately short (`p` path,
`d` declared, `c` computed, `x` delta, `f` flags, ...) because the payload is ~770 KB and
inlined.

Charting conventions, should they need extending: the histograms use a single blue
sequential hue, the divergence chart is blue/gray/red diverging with a neutral midpoint,
counts are long-tailed so the y scale defaults to log with a linear toggle, every bar has a
hover tooltip, and both light and dark palettes are defined explicitly — dark under both a
`prefers-color-scheme` media query and a `[data-theme="dark"]` scope.

The report must stay publishable: `main()` passes only **basenames** into `sources`, so no
absolute paths reach the generated HTML. Keep it that way.
