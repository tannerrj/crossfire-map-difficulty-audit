#!/usr/bin/env python3
"""Audit every map's declared ``difficulty`` header against its actual contents.

The map ``difficulty`` field drives treasure generation, so a value that does
not match what is actually standing on the map either under-rewards or
over-rewards the player.  The server only guesses a difficulty when the header
is missing (``common/map.cpp:calculate_difficulty``); this script replicates
that guess for every map and reports the divergence.

For each map it records:

  declared   the ``difficulty`` header (0 / absent means the server guesses)
  computed   what ``calculate_difficulty()`` would return for the same map
  delta      declared - computed, with declared clamped to the engine's
             ceiling of 25 (positive = declared richer than contents)
  spike      highest monster level on the map vs. the declared difficulty

Maps with nothing alive on them always compute to 1, so they are reported but
not judged - a shop's deliberately high difficulty is tuning treasure quality,
not describing combat.

The engine's own comment calls its formula "guesswork" and says a human value
is better, so this is a screening tool: it produces a review queue, not a list
of bugs.  Maps whose delta is large are the ones worth a human looking at.

Usage: difficulty_audit.py [-o out.html] [-m mapdir] [-a archdir] [-e exp_table]
                           [--delta N] [--csv out.csv] [--quiet]
"""

import argparse
import html
import json
import math
import os
import sys

# Directories below the maps root that hold no playable maps.
SKIP_DIRS = {".git", "editor", "python", "Info", "styles", "templates",
             "test", "unlinked", "animations"}

# A map object's difficulty contribution is judged a "spike" when the highest
# monster level on it clears the declared difficulty by both of these margins.
SPIKE_ABS = 10
SPIKE_MUL = 2.0

# calculate_difficulty() never returns more than this, so a declared value above
# it cannot be compared - only noted.
ENGINE_CEILING = 25

# Default divergence, in difficulty levels, before a map is flagged.
DEFAULT_DELTA = 5

# Fields worth carrying from an archetype into the map object.
ARCH_FIELDS = {"monster", "generator", "exp", "level", "other_arch",
               "generator_limit", "name", "type", "alive"}

# Multi-line blocks inside an object or map header, as start -> end keyword.
BLOCKS = {"msg": "endmsg", "lore": "endlore", "maplore": "endmaplore",
          "anim": "mina"}


# --------------------------------------------------------------------------
# Archetypes
# --------------------------------------------------------------------------

def load_archetypes(archdir):
    """Return {archname: {field: value}} for every Object in the arch tree."""
    arches = {}
    for root, dirs, files in os.walk(archdir):
        dirs[:] = [d for d in dirs if d != ".git"]
        for fn in files:
            if not fn.endswith(".arc"):
                continue
            _parse_arc(os.path.join(root, fn), arches)
    return arches


def _parse_arc(path, arches):
    cur = None
    endblock = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n").rstrip()
            if endblock is not None:
                if line == endblock:
                    endblock = None
                continue
            if line in BLOCKS:
                endblock = BLOCKS[line]
                continue
            if line.startswith("Object "):
                cur = {}
                arches[line[7:].strip()] = cur
                continue
            if line == "end":
                cur = None
                continue
            if cur is None or not line or line.startswith("#"):
                continue
            key, _, val = line.partition(" ")
            if key in ARCH_FIELDS:
                cur[key] = val.strip()


# --------------------------------------------------------------------------
# Experience table (lib/config/exp_table)
# --------------------------------------------------------------------------

def load_levels(path):
    """Return the levels[] array, 1-indexed like the server's."""
    levels = [0]
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.lower().startswith("max_level"):
                continue
            for tok in line.replace(",", " ").split():
                if tok.isdigit():
                    levels.append(int(tok))
    if len(levels) < 26:
        raise SystemExit(f"exp_table {path} has too few levels ({len(levels)-1})")
    return levels


# --------------------------------------------------------------------------
# Maps
# --------------------------------------------------------------------------

