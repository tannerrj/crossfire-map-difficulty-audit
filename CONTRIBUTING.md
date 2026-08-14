# Contributing

Contributions, pull requests and forks are all welcome.

## What is most useful

**Corrections to the difficulty calculation.** The audit mirrors
`calculate_difficulty()` from the Crossfire server's `common/map.cpp`. If that function
changes upstream, or if the mirror here diverges from it in some case, that is the highest
priority fix — the whole report rests on the two agreeing. Please cite the server source
when reporting one.

**New false-positive classes.** The flags exist to produce a reviewable queue, not the
longest possible list. If a flag is firing on maps that are demonstrably fine, that is a
bug worth reporting even without a patch. `docs/methodology.md` records the four
suppression rules already in place and why each was added; a new one should be documented
the same way.

**Map fixes found with the tool.** These belong upstream in
[crossfire-maps](https://sourceforge.net/p/crossfire/crossfire-maps/), not here. If a run
turns up genuinely mis-declared maps, the fix is a change to the map header in that
repository. Mentioning what the audit showed is useful context for such a change.

## Ground rules for the code

- **Python standard library only.** No third-party packages, no build step, no package
  manager. The tool must run from a bare checkout with nothing but Python 3.8+.
- **The report stays self-contained.** No CDN scripts, no external stylesheets, no fonts,
  no remote images. Everything inlines into the one HTML file.
- **No absolute paths in generated output.** `main()` passes basenames into the report's
  provenance line so a generated report can be published as-is. Do not widen that.
- **Match the surrounding style.** The script is plain procedural Python with docstrings on
  each phase; the template is plain HTML/CSS/JS with no framework.

Read `CLAUDE.md` for the architecture and the parsing rules that are load-bearing — in
particular that multi-line blocks must be skipped, and that only top-level map objects
count.

## Testing a change

There is no test suite. Verify a change by running the audit over a full maps checkout and
comparing the tally line against a run from before the change:

```sh
./difficulty_audit.py --csv before.csv
# apply change
./difficulty_audit.py --csv after.csv
```

An unexplained movement in the counts is the thing to chase. For parser changes, hand-check
one small map end to end — `scorn/misc/kboldtemp1` is a good one, being 30 kobolds and a
single generator — and confirm the totals still reconcile.

## Questions

I can be reached via [tannerrj GitHub Profile](https://github.com/tannerrj)
