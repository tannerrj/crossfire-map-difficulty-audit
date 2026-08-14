# Methodology

How the audit derives its numbers, and where they should not be trusted.

## The engine's own calculation

Crossfire's map header carries an optional `difficulty` field. When it is set, the server
uses it verbatim. When it is missing or zero, the server derives one in
`calculate_difficulty()` (`common/map.cpp`), and its own comment on that function is worth
quoting before anything else:

> Maps should really have a difficulty set than using this function - human calculation is
> much better than this functions guesswork.

This tool runs that guesswork against **every** map, including the ones that already
declare a value, purely so the two can be compared. The computed column is therefore not a
correction. It is a second opinion from a source that admits it is worse than a careful
human — useful exactly because it is applied uniformly to every map, which no human has
ever done.

### The formula

The server walks every square of the map and, for each object in the square's object list:

- if the object is a monster, adds its experience to the total;
- if the object is a generator, adds its own experience, then adds the experience of what
  it generates — eight times the spawn's experience if the generator is unlimited or its
  `generator_limit` is 16 or more, otherwise half the limit, on the assumption that a
  generator produces about half its allowance over a map's life.

It then scales that total against the map's area and walks the experience table for the
first level whose threshold the result does not exceed:

```
exp_pr_sq = pow(total_exp, 1.75) / (width * height + 1)
difficulty = first level 1..24 where exp_pr_sq <= level_exp(level), else 25
```

The exponent is not arbitrary — it replaced linear scaling in 2021 because linear
overshot low-level maps and undershot high-level ones. The audit reproduces this exactly,
including the ceiling of 25 and the `+1` in the denominator.

### Inputs

Reproducing the calculation outside the server needs three things:

1. **The map tree** — the objects actually placed on each map.
2. **The arch repository** — a map object is written as an archetype name plus overrides,
   so the experience, level and monster/generator flags usually come from the archetype
   rather than the map file. The audit loads every `Object` block from every `.arc` file
   (currently ~5,450 archetypes) and resolves each map object as "the map's override if
   present, otherwise the archetype's value".
3. **`lib/config/exp_table`** — the level thresholds. Parsed the same way the server parses
   it, with `levels[1] = 0`.

### Parsing details

- Only **top-level** objects count. Inventory — items inside a container, monsters inside a
  mimic — is skipped, matching the server, which walks only each square's object list.
- Multi-line blocks (`msg`/`endmsg`, `lore`/`endlore`, `maplore`/`endmaplore`,
  `anim`/`mina`) are skipped wholesale in both map and arch files. This matters: random-map
  exits carry their own `difficulty` parameter *inside* a `msg` block, and a naive scan
  would mistake those for map headers.
- A file is treated as a map only if its first line is `arch map`, which is what separates
  maps from the READMEs, quest files and scripts scattered through the tree.
- `width`/`height` default to 16 when absent.
- Directories with no playable maps are skipped: `.git`, `editor`, `python`, `Info`,
  `styles`, `templates`, `test`, `unlinked`, `animations`. Note that `styles/` **is** full
  of real maps, but they are pattern sources for the random map generator rather than
  places a player visits.

## Verification

The parser was checked by hand against `scorn/misc/kboldtemp1`: 30 kobolds at 2 experience
each, plus one generator contributing its own experience and eight kobolds' worth, gives
the 94 total the audit reports, and 94 scaled across a 20×20 map yields difficulty 2
against a declared 3. Both the monster tally and the total are reproducible independently
from the map source.

## Known false positives, and what was done about them

The first version of this tool flagged roughly a third of all maps, nearly all of it noise.
Four corrections brought it down to something reviewable:

**The engine ceiling.** `calculate_difficulty()` never returns more than 25, so a map
declaring 110 would show a divergence of 109 — a number about the engine's limits, not
about the map. Declared values are now clamped to 25 for the comparison, and maps above it
carry a `ceiling` flag so the clamping is visible rather than silent.

**Maps with no experience on them.** Towns, houses and shops always compute to 1, so
comparing them says nothing. They are flagged `empty`, given no Δ at all, and excluded from
the divergence chart. Their high declared values are usually deliberate: difficulty drives
treasure generation, so a shop with `difficulty 110` is tuning the quality of what it
stocks.

**Zero-experience NPCs.** Shopkeepers, guards and quest-givers are monsters as far as the
engine's flags are concerned. A level-15 shop keeper in a `difficulty 1` shop was tripping
the spike test across whole regions. Monsters awarding no experience are now excluded from
the spike test and from the "top monster" column, though they still appear in the monster
count.

**Median comparisons.** An early version of the report showed median declared beside median
computed. The two distributions are shaped differently — computed is bimodal, piling up at
1–2 and again at the 25 ceiling — so those medians implied a systematic inflation that the
per-map data does not support. The report now presents the Δ distribution instead, which is
the honest view of the same question.

## What the numbers still cannot tell you

- **A high-level monster is not automatically a difficulty spike.** A boss at the end of a
  dungeon is the design working. The `spike` flag is a prompt to look, nothing more.
- **Caged, scripted, or scenery monsters count as fully armed.** `scorn/misc/zoo` declares
  difficulty 1 while holding hundreds of monsters behind bars, and the audit flags it hard.
  That is the tool working correctly on information it does not have.
- **Treasure is not modelled.** The audit measures what generates loot quality, not the
  loot itself. Two maps with identical difficulty can reward very differently.
- **Player experience is not modelled.** Difficulty is not a level requirement, and the
  audit says nothing about who can survive a map — only about what is standing on it.
- **Random maps are out of scope.** Maps generated at runtime from `styles/` have no
  headers to audit; their difficulty comes from the exit's parameters instead.

## Interpreting a run

Sort by Δ and read from both ends. The `under` end finds maps whose contents have grown
past their header over the years — usually the most interesting cases. The `over` end finds
maps generating treasure richer than anything on them justifies. The middle, where
declared and computed agree, needs no attention at all, and on a healthy tree it should be
the largest group.