def parse_map(path):
    """Return (header, objects) for a map file, or None if it is not a map.

    objects is a list of attribute dicts for top-level map objects only -
    inventory is skipped, matching the server, which walks only the object
    list of each square.
    """
    with open(path, encoding="utf-8", errors="replace") as f:
        first = f.readline().rstrip("\n").rstrip()
        if first != "arch map":
            return None

        header = {}
        endblock = None
        for line in f:
            line = line.rstrip("\n").rstrip()
            if endblock is not None:
                if line == endblock:
                    endblock = None
                continue
            if line in BLOCKS:
                endblock = BLOCKS[line]
                continue
            if line == "end":
                break
            key, _, val = line.partition(" ")
            header[key] = val.strip()

        objects = []
        stack = []
        for line in f:
            line = line.rstrip("\n").rstrip()
            if endblock is not None:
                if line == endblock:
                    endblock = None
                continue
            if line in BLOCKS:
                endblock = BLOCKS[line]
                continue
            if line.startswith("arch "):
                stack.append({"arch": line[5:].strip()})
                continue
            if line == "end":
                if stack:
                    obj = stack.pop()
                    if not stack:
                        objects.append(obj)
                continue
            if not stack:
                continue
            key, _, val = line.partition(" ")
            if key in ARCH_FIELDS:
                stack[-1][key] = val.strip()
    return header, objects


def _int(val, default=0):
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def _field(obj, arch, key, default=""):
    """Effective value of key: the map override, else the archetype's."""
    if key in obj:
        return obj[key]
    return arch.get(key, default)


def analyse(header, objects, arches, levels):
    """Replicate calculate_difficulty() and collect the interpretable stats."""
    width = _int(header.get("width"), 16)
    height = _int(header.get("height"), 16)

    total_exp = 0
    monsters = 0
    generators = 0
    unknown = set()
    top = []  # (exp, level, label)

    for obj in objects:
        name = obj.get("arch", "")
        arch = arches.get(name)
        if arch is None:
            unknown.add(name)
            arch = {}

        exp = _int(_field(obj, arch, "exp"))
        is_monster = _int(_field(obj, arch, "monster")) != 0
        is_generator = _int(_field(obj, arch, "generator")) != 0

        if is_monster:
            total_exp += exp
            monsters += 1
            # Zero-exp monsters are shopkeepers, guards and other set dressing;
            # they say nothing about how hard the map is.
            if exp > 0:
                lvl = _int(_field(obj, arch, "level"))
                label = _field(obj, arch, "name") or name
                top.append((exp, lvl, label))

        if is_generator:
            total_exp += exp
            generators += 1
            other = _field(obj, arch, "other_arch")
            spawn = arches.get(other)
            if spawn is not None:
                # The server assumes a generator produces half its limit, or
                # eight of them when unlimited.
                lim = _int(_field(obj, arch, "generator_limit"))
                sexp = _int(spawn.get("exp"))
                total_exp += sexp * 8 if (not lim or lim >= 16) else sexp * (lim // 2)
                if sexp > 0:
                    slvl = _int(spawn.get("level"))
                    label = spawn.get("name") or other
                    top.append((sexp, slvl, f"{label} (generated)"))

    exp_pr_sq = math.pow(total_exp, 1.75) / (width * height + 1) if total_exp else 0
    computed = 25
    for i in range(1, 25):
        if exp_pr_sq <= levels[i]:
            computed = i
            break

    top.sort(reverse=True)
    return {
        "w": width,
        "h": height,
        "computed": computed,
        "monsters": monsters,
        "generators": generators,
        "total_exp": total_exp,
        "max_level": max((t[1] for t in top), default=0),
        "top": [{"n": t[2], "l": t[1], "e": t[0]} for t in top[:5]],
        "unknown": sorted(unknown),
    }


def classify(declared, row, delta_threshold):
    """Return the list of flags that apply to one map."""
    if declared <= 0:
        return ["unset"]

    flags = []
    if declared > ENGINE_CEILING:
        flags.append("ceiling")

    if row["total_exp"] == 0:
        # The engine always returns 1 when there is no experience on the map,
        # so the comparison says nothing.  Difficulty still drives treasure
        # generation here, which is why shops carry deliberately high values.
        if declared > 1:
            flags.append("empty")
    else:
        delta = row["delta"]
        if delta >= delta_threshold:
            flags.append("over")
        elif delta <= -delta_threshold:
            flags.append("under")
        if (row["max_level"] >= declared + SPIKE_ABS
                and row["max_level"] >= declared * SPIKE_MUL):
            flags.append("spike")
    return flags or ["ok"]


# --------------------------------------------------------------------------
# Scan
# --------------------------------------------------------------------------

def scan(mapdir, arches, levels, delta_threshold):
    rows = []
    for root, dirs, files in os.walk(mapdir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fn in sorted(files):
            path = os.path.join(root, fn)
            try:
                parsed = parse_map(path)
            except OSError:
                continue
            if parsed is None:
                continue
            header, objects = parsed
            row = analyse(header, objects, arches, levels)
            declared = _int(header.get("difficulty"))
            row["path"] = os.path.relpath(path, mapdir)
            row["name"] = header.get("name", "")
            row["region"] = header.get("region", "")
            row["declared"] = declared
            # Clamp to the engine's ceiling so a hand-set 110 does not read as
            # a divergence of 109.  Maps carrying no experience have no
            # meaningful delta at all - the engine returns 1 for all of them.
            row["delta"] = (min(declared, ENGINE_CEILING) - row["computed"]
                            if declared > 0 and row["total_exp"] > 0 else None)
            row["flags"] = classify(declared, row, delta_threshold)
            rows.append(row)
    rows.sort(key=lambda r: r["path"])
    return rows


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def build_html(rows, delta_threshold, sources):
    payload = {
        "threshold": delta_threshold,
        "spike_abs": SPIKE_ABS,
        "spike_mul": SPIKE_MUL,
        "sources": sources,
        "rows": [{
            "p": r["path"], "n": r["name"], "r": r["region"],
            "d": r["declared"], "c": r["computed"], "x": r["delta"],
            "m": r["monsters"], "g": r["generators"], "e": r["total_exp"],
            "l": r["max_level"], "w": r["w"], "h": r["h"],
            "t": r["top"], "f": r["flags"],
            "u": len(r["unknown"]),
        } for r in rows],
    }
    data = json.dumps(payload, separators=(",", ":"))
    tpl_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "difficulty_audit.tpl.html")
    with open(tpl_path, encoding="utf-8") as f:
        tpl = f.read()
    return tpl.replace("/*__DATA__*/{}", data)


def write_csv(rows, out):
    import csv
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["path", "name", "region", "declared", "computed", "delta",
                    "monsters", "generators", "total_exp", "max_monster_level",
                    "width", "height", "flags", "top_monster"])
        for r in rows:
            w.writerow([r["path"], r["name"], r["region"], r["declared"],
                        r["computed"],
                        "" if r["delta"] is None else r["delta"],
                        r["monsters"], r["generators"], r["total_exp"],
                        r["max_level"], r["w"], r["h"],
                        " ".join(r["flags"]),
                        r["top"][0]["n"] if r["top"] else ""])


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    maps_default = os.path.normpath(os.path.join(here, "..", ".."))
    devel = os.path.normpath(os.path.join(maps_default, ".."))

    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-m", "--mapdir", default=maps_default)
    ap.add_argument("-a", "--archdir",
                    default=os.path.join(devel, "crossfire-crossfire-arch"))
    ap.add_argument("-e", "--exp-table",
                    default=os.path.join(devel, "crossfire-crossfire-server",
                                         "lib", "config", "exp_table"))
    ap.add_argument("-o", "--output", default="difficulty_audit.html")
    ap.add_argument("--csv")
    ap.add_argument("--delta", type=int, default=DEFAULT_DELTA,
                    help=f"divergence before a map is flagged (default {DEFAULT_DELTA})")
    ap.add_argument("-q", "--quiet", action="store_true")
    args = ap.parse_args()

    for label, path in (("arch tree", args.archdir),
                        ("exp_table", args.exp_table),
                        ("map tree", args.mapdir)):
        if not os.path.exists(path):
            sys.exit(f"{label} not found: {path}")

    if not args.quiet:
        print(f"Loading archetypes from {args.archdir} ...", file=sys.stderr)
    arches = load_archetypes(args.archdir)
    levels = load_levels(args.exp_table)

    if not args.quiet:
        print(f"Scanning maps in {args.mapdir} ...", file=sys.stderr)
    rows = scan(args.mapdir, arches, levels, args.delta)

    # Basenames only - the report is meant to be publishable, and absolute
    # paths would carry the generating machine's directory layout into it.
    sources = {"maps": os.path.basename(os.path.normpath(args.mapdir)),
               "arch": os.path.basename(os.path.normpath(args.archdir)),
               "exp_table": os.path.basename(args.exp_table),
               "arch_count": len(arches)}
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(build_html(rows, args.delta, sources))
    if args.csv:
        write_csv(rows, args.csv)

    if not args.quiet:
        tally = {}
        for r in rows:
            for flag in r["flags"]:
                tally[flag] = tally.get(flag, 0) + 1
        summary = ", ".join(f"{k} {v}" for k, v in sorted(tally.items()))
        print(f"{len(rows)} maps, {len(arches)} archetypes: {summary}")
        print(f"wrote {args.output}" + (f" and {args.csv}" if args.csv else ""))


if __name__ == "__main__":
    main()
