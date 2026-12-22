"""APTest: an in-game scenario harness for the retail world.

Stands in for the Python client, and is driven entirely from the game. Start it
in a terminal and leave it: each scenario writes the snapshot the client would
(`ap_in.txt`, every mission open and every item held unless the scenario takes
one away), and the game loads the scenario's map and puts you at its spot on
its own. What the harness has to say appears on screen. Verdicts and every
check the game sends go to `aptest_results.txt`.

Needs the test build of the dll (`cmake --build build/game-test`), the only one
that answers these. The harness swaps it into the installed mod on start and
puts the original back when it stops, so start it before the game. Close the
real client first: both write `ap_in.txt`.

In game, in chat (or `testing_aptest <verb>` in the console):
    !next              start the first untested scenario, then the one after
    !pass [note]       record a verdict; the next untested scenario loads
    !fail <note>
    !note <text>       a finding that is not pass or fail
    !redo / !prev / !go <n>
    !tp                back to the scenario's spot
    !info / !status / !list [text]
    !give <item> / !take <item>    change what the snapshot holds
    !orb in|out|list|drop    place an orb to try (seed scenarios only)
    !door [list|drop]        looking at a one-way door: it opens near you
    plain chat               a note, recorded with where you stand

The same verbs, without the `!`, can be typed into the terminal.

Scenarios come from the installed `checkdata.txt`, so they track the data:

* Source: every `F` record, one per mission's first copy of each weapon. You are
  put at the copy with that weapon locked, so touching it sends the check and
  leaves it on the floor. Pass if a player could walk there from the mission
  start with only the mission's own requirements; fail naming what else it
  needs, which becomes a `weapon_source_gates` or `unreachable_copies` entry.
  For a drop, you are put where the monster that carries it starts: kill it
  and touch what it drops.
* Gated: every check whose data says it needs an item.
* Crates: On A Rail from `c2a2e`, with each explosive in turn.

`--unproven` keeps only the weapon sources the maps cannot prove reachable (see
`unproven_sources`), each saying why it is on the list.

`--find` runs only the `!find` scenarios (see `find_scenarios`).

`--trace` runs only the `!trace` scenarios, in each game (see `trace_scenarios`):
the line's colour and route, the fallback where a map has no nodes, toggling
off, retargeting, a target off the map, and the chat colour.

`--0.4.0` runs only the scenarios for what changed in 0.4.0 (see
`release_0_4_0_scenarios`): a mission's `COMPLETE` goes out with its checks or
not at all, and the Butterfingers toss. `--completion` is the old name for it.
They use two more verbs, standing in for the client's connection:
    !connect / !disconnect    what the snapshot says about the client
and the harness shows every COMPLETE and GOAL the game sends.

`--0.4.0-2` runs only the scenarios for what changed after 0.4.0's first
round (see `release_0_4_0_2_scenarios`): a charger's check when walked into
with use held, on full health, and without the suit; Healsanity's and
Ammosanity's pickups; and the NPC checks.

`--npc_witness` runs only the per-map Scientistsanity / Barneysanity / Soldiersanity scenarios:
witness every listed death, fail naming any that could not be witnessed or did
not send. `--npc_excluded_check` runs the NPCs the build left out, one scenario
per map: pass keeps them out, fail means they belong in `killable_npcs`.

`--pctest` runs only the precache scenarios (see `precache_scenarios`): each
map nearest the engine's 511 model slots, loaded holding every item, with a
walk-in changelevel beside you to carry the inventory into the next map.

`--sweep` is the pre-release precache check, and runs itself: every map of
every installed campaign is loaded in turn, holding every item, and read back
from `ap_boot.txt`. A map fails if it crashes the game; it warns if it is
within `SWEEP_MARGIN` slots of either table, or drops HD texture files.
Verdicts go to `aptest_results.txt` under the `sweep` group and a
summary to `build/precache_sweep.txt`. A crash stops it until the game is
relaunched; it then carries on from the next map. `--clear` with it starts over.

`--displacer` runs only the displacer scenarios (see `displacer_scenarios`): one
per Opposing Force map whose displacer Xen room holds Healsanity or Ammosanity
checks. You start where the self-teleport lands; pass if each can be picked up,
fail naming those that cannot.

`--freeplay` runs one open-ended scenario: every mission open and every item
held, starting in the hub, for playing anywhere. `!give` / `!take` still work.

`--btest` runs the scenarios for bugs under investigation, each one a fix (or a
reproduction) waiting on play to confirm it.

`--transition` runs the transition rando group: anything on that work awaiting
a human check (see `transition_scenarios`). It is appended to as work lands that only play can
confirm; a scenario stays until its verdict is in, and a fix clears its title.

`--maplogic [--chapters <list>]` runs map logic discovery for the transition
rando (see `maplogic_scenarios`), chapter by chapter in rollout order (or only
the named chapters), four scenarios each:
    1 forward from the chapter's start to its end, crowbar only;
    2 backward, carrying on from 1's save (its level state and holdings);
    3 backward from the end, every map fresh, crowbar only;
    4 forward, carrying on from 3's save.
`!pass` or `!fail` saves the game for the scenario after. Labels `T1`..`Tn`
mark each map's transitions in game. `!give` and `!take` are kept in order
with each note, and each note records the map it was made on, so
`tools/map_logic_report.py` can tell what each finding needed. A note does not
end the scenario; `!pass` or `!fail` does. Conventions:
    !note T3 needs <item or group>    !note T2 one-way <kind>
    !note seg <name>                  !note oneway lift|drop|shaft|door
The last records where you stand as the return teleporter's spot: at the bottom
of the obstacle, facing back the way you came.

`--transitionfeel` plays the seamless transition transform with set pairs (see
`transition_feel_scenarios`): walk out through one transition and in through
another, turned, at speed, and back.

`--group <name>` picks any group by name: sources, find, trace, parity, 0.4.0,
0.4.0-2, npc_witness, npc_excluded_check, pctest, sweep, displacer, freeplay,
btest, transition, maplogic or transitionfeel.

Every verdict is recorded with its group (the mode it was run in). To start a
group over:
    !clear             asks; !clear yes drops this group's results
    --clear            the same from the command line, with the group's flag,
                       without launching anything
What is dropped is kept in `aptest_results_cleared.txt`.

`--parity` runs only the Sven parity scenarios (see `parity_scenarios`): the
behaviour this game was brought in line with the Sven Co-op plugin on. They
use three more verbs, standing in for what the real client would deliver:
    !item <name>       a filler item arrives (Ammo Cache, Medkit, ...)
    !trap <name>       a trap arrives (Scientist Trap, Bot Swarm Trap, ...)
    !deathlink         somebody else's DeathLink arrives
and the harness shows every DEATH and CHAT the game sends.

Usage:
    python tests/aptest/aptest.py [--game-root "<Half-Life>"] [--unproven | --find | --trace | --parity | --0.4.0 | --0.4.0-2 | --npc_witness | --npc_excluded_check | --pctest | --sweep | --displacer | --freeplay | --btest | --transition | --maplogic [--chapters <list>] | --transitionfeel | --group <name>] [--clear]
"""

from __future__ import annotations

import argparse
import copy
import json
import importlib.util
import math
import os
import re
import shutil
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# Equipment every scenario holds unless it takes it away. Weapons come from the
# `K` records.
EQUIPMENT = ["HEV Suit", "Long Jump Module", "Flashlight", "PCV",
             "Night Vision Goggles", "Security Armor", "Melee Throw"]

# The test build of the server dll, which is the only one that answers the
# harness. Swapped into the installed mod for as long as the harness runs.
TEST_DLL = REPO / "build" / "game-test" / "hl.dll"
# Something only the test build carries, to tell the two apart.
TEST_DLL_MARKER = b"testing_aptest"

CRATE_MAP = "c2a2e"
# `kHubMap` in game/src/ap_hub.cpp.
HUB_MAP = "ap_lobby_alpha"

# Cells a source's flood fill may visit before it is left unproven.
UNPROVEN_FILL_LIMIT = 1_500_000
EXPLOSIVES = ["Hand Grenade", "Satchel Charge", "MP5", "RPG", "Tripmine"]


def load_bridge():
    """The client's own bridge module, loaded by path: the world package
    imports Archipelago, which this script has no need of."""
    path = REPO / "apworld" / "half_life" / "client" / "bridge.py"
    spec = importlib.util.spec_from_file_location("aptest_bridge", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_data():
    """The world's data module, by path for the same reason. Registered under
    its own name first, which `pkgutil.get_data` looks it up by."""
    path = REPO / "apworld" / "half_life" / "data" / "__init__.py"
    spec = importlib.util.spec_from_file_location("aptest_data", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# The air acceleration curve, the same one the client walks.
DATA = load_data()


# -------------------------------------------------------------- checkdata


@dataclass
class Chapter:
    key: str
    name: str
    maps: list[str]
    campaign: str = ""


@dataclass
class Location:
    id: int
    map: str
    kind: str
    arg: str
    name: str
    pos: str = ""
    needs: str = ""
    # From `A` and `H` records: stand-ins tagged as this check, and what
    # `!find` says about it.
    aliases: list[str] = field(default_factory=list)
    note: str = ""
    # From an `X` record: hurting it fails the mission, and the hurt sends.
    harm: bool = False


@dataclass
class Source:
    id: int
    map: str
    pos: str
    needs: str
    drop: str


@dataclass
class Transition:
    """An `E` record: one trigger_changelevel."""
    id: str
    map: str
    to: str
    at: tuple[float, float, float]
    kind: str
    partner: str
    origin: tuple[float, float, float]
    yaw: float
    use_only: bool


@dataclass
class CheckData:
    data_version: str = ""
    chapters: list[Chapter] = field(default_factory=list)
    locations: dict[int, Location] = field(default_factory=dict)
    sources: list[Source] = field(default_factory=list)
    gated: dict[str, str] = field(default_factory=dict)  # classname -> item
    goal_chapter: str = ""
    transitions: list[Transition] = field(default_factory=list)

    def chapter_of(self, map_name: str) -> Chapter | None:
        return next((c for c in self.chapters if map_name in c.maps), None)

    def by_name(self, name: str) -> Location | None:
        return next((l for l in self.locations.values() if l.name == name), None)


def read_checkdata(path: Path) -> CheckData:
    data = CheckData()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        f = line.split("|")
        if f[0] == "D":
            data.data_version = f[1]
        elif f[0] == "G" and len(f) >= 2:
            data.goal_chapter = f[1]
        elif f[0] == "C" and len(f) >= 6:
            data.chapters.append(Chapter(f[2], f[3], f[4].split(","),
                                         f[7] if len(f) > 7 else ""))
        elif f[0] == "L" and len(f) >= 6:
            data.locations[int(f[1])] = Location(
                int(f[1]), f[2], f[3], f[4], f[5],
                f[6] if len(f) > 6 else "", f[7] if len(f) > 7 else "",
            )
        elif f[0] == "F" and len(f) >= 5:
            data.sources.append(Source(int(f[1]), f[2], f[3], f[4],
                                       f[5] if len(f) > 5 else ""))
        elif f[0] == "K" and len(f) >= 3:
            data.gated[f[1]] = f[2]
        elif f[0] == "E" and len(f) >= 14:
            data.transitions.append(Transition(
                f[1], f[2], f[3], tuple(float(v) for v in f[5].split()), f[6], f[7],
                tuple(float(v) for v in f[9].split()), float(f[10]), f[13] == "1"))
        elif f[0] == "X" and len(f) >= 2 and int(f[1]) in data.locations:
            data.locations[int(f[1])].harm = True
        elif f[0] in ("A", "H") and len(f) >= 3 and int(f[1]) in data.locations:
            owner = data.locations[int(f[1])]
            if f[0] == "A":
                owner.aliases.append(f[2])
            else:
                owner.note = f[2]
    return data


# -------------------------------------------------------------- scenarios


@dataclass
class Scenario:
    title: str
    map: str
    pos: str = ""
    take: list[str] = field(default_factory=list)
    expect: list[int] = field(default_factory=list)
    steps: str = ""
    # Missions locked for this scenario, and the seed's `ally_weapon_drops`.
    closed: list[str] = field(default_factory=list)
    ally_drops: bool = True
    # Locations the server already has, such as a part's arrival, so a part
    # warp to it is allowed.
    checked: list[int] = field(default_factory=list)
    # Whether the snapshot says the client is connected. `!connect` and
    # `!disconnect` change it mid-scenario.
    connected: bool = True
    # Missions whose `COMPLETE` this scenario is waiting for. Any other one the
    # game sends is called out.
    expect_complete: list[str] = field(default_factory=list)
    # The seed's `butterfingers_reissue`.
    butterfingers_reissue: bool = True
    # The seed's air acceleration [minimum, maximum], or None to leave it to the
    # game. `!give` / `!take Progressive Air Acceleration` step it.
    air_acceleration: tuple[int, int] | None = None
    # The seed's `melee_throw`: whether Melee Throw is in the pool at all.
    melee_throw: bool = True
    # Placed crouched, for a spot in a vent.
    crouch: bool = False
    # The seed's `viewmodel_style` as the campaign key whose hands every map
    # uses, or "" for each map's own.
    viewmodel_hands: str = ""
    # Only `!tp` goes to `pos`; arriving starts at the map's spawn, for a spot
    # that would kill a player placed on it.
    manual_tp: bool = False
    # Test-only locations the game tags for this scenario alone, so NPCs left
    # out of the data can be labelled, found and traced: `(id, L record)`.
    probes: list[tuple[int, str]] = field(default_factory=list)
    # Checks to draw a trace line to once placed, in turn: each one arriving
    # moves the line on to the next not yet collected.
    trace: list[int] = field(default_factory=list)
    # Exactly what the snapshot holds (the crowbar always comes), in place of
    # every item; for map logic discovery.
    holds: list[str] | None = None
    # The way the player faces when placed, in degrees.
    yaw: float | None = None
    # `(text, "x y z")` labels drawn at points in the map.
    labels: list[tuple[str, str]] = field(default_factory=list)
    # Label every transition of whatever map the player is on (`T<n> > <to>`),
    # marking this one, the entry, as `(entry)`. None for no transition labels.
    entry: str | None = None
    # Transition pairs the dll plays with for this scenario, in place of a seed's.
    pairs: list[tuple[str, str]] = field(default_factory=list)
    # The game is saved under this name on `!pass` or `!fail`.
    save_as: str = ""
    # Start by loading this save (wherever it was taken) instead of `map`.
    load: str = ""
    # Start holding what the scenario with this title last ended holding (its
    # own `holds` plus what was given in it), and keep counting from there.
    inherit: str = ""
    # A transitions mode seed's slot data, published as the client would: the
    # dll plays its pairing, and only its chapters are open.
    seed: dict | None = None


def seed_file_scenario(path: Path) -> Scenario:
    """One scenario playing a whole generated seed, from `tools/seed_run.py`."""
    seed = json.loads(path.read_text(encoding="utf-8"))
    spoiler = path.parent / "transitions.txt"
    return Scenario(
        title=f"Seed run {path.parent.name}",
        map=seed["start_map"], entry="", seed=seed,
        steps="\n".join([
            f"Seed {path.parent.name}: {len(seed.get('transition_pairs', []))} pairs,"
            f" {len(seed.get('one_way_transitions', {}))} one-way,"
            f" {len(seed.get('inert_transitions', []))} inert,"
            f" starting on {seed['start_map']}.",
            f"Spoiler: {spoiler}",
            "Labels name each trigger by id and where it leads. Play the seed",
            "through: each transition should go where the spoiler says, and one",
            "labelled (not in seed) or (inert) should do nothing.",
            "!note <what> for anything wrong on the way, then !pass or !fail <what>.",
        ]))


# Teleporters and door openers placed in game with `!orb` and `!door`, for
# working out one-ways before they go into the map data (TRANSITION_RANDO.md
# 3.3). Every scenario seed carries them.
WORKSHOP = Path(__file__).parent / "workshop.json"


def load_workshop() -> dict:
    try:
        data = json.loads(WORKSHOP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {"orbs": list(data.get("orbs", [])),
            "teleporters": list(data.get("teleporters", [])),
            "door_openers": list(data.get("door_openers", []))}


def nearest_transition(data: "CheckData", map_name: str, at) -> str:
    """The map's transition nearest `at` across the floor: an orb's own. Height
    is left out, as a trigger can hang far above the room it belongs to."""
    ts = [t for t in data.transitions if t.map == map_name]
    if not ts:
        return ""
    return min(ts, key=lambda t: math.dist(at[:2], t.at[:2])).id


def migrate_workshop(data: "CheckData") -> None:
    """Teleporters placed spot to spot become an entrance tied to the
    transition nearest it and an exit tied to the one nearest its landing."""
    work = load_workshop()
    if not work["teleporters"]:
        return
    for tp in work["teleporters"]:
        work["orbs"].append({"map": tp["map"], "kind": "out", "label": tp.get("label", "Teleporter"),
                             "key": nearest_transition(data, tp["map"], tp["at"]),
                             "at": tp["at"][:3], "yaw": 0.0})
        work["orbs"].append({"map": tp["to_map"], "kind": "in", "label": "",
                             "key": nearest_transition(data, tp["to_map"], tp["to"]),
                             "at": tp["to"][:3], "yaw": tp["to"][3] if len(tp["to"]) > 3 else 0.0})
    work["teleporters"] = []
    save_workshop(work)


def save_workshop(data: dict) -> None:
    WORKSHOP.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def load_seed(name: str) -> dict:
    """A seed's slot data kept under `seeds/`, from the apworld's generator."""
    return json.loads((Path(__file__).parent / "seeds" / f"{name}.json").read_text(
        encoding="utf-8"))


def cache_key(data: CheckData) -> str:
    """What the cached verdicts depend on: the data and the confirmed list."""
    import hashlib
    confirmed = (REPO / "tools" / "campaigns").glob("*.py")
    digest = hashlib.sha1(b"".join(p.read_bytes() for p in sorted(confirmed)))
    return f"{data.data_version}:{digest.hexdigest()[:8]}"


def unproven_sources(data: CheckData, game_root: Path,
                     cache: Path) -> dict[tuple[int, str], str]:
    """`{(location id, map): why}` for every source the maps cannot prove.

    Proven means a copy lying in the map, needing nothing beyond its mission,
    whose flood fill (the generator's, a crouched player ignoring gravity)
    reaches the map's start or a landmark. Everything else needs a player:

    * a drop: the monster has to die somewhere its weapon can be reached;
    * a copy handed over, which has no position to test;
    * a copy behind a gate, which someone set by hand from play;
    * a copy whose fill never reaches an entry (sealed, or out of bounds), or
      runs past the cell limit first.

    Slow (a fill per copy), so cached beside the results, keyed on the data
    version.
    """
    if cache.is_file():
        lines = cache.read_text(encoding="utf-8").splitlines()
        if lines and lines[0] == cache_key(data):
            found = {}
            for line in lines[1:]:
                location_id, map_name, why = line.split("|", 2)
                found[(int(location_id), map_name)] = why
            return found

    sys.path.insert(0, str(REPO / "tools"))
    from bsp_entities import ClipHull, load_map
    from build_campaign_data import fill_reaches_entry, map_entries, point_seeds
    from campaigns import KNOWN_CAMPAIGNS

    game_dir = {m: c.game_dir for c in KNOWN_CAMPAIGNS for m in c.maps}
    # Already settled in play: `confirmed_copies` in tools/campaigns.
    # A map, or one copy as `map@x y z`.
    confirmed = {
        (f"{c.display('First ' + item)}", key)
        for c in KNOWN_CAMPAIGNS for item, keys in c.confirmed_copies.items()
        for key in keys
    }
    found: dict[tuple[int, str], str] = {}
    for source in data.sources:
        key = (source.id, source.map)
        name = data.locations[source.id].name
        if ((name, source.map) in confirmed
                or (name, f"{source.map}@{source.pos}") in confirmed):
            continue
        if source.drop:
            found[key] = f"dropped by an {source.drop}" if source.drop == "ally" \
                else f"dropped by a {source.drop}"
            continue
        if not source.pos:
            found[key] = "handed over; nothing to test"
            continue
        if source.needs:
            found[key] = f"behind a gate on {source.needs}, set by hand"
            continue
        bsp = game_root / game_dir[source.map] / "maps" / f"{source.map}.bsp"
        position = tuple(float(v) for v in source.pos.split())
        print(f"  filling from {data.locations[source.id].name} on {source.map}"
              " (cached after the first run) ...", flush=True)
        # Well past the generator's limit for pools: a weapon in open level
        # is often a long way from any way in. Settles all but a handful.
        verdict = fill_reaches_entry(ClipHull(bsp), map_entries(load_map(bsp)),
                                     point_seeds(position), limit=UNPROVEN_FILL_LIMIT)
        if verdict is False:
            found[key] = "sealed: its fill never reaches a way into the map"
        elif verdict is None:
            found[key] = "its fill ran out of cells before reaching a way in"

    cache.write_text("\n".join([cache_key(data)] + [
        f"{i}|{m}|{why}" for (i, m), why in found.items()
    ]) + "\n", encoding="utf-8")
    return found


def find_scenarios(data: CheckData) -> list[Scenario]:
    """`!find` for a weapon with no copy on the current map: the earliest copy
    the player can reach, or the earliest at all when none can be.

    Mirrors `EarliestSource` in ap_locations.cpp: campaign order, ally drops
    left out (as the seed's default), a copy available when its mission is open
    and its `needs` are held.
    """
    order = {c.key: i for i, c in enumerate(data.chapters)}

    def rank(source: Source) -> tuple[int, int]:
        chapter = data.chapter_of(source.map)
        return order[chapter.key], chapter.maps.index(source.map)

    def where(source: Source) -> str:
        chapter = data.chapter_of(source.map)
        part = chapter.maps.index(source.map) + 1
        return f"{chapter.name}, part {part} ({source.map})"

    # A weapon with copies in at least three missions, so locking the earliest
    # still leaves a later one to fall back to.
    by_id: dict[int, list[Source]] = {}
    for source in data.sources:
        if source.drop != "ally" and data.chapter_of(source.map) is not None:
            by_id.setdefault(source.id, []).append(source)
    # `!find` matches by substring, and "First Glock" is inside "Blue Shift:
    # First Glock", so only a name nothing else contains answers by itself.
    names = [l.name.lower() for l in data.locations.values()]

    def unique(name: str) -> bool:
        return sum(name.lower() in n for n in names) == 1

    candidates = []
    for id_, sources in by_id.items():
        if not unique(data.locations[id_].name):
            continue
        sources.sort(key=rank)
        chapters = {data.chapter_of(s.map).key for s in sources}
        if len(chapters) >= 3 and not sources[0].needs:
            candidates.append((len(chapters), id_))
    _, weapon_id = max(candidates)
    sources = by_id[weapon_id]
    location = data.locations[weapon_id]
    first = data.chapter_of(sources[0].map)
    second = next(s for s in sources if data.chapter_of(s.map) is not first)
    # Somewhere to stand with no copy of it.
    copy_maps = {s.map for s in data.sources if s.id == weapon_id}
    stand = next(m for c in data.chapters for m in c.maps if m not in copy_maps)
    query = location.name.lower()
    every = sorted({data.chapter_of(s.map).key for s in sources})

    def scenario(title: str, closed: list[str], expect: list[str]) -> Scenario:
        return Scenario(
            title=f"Find: {title}", map=stand, closed=closed, ally_drops=False,
            steps="\n".join([f"Type !find {query} and expect:", *expect,
                              "!pass if it matches, else !fail <what it said>."]),
        )

    out = [
        scenario(f"{location.name}, every mission open", [], [
            "  '...the earliest available is in:'",
            f"  In {where(sources[0])}, with an ap_warp line.",
        ]),
        scenario(f"{location.name}, {first.name} locked", [first.key], [
            "  '...the earliest available is in:'",
            f"  In {where(second)}, with an ap_warp line.",
        ]),
        scenario(f"{location.name}, every copy's mission locked", every, [
            "  '...the earliest is in a locked map:'",
            f"  In {where(sources[0])}, and no ap_warp line.",
        ]),
    ]

    # A copy behind an item: skipped while the item is missing.
    gated = [(rank(s), s) for s in data.sources
             if s.needs and s.drop != "ally" and data.chapter_of(s.map) is not None
             and unique(data.locations[s.id].name)
             and all(rank(o) >= rank(s) for o in data.sources
                     if o.id == s.id and o.drop != "ally"
                     and data.chapter_of(o.map) is not None)]
    if gated:
        _, source = min(gated, key=lambda g: g[0])
        location = data.locations[source.id]
        others = [o for o in data.sources if o.id == source.id and o is not source
                  and o.drop != "ally" and data.chapter_of(o.map) is not None]
        item = source.needs.split(" or ")[0]
        query = location.name.lower()
        copy_maps = {o.map for o in data.sources if o.id == source.id}
        stand = next(m for c in data.chapters for m in c.maps if m not in copy_maps)
        nxt = min(others, key=rank) if others else None
        out.append(Scenario(
            title=f"Find: {location.name} without the {item}",
            map=stand, take=[item], ally_drops=False,
            steps="\n".join([
                f"Its earliest copy, {where(source)}, needs the {item}, which you",
                f"do not hold. Type !find {query} and expect:",
                *([f"  '...the earliest available is in:' {where(nxt)}."] if nxt else
                  [f"  '...the earliest needs the {source.needs}, which you do not have:'",
                   f"  In {where(source)}, with an ap_warp line."]),
                f"Then !give {item}, !find {query} again, and expect {where(source)}",
                f"after '...the earliest available is in:', with 'Needs the {source.needs} to reach.'",
                "!pass if both match, else !fail <what it said>.",
            ]),
        ))
    return out


# What chat should look like in each game: the HUD colour.
CHAT_COLOUR = {
    "half_life": "Half-Life's usual orange-yellow",
    "opposing_force": "green, like Opposing Force's HUD",
    "blue_shift": "blue, like Blue Shift's HUD",
}
CAMPAIGN_NAME = {"half_life": "Half-Life", "opposing_force": "Opposing Force",
                 "blue_shift": "Blue Shift"}
# A map with at least this many nodes has a graph worth routing along.
TRACE_RICH_NODES = 30


def node_counts(data: CheckData, game_root: Path) -> dict[str, int]:
    """`info_node`s per campaign map: what `!trace` has to route along."""
    sys.path.insert(0, str(REPO / "tools"))
    from bsp_entities import load_map
    from campaigns import KNOWN_CAMPAIGNS

    game_dir = {m: c.game_dir for c in KNOWN_CAMPAIGNS for m in c.maps}
    counts: dict[str, int] = {}
    for chapter in data.chapters:
        for map_name in chapter.maps:
            bsp = game_root / game_dir.get(map_name, "valve") / "maps" / f"{map_name}.bsp"
            if bsp.is_file():
                counts[map_name] = sum(e.get("classname") == "info_node"
                                       for e in load_map(bsp))
    return counts


def trace_scenarios(data: CheckData, nodes: dict[str, int]) -> list[Scenario]:
    """`!trace` in each game: one scenario per line colour on the best-noded map
    that has one, standing on the check, a map with no nodes, `!trace` with no
    text, and once overall a target off the map and a map change mid-trace.

    The line is red to health (wall units and Xen's pools), orange to HEV
    chargers, blue to weapons. Mirrors `LineColour` in ap_locations.cpp.
    """
    # Every positioned check on a map: (location, map, pos, colour).
    def colour(location: Location) -> str:
        if location.kind == "weapon_pickup":
            return "BLUE"
        return "ORANGE" if location.arg.startswith("func_recharge") else "RED"

    spots: list[tuple[Location, str, str, str]] = []
    for location in data.locations.values():
        if location.kind == "charger" and location.pos and not location.needs:
            spots.append((location, location.map, location.pos, colour(location)))
    for source in data.sources:
        if source.pos and not source.drop and not source.needs:
            location = data.locations[source.id]
            spots.append((location, source.map, source.pos, "BLUE"))

    def campaign_of(map_name: str) -> str:
        chapter = data.chapter_of(map_name)
        return chapter.campaign if chapter else ""

    def query(location: Location) -> str:
        return location.name.lower()

    off = "Then !trace alone: the line is gone within a second, nothing printed."
    verdict = "!pass, or !fail <what was wrong>."
    out: list[Scenario] = []
    campaigns = list(dict.fromkeys(c.campaign for c in data.chapters if c.campaign))
    for campaign in campaigns:
        game = CAMPAIGN_NAME.get(campaign, campaign)
        chat = f"Chat text (these lines) should be {CHAT_COLOUR.get(campaign, 'unchanged')}."
        mine = [s for s in spots if campaign_of(s[1]) == campaign]
        rich = sorted((s for s in mine if nodes.get(s[1], 0) >= TRACE_RICH_NODES),
                      key=lambda s: -nodes[s[1]])

        def first(want: str):
            return next((s for s in rich if s[3] == want
                         and not (want == "RED" and s[0].arg.startswith("trigger_hurt"))),
                        None)

        for want, what in (("RED", "health charger"), ("ORANGE", "HEV charger"),
                           ("BLUE", "weapon")):
            spot = first(want)
            if spot is None:
                continue
            location, map_name, _, _ = spot
            # Another check on the same map, to retarget to.
            other = next((s for s in mine if s[1] == map_name and s[0] is not location), None)
            steps = [
                f"{game}, {map_name} ({nodes[map_name]} nodes), from the map's start.",
                f"Type !trace {query(location)}. Expect the !find answer, then a",
                f"line in {want} from you along the walkable route to it.",
                "Walk it: the line is redrawn from you each second.",
            ]
            if other is not None:
                steps.append(f"With it on, !trace {query(other[0])}: it switches to a "
                             f"line in {other[3]} to that one, after its !find answer.")
            steps += [off, chat, verdict]
            out.append(Scenario(title=f"Trace: {game} {what} on {map_name} from the start",
                                map=map_name, steps="\n".join(steps)))

        # Standing on it: one short line, no fallback message.
        if rich:
            location, map_name, pos, want = rich[0]
            out.append(Scenario(
                title=f"Trace: {game} standing at {location.name}",
                map=map_name, pos=pos, steps="\n".join([
                    f"You are next to it. !trace {query(location)}: a short line in {want}",
                    "straight to it, and no 'No walking route' line.",
                    "Then collect it (use the charger, take the weapon): the line",
                    "goes away by itself, with nothing printed but the check itself.",
                    "!trace it again: a line, which collecting it again does not end.",
                    off, verdict,
                ])))

        # No graph, or next to none: the straight-line fallback.
        sparse = sorted(mine, key=lambda s: nodes.get(s[1], 0))
        if sparse and nodes.get(sparse[0][1], 0) < TRACE_RICH_NODES:
            location, map_name, _, want = sparse[0]
            out.append(Scenario(
                title=f"Trace: {game} fallback on {map_name} "
                      f"({nodes.get(map_name, 0)} nodes) to {location.name}",
                map=map_name, steps="\n".join([
                    f"{map_name} has {nodes.get(map_name, 0)} nodes. From the start,",
                    f"!trace {query(location)}. Out of sight of it, expect once",
                    "'No walking route known from here; the line points straight",
                    f"at it.' and a straight line in {want}; in sight, a straight line and",
                    "no message. Nothing should hang or stutter.",
                    off, verdict,
                ])))

        # No text: the nearest unfound check.
        if rich:
            map_name = rich[0][1]
            out.append(Scenario(
                title=f"Trace: {game} nearest check on {map_name}",
                map=map_name, steps="\n".join([
                    "!trace with nothing after it. Expect the same answer as !find",
                    "with nothing after it, and a line to that check in its colour",
                    "(red health, orange HEV, blue weapon).",
                    off, chat, verdict,
                ])))

    # Once: Xen's healing pools are red like the wall units.
    pool = next((s for s in spots if s[0].arg.startswith("trigger_hurt")
                 and nodes.get(s[1], 0) >= TRACE_RICH_NODES), None)
    if pool is not None:
        location, map_name, _, _ = pool
        out.append(Scenario(
            title=f"Trace: healing pool {location.name}", map=map_name,
            steps="\n".join([
                f"!trace {query(location)}: a RED line to the pool, ending at the",
                "water rather than stopping well short of it.", off, verdict,
            ])))

    # Once: a target on another map, and the map changing under a trace.
    here = next((s for s in spots if nodes.get(s[1], 0) >= TRACE_RICH_NODES), None)
    away = next((s for s in spots if here is not None and s[1] != here[1]), None)
    if here is not None and away is not None:
        out.append(Scenario(
            title=f"Trace: off the map, and a map change, from {here[1]}",
            map=here[1], steps="\n".join([
                f"!trace {query(away[0])}: the !find answer (where it is, how to get",
                "there), then 'Nothing on this map to trace to.' and no line.",
                f"Then !trace {query(here[0])} (a line), then !hub. In the hub: no line.",
                "!trace there starts a new trace rather than stopping the old one.",
                verdict,
            ])))
    return out


# The longest line the chat area shows whole.
STEP_WIDTH = 150


def reflow(steps: str) -> list[str]:
    """A scenario's steps as whole sentences, one message each.

    The steps are written wrapped to fit the source, and each line sent on its
    own reads as a string of fragments in the chat area. Lines are joined until
    one ends a sentence, and a sentence longer than the chat area is broken
    between words.
    """
    sentences: list[str] = []
    current = ""
    for line in steps.splitlines():
        line = line.strip()
        if not line:
            continue
        current = f"{current} {line}".strip()
        if current.rstrip("'\")").endswith((".", "!", "?", ":")):
            sentences.append(current)
            current = ""
    if current:
        sentences.append(current)
    out: list[str] = []
    for sentence in sentences:
        while len(sentence) > STEP_WIDTH:
            cut = sentence.rfind(" ", 0, STEP_WIDTH)
            if cut <= 0:
                break
            out.append(sentence[:cut])
            sentence = sentence[cut + 1:]
        out.append(sentence)
    return out


# What `!item` and `!trap` can send: the names `GrantFiller` and `SpringNow`
# in the game answer to.
FILLER = ("Medkit", "Health Charge", "Armor Battery", "Ammo Cache")
TRAPS = ("Scientist Trap", "Headcrab Trap", "Bot Swarm Trap", "Butterfingers Trap",
         "Bunny Hop Trap", "Sticky Key Trap", "Reload Trap")


def parity_scenarios(data: CheckData) -> list[Scenario]:
    """The behaviour brought in line with the Sven Co-op plugin, one scenario
    per change (the ids are `.claude/sven-parity-handoff.md`'s).

    Missions are looked up by key, so the scenarios follow the data.
    """
    by_key = {c.key: c for c in data.chapters}
    index = {c.key: i for i, c in enumerate(data.chapters)}

    def reached(key: str) -> list[int]:
        """Every part of a mission arrived at, so each can be part-warped to."""
        maps = set(by_key[key].maps)
        return [l.id for l in data.locations.values()
                if l.kind == "map_reached" and l.map in maps]

    office = by_key["c1a2"]
    blast = by_key["c1a4"]
    verdict = "!pass, or !fail <what was different>."
    out = [
        Scenario(
            title="Parity B1/B5: !find wording and old-style names",
            map=office.maps[0], steps="\n".join([
                f"!find {office.name.lower()} - health charger 1 (part 1), then",
                f"!find {office.name.lower()}: health charger 1 (part 1).",
                f"Both name '{office.name}: Health Charger 1 (Part 1)' and answer in",
                "two lines: '<direction>, <height>, about N units away.' (the height",
                "as 'level with you', 'a little above you', 'well below you' ...),",
                "then 'You have a clear line to it.' or 'Something solid is in the way.'",
                f"Then !find {office.name.lower()}: health charger 1 (part 2): it is off",
                "this map, and the last line says 'Get there with !warp ...'.",
                verdict,
            ])),
        Scenario(
            title="Parity B2: melee throw does four times a swing",
            map=office.maps[0], steps="\n".join([
                "Find a zombie (later in this map). Throw the crowbar at it",
                "(the throw key): a zombie on Normal dies in two throws, where",
                "it takes five swings.",
                verdict,
            ])),
        Scenario(
            title="Parity O4/O11: !ap numbers and the new !warp forms",
            map=office.maps[0], checked=reached(office.key), steps="\n".join([
                "!ap: each line ends '(hl N)', '(of N)' or '(bs N)' before its status,",
                f"{office.name} as '(hl {sum(1 for c in data.chapters[:index[office.key]] if c.campaign == office.campaign)})'.",
                "!warp hl <that number> goes there. Every part is marked reached, so",
                f"each of these goes to {office.name} part 2: !warp office 2,",
                "!warp office p2, !warp office part 2, !warp office pt 2,",
                f"and !warp {office.maps[1]} (the map name).",
                f"!warp {by_key['c2a3'].maps[2]}: refused, part 3 of a mission not reached.",
                verdict,
            ])),
        Scenario(
            title="Parity O6/O12: renamed weapons and the tracker's weapon blocks",
            map=office.maps[0], steps="\n".join([
                "!find displacer cannon and !find barnacle grapple each name",
                "'Opposing Force: First Displacer Cannon' / '... First Barnacle Grapple'.",
                "!tracker weapons: one 'Half-Life: Weapons (f/t)' block per game, the",
                "weapon checks under it and no longer under any map.",
                "!tracker opposing: Opposing Force's missions and its weapons block.",
                verdict,
            ])),
        Scenario(
            title="Parity O8: grenades once per mission load",
            map=office.maps[0], steps="\n".join([
                "Throw every hand grenade (and use up satchels, tripmines, snarks).",
                "!take Flashlight then !give Flashlight (a new snapshot): none come back.",
                "Walk on into part 2: still none. Die and reload: still none.",
                "!redo (a mission load): they are back.",
                verdict,
            ])),
        Scenario(
            title="Parity O9: the flashlight key without the flashlight",
            map=office.maps[0], take=["Flashlight"], steps="\n".join([
                "Press the flashlight key: 'You have not found the Flashlight yet.'",
                "Hold it down or mash it: at most once a second.",
                "!give Flashlight: the key works.",
                verdict,
            ])),
        Scenario(
            title="Parity O9: the night vision key without the goggles",
            map=by_key["of1a1"].maps[0], take=["Night Vision Goggles"],
            steps="\n".join([
                "Press the flashlight key: 'You have not found the Night Vision",
                "Goggles yet.' At most once a second.",
                verdict,
            ])),
        Scenario(
            title="Parity O10/O15: Ammo Cache and trap messages",
            map=office.maps[0], steps="\n".join([
                "Fire off some of several weapons' ammo, then !item Ammo Cache:",
                "every weapon you carry is topped up, not only the one in your hands",
                "(two clips' worth; 20 for grenades and the like; 2 RPG rockets).",
                "!trap Scientist Trap: 'Someone called for a science team.'",
                "!trap Headcrab Trap: 'What remarkable specimen!'",
                verdict,
            ])),
        Scenario(
            title="Parity O13: plain chat goes out, commands do not",
            map=office.maps[0], steps="\n".join([
                "Say 'hello' in chat: the harness shows 'CHAT: <your name> | hello',",
                "and the line still shows in game. !ap: no CHAT for it.",
                verdict,
            ])),
    ]

    for key, name in (("c1a2", "Freeman"), ("of1a1", "Shephard"),
                      ("ba_security1", "Barney")):
        chapter = by_key.get(key)
        if chapter is None:
            continue
        out.append(Scenario(
            title=f"Parity O14: a death in {chapter.name} is {name}'s",
            map=chapter.maps[0], steps="\n".join([
                f"kill in the console: the harness shows 'DEATH: {name} | ...'.",
                "!deathlink: you die, and the harness shows no DEATH for it",
                "(within 2 seconds it is the DeathLink's, not yours).",
                verdict,
            ])))

    out += [
        *menu_scenarios("Parity O16", office, blast, reached(office.key)),
    ]
    return out


def menu_scenarios(prefix: str, office: Chapter, blast: Chapter,
                   reached: list[int]) -> list[Scenario]:
    """`!menu` laid out as the Half-Life 2 game's: 1-7 entries, 8 back to the
    page before, 9 more, 0 exit."""
    verdict = "!pass, or !fail <what was different>."
    return [
        Scenario(
            title=f"{prefix}: !menu warp pages",
            map=office.maps[0], checked=reached, closed=[blast.key],
            steps="\n".join([
                "!menu: 'Archipelago' with 1. Warp to a mission, 2. Warp points,",
                "3. Tracker, 4. Find the nearest check, 5. Trace to the nearest",
                "check, 6. Go to the hub, 7. Set this part's warp point, and",
                "0. Exit, with no 8. Back. The number keys pick, not weapons.",
                "A number with nothing on it leaves the menu up.",
                "1, then Half-Life: its open missions as '<n>. <name> [status]',",
                f"without {blast.name} (locked). 9 shows the next 7 and 8 the",
                "page before; 8 on the first page goes back to the games, and 8",
                "again to the main page.",
                "1, Half-Life, Office Complex: 'From the start', then each part",
                "as 'Part N (f/t found)'. Pick Part 3: you warp there.",
                verdict,
            ])),
        Scenario(
            title=f"{prefix}: !menu tracker, nearest, warp points, hub, exit",
            map=office.maps[0], steps="\n".join([
                "!setwarp here, then !menu, 2: 'here (Office Complex)'. Pick it:",
                "you warp to it.",
                "!menu, 3: 'Tracker: Office Complex [status]', then 'Part N: f/t'",
                "for each part, '(here)' on this one, then 'Weapons: f/t' and",
                "'Track another mission'.",
                "Pick this part: unfound first, found greyed '[done]'. Picking one",
                "gives the !find answer for it and draws a line to it. 8: back to",
                "the tracker.",
                "Track another mission, then a game: its missions as '<name>: f/t'.",
                "Pick one: the tracker follows it.",
                "!menu, 4: the !find answer for the nearest check.",
                "!menu, 5: a line is drawn to it. !menu shows 'Stop tracing', and",
                "picking that removes the line.",
                "!menu, then !menu again: it closes. !menu, 0: it closes, and the",
                "number keys pick weapons again.",
                "!menu, 7: the warp point for this part is set.",
                "!menu, 6: you go to the hub.",
                verdict,
            ])),
    ]


def nav_parity_scenarios(data: CheckData, game_root: Path) -> list[Scenario]:
    """0.4.0's navigation brought in line with the Half-Life 2 game: the menu,
    !trace to a part's way in and a mission's way out, and Blue Shift's warp
    points naming their mission."""
    by_key = {c.key: c for c in data.chapters}
    office = by_key.get("c1a2")
    blast = by_key.get("c1a4")
    if office is None or blast is None:
        return []
    verdict = "!pass, or !fail <what was different>."
    names = {l.name: l for l in data.locations.values()}
    part2 = next((l for l in data.locations.values()
                  if l.kind == "map_reached" and l.map == office.maps[1]), None)
    reached = [l.id for l in data.locations.values()
               if l.kind == "map_reached" and l.map in office.maps]
    out = menu_scenarios("0.4.0", office, blast, reached)

    # Everything on part 1 found, so the nearest thing left is the way on.
    first = office.maps[0]
    here = {l.id for l in data.locations.values() if l.map == first}
    here |= {s.id for s in data.sources if s.map == first}
    if part2 is not None:
        out.append(Scenario(
            title="0.4.0: !trace to a part's way in",
            map=first, checked=sorted(here), expect=[part2.id],
            steps="\n".join([
                f"Everything on this map is found. !trace alone: 'The way into it",
                f"is here:' for {part2.name}, and a white line to the changelevel",
                f"into {office.maps[1]}.",
                f"!trace off, then !trace {part2.name.lower()}: the same line.",
                "Walk it: the check arrives on the far side, and the line is gone.",
                verdict,
            ])))
    # Office Complex's way out is a changelevel only a trigger fires, on part 3.
    complete = names.get(f"{office.name}: Complete")
    if complete is not None and len(office.maps) > 2:
        out.append(Scenario(
            title="0.4.0: !trace to a mission's way out",
            map=office.maps[2], expect=[complete.id],
            expect_complete=[office.key],
            steps="\n".join([
                f"!trace {complete.name.lower()}: 'The way out is here:' and a white",
                "line to the spot that sends you on to the next mission.",
                f"Follow it: {office.name} completes and you return to the hub.",
                verdict,
            ])))
    if "ba_xen2" in {m for c in data.chapters for m in c.maps}:
        out.append(Scenario(
            title="0.4.0: Blue Shift warp points name their mission",
            map="ba_xen2", steps="\n".join([
                "!setwarp chum, then !warps: '!warp chum    Focal Point (ba_xen2)',",
                "not 'outside a mission'.",
                "!menu, 2: 'chum (Focal Point)'. !hub, then !warp chum: you are",
                "back where you set it.",
                verdict,
            ])))
    return out


def mission_exits(data: CheckData, game_root: Path) -> dict[str, tuple[str, str]]:
    """Each mission's walk-in exit: `{key: (map, "x y z")}`.

    A `trigger_changelevel` into a later mission that fires on touch, not one a
    script or a button fires, so standing in it is enough.
    """
    sys.path.insert(0, str(REPO / "tools"))
    from bsp_entities import brush_model_centres, load_map
    from campaigns import KNOWN_CAMPAIGNS

    game_dir = {m: c.game_dir for c in KNOWN_CAMPAIGNS for m in c.maps}
    order = {m: i for i, c in enumerate(data.chapters) for m in c.maps}
    exits: dict[str, tuple[str, str]] = {}
    for index, chapter in enumerate(data.chapters):
        for map_name in chapter.maps:
            bsp = game_root / game_dir.get(map_name, "valve") / "maps" / f"{map_name}.bsp"
            if not bsp.is_file():
                continue
            centres = brush_model_centres(bsp)
            for entity in load_map(bsp):
                if (entity.get("classname") != "trigger_changelevel"
                        or entity.get("targetname")
                        or order.get(entity.get("map", ""), -1) <= index):
                    continue
                centre = centres.get(entity.get("model", ""))
                if centre is not None and chapter.key not in exits:
                    exits[chapter.key] = (map_name, " ".join(f"{v:g}" for v in centre))
    return exits


def completion_scenarios(data: CheckData,
                         exits: dict[str, tuple[str, str]]) -> list[Scenario]:
    """A mission's `COMPLETE` goes out only with its checks.

    It used to be sent whatever became of them, and the client counted it toward
    the finale's seal: a mission walked out of while the client was disconnected
    opened Nihilanth a mission early.
    """
    by_key = {c.key: c for c in data.chapters}
    complete = {l.arg: l for l in data.locations.values() if l.kind == "chapter_complete"}
    verdict = "!pass, or !fail <what was different>."
    out: list[Scenario] = []

    # The first Half-Life mission with an exit you can walk into.
    key = next((c.key for c in data.chapters
                if c.key in exits and c.key in complete and c.campaign == "half_life"),
               None)
    if key is not None:
        chapter = by_key[key]
        exit_map, exit_pos = exits[key]
        check = complete[key]
        out += [
            Scenario(
                title=f"Completion: leaving {chapter.name} while connected",
                map=exit_map, pos=exit_pos, expect=[check.id], expect_complete=[key],
                steps="\n".join([
                    f"You are put in {chapter.name}'s exit ({exit_map}); it fires at once.",
                    f"On screen: '{chapter.name} complete. Returning to the hub.'",
                    f"The harness shows the check '{check.name}' and COMPLETE {key}.",
                    "The control for the next scenario. " + verdict,
                ])),
            Scenario(
                title=f"Completion: leaving {chapter.name} while disconnected",
                map=exit_map, pos=exit_pos, connected=False,
                steps="\n".join([
                    f"The client reads as disconnected. You are put in {chapter.name}'s",
                    f"exit ({exit_map}); it fires at once.",
                    f"On screen: '{chapter.name} could not be recorded: the client is",
                    "not connected. Returning to the hub.' You end up in the hub.",
                    "The harness shows no check and no COMPLETE: one here means the",
                    "seal would count a mission the server never heard of. " + verdict,
                ])),
        ]

    # The finale finishes on arrival, which waits for the client instead.
    finale = next((c for c in data.chapters if c.key == data.goal_chapter), None)
    if finale is not None and len(finale.maps) > 1 and finale.key in complete:
        last = finale.maps[-1]
        check = complete[finale.key]
        out.append(Scenario(
            title=f"Completion: arriving on {finale.name}'s last map disconnected",
            map=last, connected=False, expect=[check.id], expect_complete=[finale.key],
            steps="\n".join([
                f"The client reads as disconnected; you arrive on {last}.",
                "The harness shows nothing: no check, no COMPLETE, no GOAL.",
                f"!connect: now '{check.name}' arrives, with COMPLETE {finale.key}",
                "and GOAL. The arrival was held, not dropped. " + verdict,
            ])))
    return out


def butterfingers_scenarios(data: CheckData) -> list[Scenario]:
    """The Butterfingers toss bounces like Sven Co-op's, and never ends up
    inside a wall.

    It used to appear at a fixed point ahead of the player, which facing a wall
    put inside it, and stop dead on the first surface it met.
    """
    # Anomalous Materials: the lobby and the corridors past it are quiet, with
    # open floor, close walls and railings, and nothing to shoot at you while
    # you watch where the weapon lands.
    stage = next((c for c in data.chapters if c.key == "c1a0"), None)
    if stage is None:
        return []
    verdict = "!pass, or !fail <what was different>."
    return [
        Scenario(
            title="0.4.0: Butterfingers bounces and stays out of walls",
            map=stage.maps[0], steps="\n".join([
                "Each time, hold a weapon and spring it with trap_butterfingers in",
                "the console (at once) or !trap Butterfingers Trap (after the delay).",
                "Open floor, looking ahead: it tumbles, bounces two or three times",
                "with a clatter on each, skids to a stop and lies flat.",
                "Nose against a wall: it bounces back off the wall into the room,",
                "never into or through it, and you do not catch it in the air.",
                "Looking straight down: it bounces up off the floor at your feet.",
                "Each time, once it has landed you can walk over it and pick it up.",
                verdict,
            ])),
        Scenario(
            title="0.4.0: Butterfingers without the reissue",
            map=stage.maps[0], butterfingers_reissue=False, steps="\n".join([
                "The seed has butterfingers_reissue off. Hold a gun and spring",
                "trap_butterfingers in the console: 'Butterfingers! Go and pick it",
                "back up.', with no mention of the suit. Leave it on the floor and",
                "wait over 30 seconds: it does not come back, and the gun on the",
                "floor still picks up.",
                verdict,
            ])),
        Scenario(
            title="0.4.0: Butterfingers without the reissue, last weapon",
            map=stage.maps[0], butterfingers_reissue=False,
            # Only the crowbar, which every scenario starts with.
            take=sorted({item for classname, item in data.gated.items()
                         if classname.startswith("weapon_")
                         and classname != "weapon_crowbar"}),
            steps="\n".join([
                "The seed has butterfingers_reissue off and you carry only the",
                "crowbar. trap_butterfingers in the console with it in hand, then",
                "leave it on the floor: once 30 seconds are up, 'The suit reissues",
                "your weapon.' and the crowbar is back, since you had nothing else.",
                verdict,
            ])),
    ]


def air_acceleration_scenarios(data: CheckData) -> list[Scenario]:
    """Progressive Air Acceleration holds sv_airaccelerate where the items say,
    and gives it back when a seed does not ask for it."""
    stage = next((c for c in data.chapters if c.key == "c1a0"), None)
    if stage is None:
        return []
    verdict = "!pass, or !fail <what was different>."
    item = "Progressive Air Acceleration"
    return [
        Scenario(
            title="0.4.0: Progressive Air Acceleration steps",
            map=stage.maps[0], air_acceleration=(0, 150), steps="\n".join([
                "The seed runs air acceleration 0 to 150. sv_airaccelerate in the",
                "console reads 0, and strafing in mid-air does not steer you.",
                f"!give {item}: 'Received: {item} (air acceleration 2)', and the",
                "console reads 2. Each further !give goes 4, 6, 9, 12, 15...",
                "Type sv_airaccelerate 50 in the console: back within a moment.",
                f"!take {item} lowers it a step, silently. Give it enough times and",
                "it stops at 150 and says nothing more. Air strafing turns sharply.",
                verdict,
            ])),
        Scenario(
            title="0.4.0: Air acceleration left to the game",
            map=stage.maps[0], steps="\n".join([
                "The seed has Progressive Air Acceleration off. Straight after the",
                "scenario above: sv_airaccelerate reads what it did before that",
                "one (10 in retail). Set it to 30 yourself: it stays 30.",
                verdict,
            ])),
    ]


def throw_refusal_scenarios(data: CheckData) -> list[Scenario]:
    """A throw before Melee Throw arrives says why nothing happened, as the
    flashlight key does, and stays silent in a seed without it."""
    stage = next((c for c in data.chapters if c.key == "c1a0"), None)
    if stage is None:
        return []
    verdict = "!pass, or !fail <what was different>."
    item = "Melee Throw"
    return [
        Scenario(
            title="0.4.0: Melee Throw refused until it arrives",
            map=stage.maps[0], take=[item], steps="\n".join([
                "Melee Throw is in the seed but not sent. Crowbar in hand, press",
                f"mouse2: nothing is thrown, and 'You have not found {item} yet.'",
                "Hold mouse2 down: the message repeats at most once a second.",
                f"!give {item}, then mouse2: the crowbar is thrown, no message.",
                verdict,
            ])),
        Scenario(
            title="0.4.0: Melee Throw not in the seed",
            map=stage.maps[0], take=[item], melee_throw=False, steps="\n".join([
                "The seed has melee_throw off. Crowbar in hand, press mouse2:",
                "nothing is thrown and nothing is said.",
                verdict,
            ])),
    ]


def sniper_scope_scenarios(data: CheckData) -> list[Scenario]:
    """The Sniper Rifle's mouse2 zooms, as the crossbow's does."""
    stage = next((c for c in data.chapters if c.key == "of1a1"), None)
    if stage is None:
        return []
    item = "Sniper Rifle"
    return [
        Scenario(
            title="0.4.0: Sniper Rifle scope",
            map=stage.maps[0], take=[item], steps="\n".join([
                f"!give {item}: it is handed to you. Switch to it.",
                "mouse2: the view zooms in tight. mouse2 again: back to normal.",
                "Zoom, then reload: the zoom drops for the reload.",
                "Zoom, then switch weapons: the new weapon is not zoomed.",
                "Zoomed shots land where the view is centred.",
                "!pass, or !fail <what was different>.",
            ])),
    ]


def thrown_break_scenarios(data: CheckData) -> list[Scenario]:
    """A thrown crowbar breaks what it hits hard enough, and flies on through."""
    stage = next((c for c in data.chapters if c.key == "c1a0"), None)
    if stage is None:
        return []
    return [
        Scenario(
            title="0.4.0: Thrown melee breaks through breakables",
            map=stage.maps[0], steps="\n".join([
                "Crowbar in hand. Throw it (mouse2) at a window: the glass breaks",
                "and the crowbar carries on through the gap, landing beyond it.",
                "Throw it at a breakable that takes more than one hit: it is",
                "damaged, the crowbar drops in front of it. Throw until it breaks:",
                "the last throw carries on through.",
                "Throw it at a plain wall: it stops and drops, as before.",
                "!pass, or !fail <what was different>.",
            ])),
    ]


def new_trap_scenarios(data: CheckData) -> list[Scenario]:
    """The three 0.4.0 traps. Each springs five seconds after `!trap`."""
    stage = next((c for c in data.chapters if c.key == "c1a0"), None)
    if stage is None:
        return []
    verdict = "!pass, or !fail <what was different>."
    return [
        Scenario(
            title="0.4.0: Bunny Hop Trap",
            map=stage.maps[0], steps="\n".join([
                "!trap Bunny Hop Trap: 'Bunny hop! You can't stop jumping.' You",
                "jump every time you land, smoothly, for fifteen seconds; moving",
                "and strafing still work. Then it stops on its own.",
                "Spring it again and change level (or load a save) mid-hop: the",
                "hopping stops in the new map.",
                verdict,
            ])),
        Scenario(
            title="0.4.0: Sticky Key Trap",
            map=stage.maps[0], steps="\n".join([
                "!trap Sticky Key Trap: 'Sticky key! Your <key> key is stuck.'",
                "You move that way (forward, back, strafe left or strafe right)",
                "without touching it, for fifteen seconds. Pressing and letting",
                "go of that key yourself does not unstick it. Then it lets go.",
                "Spring it twice in a row: the second picks a key afresh and you",
                "only ever move one way at a time.",
                verdict,
            ])),
        Scenario(
            title="0.4.0: Reload Trap",
            map=stage.maps[0], steps="\n".join([
                "Hold a weapon with a full clip (9mm handgun or MP5), note the",
                "clip and reserve. !trap Reload Trap: 'Reload!', and the full",
                "reload animation plays. Afterwards the clip is full again and",
                "clip plus reserve is what it was: no ammo lost or gained.",
                "With the shotgun: it reloads shell by shell from empty.",
                "With the crowbar: just 'Reload!', nothing else happens.",
                verdict,
            ])),
    ]


def reissue_scenarios(data: CheckData) -> list[Scenario]:
    """A reissued weapon's floor copy goes, and never sends a weapon check."""
    stage = next((c for c in data.chapters if c.key == "c1a0"), None)
    if stage is None:
        return []
    return [
        Scenario(
            title="0.4.0: Butterfingers reissue takes the floor copy",
            map=stage.maps[0], steps="\n".join([
                "Crowbar in hand. !trap Butterfingers Trap and leave the crowbar",
                "on the floor. Half a minute later 'The suit reissues your",
                "weapon.': you hold it again and the floor copy is gone.",
                "Spring it again, quicksave while the crowbar is on the floor,",
                "quickload, wait for the reissue if it comes, and walk over",
                "wherever a copy lies: no 'Found: ... Crowbar' check is sent.",
                "!pass, or !fail <what was different>.",
            ])),
    ]


def microwave_scenarios(data: CheckData) -> list[Scenario]:
    """The Anomalous Materials microwave is sent when the casserole bursts,
    which takes all five presses of its button, not the first."""
    location = next((l for l in data.locations.values()
                     if l.kind == "fired" and l.arg == "microwavepopmm1"), None)
    if location is None:
        return []
    return [
        Scenario(
            title="0.4.0: Microwave check",
            map=location.map, pos=location.pos, expect=[location.id], steps="\n".join([
                "You stand by the break room microwave. Press its button once: it",
                "beeps, and the harness shows no check.",
                "Keep pressing it: each press beeps, and the fifth bursts the",
                f"casserole with goop on the walls. Only then '{location.name}'",
                "arrives, once. Pressing it again sends nothing more.",
                "!pass, or !fail <what was different>.",
            ])),
    ]


def playtest_fix_scenarios(data: CheckData) -> list[Scenario]:
    """Fixes from playtesting: ladder tops and water exits without air
    control, Opposing Force's ammo icons, Captive Freight's dark part, and the
    hub's help."""
    verdict = "!pass, or !fail <what was different>."
    maps = {m for c in data.chapters for m in c.maps}
    scenarios: list[Scenario] = []
    if "c2a1" in maps:
        scenarios.append(Scenario(
            # At the foot of a ladder with a ledge at its top.
            title="0.4.0: Off the top of a ladder at air acceleration 0",
            map="c2a1", pos="-896 169 -72", air_acceleration=(0, 150),
            steps="\n".join([
                "Air acceleration is 0: sv_airaccelerate reads 0. A ladder is in",
                "front of you. Climb it holding forward: at the top you carry on",
                "onto the ledge rather than dropping back onto the ladder.",
                "Away from ladders, strafing in mid-air still does not steer you.",
                verdict,
            ])))
    if "c2a5" in maps:
        scenarios.append(Scenario(
            title="0.4.0: Out of water at air acceleration 0",
            map="c2a5", air_acceleration=(0, 150),
            steps="\n".join([
                "Air acceleration is 0: sv_airaccelerate reads 0. Find water whose",
                "edge is a low ledge above the surface (sv_cheats 1 and noclip if",
                "need be). Swim to it and jump out holding forward: you land on",
                "the ledge rather than dropping back into the water. Likewise",
                "jumping from waist-deep water onto a step.",
                "Away from water, strafing in mid-air still does not steer you.",
                verdict,
            ])))
    # Past the intro rides, where the player can move and use the console.
    if "of1a1" in maps:
        scenarios.append(Scenario(
            title="0.4.0: Opposing Force ammo icons",
            map="of1a1", steps="\n".join([
                "In the console: sv_cheats 1, then give weapon_sporelauncher,",
                "give weapon_shockrifle, give weapon_penguin, give weapon_eagle,",
                "give weapon_m249, give weapon_sniperrifle, give weapon_displacer.",
                "Holding each, its ammo icon shows bottom right beside the count,",
                "the Opposing Force icon rather than a blank or a Half-Life one.",
                "The pickup list on the right shows the same icons.",
                verdict,
            ])))
    if "ba_yard3a" in maps:
        scenarios.append(Scenario(
            title="0.4.0: Captive Freight part 3 needs the flashlight",
            map="ba_yard3a", take=["Flashlight"], steps="\n".join([
                "You hold no Flashlight. Play on from the start of the part: it is",
                "too dark to find the way on, and the flashlight key does nothing.",
                "!give Flashlight: the flashlight works, and the way on can be seen.",
                "!pass if strict logic is right to want it, else !fail <why>.",
            ])))
    if "c1a0" in maps:
        scenarios.append(Scenario(
            title="0.4.0: Hub help names no panels",
            map="c1a0", steps="\n".join([
                "!hub. Then !ap: its last line begins 'Head into a mission from the",
                "hub'. !help: its last line is 'In the hub, each mission can be",
                "entered from the room itself, without typing.' Neither mentions a",
                "panel, a button or a trigger.",
                verdict,
            ])))
    return scenarios


def hd_lock_scenarios(data: CheckData) -> list[Scenario]:
    """The HD option locked on a map at the precache limit. Pit Worm's Nest part
    1 has the most brush models of any map, so the most likely to run out."""
    if "of4a4" not in {m for c in data.chapters for m in c.maps}:
        return []
    return [
        Scenario(
            title="0.4.0: HD option locked at the precache limit",
            map="of4a4", steps="\n".join([
                "If the map loads: the console shows '[AP] slots on of4a4'. If the",
                "chat shows 'Warning! Pre-cache limit reached: disabling ...",
                "models', open Options > Video and switch Enable HD models: it is",
                "refused with 'HD models cannot be switched on this map' and the",
                "game carries on. Typing _sethdmodels in the console is refused",
                "the same way. Walk into a changelevel (noclip if need be): on the",
                "next map the switch works again.",
                "No warning: !note with the 'texture models' line of ap_boot.txt.",
                "!pass, or !fail <what was different, or the crash text>.",
            ])),
    ]


def insecurity_guard_scenarios(data: CheckData) -> list[Scenario]:
    """The guard at the end of Insecurity part 2 opens up once the glock and
    the armour have been found, whether or not either has arrived, and on full
    armour as well."""
    wanted = {"Blue Shift: First Glock", "Blue Shift: First Security Armor"}
    checks = [l.id for l in data.locations.values()
              if l.map == "ba_security2" and l.name in wanted]
    if len(checks) != len(wanted):
        return []
    verdict = "!pass, or !fail <what was different>."
    # Beside the armour locker, a short walk from the range.
    near_locker = "502 1360 236"
    route = [
        "Take the vest and helmet from the locker by the range, then the glock",
        "the range guard hands over, then walk back to the guard at the exit",
        "door by the lobby.",
    ]
    return [
        Scenario(
            title="0.4.0: Insecurity guard without the glock or armour",
            map="ba_security2", pos=near_locker, take=["Glock", "Security Armor"],
            expect=checks, steps="\n".join([
                "You hold neither the Glock nor the Security Armor.",
                *route,
                "Each pickup is refused, but the checks for the first glock and",
                "the first security armour arrive. Touching the pickups again",
                "changes nothing. The exit guard says the door is open, presses",
                "the button, and the door opens.",
                verdict,
            ])),
        Scenario(
            title="0.4.0: Insecurity guard on full armour",
            map="ba_security2", pos=near_locker, expect=checks,
            steps="\n".join([
                "You hold the Glock and the Security Armor. In the console:",
                "sv_cheats 1, then give item_battery until the armour reads 100.",
                *route,
                "The vest and helmet stay in the locker, but the exit guard still",
                "says the door is open, presses the button, and the door opens.",
                verdict,
            ])),
    ]


def chumtoad_cave_scenarios(data: CheckData) -> list[Scenario]:
    """Focal Point part 2's snarks, in the chumtoad cave at the bottom of the
    pit, need the Flashlight in logic."""
    snarks = next((l for l in data.locations.values()
                   if l.name == "Blue Shift: First Snarks"), None)
    if snarks is None:
        return []
    query = snarks.name.lower()
    return [Scenario(
        title="0.4.0: Focal Point chumtoad cave needs the flashlight",
        # Treading water at the top of the pit, beside the healing pool.
        map="ba_xen2", pos="1048 2088 -60", expect=[snarks.id],
        steps="\n".join([
            "You hold the Flashlight, at the top of the water over the pit.",
            f"!trace {query}: a BLUE line down the pit into the cave.",
            "Swim down and follow it without the flashlight on, then with it.",
            "Take the snarks: the check arrives.",
            f"!take Flashlight, then !find {query}: the cave copy is not offered,",
            "the earliest available is in Power Struggle.",
            "!pass if the cave is too dark to find without the flashlight, else",
            "!fail <why>.",
        ]))]


def release_0_4_0_scenarios(data: CheckData, game_root: Path) -> list[Scenario]:
    """What changed in 0.4.0. Appended to, never reordered."""
    return (completion_scenarios(data, mission_exits(data, game_root))
            + butterfingers_scenarios(data)
            + air_acceleration_scenarios(data)
            + throw_refusal_scenarios(data)
            + sniper_scope_scenarios(data)
            + thrown_break_scenarios(data)
            + new_trap_scenarios(data)
            + reissue_scenarios(data)
            + microwave_scenarios(data)
            + playtest_fix_scenarios(data)
            + hd_lock_scenarios(data)
            + insecurity_guard_scenarios(data)
            + chumtoad_cave_scenarios(data)
            + nav_parity_scenarios(data, game_root))


def charger_use_scenarios(data: CheckData) -> list[Scenario]:
    """A charger's check comes from the charger's own use, not the use press:
    walking up with use already held sends it, and so do full, empty and
    suitless."""
    verdict = "!pass, or !fail <what was different>."
    chargers = [l for l in data.locations.values()
                if l.kind == "charger" and l.pos and not l.needs
                and not l.arg.startswith("trigger_hurt")]

    def first(classname: str, campaign: str, skip: int = 0) -> Location | None:
        found = [l for l in chargers if l.arg.startswith(classname + "@")
                 and (data.chapter_of(l.map) or Chapter("", "", [])).campaign == campaign]
        return found[skip] if len(found) > skip else None

    def held(location: Location, what: str) -> Scenario:
        return Scenario(
            title=f"0.4.0-2: Walk into {what} holding use ({location.name})",
            map=location.map, pos=location.pos, expect=[location.id],
            steps="\n".join([
                f"You stand by {what}. Step back from it, hold use, and walk into",
                "it without letting go: it starts on its own, and",
                f"'{location.name}' arrives once, however long you hold it.",
                verdict,
            ]))

    out: list[Scenario] = []
    health = first("func_healthcharger", "half_life")
    if health is not None:
        out.append(held(health, "a health charger"))
    hev = first("func_recharge", "half_life")
    if hev is not None:
        out.append(held(hev, "an HEV charger"))
    full = first("func_healthcharger", "half_life", 1)
    if full is not None:
        out.append(Scenario(
            title="0.4.0-2: Health charger on full health",
            map=full.map, pos=full.pos, expect=[full.id],
            steps="\n".join([
                "You are on full health by a health charger. Tap use on it once:",
                f"it makes its deny noise, and '{full.name}' arrives.",
                verdict,
            ])))
    suitless = first("func_recharge", "half_life", 1)
    if suitless is not None:
        out.append(Scenario(
            title="0.4.0-2: HEV charger without the suit",
            map=suitless.map, pos=suitless.pos, take=["HEV Suit"],
            expect=[suitless.id],
            steps="\n".join([
                "You have no HEV Suit, by an HEV charger. Hold use on it: it",
                f"makes its deny noise, gives nothing, and '{suitless.name}'",
                "arrives once.",
                verdict,
            ])))
    for campaign in ("opposing_force", "blue_shift"):
        other = first("func_healthcharger", campaign)
        if other is not None:
            out.append(held(other, "a health charger"))
    out.append(Scenario(
        title="0.4.0-2: Hub panels still answer use",
        map="c1a0", steps="\n".join([
            "!hub. In the hub, press use on a mission's panel: it answers as it did",
            "before (warps, or says why not). Holding use while walking into one",
            "does nothing until use is pressed.",
            verdict,
        ])))
    return out


def pickup_scenarios(data: CheckData) -> list[Scenario]:
    """Healsanity and Ammosanity: every pickup is its own check, sent on touch
    whether or not it can be taken, and only the one touched."""
    verdict = "!pass, or !fail <what was different>."
    pickups = [l for l in data.locations.values()
               if l.kind in ("heal_pickup", "ammo_pickup") and l.pos]
    order = {m: i for i, m in enumerate(m for c in data.chapters for m in c.maps)}
    pickups.sort(key=lambda l: (order.get(l.map, 1 << 20), l.id))

    def first(test) -> Location | None:
        return next((l for l in pickups if test(l)), None)

    def classname(l: Location) -> str:
        return l.arg.split("@")[0]

    out: list[Scenario] = []
    kit = first(lambda l: classname(l) == "item_healthkit")
    if kit is not None:
        out.append(Scenario(
            title="0.4.0-2: Health kit on full health",
            map=kit.map, pos=kit.pos, expect=[kit.id], steps="\n".join([
                "You are on full health, by a health kit. Walk over it: it stays",
                f"on the floor, and '{kit.name}' arrives once. Walk off and back",
                "on: nothing more.",
                verdict,
            ])))
    battery = first(lambda l: classname(l) == "item_battery")
    if battery is not None:
        out.append(Scenario(
            title="0.4.0-2: Battery without the HEV Suit item",
            map=battery.map, pos=battery.pos, take=["HEV Suit"], expect=[battery.id],
            steps="\n".join([
                "You hold no HEV Suit item, so armour stays at 0. Walk over the",
                f"battery: '{battery.name}' arrives, and your armour stays 0.",
                verdict,
            ])))
    # Two of a kind side by side: each sends its own check and no other.
    for l in pickups:
        twin = next((o for o in pickups if o.map == l.map and o.id != l.id
                     and classname(o) == classname(l) and "#" not in o.arg
                     and not classname(o).startswith("func_")
                     and sum((float(a) - float(b)) ** 2 for a, b in
                             zip(l.pos.split(), o.pos.split())) < 24 ** 2), None)
        if twin is not None and not classname(l).startswith("func_"):
            out.append(Scenario(
                title="0.4.0-2: Two pickups side by side",
                map=l.map, pos=l.pos, expect=[l.id, twin.id], steps="\n".join([
                    f"Two of a kind lie a few units apart: '{l.name}' and",
                    f"'{twin.name}'. Fill that ammo first if you can (sv_cheats 1,",
                    "impulse 101). Edge onto one from the side away from the other:",
                    "only its check arrives. Then step onto the other: only that",
                    "one's arrives. No other check comes at any point.",
                    verdict,
                ])))
            break
    stacked = first(lambda l: "#" in l.arg)
    if stacked is not None:
        base = stacked.arg.split("#")[0]
        under = next((l for l in pickups if l.map == stacked.map and l.arg == base), None)
        if under is not None:
            out.append(Scenario(
                title="0.4.0-2: Two pickups on the same spot",
                map=stacked.map, pos=stacked.pos, expect=[under.id, stacked.id],
                steps="\n".join([
                    "Two pickups were placed on exactly the same spot. Walk over",
                    f"them: '{under.name}' and '{stacked.name}' both arrive, once each.",
                    verdict,
                ])))
    for crate_class, what in (("func_breakable", "crate"), ("func_pushable", "pushable crate")):
        crate = first(lambda l: classname(l) == crate_class)
        if crate is None:
            continue
        out.append(Scenario(
            title=f"0.4.0-2: A {what}'s drop",
            map=crate.map, pos=crate.pos, expect=[crate.id], steps="\n".join([
                f"A {what} that drops a pickup is in front of you. Break it with",
                "the crowbar: nothing arrives yet. Touch what fell out:",
                f"'{crate.name}' arrives once.",
                "Quickload and break it with a gun from range, then walk over:",
                "the same.",
                verdict,
            ])))
    spore = first(lambda l: classname(l) == "ammo_spore")
    if spore is not None:
        out.append(Scenario(
            title="0.4.0-2: Spore plant",
            map=spore.map, pos=spore.pos, expect=[spore.id], steps="\n".join([
                "A spore plant is near you. Shoot it so it fires its spore and",
                f"empties, then touch it: '{spore.name}' arrives. Quickload, touch",
                "it full: the same, once.",
                verdict,
            ])))
    box = first(lambda l: classname(l) == "weaponbox")
    if box is not None:
        out.append(Scenario(
            title="0.4.0-2: Weapon box",
            map=box.map, pos=box.pos, expect=[box.id], steps="\n".join([
                f"A weapon box lies near you. Walk over it: '{box.name}' arrives.",
                verdict,
            ])))
    armour = [l for l in pickups if classname(l) in ("item_helmet", "item_armorvest")
              and l.map == "ba_security2"]
    if armour:
        out.append(Scenario(
            title="0.4.0-2: Blue Shift helmet and vest",
            map="ba_security2", pos=armour[0].pos, expect=[l.id for l in armour],
            steps="\n".join([
                "The armour locker by the range. Take what is in it (open it if",
                "it is shut): " + ", ".join(f"'{l.name}'" for l in armour),
                "arrive. Then sv_cheats 1 and give item_battery to full armour,",
                "quickload, and touch them again full: they arrive and stay.",
                verdict,
            ])))
    saved = first(lambda l: classname(l) == "item_healthkit" and l.id != (kit.id if kit else 0))
    if saved is not None:
        out.append(Scenario(
            title="0.4.0-2: A pickup's check survives a save",
            map=saved.map, pos=saved.pos, expect=[saved.id], steps="\n".join([
                "Quicksave without touching the health kit here, quit to the",
                "menu, and load that save. Then walk over the kit:",
                f"'{saved.name}' arrives.",
                verdict,
            ])))
    return out


def freeplay_scenarios() -> list[Scenario]:
    """Every mission open and every item held, from the hub: open testing."""
    return [Scenario(
        title="Freeplay: every mission and every item",
        map=HUB_MAP, steps="\n".join([
            "Every mission is open and every item is held. Go anywhere.",
            "!take / !give change what you hold. !note any finding.",
        ])),
        Scenario(
            title="Freeplay: trace to .357 Rounds (Part 2) in of1a2",
            map="of1a2", trace=[7761075], expect=[7761075],
            steps="\n".join([
                "The ammo_357 at 320 -2608 -1808, once left out as inside a lethal",
                "trigger_hurt that is switched off later. Follow the trace line,",
                "pick it up once the hurt is off: expect the check.",
                "!pass, or !fail <what you found>.",
            ])),
    ]


def btest_scenarios(data: CheckData) -> list[Scenario]:
    """Bugs under investigation. Append, never reorder: verdicts match by title."""
    out: list[Scenario] = []
    # The Black Mesa Inbound guard, placed in part 5, who rides on into part 6
    # and opens the train door there.
    guard = next((l for l in data.locations.values()
                  if l.map == "c0a0d" and l.kind == "barney"), None)
    if guard is not None:
        out.append(Scenario(
            title="btest: Black Mesa Inbound guard killed in part 6",
            map="c0a0d", expect=[guard.id], steps="\n".join([
                f"{where_in_mission(data, 'c0a0d')}. In the console: developer 1.",
                f"The guard on this train is {guard.name}. Leave him",
                "unhurt and ride on into c0a0e. Once there, run ap_tagged: note",
                "whether he is listed, and if so with what (alive, no damage, in a",
                "script). Then shoot him dead, and note the AP: line the console",
                "logs for his death, if any.",
                "!pass if the check arrived, else !fail <ap_tagged line and AP:",
                "death line, or that there were none>.",
            ])))
    # Insecurity's glass tram-exit doors: a cold warp opened them as seam doors,
    # then the guard's script toggled them shut for good.
    if data.chapter_of("ba_security1") is not None:
        out.append(Scenario(
            title="btest: Insecurity glass doors after the guard's script",
            map="ba_security1", steps="\n".join([
                "You arrive by warp at the start of Insecurity. Do not move.",
                "The glass doors ahead should be closed. Wait for the guard to",
                "walk over and open them (about half a minute), then walk through.",
                "!pass if they opened and you got through, else !fail saying",
                "whether they started open and what the guard did.",
            ])))
    # Checks only the displacer reaches, which read as missed without a label.
    if data.chapter_of("of3a4") is not None:
        out.append(Scenario(
            title="btest: tracker labels the displacer's checks",
            map="of3a4", steps="\n".join([
                "!tracker crush, then open the console: part 1's Healing Pool,",
                "Battery 1 and Battery 2 end '[needs Displacer Cannon]'.",
                "!tracker office: nothing there has that label.",
                "!menu, 3, Part 1: the same three checks have the label, uncut,",
                "and every entry and 0. Exit still fit on the page.",
                "!pass, or !fail <what was different>.",
            ])))
    return out


def viewmodel_scenarios() -> list[Scenario]:
    """`viewmodel_style`: each game's hands on another game's maps."""
    look = ("Switch through every weapon you hold and look at the hands: "
            "Gordon's are orange HEV gloves, Shephard's green with black fingerless "
            "gloves, Barney's blue sleeves and bare hands.")
    cases = [
        ("always_shephard", "opposing_force", "c1a2", "Half-Life",
         "Shephard's on every weapon."),
        ("always_shephard", "opposing_force", "ba_security2", "Blue Shift",
         "Shephard's on every weapon."),
        ("always_barney", "blue_shift", "c1a2", "Half-Life",
         "Barney's on every weapon."),
        ("always_barney", "blue_shift", "of1a1", "Opposing Force",
         "Barney's on Half-Life's weapons. Opposing Force's own (knife, pipe "
         "wrench, Desert Eagle, M249, sniper rifle, grapple, shock roach, spore "
         "launcher, displacer) have no Blue Shift model and keep Shephard's."),
        ("always_gordon", "half_life", "of1a1", "Opposing Force",
         "Gordon's on Half-Life's weapons, Shephard's on Opposing Force's own."),
        ("per_campaign", "", "of1a1", "Opposing Force",
         "Shephard's on every weapon, as the game shipped."),
    ]
    return [Scenario(
        title=f"0.4.0-2: viewmodel_style {style} on {'an' if game[0] in 'AEIOU' else 'a'} "
              f"{game} map",
        map=map_name, viewmodel_hands=hands, steps="\n".join([
            f"The seed has viewmodel_style: {style}, on {map_name}.",
            look,
            f"Expect {expect}",
            "No missing model, purple checkerboard or crash on any switch.",
            "!pass, or !fail naming the weapon and whose hands it showed.",
        ])) for style, hands, map_name, game, expect in cases]


def eagle_restore_scenarios(data: CheckData, game_root: Path) -> list[Scenario]:
    """The Desert Eagle restored with its laser on: a player crashed carrying
    it from Unforeseen Consequences part 2 (c1a1) into part 3 (c1a1a). Its two
    `bool`s are saved as `FIELD_BOOLEAN`, which the SDK writes as an `int`, so
    restoring them overwrites the low bytes of the laser pointer after them."""
    sys.path.insert(0, str(REPO / "tools"))
    from bsp_entities import load_map

    if data.chapter_of("c1a1") is None:
        return []
    report = ("!fail with the console's last lines if the game crashes, or "
              "!pass if every step loads.")
    out: list[Scenario] = []
    bsp = game_root / "valve" / "maps" / "c1a1.bsp"
    spot = changelevel_spot(bsp, load_map(bsp), ["c1a1a"]) if bsp.is_file() else None
    if spot is not None:
        _, pos, crouched = spot
        out.append(Scenario(
            title="0.4.0-2: Desert Eagle laser carried from c1a1 to c1a1a",
            map="c1a1", pos=pos, crouch=crouched, steps="\n".join([
                "Control first: draw the Desert Eagle with its laser off and walk",
                "through the changelevel to c1a1a beside you. Then !redo, which",
                "reloads c1a1. Draw the Eagle, right-click until the red dot shows,",
                "and walk through again. A crash on the second load, right after",
                "'Loading game from SAVE\\c1a1.HL1', confirms the bug.",
                report,
            ])))
    out.append(Scenario(
        title="0.4.0-2: Desert Eagle laser through save and load",
        map="c1a1", steps="\n".join([
            "Control first: draw the Desert Eagle, laser off. In the console:",
            "save eagletest, then load eagletest. Then right-click until the red",
            "dot shows and do the same again. A crash on the second load",
            "confirms the bug without a level change.",
            report,
        ])))
    return out


NPC_KINDS = ("scientist", "barney", "soldier")


def npc_mechanics_scenarios(data: CheckData) -> list[Scenario]:
    """Scientistsanity and Barneysanity's rules, on single NPCs: who may kill,
    what counts as witnessed, and the tag surviving saves and transitions."""
    verdict = "!pass, or !fail <what was different>."
    npcs = [l for l in data.locations.values() if l.kind in NPC_KINDS and l.pos]
    order = {m: i for i, m in enumerate(m for c in data.chapters for m in c.maps)}
    npcs.sort(key=lambda l: (order.get(l.map, 1 << 20), l.id))
    out: list[Scenario] = []
    first = next((l for l in npcs if not l.needs), None)
    if first is None:
        return out
    out.append(Scenario(
        title="0.4.0-2: ap_tagged lists the map's NPCs",
        map=first.map, steps="\n".join([
            "In the console: developer 1, then ap_tagged. Every scientist and",
            "guard check on this map is listed with its name, alive, and every",
            "pickup check too. Note any NPC listed as 'no damage' or 'in a",
            "script' in your verdict.",
            verdict,
        ])))
    out.append(Scenario(
        title="0.4.0-2: An NPC killed by the player",
        map=first.map, pos=first.pos, expect=[first.id], steps="\n".join([
            f"'{first.name}' starts near you. Kill it with any weapon: its",
            "check arrives once, and the console (developer 1) says",
            "'player caused it'. Quickload and kill it with a grenade from",
            "out of sight round a corner: the same.",
            verdict,
        ])))
    out.append(Scenario(
        title="0.4.0-2: An NPC killed by something else",
        map=first.map, pos=first.pos, expect=[first.id], steps="\n".join([
            f"Get '{first.name}' killed by something other than you: lure a",
            "monster to it, or sv_cheats 1 and give monster_headcrab beside",
            "it. Watch it die: its check arrives, 'seen' in the console. Then",
            "quickload, walk well away and out of sight (another room, a",
            "door shut between you), and let it die there: nothing arrives,",
            "and the console says 'unwitnessed'.",
            verdict,
        ])))
    out.append(Scenario(
        title="0.4.0-2: An NPC's check survives a save",
        map=first.map, pos=first.pos, expect=[first.id], steps="\n".join([
            "Quicksave without hurting anyone, quit to the menu, and load that",
            f"save. Kill '{first.name}': its check arrives.",
            verdict,
        ])))
    follower = next((l for l in npcs if l.kind == "barney" and not l.needs
                     and l.map != first.map), None)
    if follower is not None:
        out.append(Scenario(
            title="0.4.0-2: A guard carried through a level change",
            map=follower.map, pos=follower.pos, expect=[follower.id],
            steps="\n".join([
                f"'{follower.name}' starts near you. Press use on him so he",
                "follows, and lead him through the next level change. Kill him",
                f"on the far side: '{follower.name}' arrives, the check of the",
                "map he came from. If he cannot be led that far, !skip.",
                verdict,
            ])))
    return out


def where_in_mission(data: CheckData, map_name: str) -> str:
    """"Anomalous Materials, part 2 of 5", for a scenario's first line."""
    chapter = data.chapter_of(map_name)
    if chapter is None:
        return map_name
    if len(chapter.maps) == 1:
        return f"{chapter.name} ({map_name})"
    return (f"{chapter.name}, part {chapter.maps.index(map_name) + 1} of "
            f"{len(chapter.maps)} ({map_name})")


def npc_witness_scenarios(data: CheckData) -> list[Scenario]:
    """One per map with scientist, barney or soldier checks: witness every death."""
    import json
    campaign = json.loads((REPO / "apworld/half_life/data/campaign.json").read_text())
    critical = {e["id"] for e in campaign["locations"] if e["trigger"].get("critical")}
    by_map: dict[str, list[Location]] = {}
    for l in data.locations.values():
        if l.kind in NPC_KINDS:
            by_map.setdefault(l.map, []).append(l)
    out: list[Scenario] = []
    for chapter in data.chapters:
        for map_name in chapter.maps:
            npcs = sorted(by_map.get(map_name, ()), key=lambda l: [
                int(part) if part.isdigit() else part
                for part in re.split(r"(\d+)", l.name)])
            if not npcs:
                continue
            intro = chapter.key in INTRO_CHAPTERS
            lines = [
                where_in_mission(data, map_name),
                "Witness every one of these deaths: kill each yourself, or watch",
                "something else kill it. developer 1 logs why each counted.",
                *(f"  {l.name}: {l.arg.split('@')[0]}"
                  + (f" at {l.pos}" if l.pos else "")
                  + (f" (needs the {l.needs})" if l.needs else "")
                  + (" [fails the mission when hurt: quicksave, hurt it, quickload;"
                     " the hurt sends]" if l.harm else
                     " [fails the mission: quicksave, kill, quickload]"
                     if l.id in critical else "")
                  + (f"\n    {l.note}" if l.note else "") for l in npcs),
            ]
            if intro:
                lines += [
                    "This is the intro ride: shoot them from the train with a gun.",
                    "One you cannot see or hit from the train is a fail too.",
                ]
            lines.append("!pass if every check arrived, else !fail naming the ones "
                         "that could not be witnessed or did not send.")
            out.append(Scenario(
                title=f"0.4.0-2: Witness every NPC death in {map_name}",
                map=map_name, expect=[l.id for l in npcs], steps="\n".join(lines)))
    return out


# Each game's opening ride, where NPCs are shot from the train.
INTRO_CHAPTERS = {"c0a0", "of0a0", "ba_tram1"}


# Ids for `Scenario.probes`, well clear of every real location.
PROBE_ID_BASE = 9_900_000


def npc_excluded_scenarios(data: CheckData, game_root: Path) -> list[Scenario]:
    """One per map with scientists, barneys or soldiers the build left out, to confirm
    each belongs out. A fail goes into `killable_npcs`."""
    sys.path.insert(0, str(REPO / "tools"))
    from bsp_entities import load_map
    from build_campaign_data import NPC_TRIGGERS, map_npcs, resolve_world_item
    from campaigns import KNOWN_CAMPAIGNS

    reasons = {
        "fails": "hurting or killing it reloads the game",
        "removed": "the map can delete it with a killtarget",
        "unseen": "not in sight of the intro train's route",
        "curated": "listed by hand as unkillable",
    }
    game_dir = {m: c.game_dir for c in KNOWN_CAMPAIGNS for m in c.maps}
    unkillable = {(m, cls, at) for c in KNOWN_CAMPAIGNS
                  for m, keys in c.unkillable_npcs.items() for cls, at in keys}
    intro = {m for c in KNOWN_CAMPAIGNS for m in c.intro_trains}
    kept = {(l.map, l.arg) for l in data.locations.values() if l.kind in NPC_KINDS}
    # A stand-in is tagged as the NPC it replaces, so it is not left out.
    kept |= {(l.map, alias) for l in data.locations.values() for alias in l.aliases}
    next_probe = PROBE_ID_BASE
    out: list[Scenario] = []
    for chapter in data.chapters:
        for map_name in chapter.maps:
            bsp = game_root / game_dir.get(map_name, "valve") / "maps" / f"{map_name}.bsp"
            if not bsp.is_file():
                continue
            ents = [resolve_world_item(e) for e in load_map(bsp)]
            left = []
            probes: list[tuple[int, str]] = []
            for kind in NPC_TRIGGERS:
                for n in map_npcs(kind, ents):
                    arg = (f"{n['classname']}@{' '.join(str(v) for v in n['at'])}"
                           + (f"#{n['ordinal']}" if n["ordinal"] > 1 else ""))
                    if (map_name, arg) in kept:
                        continue
                    why = n["out"] or ("curated" if (map_name, n["classname"], n["at"])
                                       in unkillable else "unseen" if map_name in intro
                                       else "?")
                    label = (f"Excluded {n['display']}"
                             + (f" \"{n['targetname']}\"" if n["targetname"] else ""))
                    left.append(f"  {label} ({n['classname']})"
                                + f" at {' '.join(str(v) for v in n['at'])}: {reasons.get(why, why)}")
                    pos = " ".join(f"{v:g}" for v in n["position"])
                    probes.append((next_probe, f"L|{next_probe}|{map_name}|{kind}|{arg}|"
                                               f"{label}|{pos}"))
                    next_probe += 1
            if not left:
                continue
            out.append(Scenario(
                title=f"0.4.0-2: npc_excluded_check: {map_name}",
                map=map_name, probes=probes, steps="\n".join([
                    where_in_mission(data, map_name),
                    "These were left out of Scientistsanity / Barneysanity / Soldiersanity:",
                    *left,
                    "For this scenario only they are tagged: labelled, in ap_tagged,",
                    "and !find excluded / !trace excluded point at them. A death",
                    "that would have counted says so here.",
                    "Play the map and judge each: is its death something a player",
                    "can fairly cause or witness without failing the mission?",
                    "!pass if all should stay out, else !fail naming the ones that",
                    "should be checks.",
                ])))
    return out


def release_0_4_0_2_scenarios(data: CheckData, game_root: Path) -> list[Scenario]:
    """What changed after 0.4.0's first round. Verdicts match by title, so
    reordering keeps them."""
    return (charger_use_scenarios(data)
            + pickup_scenarios(data)
            + eagle_restore_scenarios(data, game_root)
            + npc_mechanics_scenarios(data)
            + npc_map_scenarios(data, game_root)
            + viewmodel_scenarios()
            + remote_complete_scenarios(data))


def remote_complete_scenarios(data: CheckData) -> list[Scenario]:
    """A completion the server has but this machine never played is marked."""
    complete = {l.arg: l.id for l in data.locations.values() if l.kind == "chapter_complete"}
    if not {"c1a0c", "c1a2"} <= complete.keys():
        return []
    return [Scenario(
        title="0.4.0-2: A mission complete only on the server is marked remote",
        map="c1a0", closed=["c1a0c"],
        checked=[complete["c1a0c"], complete["c1a2"]],
        steps="\n".join([
            "Unforeseen Consequences (locked) and Office Complex (open) were",
            "completed on the server, not played here. Type !ap: Unforeseen",
            "Consequences' line ends '[locked] (Remote Complete)' and Office",
            "Complex's '[unlocked] (Remote Complete)'. Open !menu and its mission",
            "warps: Office Complex's entry ends '[unlocked] (Remote Complete)'.",
            "!pass, or !fail <what was shown>.",
        ]))]


def npc_map_scenarios(data: CheckData, game_root: Path) -> list[Scenario]:
    """The witness and excluded-NPC scenarios together, map by map in mission
    and part order: each map's witness pass, then its excluded check."""
    order = {m: i for i, m in enumerate(m for c in data.chapters for m in c.maps)}
    tagged = ([(order.get(s.map, len(order)), 0, s) for s in npc_witness_scenarios(data)]
              + [(order.get(s.map, len(order)), 1, s)
                 for s in npc_excluded_scenarios(data, game_root)])
    return [s for _, _, s in sorted(tagged, key=lambda t: (t[0], t[1]))]


# How far from a map's `info_displacer_xen_target` its Xen room is searched,
# and the grid the search walks. The room's own pickups sit about 950 units
# from the target; at 2048 the search began catching the map around it.
XEN_ROOM_RADIUS = 1536
XEN_ROOM_GRID = 32
PICKUP_KINDS = ("heal_pickup", "ammo_pickup")


def xen_room_pickups(bsp: Path, entities: list[dict[str, str]],
                     pickups: list[Location]) -> tuple[str, list[Location]] | None:
    """`(landing spot, pickups)` for the Xen room the displacer's self-teleport
    lands in, or None for a map without one.

    The room is the open space joined to the target within `XEN_ROOM_RADIUS`,
    filled crouched and without gravity, so it can list a pickup of the map
    around the room as well.
    """
    sys.path.insert(0, str(REPO / "tools"))
    import collections
    import math
    from bsp_entities import CONTENTS_SOLID, HULL_CROUCHING, ClipHull

    target = next((e["origin"] for e in entities
                   if e.get("classname") == "info_displacer_xen_target"
                   and e.get("origin")), None)
    if target is None:
        return None
    centre = tuple(float(v) for v in target.split())
    clip = ClipHull(bsp)
    step = XEN_ROOM_GRID

    def open_at(p) -> bool:
        return (math.dist(p, centre) <= XEN_ROOM_RADIUS
                and clip.contents(p, HULL_CROUCHING) != CONTENTS_SOLID)

    base = tuple(round(v / step) * step for v in centre)
    start = next((p for p in ((base[0], base[1], base[2] + dz * step)
                              for dz in range(4)) if open_at(p)), None)
    if start is None:
        return None
    seen = {start}
    queue = collections.deque([start])
    while queue:
        x, y, z = queue.popleft()
        for d in ((step, 0, 0), (-step, 0, 0), (0, step, 0),
                  (0, -step, 0), (0, 0, step), (0, 0, -step)):
            q = (x + d[0], y + d[1], z + d[2])
            if q not in seen and open_at(q):
                seen.add(q)
                queue.append(q)

    def inside(location: Location) -> bool:
        p = [round(float(v) / step) * step for v in location.pos.split()]
        return any((p[0] + dx * step, p[1] + dy * step, p[2] + dz * step) in seen
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1, 2))

    return target, [l for l in pickups if l.pos and inside(l)]


def xen_rooms(data: CheckData, game_root: Path,
              cache: Path) -> dict[str, tuple[str, list[int]]]:
    """`{map: (landing spot, pickup ids)}` for every map whose Xen room holds
    pickup checks, in mission order. Slow (a fill per map), so cached beside
    the results, keyed like `unproven_sources`."""
    if cache.is_file():
        lines = cache.read_text(encoding="utf-8").splitlines()
        if lines and lines[0] == cache_key(data):
            rooms = {}
            for line in lines[1:]:
                map_name, spot, ids = line.split("|", 2)
                rooms[map_name] = (spot, [int(i) for i in ids.split(",")])
            return rooms

    sys.path.insert(0, str(REPO / "tools"))
    from bsp_entities import load_map
    from campaigns import KNOWN_CAMPAIGNS

    game_dir = {m: c.game_dir for c in KNOWN_CAMPAIGNS for m in c.maps}
    by_map: dict[str, list[Location]] = {}
    for l in data.locations.values():
        if l.kind in PICKUP_KINDS:
            by_map.setdefault(l.map, []).append(l)
    rooms: dict[str, tuple[str, list[int]]] = {}
    for chapter in data.chapters:
        for map_name in chapter.maps:
            if not by_map.get(map_name):
                continue
            bsp = game_root / game_dir.get(map_name, "valve") / "maps" / f"{map_name}.bsp"
            if not bsp.is_file():
                continue
            entities = load_map(bsp)
            if not any(e.get("classname") == "info_displacer_xen_target"
                       for e in entities):
                continue
            print(f"  searching {map_name}'s Xen room (cached after the first run) ...",
                  flush=True)
            found = xen_room_pickups(bsp, entities, by_map[map_name])
            if found is not None and found[1]:
                rooms[map_name] = (found[0], [l.id for l in found[1]])

    cache.write_text("\n".join([cache_key(data)] + [
        f"{m}|{spot}|{','.join(str(i) for i in ids)}" for m, (spot, ids) in rooms.items()
    ]) + "\n", encoding="utf-8")
    return rooms


def displacer_scenarios(data: CheckData, game_root: Path,
                        store: Path) -> list[Scenario]:
    """One per Opposing Force map whose displacer Xen room holds Healsanity or
    Ammosanity checks: can each be picked up, and only by displacing there?"""
    out: list[Scenario] = []
    rooms = xen_rooms(data, game_root, store / "aptest_displacer.txt")
    for map_name, (spot, ids) in rooms.items():
        pickups = sorted((data.locations[i] for i in ids if i in data.locations),
                         key=lambda l: l.name)
        if not pickups:
            continue
        out.append(Scenario(
            title=f"displacer: Xen room pickups in {map_name}",
            map=map_name, pos=spot, expect=[l.id for l in pickups],
            trace=[l.id for l in pickups],
            steps="\n".join([
                where_in_mission(data, map_name),
                "You are at the displacer's landing spot (!tp comes back here).",
                "Displacer secondary fire, from the map, lands here too. These",
                "pickup checks are in or near its Xen room. A trace line leads",
                "to the first, and moves to the next as each one arrives:",
                *(f"  {l.name}: {l.arg.split('@')[0]} at {l.pos}"
                  + (f" (needs the {l.needs})" if l.needs else "") for l in pickups),
                "!trace <name> aims at another, past one that cannot be reached.",
                "Pick up each one you can reach. Then judge whether each could",
                "also be reached from the map without the displacer.",
                "!pass if every one arrived, else !fail naming the ones that",
                "cannot be reached. !note any reachable without the displacer.",
            ])))
    return out


def transition_scenarios(data: CheckData, game_root: Path) -> list[Scenario]:
    """Transition rando: anything awaiting a human check. Appended to, never
    reordered; verdicts match by title."""
    sys.path.insert(0, str(REPO / "tools"))
    from bsp_entities import load_map
    from campaigns import KNOWN_CAMPAIGNS

    game_dir = {m: c.game_dir for c in KNOWN_CAMPAIGNS for m in c.maps}
    out: list[Scenario] = []

    # Transition rando foundation: checkdata format 9 adds `E` records. Hub
    # play must be unchanged with them in the file.
    source = next((s for s in data.sources if s.pos and not s.drop and not s.needs
                   and s.id in data.locations
                   and (c := data.chapter_of(s.map)) and c.campaign == "half_life"),
                  None)
    if source is not None:
        location = data.locations[source.id]
        item = data.gated.get(location.arg.split(",")[0])
        out.append(Scenario(
            title="Transition: format 9 checkdata, a hub-mode pickup",
            map=source.map, pos=source.pos,
            take=[item] if item else [], expect=[location.id], steps="\n".join([
                "checkdata.txt now carries transition (`E`) records. The map loaded",
                "and nothing on screen or in ap_boot.txt complains about the data.",
                f"You are at a copy. Touch it: expect '{location.name}', once.",
                "!pass, or !fail <what was different>.",
            ])))
    for chapter in data.chapters:
        # Not the tram ride: its changelevels are crossed riding, not walking.
        if (chapter.campaign != "half_life" or len(chapter.maps) < 2
                or chapter.maps[0].startswith("c0a0")):
            continue
        bsp = game_root / game_dir.get(chapter.maps[0], "valve") / "maps" / f"{chapter.maps[0]}.bsp"
        if not bsp.is_file():
            continue
        spot = changelevel_spot(bsp, load_map(bsp), chapter.maps[1:2])
        if spot is None:
            continue
        target, pos, crouched = spot
        out.append(Scenario(
            title="Transition: format 9 checkdata, a hub-mode changelevel",
            map=chapter.maps[0], pos=pos, crouch=crouched, steps="\n".join([
                f"{chapter.name}, part 1. A changelevel to {target} is beside you"
                + (", in a vent: keep holding crouch" if crouched else "") + ".",
                "Walk through it. The next part loads as it always has: you",
                "arrive in place, holding what you held, with no hub detour.",
                "!pass, or !fail <what was different>.",
            ])))
        break

    # Map logic discovery's harness (9.2 step 3): placed facing in from an
    # entry, crowbar only, the map's transitions labelled at their centres.
    # Rollout step 1's chapter (9.4), the first discovery will be run on.
    first_step = next((c for c in data.chapters if c.key == "c1a0"), None)
    discovery = maplogic_scenarios(data, [first_step]) if first_step else []
    if discovery:
        first = discovery[0]
        out.append(Scenario(
            title="Transition: map logic labels, facing and holdings",
            map=first.map, pos=first.pos, yaw=first.yaw, holds=[], entry=first.entry,
            steps="\n".join([
                f"You are just inside {first.map}'s entry, facing into the map, not",
                "at the transition. You hold only the crowbar: no suit, no HUD.",
                "Labels 'T1 > ...' float at each transition, the entry marked",
                "(entry), visible from across the map, through walls.",
                "!status: it ends 'You are at x y z yaw map' with your position and",
                "facing, as does the terminal's '(from game) status' line after an @.",
                "Type kill in the console and respawn: the labels come back.",
                "Walk through a transition: the next map's transitions are labelled",
                "too, none marked (entry).",
                "!pass, or !fail <what was different>.",
            ])))

    # The transform (9.2 step 4), the same scenarios as `--transitionfeel`.
    out += transition_feel_scenarios(data)

    # Seed plumbing (9.2 step 6): the generator's area seed for rollout step 1,
    # played through the snapshot as a real seed is.
    seed = load_seed("first_step_area")
    pairs = ", ".join(f"{a} <> {b}" for a, b in seed["transition_pairs"])
    ways = ", ".join(f"{a} > {b}" for a, b in seed["one_way_transitions"].items())
    orbs = ", ".join(f"{a} > {b}" for a, b in seed["backtrack_orbs"].items())
    paired_map = seed["transition_pairs"][0][0].split(":")[0]
    out.append(Scenario(
        title="Transition: an area seed, Anomalous Materials into Nihilanth",
        # Where its pair is, not the seed's start: the way there is vanilla.
        map=paired_map, entry="", seed=seed,
        steps="\n".join([
            f"A transitions seed (area): {pairs}; one-way {ways or 'none'};",
            f"orbs {orbs or 'none'}; inert {', '.join(seed['inert_transitions'])}.",
            "The rest inside its chapters are vanilla, so you start in "
            f"{paired_map}, where its pair is;",
            "any leading out of them is inert and labelled (not in seed). Noclip",
            "wherever the map blocks you. Labels name each trigger by id and where",
            "it leads. Walking an inert one does nothing.",
            "A paired one lands you in place at its partner; walk back through and",
            "you return, where its partner can be walked into. A scripted one (the",
            "resonance cascade's exit, c1a0e:0) fires when its script ends: push the",
            "sample in and wait for the teleport.",
            "!trace from a map: it follows the seed's pairing, not vanilla.",
            "The warp menu lists only chapters you have been in, and no hub.",
            "Leaving Anomalous Materials by its pair: 'Anomalous Materials",
            "complete.' Die and reload mid-map: the pairing still holds.",
            "!pass, or !fail <what was different>.",
        ])))

    # The playtest of each chapter (9.3 step 6) and of the whole campaign, on
    # seeds kept by `tools/seed_run.py --keep`.
    out += [kept_seed_scenario(name, title) for name, title in kept_seeds(data)]

    return out


# Whole campaign seeds kept for `--transition`: `(seed name, what it is)`.
CAMPAIGN_SEEDS = [
    ("campaign_area", "area"),
    ("campaign_chapter_maps", "chapter maps"),
    ("campaign_total", "total"),
    ("campaign_area_reverse", "area, reverse allowed"),
    ("campaign_total_chaotic", "total, chaotic"),
    ("campaign_area_equipment", "area, equipment shuffled"),
    ("campaign_total_equipment", "total, equipment shuffled"),
    ("campaign_total_chaotic_equipment", "total, chaotic, equipment shuffled"),
]


def kept_seeds(data: CheckData) -> list[tuple[str, str]]:
    """`(seed name, scenario title)` for every kept seed: each Half-Life
    chapter in total shuffle, in campaign order, then the whole campaign in
    each mode. A chapter's seed also holds Anomalous Materials, a start that
    needs nothing in hand where most chapters gate on a weapon, and the goal
    chapter, which has none of its own."""
    chapters = [c for c in data.chapters if c.campaign == "half_life"]
    out = [(f"chapter_{c.key}_total", f"Transition: {c.name}, a total seed")
           for c in chapters[1:-1]]
    return out + [(name, f"Transition: the whole campaign, {what}")
                  for name, what in CAMPAIGN_SEEDS]


def kept_seed_scenario(name: str, title: str) -> Scenario:
    seed = load_seed(name)
    spoiler = Path(__file__).parent / "seeds" / f"{name}.txt"
    return Scenario(
        title=title, map=seed["start_map"], entry="", seed=seed,
        steps="\n".join([
            f"A transitions seed ({seed['map_shuffle']}):"
            f" {len(seed.get('transition_pairs', []))} pairs,"
            f" {len(seed.get('one_way_transitions', {}))} one-way,"
            f" {len(seed.get('backtrack_orbs', {}))} orbs,"
            f" {len(seed.get('inert_transitions', []))} inert,"
            f" starting on {seed['start_map']}.",
            f"Chapters in it: {', '.join(seed['transition_chapters'])}.",
            f"Shuffled equipment: {', '.join(seed['shuffled_equipment']) or 'none'}.",
            f"Spoiler: {spoiler}",
            "Labels name each trigger by id and where it leads. Walk every",
            "transition at least once, both ways where it is a pair: each lands",
            "you in place at what the spoiler names, on the floor, facing in, and",
            "not stuck. One labelled (not in seed) or (inert) does nothing.",
            "Use each backtrack orb. Die and reload mid-map: the pairing holds.",
            "Warp out and back: the menu lists only chapters you have been in.",
            "Reach the goal map and finish it: the seed completes.",
            "Say anything wrong in plain chat as you go: it is kept with the map",
            "and where you stand, and the seed carries on. Then !pass or !fail <what>.",
        ]))


# How far inside its transition a map logic scenario starts, so the player
# does not walk straight back out through it.
MAPLOGIC_STEP_IN = 64


def map_transitions(data: CheckData, map_name: str) -> list[Transition]:
    """The map's transitions in label order: `T1` is the first by id. The same
    order `tools/map_logic_report.py` reads the labels back in."""
    return sorted((t for t in data.transitions if t.map == map_name),
                  key=lambda t: int(t.id.rpartition(":")[2]))


def pick_chapters(data: CheckData, wanted: list[str]) -> list[Chapter]:
    """The chapters named on the command line, in data order: by key, name,
    or Half-Life campaign number (`N` or `A:B`, Black Mesa Inbound being 0, as
    `tools/seed_run.py` counts them)."""
    numbered = [c for c in data.chapters if c.campaign == "half_life"]
    picked: list[Chapter] = []
    for name in wanted:
        first, colon, last = name.partition(":")
        if first.isdigit() and (not colon or last.isdigit()):
            lo, hi = int(first), int(last or first)
            if not 0 <= lo <= hi < len(numbered):
                raise SystemExit(f"--chapters {name}: chapters run 0 to {len(numbered) - 1}")
            found = numbered[lo:hi + 1]
        else:
            found = [c for c in data.chapters
                     if name == c.key or name.lower() == c.name.lower()][:1]
        if not found:
            raise SystemExit(f"--chapters: no chapter {name!r}; use a number, or a key "
                             f"such as {data.chapters[0].key}")
        picked += [c for c in found if c not in picked]
    order = {c.key: i for i, c in enumerate(data.chapters)}
    return sorted(picked, key=lambda c: order[c.key])


# The train ride chapters, last in the rollout (TRANSITION_RANDO.md 9.4).
ROLLOUT_LAST = ["of1a5", "c0a0", "of0a0", "ba_tram1"]
# The goal chapter that joins rollout step 1.
ROLLOUT_WITH_FIRST = "c4a3"


def rollout_order(data: CheckData) -> list[Chapter]:
    """Chapters in rollout order (9.4): campaign order, Nihilanth straight after
    Anomalous Materials, the train rides last."""
    last = [c for k in ROLLOUT_LAST for c in data.chapters if c.key == k]
    rest = [c for c in data.chapters if c.key not in ROLLOUT_LAST]
    goal = [c for c in rest if c.key == ROLLOUT_WITH_FIRST]
    rest = [c for c in rest if c.key != ROLLOUT_WITH_FIRST]
    first = next((i for i, c in enumerate(rest) if c.campaign == "half_life"), 0)
    return rest[:first + 1] + goal + rest[first + 1:] + last


def step_in(t: Transition, distance: float) -> str:
    """A spot `distance` inside the map from a transition's frame."""
    yaw = math.radians(t.yaw)
    return " ".join(f"{v:g}" for v in (t.origin[0] - distance * math.cos(yaw),
                                        t.origin[1] - distance * math.sin(yaw),
                                        t.origin[2]))


def chapter_entry(data: CheckData, chapter: Chapter) -> Transition | None:
    """The way into a chapter's first map from an earlier chapter's."""
    order = {m: i for i, m in enumerate(m for c in data.chapters for m in c.maps)}
    first = chapter.maps[0]
    return next((t for t in map_transitions(data, first)
                 if t.to in order and order[t.to] < order[first]
                 and t.to not in chapter.maps), None)


def chapter_exit(data: CheckData, chapter: Chapter) -> Transition | None:
    """The way out of a chapter forwards: from its last map if it has one,
    else from whichever of its maps leads to a later chapter, else (a finale)
    the way into its last map, the ending scene."""
    order = {m: i for i, m in enumerate(m for c in data.chapters for m in c.maps)}
    last = order[chapter.maps[-1]]
    ways = [t for m in reversed(chapter.maps) for t in map_transitions(data, m)
            if t.to in order and order[t.to] > last]
    if not ways and len(chapter.maps) > 1:
        # A finale that ends in its ending scene: the way into that.
        ways = [t for t in map_transitions(data, chapter.maps[-2]) if t.to == chapter.maps[-1]]
    return ways[0] if ways else None


def maplogic_title(chapter: Chapter, n: int) -> str:
    return f"Map logic: {chapter.name} {n} ({MAPLOGIC_PASSES[n - 1]})"


MAPLOGIC_PASSES = ["forward", "backward, kept state", "backward, fresh",
                   "forward, after backward"]

MAPLOGIC_NOTES = [
    "Where a way on needs something, !give it (only what it always needs), then",
    "!note T<n> needs <item>. T<n> is this map's label; the note records the map.",
    "!note T<n> one-way <kind> for a transition that only goes one way.",
    "!note oneway lift|drop|shaft|door at the bottom of a one-way obstacle,",
    "facing back the way you came. !note seg <name> where a map splits.",
    "Anything else of interest: !note <text>, or just type it.",
    "Turn noclip off before walking into a transition: noclip touches no triggers.",
    "To try a fix: !orb out [T<n>] for an orange way out, !orb in [T<n>] for",
    "a green arrival (nearest transition unless named; it leads where that transition does",
    "in the seed); !door looking at a one-way door opens it near you. !orb list, !orb drop.",
]


def maplogic_scenarios(data: CheckData, chapters: list[Chapter]) -> list[Scenario]:
    """Map logic discovery (TRANSITION_RANDO.md section 8), four scenarios per
    chapter, in the order given:

    1. forward from the chapter's entry to its exit, crowbar only;
    2. backward, carrying on from 1's save: its level state and holdings;
    3. backward from the exit, every map fresh, crowbar only;
    4. forward, carrying on from 3's save.
    A boss chapter's way out is its boss exit, which leads on once the boss is
    dead (TRANSITION_RANDO.md 7.6): here it leads to Blast Pit, so coming back
    can be played, and runs 3 and 4 start at the map's spawn.
    """
    out: list[Scenario] = []
    for chapter in chapters:
        entry, exit_ = chapter_entry(data, chapter), chapter_exit(data, chapter)
        boss = chapter.key == data.goal_chapter
        save = f"aptest_ml_{chapter.key}"
        ways = (f"{len(chapter.maps)} maps: " + ", ".join(chapter.maps))
        start_at = (f"at {entry.id}, its way in from {entry.to}," if entry else
                    "at its start,")
        end_at = (f"the way out to {exit_.to} ({exit_.id}, {exit_.kind})" if exit_ else
                  "its end")
        out.append(Scenario(
            title=maplogic_title(chapter, 1), map=chapter.maps[0],
            seed=chapter_seed(data, chapter, chapter.maps[0]),
            pos=step_in(entry, MAPLOGIC_STEP_IN) if entry else "",
            yaw=(entry.yaw + 180) % 360 if entry else None,
            holds=[], entry=entry.id if entry else "", save_as=f"{save}_1",
            steps="\n".join([
                f"{chapter.name} forwards. {ways}. You start in {chapter.maps[0]} "
                f"{start_at} holding only the crowbar.",
                f"Play through to {end_at}" + ("." if boss and exit_ else "; do not take it."),
                *([f"Here the boss exit leads to {BOSS_ONWARD}'s first map, as when this",
                   "is not the final boss. Take it after the kill and walk straight back:",
                   f"you arrive at {exit_.id}. Place a green orb (!orb in "
                   f"T{map_transitions(data, exit_.map).index(exit_) + 1}) where coming",
                   "back should land."] if boss and exit_ else []),
                *MAPLOGIC_NOTES,
                f"!pass at the end (the game is saved for scenario 2), or !fail <what>.",
            ])))
        out.append(Scenario(
            title=maplogic_title(chapter, 2), map=chapter.maps[-1], entry="", holds=[],
            seed=chapter_seed(data, chapter, chapter.maps[-1]),
            load=f"{save}_1", inherit=maplogic_title(chapter, 1),
            steps="\n".join([
                f"{chapter.name} backwards, carrying on from scenario 1: its maps as",
                "you left them, holding what you held.",
                f"Walk back to {chapter.maps[0]}'s way in"
                + (f" ({entry.id})" if entry else "") + "; do not take it.",
                "Noclip through anything one-way, and !note it before you do.",
                *MAPLOGIC_NOTES,
                "!pass at the start, or !fail <what>.",
            ])))
        out.append(Scenario(
            title=maplogic_title(chapter, 3), map=exit_.map if exit_ else chapter.maps[-1],
            seed=chapter_seed(data, chapter, exit_.map if exit_ else chapter.maps[-1]),
            # A boss exit's trigger is out of reach: start from spawn instead.
            pos=step_in(exit_, MAPLOGIC_STEP_IN) if exit_ and not boss else "",
            yaw=(exit_.yaw + 180) % 360 if exit_ and not boss else None,
            holds=[], entry=exit_.id if exit_ and not boss else "", save_as=f"{save}_3",
            steps="\n".join([
                f"{chapter.name} backwards from scratch, as if come in from the next",
                "chapter: every map loads fresh, holding only the crowbar."
                + ("" if boss else f" You start in {exit_.map if exit_ else chapter.maps[-1]} by "
                   + (f"{exit_.id}, the way out to {exit_.to}." if exit_ else "its end.")),
                *([f"Its boss exit ({exit_.id}) becomes a teleporter near the bottom of",
                   "the arena once the boss is dead. You start at the map's spawn: noclip",
                   "to where that teleporter should stand, noclip off, and note it",
                   "(just type it). That is where coming in backwards arrives."]
                  if boss else []),
                f"Walk back to {chapter.maps[0]}'s way in"
                + (f" ({entry.id})" if entry else "") + "; do not take it.",
                "Noclip through anything one-way, and !note it before you do.",
                *MAPLOGIC_NOTES,
                "!pass at the start (the game is saved for scenario 4), or !fail <what>.",
            ])))
        out.append(Scenario(
            title=maplogic_title(chapter, 4), map=chapter.maps[0], entry="", holds=[],
            seed=chapter_seed(data, chapter, chapter.maps[0]),
            load=f"{save}_3", inherit=maplogic_title(chapter, 3),
            steps="\n".join([
                f"{chapter.name} forwards again, carrying on from scenario 3: its maps",
                "as the backward run left them, holding what you held.",
                f"Play through to {end_at}; do not take it.",
                "Note anything that differs from scenario 1, and every one-way and its kind.",
                *MAPLOGIC_NOTES,
                "!pass at the end, or !fail <what>.",
            ])))
    return out


# The transform's pairs (TRANSITION_RANDO.md 9.2 step 4): (exit, arrival, what
# it shows). Walk transitions with partners and no audit flags, so the frames
# are trusted.
TRANSITION_FEEL_PAIRS = [
    ("c1a0:1", "c1a0b:2", "no turn: a straight carry into another map"),
    ("c1a0:1", "c1a2:0", "a quarter turn, out of the chapter"),
    ("c1a2:0", "c1a2b:0", "a quarter turn"),
    ("c1a0d:1", "c1a0b:2", "a half turn"),
    ("c1a2:0", "c1a2:2", "a same-map pair: no level change"),
]
# Pairs a follower is led through. Office Complex, since Anomalous Materials'
# scientists refuse to follow.
TRANSITION_FOLLOW_PAIRS = [
    ("c1a2:0", "c1a2b:0", "a level change with a quarter turn"),
    ("c1a2:0", "c1a2:2", "a same-map move"),
    ("c1a2:0", "c1a0b:2", "out of the chapter"),
]


def inside_exit(a: Transition) -> str:
    """`"x y z"` a step inside exit `a`, on the map's side of it."""
    yaw = math.radians(a.yaw)
    return " ".join(f"{v:g}" for v in (
        a.origin[0] - TRANSITION_FEEL_STEP_IN * math.cos(yaw),
        a.origin[1] - TRANSITION_FEEL_STEP_IN * math.sin(yaw), a.origin[2]))


def pair_seed(data: CheckData, a: Transition, b: Transition) -> dict | None:
    """A transitions mode seed playing just `a <> b`, for a pair across two
    chapters: in hub mode leaving the chapter finishes it and returns to the
    hub. None for a pair inside one chapter, which hub mode plays as is."""
    chapter = {m: c.key for c in data.chapters for m in c.maps}
    ca, cb = chapter.get(a.map), chapter.get(b.map)
    if ca is None or cb is None or ca == cb:
        return None
    seed = copy.deepcopy(load_seed("first_step_area"))
    seed.update(
        start_map=a.map, starting_chapters=[ca], transition_chapters=[ca, cb],
        transition_pairs=[[a.id, b.id]], one_way_transitions={}, backtrack_orbs={},
        inert_transitions=[],
        excluded_chapters=[k for k in seed["excluded_chapters"] if k not in (ca, cb)])
    return seed
# How far inside the exit a transition feel scenario starts.
TRANSITION_FEEL_STEP_IN = 128


def transition_feel_scenarios(data: CheckData) -> list[Scenario]:
    """The seamless transform, felt without a seed: each scenario pairs two
    transitions and starts the player inside the first, facing out of it. Then
    the follow scenarios, a follower led through such a pair."""
    by_id = {t.id: t for t in data.transitions}
    out: list[Scenario] = []
    for a_id, b_id, what in TRANSITION_FOLLOW_PAIRS:
        a, b = by_id.get(a_id), by_id.get(b_id)
        if a is None or b is None:
            continue
        labels = {t.id: f"T{n}" for n, t in enumerate(map_transitions(data, a.map), 1)}
        same = a.map == b.map
        out.append(Scenario(
            title=f"Transition follow: {a_id} to {b_id} ({what})",
            map=a.map, pos=inside_exit(a), yaw=(a.yaw + 180) % 360, entry=a_id,
            pairs=[(a_id, b_id)], seed=pair_seed(data, a, b), steps="\n".join([
                f"You start just inside {labels[a_id]} (marked entry, behind you),"
                " facing into the map.",
                f"{labels[a_id]} now leads to {b_id}"
                + (", in this same map." if same else f" in {b.map}."),
                "Get a scientist following you (press use on him) and lead him",
                f"through {labels[a_id]}, with him trailing a few steps behind.",
                "Expect: he comes through, in the same room as you and in sight,",
                "not inside you, a wall or the floor, about where he trailed you",
                "(turned with you), and still following.",
                "Try again with him further back, and with two following if you can.",
                "!pass, or !fail <missing, in a wall, other room, stopped following>.",
            ])))
    for a_id, b_id, what in TRANSITION_FEEL_PAIRS:
        a, b = by_id.get(a_id), by_id.get(b_id)
        if a is None or b is None:
            continue
        turn = ((b.yaw + 180) - a.yaw) % 360
        same = a.map == b.map
        seed = pair_seed(data, a, b)
        labels = {t.id: f"T{n}" for n, t in enumerate(map_transitions(data, a.map), 1)}
        out.append(Scenario(
            title=f"Transition feel: {a_id} to {b_id} ({what})",
            map=a.map, pos=inside_exit(a), yaw=a.yaw,
            entry=a_id, pairs=[(a_id, b_id)], seed=seed, steps="\n".join([
                f"You face {labels[a_id]} (marked entry), which now leads to {b_id}"
                f" in {b.map}" + (", in this same map" if same else "") + "."
                + (" Transitions mode: no hub, and arriving does not return you"
                   " to one." if seed is not None else ""),
                "Walk, then run, through it. Expect: " + (
                    "no load at all; you are moved across the map" if same else
                    f"{b.map} loads with your gear and health") + ",",
                f"you come out just inside {b_id}, facing into the map (a {turn:g} degree",
                "turn from how you went in), still moving, not in a wall, not",
                "bounced back through it.",
                "Turn round and walk back through: you come out where you went in,",
                f"facing back into {a.map}.",
                "Strafe through it, both ways: the view is level afterwards, not",
                "tilted.",
                "!pass, or !fail <what was off: position, facing, speed, stuck, bounce, tilt>.",
            ])))
    return out


# A map with at least this many brush models is a precache suspect: each one
# takes a model slot before anything in the map is spawned, and the engine has
# 511 in all. Pit Worm's Nest part 1 has 331 and is reported unplayable.
PRECACHE_SUSPECT_BRUSHES = 240
# Half-Life maps checked as well, for crashes reported holding Opposing Force's
# weapons outside it: the most brush models, and c2a1, the most slots measured.
PRECACHE_HALF_LIFE_MAPS = 3
PRECACHE_HALF_LIFE_MEASURED = ["c2a1"]


def changelevel_spot(bsp: Path, entities: list[dict[str, str]],
                     wanted: list[str]) -> tuple[str, str, bool] | None:
    """`(target map, "x y z", crouched)`: a floor spot beside a walk-in
    changelevel, not inside it, on the side with the most room (the map's side,
    not the stub beyond it). Changelevels to `wanted` maps are tried in that
    order; a standing spot first, then a crouched one, for the vents some
    transitions are in."""
    sys.path.insert(0, str(REPO / "tools"))
    from bsp_entities import (CONTENTS_EMPTY, CONTENTS_SOLID, HULL_CROUCHING,
                              HULL_STANDING, ClipHull, brush_model_bounds)

    clip = ClipHull(bsp)
    bounds = brush_model_bounds(bsp)
    triggers = [(e.get("map", ""), bounds[e["model"]]) for e in entities
                if e.get("classname") == "trigger_changelevel"
                and not int(e.get("spawnflags", "0") or 0) & 2  # use only
                and e.get("model") in bounds]

    def inside_any(point) -> bool:
        return any(all(lo[i] - 16 <= point[i] <= hi[i] + 16 for i in range(3))
                   for _, (lo, hi) in triggers)

    def fits(point, hull: int) -> bool:
        if clip.contents(point, hull) != CONTENTS_EMPTY or inside_any(point):
            return False
        # A floor within a step or two below.
        return any(clip.contents((point[0], point[1], point[2] - drop), hull)
                   == CONTENTS_SOLID for drop in range(4, 72, 4))

    for target in wanted:
        for hull, height in ((HULL_STANDING, 36), (HULL_CROUCHING, 18)):
            best: tuple[int, tuple[float, float, float]] | None = None
            for _, (lo, hi) in (t for t in triggers if t[0] == target):
                centre = [(lo[i] + hi[i]) / 2 for i in range(3)]
                for axis in (0, 1):
                    for sign in (-1, 1):
                        face = hi[axis] if sign > 0 else lo[axis]
                        for z in range(int(lo[2]) + height, int(hi[2]) + 1, 8):
                            point = list(centre)
                            point[axis] = face + sign * 40
                            point[2] = z
                            if not fits(tuple(point), hull):
                                continue
                            room = 0
                            for step in range(1, 7):
                                ahead = list(point)
                                ahead[axis] += sign * 48 * step
                                if clip.contents(tuple(ahead), hull) != CONTENTS_EMPTY:
                                    break
                                room += 1
                            if best is None or room > best[0]:
                                best = (room, tuple(point))
                            break
            if best is not None:
                return (target, " ".join(f"{v:g}" for v in best[1]),
                        hull == HULL_CROUCHING)
    return None


def precache_scenarios(data: CheckData, game_root: Path) -> list[Scenario]:
    """Loading the maps nearest the engine's precache limits holding every
    item, so every weapon is precached and drawn, then walking through a
    changelevel so the next map loads with the inventory carried across."""
    sys.path.insert(0, str(REPO / "tools"))
    from bsp_entities import brush_model_bounds, load_map
    from campaigns import KNOWN_CAMPAIGNS

    game_dir = {m: c.game_dir for c in KNOWN_CAMPAIGNS for m in c.maps}

    def bsp_of(map_name: str) -> Path:
        return game_root / game_dir.get(map_name, "valve") / "maps" / f"{map_name}.bsp"

    brushes: dict[str, int] = {}
    for chapter in data.chapters:
        for map_name in chapter.maps:
            if bsp_of(map_name).is_file():
                brushes[map_name] = len(brush_model_bounds(bsp_of(map_name)))

    suspects = [m for m, n in sorted(brushes.items(), key=lambda kv: -kv[1])
                if n >= PRECACHE_SUSPECT_BRUSHES]
    # Every part of Pit Worm's Nest, the one mission reported unplayable.
    pit_worm = next((c for c in data.chapters if c.name == "Pit Worm's Nest"), None)
    if pit_worm is not None:
        suspects += [m for m in pit_worm.maps if m in brushes and m not in suspects]
    half_life = sorted((m for c in data.chapters if c.campaign == "half_life"
                        for m in c.maps if m in brushes), key=lambda m: -brushes[m])
    for map_name in half_life[:PRECACHE_HALF_LIFE_MAPS] + PRECACHE_HALF_LIFE_MEASURED:
        if map_name in brushes and map_name not in suspects:
            suspects.append(map_name)

    out: list[Scenario] = []
    for map_name in suspects:
        chapter = data.chapter_of(map_name)
        index = chapter.maps.index(map_name)
        # The next part first, then an earlier one. Never out of the mission:
        # leaving it returns to the hub rather than loading the next map.
        wanted = chapter.maps[index + 1:] + chapter.maps[:index]
        spot = changelevel_spot(bsp_of(map_name), load_map(bsp_of(map_name)), wanted)
        report = ("On a crash: !fail with the error text and the last 'precache' "
                  "lines of ap_boot.txt. Otherwise !pass with the console's "
                  "'[AP] slots on' line from each map as the note.")
        if spot is None:
            out.append(Scenario(
                title=f"Precache: {map_name} ({brushes[map_name]} brush models)",
                map=map_name, steps="\n".join([
                    f"{chapter.name}, part {index + 1}, holding every item. The map",
                    "loaded. It has no walk-in changelevel to another part of the",
                    "mission: play on to its scripted one, or !next if there is none.",
                    "Draw each Opposing Force weapon once.",
                    report,
                ])))
            continue
        target, pos, crouched = spot
        out.append(Scenario(
            title=f"Precache: {map_name} ({brushes[map_name]} brush models) to {target}",
            map=map_name, pos=pos, crouch=crouched, steps="\n".join([
                f"{chapter.name}, part {index + 1}, holding every item. The map loaded.",
                "Draw each Opposing Force weapon once.",
                f"A changelevel to {target} is beside you"
                + (", in a vent: you are put there crouched, so keep holding crouch"
                   if crouched else "")
                + ". Walk through it and let the next map load.",
                report,
            ])))
    return out


# A map within this many slots of either 511-slot table is a warning in the sweep:
# the next model added to the game could be the one that does not fit.
SWEEP_MARGIN = 20
# Seconds a map has to load before the sweep calls it a crash.
SWEEP_LOAD_TIMEOUT = 120
# Seconds on each map after it loads: the loadout grants every weapon on the
# first frames, and a weapon spawned without its models crashes then.
SWEEP_SETTLE = 6


def sweep_scenarios(data: CheckData, game_root: Path) -> list[Scenario]:
    """Every map of every installed campaign, in mission order."""
    sys.path.insert(0, str(REPO / "tools"))
    from campaigns import KNOWN_CAMPAIGNS

    game_dir = {m: c.game_dir for c in KNOWN_CAMPAIGNS for m in c.maps}
    out: list[Scenario] = []
    for chapter in data.chapters:
        for map_name in chapter.maps:
            bsp = game_root / game_dir.get(map_name, "valve") / "maps" / f"{map_name}.bsp"
            if bsp.is_file():
                out.append(Scenario(title=f"Sweep: {map_name}", map=map_name,
                                    seed=sweep_seed(data, map_name),
                                    steps="Automated: nothing to do."))
    return out


# Where a boss exit leads in discovery: Blast Pit's first map.
BOSS_ONWARD = "Blast Pit"


def chapter_seed(data: CheckData, chapter: Chapter, start_map: str) -> dict:
    """A transitions mode seed for map logic discovery of this chapter,
    shuffling nothing. Its ways out work as in vanilla, one map into the next
    chapter, so arriving through them can be played; in those neighbouring
    chapters everything but the way back in is inert, so play stays put."""
    inside = set(chapter.maps)
    near = {n.key for t in data.transitions if t.map in inside and t.to not in inside
            for n in [data.chapter_of(t.to)] if n is not None and n.key != chapter.key}
    neighbours = [n for n in data.chapters if n.key in near]
    inert = [t.id for n in neighbours for t in data.transitions
             if t.map in n.maps and t.to not in inside]
    # A boss exit (into the chapter's last map, an ending with no way on) leads
    # on to a chapter rather than the ending, as it does when
    # its boss is not the final one (7.6): Blast Pit's way in from Power Up.
    pairs = []
    last = chapter.maps[-1]
    ending = len(chapter.maps) > 1 and all(t.to in inside for t in data.transitions if t.map == last)
    for exit_ in [t for t in data.transitions
                  if ending and t.map in inside and t.map != last and t.to == last]:
        onward = next((c for c in data.chapters if c.name == BOSS_ONWARD), None)
        entry = onward and next((t for t in data.transitions if t.map == onward.maps[0]
                                 and data.chapter_of(t.to) is not onward), None)
        if entry is None or onward.key == chapter.key:
            continue
        pairs.append([exit_.id, entry.id])
        if onward not in neighbours:
            neighbours.append(onward)
            inert += [t.id for t in data.transitions
                      if t.map in onward.maps and t.id != entry.id]
    seed = copy.deepcopy(load_seed("first_step_area"))
    keys = [chapter.key] + [n.key for n in neighbours]
    seed.update(
        start_map=start_map, starting_chapters=keys, transition_chapters=keys,
        transition_pairs=pairs, one_way_transitions={}, backtrack_orbs={},
        inert_transitions=inert, ending_map="",
        excluded_chapters=[k for k in seed["excluded_chapters"] if k not in keys])
    return seed


def sweep_seed(data: CheckData, map_name: str) -> dict:
    """A transitions mode seed over every chapter, shuffling nothing: the mode
    precaches the orbs, so the sweep measures the worst case."""
    seed = copy.deepcopy(load_seed("first_step_area"))
    keys = [c.key for c in data.chapters]
    chapter = next(c.key for c in data.chapters if map_name in c.maps)
    seed.update(
        start_map=map_name, starting_chapters=[chapter], transition_chapters=keys,
        transition_pairs=[], one_way_transitions={}, backtrack_orbs={},
        inert_transitions=[], excluded_chapters=[])
    return seed


@dataclass
class SweepResult:
    map: str
    verdict: str = "fail"
    models: int = 0
    sounds: int = 0
    notes: list[str] = field(default_factory=list)


def read_sweep(lines: list[str], map_name: str) -> SweepResult | None:
    """What `ap_boot.txt` says about one load of `map_name`, from its
    'precache begins' line on, or None if it has not finished loading."""
    begin = next((i for i in range(len(lines) - 1, -1, -1)
                  if lines[i].startswith(f"precache begins on {map_name} ")), None)
    if begin is None:
        return None
    result = SweepResult(map_name)
    done = False
    for line in lines[begin:]:
        if line.startswith(f"slots on {map_name}: "):
            # "slots on c1a0: models 365 of 511, sounds 140 of 511"
            words = line.replace(",", "").split()
            result.models = int(words[words.index("models") + 1])
            result.sounds = int(words[words.index("sounds") + 1])
            done = True
        elif line.startswith("precache texture models: ") and " 0 dropped" not in line:
            result.notes.append(":".join(line[len("precache "):].split(":")[:2]))
    if not done:
        return None
    tight = max(result.models, result.sounds) > 511 - SWEEP_MARGIN
    result.verdict = "warn" if tight or result.notes else "pass"
    return result


def game_running() -> bool | None:
    """Whether a Half-Life process (native, or hl.exe under Proton) exists;
    None where there is no /proc to look in."""
    proc = Path("/proc")
    if not proc.is_dir():
        return None
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            argv0 = (entry / "cmdline").read_bytes().split(b"\0", 1)[0].decode(errors="replace")
        except OSError:
            continue
        if argv0.replace("\\", "/").rsplit("/", 1)[-1].lower() in ("hl.exe", "hl_linux"):
            return True
    return False


def run_sweep(harness: "Harness", store: Path, start_at: int | None = None) -> int:
    """Load every sweep scenario's map in turn and record what it cost: those
    without a result yet, or with `start_at`, every one from that number on."""
    boot = store / "ap_boot.txt"
    report = REPO / "build" / "precache_sweep.txt"
    done = harness.latest_verdicts()
    todo = [i for i, s in enumerate(harness.scenarios)
            if (i >= start_at if start_at is not None else s.title not in done)]
    print(f"{len(todo)} of {len(harness.scenarios)} maps left to sweep.")
    if todo:
        input("Start Half-Life, load any map (the hub will do), then press Enter.")
    # Only trusted if it sees the game now: otherwise the load timeout is all.
    watch = game_running() is True
    if todo and not watch:
        print("Half-Life's process was not found, so a crash is only noticed when a "
              f"map has not loaded after {SWEEP_LOAD_TIMEOUT} seconds.")

    def lines() -> list[str]:
        try:
            return boot.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []

    def gone() -> bool:
        return watch and game_running() is False

    for index in todo:
        scenario = harness.scenarios[index]
        start = len(lines())
        harness.start(index)
        deadline = time.time() + SWEEP_LOAD_TIMEOUT
        result = None
        while time.time() < deadline and result is None and not gone():
            time.sleep(1)
            now = lines()
            # A relaunch starts the file over.
            result = read_sweep(now[start:] if len(now) >= start else now, scenario.map)
        if result is not None:
            # A grant on the first frames crashes a map that loaded fine.
            settle = time.time() + SWEEP_SETTLE
            while time.time() < settle and not gone():
                time.sleep(1)
            note = (f"models {result.models}, sounds {result.sounds}"
                    + ("; " + "; ".join(result.notes) if result.notes else ""))
            if not gone():
                harness.record_only(result.verdict, note)
                print(f"  {result.verdict:4}  {scenario.map}: {note}")
                continue
            harness.record_only("fail", "crashed after loading; " + note)
            print(f"  fail  {scenario.map}: crashed after loading ({note})")
        else:
            tail = "; ".join(l.strip() for l in lines() if "precache" in l)[-300:]
            harness.record_only("fail", "crashed or never loaded; last: " + (tail or "nothing"))
            print(f"  fail  {scenario.map}: crashed or never loaded")
        print("        The last precache lines of ap_boot.txt and the console's error are")
        print("        what to look at. Relaunch Half-Life, load any map, then press")
        input("        Enter to carry on from the next map (Ctrl+C to stop).")
        watch = game_running() is True

    verdicts = harness.latest_verdicts()
    notes = harness.latest_notes()
    report.parent.mkdir(parents=True, exist_ok=True)
    rows = [f"{verdicts.get(s.title, '-'):4}  {s.map:12} {notes.get(s.title, '')}"
            for s in harness.scenarios]
    report.write_text("\n".join(rows) + "\n", encoding="utf-8")
    counts = {v: sum(1 for s in harness.scenarios if verdicts.get(s.title) == v)
              for v in ("pass", "warn", "fail")}
    print(f"Sweep: {counts['pass']} pass, {counts['warn']} warn, {counts['fail']} fail. "
          f"Summary in {report}.")
    return 1 if counts["fail"] else 0


def build_scenarios(data: CheckData,
                    only: dict[tuple[int, str], str] | None = None) -> list[Scenario]:
    """Appended to, never reordered: results are recorded by title, but a
    stable order keeps `go <n>` meaning the same thing between runs.

    With `only`, just the sources it names, each saying why it is there.
    """
    scenarios: list[Scenario] = []

    for source in data.sources:
        location = data.locations.get(source.id)
        if location is None:
            continue
        why = None
        if only is not None:
            why = only.get((source.id, source.map))
            if why is None:
                continue
        chapter = data.chapter_of(source.map)
        where = f"{chapter.name if chapter else source.map} ({source.map})"
        item = data.gated.get(location.arg.split(",")[0])
        drop = f" [{source.drop} drop]" if source.drop else ""
        if source.drop:
            how = (f"The {source.drop} carrying it is near you. Kill it and touch "
                   f"the weapon it drops: expect '{location.name}'.")
        elif source.pos:
            how = f"You are at the copy. Touch it: expect '{location.name}'."
        else:
            how = (f"Handed over on {source.map}, not left lying: play to it: "
                   f"expect '{location.name}'.")
        scenarios.append(Scenario(
            # The position tells two carriers on one map apart, so one
            # replacing another is a new scenario, not an old verdict.
            title=f"Source: {location.name} in {where}"
                  + (f" at {source.pos}" if source.pos else "") + drop,
            map=source.map, pos=source.pos,
            take=[item] if item else [], expect=[location.id],
            steps="\n".join(filter(None, [
                f"Unproven: {why}." if why else "",
                how,
                f"Data says it needs: {source.needs}." if source.needs else "",
                "Could a player walk here from the mission start with only its own",
                "requirements" + (" and the item above" if source.needs else "")
                + "? !pass, or !fail <what else it needs>.",
            ])),
        ))

    if only is not None:
        return scenarios

    for location in data.locations.values():
        if not location.needs:
            continue
        chapter = data.chapter_of(location.map)
        where = f"{chapter.name if chapter else location.map} ({location.map})"
        scenarios.append(Scenario(
            title=f"Gated: {location.name} needs {location.needs}",
            map=location.map, expect=[location.id],
            steps="\n".join([
                f"You start at the map's spawn holding {location.needs}.",
                f"Reach '{location.name}' in {where}"
                + (f" (at {location.pos})" if location.pos else "") + ".",
                f"Then !take {location.needs.split(' or ')[0]} and confirm it cannot be",
                "reached without it. !pass if both hold, else !fail <what you found>.",
            ]),
        ))

    for explosive in [None, *EXPLOSIVES]:
        held = f"only the {explosive}" if explosive else "no explosive at all"
        scenarios.append(Scenario(
            title=f"Crates: On A Rail ({CRATE_MAP}) with {held}",
            map=CRATE_MAP,
            take=[e for e in EXPLOSIVES if e != explosive],
            steps="\n".join([
                f"Holding {held}. Ride on to the crates that block the track.",
                "Can you clear them and carry on? !note <yes/no, and how>.",
                "Logic: loose takes Hand Grenade, Satchel Charge or the MP5's",
                "grenades; strict only Hand Grenade or Satchel Charge.",
            ]),
        ))

    return scenarios


# -------------------------------------------------------------- the dll


class DllSwap:
    """The installed `hl.dll` swapped for the test build, and back.

    The original is moved aside beside it, never copied, so it comes back byte
    for byte. A backup already there means an earlier run never got to restore
    it, and is kept: it is the real one, and what is installed is a test dll.
    Every move is a rename within the folder, so a running game keeps the dll
    it loaded and sees the other one on its next launch.
    """

    def __init__(self, installed: Path, test_dll: Path) -> None:
        self.installed = installed
        self.test_dll = test_dll
        self.backup = installed.with_name(installed.name + ".aptest-original")

    def check(self) -> str | None:
        """Why the swap cannot go ahead, or None."""
        if not self.test_dll.is_file():
            return f"{self.test_dll} not found; cmake --build build/game-test first"
        if TEST_DLL_MARKER not in self.test_dll.read_bytes():
            return f"{self.test_dll} is not a test build (HLAP_TEST_BUILD off)"
        if not self.installed.is_file() and not self.backup.is_file():
            return f"{self.installed} not found; install the mod first"
        return None

    def stale(self) -> list[Path]:
        """Game sources newer than the test dll: it may not be what you think."""
        built = self.test_dll.stat().st_mtime
        return sorted(p for p in (REPO / "game" / "src").rglob("*")
                      if p.is_file() and p.stat().st_mtime > built)

    def swap_in(self) -> None:
        if self.backup.is_file():
            print(f"Keeping {self.backup.name}, left by a run that did not finish.")
        else:
            os.replace(self.installed, self.backup)
        temp = self.installed.with_name(self.installed.name + ".aptest-tmp")
        shutil.copy2(self.test_dll, temp)
        os.replace(temp, self.installed)
        print(f"Test dll in place: {self.installed}")

    def restore(self) -> None:
        if self.backup.is_file():
            os.replace(self.backup, self.installed)
            print(f"Original dll restored: {self.installed}")


# -------------------------------------------------------------- the harness


# The scenario groups, one per run mode. Each run records its group with every
# verdict, so `clear` can drop one group's results and leave the others.
GROUPS = ("sources", "find", "trace", "parity", "0.4.0", "0.4.0-2",
          "npc_witness", "npc_excluded_check", "pctest", "sweep", "displacer", "freeplay",
          "btest", "transition", "maplogic", "transitionfeel", "seed")
# Groups whose `!note` records a finding and stays in the scenario: only
# `!pass` and `!fail` are its verdict.
NOTES_STAY = {"maplogic", "seed"}


def held_after(given: list[str]) -> list[str]:
    """What a run of `!give` and `-`-prefixed `!take` steps leaves held."""
    held: list[str] = []
    for step in given:
        if step.startswith("-"):
            if step[1:] in held:
                held.remove(step[1:])
        elif step not in held:
            held.append(step)
    return held

# Groups since renamed: their verdicts are the new group's.
FORMER_GROUPS = {"completion": "0.4.0"}
# A subgroup runs a slice of its parent on its own. Its scenarios are also the
# parent's, and clearing the parent clears it too.
SUBGROUPS = {"npc_witness": "0.4.0-2", "npc_excluded_check": "0.4.0-2"}


def select_scenarios(group: str, data: CheckData, store: Path, game_root: Path,
                     unproven: bool = False,
                     chapters: list[str] | None = None,
                     seed_file: Path | None = None) -> list[Scenario]:
    if group == "seed":
        return [seed_file_scenario(seed_file)]
    if group == "maplogic":
        order = rollout_order(data)
        picked = pick_chapters(data, chapters) if chapters else order
        return maplogic_scenarios(data, [c for c in order if c in picked])
    if group == "parity":
        return parity_scenarios(data)
    if group == "trace":
        return trace_scenarios(data, node_counts(data, game_root))
    if group == "find":
        return find_scenarios(data)
    if group == "0.4.0":
        return release_0_4_0_scenarios(data, game_root)
    if group == "0.4.0-2":
        return release_0_4_0_2_scenarios(data, game_root)
    if group == "npc_witness":
        return npc_witness_scenarios(data)
    if group == "npc_excluded_check":
        return npc_excluded_scenarios(data, game_root)
    if group == "pctest":
        return precache_scenarios(data, game_root)
    if group == "sweep":
        return sweep_scenarios(data, game_root)
    if group == "displacer":
        return displacer_scenarios(data, game_root, store)
    if group == "freeplay":
        return freeplay_scenarios()
    if group == "btest":
        return btest_scenarios(data)
    if group == "transition":
        return transition_scenarios(data, game_root)
    if group == "transitionfeel":
        return transition_feel_scenarios(data)
    only = None
    if unproven:
        only = unproven_sources(data, game_root, store / "aptest_unproven.txt")
    return build_scenarios(data, only)


def clear_results(results: Path, group: str, titles: set[str]) -> int:
    """Drop one group's verdicts from `results`. Returns how many went.

    A line is the group's if it names the group, or, written before lines named
    one, if its title is one of the group's scenarios. What is dropped is kept
    in `aptest_results_cleared.txt` beside it, so a clear can be undone by hand.
    """
    if not results.exists():
        return 0
    kept: list[str] = []
    dropped: list[str] = []
    for line in results.read_text(encoding="utf-8").splitlines():
        parts = line.split("|")
        named = parts[6] if len(parts) > 6 else ""
        named = FORMER_GROUPS.get(named, named)
        title = parts[2] if len(parts) > 2 else ""
        if group in SUBGROUPS:
            ours = named == group or (named in ("", SUBGROUPS[group]) and title in titles)
        else:
            ours = (named == group or SUBGROUPS.get(named) == group
                    or (not named and title in titles))
        (dropped if ours else kept).append(line)
    if dropped:
        backup = results.with_name("aptest_results_cleared.txt")
        with backup.open("a", encoding="utf-8") as handle:
            handle.write("".join(line + "\n" for line in dropped))
        results.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
    return len(dropped)


def clear_titles(results: Path, titles: set[str]) -> int:
    """Drop these scenarios' verdicts, whatever group recorded them, so they
    read as untested again: for a failure fixed since. Kept in
    `aptest_results_cleared.txt` like `clear_results`'s."""
    if not results.exists():
        return 0
    kept: list[str] = []
    dropped: list[str] = []
    for line in results.read_text(encoding="utf-8").splitlines():
        parts = line.split("|")
        (dropped if len(parts) > 2 and parts[2] in titles else kept).append(line)
    if dropped:
        backup = results.with_name("aptest_results_cleared.txt")
        with backup.open("a", encoding="utf-8") as handle:
            handle.write("".join(line + "\n" for line in dropped))
        results.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
    return len(dropped)


class Harness:
    def __init__(self, store: Path, bridge_module, group: str,
                 scenarios: list[Scenario]) -> None:
        self.store = store
        self.data = read_checkdata(store / "checkdata.txt")
        migrate_workshop(self.data)
        self.group = group
        self.scenarios = scenarios
        self.bridge = bridge_module.Bridge(store)
        self.bridge.reset_cursor()
        self.results_path = store / "aptest_results.txt"
        self.go_path = store / "aptest_go.txt"
        self.probes_path = store / "aptest_probes.txt"
        self.say_path = store / "aptest_say.txt"
        self.say_path.write_text("", encoding="utf-8")
        self.seq = self.last_seq()
        self.current = -1
        self.items: set[str] = self.base_items()
        # Every `!give` and `!take` (as `-Item`) since the scenario started.
        self.given: list[str] = []
        # Progressive Air Acceleration copies given: counted, not held.
        self.air_received = 0
        self.seen: set[int] = set()
        # Missions the game finished since the scenario started. A preset
        # completion not among them was never played here: it is remote.
        self.played: set[str] = set()
        self.connected = True
        # Re-entrant: a verdict from the game arrives inside the poll and
        # starts the next scenario, which takes the lock again.
        self.lock = threading.RLock()
        self.running = True

    # Talking to the player, in game and here.

    def tell(self, text: str, hud: bool = True) -> None:
        print(text)
        with self.say_path.open("a", encoding="utf-8") as handle:
            for line in text.strip("\n").splitlines():
                handle.write(("hud|" if hud else "con|") + line.strip() + "\n")

    def last_seq(self) -> int:
        """The sequence number of the scenario the game last saw, so a
        restarted harness never repeats one the game would ignore."""
        if self.go_path.is_file():
            for line in self.go_path.read_text(encoding="utf-8").splitlines():
                if line.startswith("seq="):
                    return int(line[4:] or 0)
        return 0

    # The snapshot.

    def base_items(self) -> set[str]:
        return set(EQUIPMENT) | set(self.data.gated.values())

    def air_accelerate(self) -> int:
        s = self.scenario()
        if s is None or s.air_acceleration is None:
            return -1
        return DATA.air_accelerate_value(*s.air_acceleration, self.air_received)

    def probe_ids(self) -> set[int]:
        s = self.scenario()
        return {i for i, _ in s.probes} if s is not None else set()

    def server_checked(self) -> set[int]:
        s = self.scenario()
        return set(s.checked if s is not None else ()) | self.seen

    def publish(self, force: bool = False) -> None:
        s = self.scenario()
        self.bridge.write_snapshot(
            connected=self.connected,
            chapters=([c.key for c in self.data.chapters
                       if c.key in s.seed["transition_chapters"]]
                      if s is not None and s.seed else
                      [c.key for c in self.data.chapters
                       if s is None or c.key not in s.closed]),
            transitions=(dict(s.seed, **load_workshop())
                         if s is not None and s.seed else None),
            items=sorted(self.items),
            goal_open=True,
            death_link=False,
            # Ally drops are among the scenarios, so `!find` should show them.
            ally_weapon_drops=s.ally_drops if s is not None else True,
            butterfingers_reissue=s.butterfingers_reissue if s is not None else True,
            air_accelerate=self.air_accelerate(),
            melee_throw=s.melee_throw if s is not None else True,
            viewmodel_hands=s.viewmodel_hands if s is not None else "",
            excluded=[],
            remote=[l.arg for l in self.data.locations.values()
                    if l.kind == "chapter_complete" and l.id in self.server_checked()
                    and l.arg not in self.played],
            ungated=[],
            starting=["weapon_crowbar"],
            # What the server would hold: the scenario's own, plus every check
            # the game has sent since the scenario started, so a load keeps
            # them collected as a real seed does.
            checked=sorted(self.server_checked()),
            missing=sorted((set(self.data.locations) | self.probe_ids())
                           - self.server_checked()),
            data_version=self.data.data_version,
            slot="aptest:1",
            force=force,
        )

    # Scenarios.

    def scenario(self) -> Scenario | None:
        if 0 <= self.current < len(self.scenarios):
            return self.scenarios[self.current]
        return None

    def start(self, index: int) -> None:
        if not 0 <= index < len(self.scenarios):
            self.tell(f"[aptest] No scenario {index}; there are {len(self.scenarios)}.")
            return
        with self.lock:
            self.current = index
            s = self.scenarios[index]
            self.items = (set(s.holds) if s.holds is not None
                          else self.base_items() - set(s.take))
            self.given = []
            if s.inherit:
                given = self.last_given(s.inherit)
                if given is None:
                    self.tell(f"[aptest] '{s.inherit}' has no verdict yet; holding only "
                              "this scenario's own.")
                else:
                    self.given = given
                    self.items |= set(held_after(given))
            self.air_received = 0
            self.seen = set()
            self.played = set()
            self.connected = s.connected
            self.publish(force=True)
            # The game loads the map when the sequence number moves, so a
            # redo of the same scenario reloads it too.
            self.seq += 1
            go = [f"seq={self.seq}", f"map={s.map}"] + ([f"pos={s.pos}"] if s.pos else [])
            if s.load:
                go.append(f"load={s.load}")
            if s.save_as:
                go.append(f"save={s.save_as}")
            if s.yaw is not None:
                go.append(f"yaw={s.yaw:g}")
            go += [f"label={pos} {text}" for text, pos in s.labels]
            if s.entry is not None:
                go += ["transitions=1", f"entry={s.entry}"]
            go += [f"pair={a} {b}" for a, b in s.pairs]
            if s.crouch:
                go.append("crouch=1")
            if s.manual_tp:
                go.append("manual=1")
            # Before the go file: the game rereads its data when that changes.
            self.probes_path.write_text("".join(r + "\n" for _, r in s.probes),
                                        encoding="utf-8")
            self.go_path.write_text("\n".join(go) + "\n", encoding="utf-8")
            self.tell(f"[aptest] {index}/{len(self.scenarios) - 1}: {s.title}")
            if s.take:
                self.tell(f"[aptest] Without: {', '.join(s.take)}")
            if s.holds is not None:
                held = sorted(self.items) if s.inherit else s.holds
                self.tell(f"[aptest] Holding only: {', '.join(['Crowbar', *held])}")
            if not s.connected:
                self.tell("[aptest] The client reads as disconnected. !connect to change.")
            self.info()
            self.trace_next()

    def trace_next(self) -> None:
        """Point the game's trace line at the scenario's next uncollected check.
        Shown, like every line, only once the player is placed."""
        s = self.scenario()
        if s is None:
            return
        left = [i for i in s.trace if i not in self.seen]
        if left:
            with self.say_path.open("a", encoding="utf-8") as handle:
                handle.write(f"trace|{left[0]}\n")
        elif s.trace:
            self.tell("[aptest] Every traced check has arrived.")

    def info(self) -> None:
        s = self.scenario()
        if s is None:
            self.tell("[aptest] No scenario running. !next starts the first untested.")
            return
        for number, line in enumerate(reflow(s.steps), 1):
            self.tell(f"{number}. {line}")

    def first_untested(self, after: int = -1) -> int | None:
        verdicts = self.latest_verdicts()
        return next((i for i, s in enumerate(self.scenarios)
                     if i > after and s.title not in verdicts), None)

    def record_only(self, verdict: str, note: str) -> bool:
        """Write the verdict for the running scenario, and nothing else."""
        s = self.scenario()
        if s is None:
            self.tell("[aptest] No scenario running.")
            return False
        sent = ",".join(str(i) for i in sorted(self.seen))
        line = "|".join([time.strftime("%Y-%m-%d %H:%M:%S"), str(self.current),
                         s.title, verdict, note.replace("|", "/"), sent, self.group,
                         ";".join(self.given).replace("|", "/")])
        with self.results_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        return True

    def record(self, verdict: str, note: str) -> None:
        if not self.record_only(verdict, note):
            return
        self.tell(f"[aptest] Recorded {verdict}.")
        following = self.first_untested(self.current)
        if following is None:
            self.tell("[aptest] That was the last untested scenario.")
            self.status()
        else:
            self.start(following)

    def latest_verdicts(self) -> dict[str, str]:
        verdicts: dict[str, str] = {}
        if self.results_path.exists():
            for line in self.results_path.read_text(encoding="utf-8").splitlines():
                parts = line.split("|")
                if len(parts) >= 4 and parts[3] != "remark" and not (
                        parts[3] == "note" and len(parts) > 6 and parts[6] in NOTES_STAY):
                    verdicts[parts[2]] = parts[3]
        return verdicts

    def last_given(self, title: str) -> list[str] | None:
        """The 8th field of the latest verdict (pass or fail) for `title`."""
        given = None
        if self.results_path.exists():
            for line in self.results_path.read_text(encoding="utf-8").splitlines():
                parts = line.split("|")
                if len(parts) >= 4 and parts[2] == title and parts[3] in ("pass", "fail"):
                    given = [g for g in (parts[7] if len(parts) > 7 else "").split(";") if g]
        return given

    def latest_notes(self) -> dict[str, str]:
        notes: dict[str, str] = {}
        if self.results_path.exists():
            for line in self.results_path.read_text(encoding="utf-8").splitlines():
                parts = line.split("|")
                if len(parts) >= 5 and parts[3] != "remark":
                    notes[parts[2]] = parts[4]
        return notes

    def status(self, where: str = "") -> None:
        verdicts = self.latest_verdicts()
        counts: dict[str, int] = {}
        for s in self.scenarios:
            verdict = verdicts.get(s.title, "untested")
            counts[verdict] = counts.get(verdict, 0) + 1
        self.tell("[aptest] " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        first = self.first_untested()
        if first is not None:
            self.tell(f"[aptest] First untested: {first} {self.scenarios[first].title}")
        if where:
            self.tell(f"[aptest] You are at {where} (x y z yaw map).")

    def list(self, text: str) -> None:
        verdicts = self.latest_verdicts()
        shown = 0
        for index, s in enumerate(self.scenarios):
            if text.lower() in s.title.lower():
                mark = verdicts.get(s.title, "")
                self.tell(f"{index:4} {('[' + mark + '] ') if mark else ''}{s.title}",
                          hud=False)
                shown += 1
        self.tell(f"[aptest] {shown} listed in the console (~).")

    def clear(self, arg: str) -> None:
        """`!clear` asks, `!clear yes` drops every verdict in this run's group."""
        if arg.lower() != "yes":
            self.tell(f"[aptest] This drops every '{self.group}' result "
                      f"({len(self.scenarios)} scenarios). !clear yes to go ahead.")
            return
        count = clear_results(self.results_path, self.group,
                              {s.title for s in self.scenarios})
        self.tell(f"[aptest] Cleared {count} '{self.group}' result(s); "
                  "they are kept in aptest_results_cleared.txt.")
        self.status()

    def workshop_orb(self, arg: str, where: str) -> None:
        """`!orb out [T<n>|#name]`: an orange way out of the map here, labelled
        with the map it leads to in the seed.
        `!orb in [T<n> ...|#name]`: a green arrival here, facing as you face,
        for any of the transitions named. Each belongs to a
        transition of this map (the nearest, unless named), and an entrance
        sends you to wherever that transition leads in the seed, onto the exit
        placed there; `#name` pairs an entrance and exit inside the map.
        Placing one again moves it. `!orb list`, `!orb drop [n]`."""
        words = arg.split()
        what = words[0].lower() if words else ""
        data = load_workshop()
        fields = where.split()
        if what in ("in", "out"):
            if len(fields) < 5:
                self.tell("[aptest] !orb in/out has to be sent from the game.")
                return
            map_name, at = fields[4], [float(v) for v in fields[:3]]
            rest = words[1:]
            key = ""
            ts = map_transitions(self.data, map_name)
            keys = []
            while rest and re.fullmatch(r"[Tt]\d+", rest[0]):
                n = int(rest[0][1:])
                if not 1 <= n <= len(ts):
                    self.tell(f"[aptest] {map_name} has no {rest[0].upper()}.")
                    return
                keys.append(ts[n - 1].id)
                rest = rest[1:]
            if what == "out" and len(keys) > 1:
                self.tell("[aptest] An orange orb leads through one transition; name one.")
                return
            if keys:
                key = "+".join(keys)  # a green arrival for any of them
            elif rest and rest[0].startswith("#") and len(rest[0]) > 1:
                key, rest = rest[0], rest[1:]
            else:
                key = nearest_transition(self.data, map_name, at)
            if not key:
                self.tell(f"[aptest] {map_name} has no transitions; name it: !orb {what} #name.")
                return
            orb = {"map": map_name, "kind": what, "key": key,
                   "label": "",
                   "at": at, "yaw": float(fields[3])}
            orb.update({k: o["after"] for o in data["orbs"]
                        if (o["map"], o["kind"], o["key"]) == (map_name, what, key) and o.get("after")
                        for k in ("after",)})
            before = len(data["orbs"])
            data["orbs"] = [o for o in data["orbs"]
                            if (o["map"], o["kind"], o["key"]) != (map_name, what, key)]
            moved = len(data["orbs"]) < before
            data["orbs"].append(orb)
            save_workshop(data)
            colour = "orange way out" if what == "out" else "green arrival"
            self.record_only("note", f"[{map_name}] orb {what} {key} {orb['label']} "
                             f"@{' '.join(fields[:4])}".rstrip())
            self.tell(f"[aptest] {'Moved the' if moved else 'Placed a'} {colour} for {key} here.")
            self.publish(force=True)
        elif what == "list":
            self.workshop_list(data)
        elif what == "drop":
            self.workshop_drop(data, "orbs", words[1] if len(words) > 1 else "")
        else:
            self.tell("[aptest] !orb out [T<n>|#name] | in [T<n> ...|#name] | list | drop [n]")

    def workshop_door(self, arg: str, where: str) -> None:
        """`!door` looking at a one-way door from its far side (the side it
        will not open from): it opens for you from there, and from the near
        side once it has been opened in play. `!door list`, `!door drop [n]`."""
        words = arg.split()
        data = load_workshop()
        if words and words[0].lower() == "list":
            self.workshop_list(data)
            return
        if words and words[0].lower() == "drop":
            self.workshop_drop(data, "door_openers", words[1] if len(words) > 1 else "")
            return
        fields = where.split()
        if len(words) < 3 or not words[0].startswith("*") or len(fields) < 5:
            self.tell("[aptest] !door: look at the door, within a few steps.")
            return
        door = {"map": fields[4], "model": words[0], "classname": words[1],
                "targetname": words[2], "at": [float(v) for v in fields[:3]],
                "note": " ".join(words[3:])}
        # Placing one again moves its far side to here, so an opener placed
        # from the wrong side can be turned round.
        door.update({"after": d["after"] for d in data["door_openers"]
                     if (d["map"], d["model"]) == (door["map"], door["model"]) and d.get("after")})
        before = len(data["door_openers"])
        data["door_openers"] = [d for d in data["door_openers"]
                                if not (d["map"] == door["map"] and d["model"] == door["model"])]
        replaced = len(data["door_openers"]) < before
        data["door_openers"].append(door)
        save_workshop(data)
        self.record_only("note", f"[{door['map']}] door opener {door['model']} "
                         f"({door['targetname']}) @{' '.join(fields[:4])}")
        self.tell(f"[aptest] Door {door['model']} on {door['map']} "
                  f"{'now opens from this side instead' if replaced else 'now opens as you come near it from this side'}"
                  ", and from the other once it has opened.")
        self.publish(force=True)

    def workshop_list(self, data: dict) -> None:
        for n, o in enumerate(data["orbs"], 1):
            wait = f" after {o['after']}" if o.get("after") else ""
            self.tell(f"[aptest] orb {n}: {o['map']} {o['kind']} {o['key']} "
                      f"{' '.join(f'{v:.0f}' for v in o['at'])} {o['label']}".rstrip() + wait)
        for n, d in enumerate(data["door_openers"], 1):
            wait = f" after {d['after']}" if d.get("after") else ""
            self.tell(f"[aptest] door {n}: {d['map']} {d['model']} ({d['targetname']}){wait}")
        if not data["orbs"] and not data["door_openers"]:
            self.tell("[aptest] Nothing placed yet.")

    def workshop_drop(self, data: dict, kind: str, which: str) -> None:
        items = data[kind]
        if not items:
            self.tell("[aptest] Nothing to drop.")
            return
        n = int(which) if which.isdigit() else len(items)
        if not 1 <= n <= len(items):
            self.tell(f"[aptest] No {n}; !orb list shows them.")
            return
        gone = items.pop(n - 1)
        save_workshop(data)
        self.tell(f"[aptest] Dropped {kind[:-1].replace('_', ' ')} {n} on {gone['map']}.")
        self.publish(force=True)

    def command(self, verb: str, arg: str, where: str = "") -> None:
        """One verb, from the game (`!pass`) or typed here (`pass`). `where` is
        the player's `x y z yaw map` when the game sent it."""
        with self.lock:
            if verb == "pass":
                self.record("pass", arg)
            elif verb == "note" and self.group in NOTES_STAY:
                if not arg:
                    self.tell("[aptest] !note needs a note.")
                    return
                # `x y z yaw map` from the game: the map goes in front of the
                # note, so a T<n> in it reads against the right map.
                fields = where.split()
                if len(fields) >= 5:
                    arg = f"[{fields[4]}] {arg}"
                    where = " ".join(fields[:4])
                if re.sub(r"^\[\S+\]\s*", "", arg).lower().startswith("oneway") and not where:
                    self.tell("[aptest] Send !note oneway from the game, standing "
                              "at the return teleporter's spot.")
                    return
                # Every note from the game says where it was made.
                if where:
                    arg += f" @{where}"
                if self.record_only("note", arg):
                    given = "; ".join(self.given) or "nothing"
                    self.tell(f"[aptest] Noted, after giving {given}: {arg}")
            elif verb == "orb":
                self.workshop_orb(arg, where)
            elif verb == "door":
                self.workshop_door(arg, where)
            elif verb == "chat":
                # Plain chat in the game, in any group: kept as a note for
                # later, with where it was said, and the scenario carries on.
                fields = where.split()
                if len(fields) >= 5:
                    arg = f"[{fields[4]}] {arg} @{' '.join(fields[:4])}"
                # A note where notes stay, so the reports read it; elsewhere
                # a remark, which is never a verdict.
                kind = "note" if self.group in NOTES_STAY else "remark"
                if arg and self.record_only(kind, arg):
                    self.tell(f"[aptest] Noted: {arg}")
            elif verb in ("fail", "note"):
                if arg:
                    self.record(verb, arg)
                else:
                    self.tell(f"[aptest] !{verb} needs a note.")
            elif verb == "next":
                if self.current < 0:
                    first = self.first_untested()
                    self.start(0 if first is None else first)
                else:
                    self.start(self.current + 1)
            elif verb == "prev":
                self.start(self.current - 1)
            elif verb == "redo":
                if self.current < 0:
                    self.tell("[aptest] Nothing to redo. !next starts the first untested.")
                else:
                    self.start(self.current)
            elif verb == "go" and arg.isdigit():
                self.start(int(arg))
            elif verb == "info":
                self.info()
            elif verb == "status":
                self.status(where)
            elif verb == "list":
                self.list(arg)
            elif verb == "clear":
                self.clear(arg)
            elif verb in ("connect", "disconnect"):
                self.connected = verb == "connect"
                self.publish()
                self.tell(f"[aptest] The client now reads as {verb}ed.")
            elif verb in ("item", "trap") and arg:
                # The game ignores a name it does not know, so check it here
                # and say what would have worked. Chat is not careful about case.
                known = FILLER if verb == "item" else TRAPS
                name = next((n for n in known if n.lower() == arg.lower()), None)
                if name is None:
                    self.tell(f"[aptest] No {verb} '{arg}'. Try: {', '.join(known)}.")
                    return
                arg = name
                self.bridge.queue_event(verb.upper(), arg)
                self.publish()
                self.tell(f"[aptest] {verb} sent: {arg}")
            elif verb == "deathlink":
                self.bridge.queue_event("DEATHLINK", "APTest~a test DeathLink")
                self.publish()
                self.tell("[aptest] DeathLink sent.")
            elif verb in ("give", "take") and arg.lower() == DATA.AIR_ACCELERATE_ITEM.lower():
                self.air_received = max(0, self.air_received + (1 if verb == "give" else -1))
                self.publish()
                self.tell(f"[aptest] {verb}: {DATA.AIR_ACCELERATE_ITEM} "
                          f"({self.air_received}, sv_airaccelerate {self.air_accelerate()})")
            elif verb in ("give", "take") and arg:
                # Chat is not careful about case; the snapshot is.
                arg = next((n for n in self.base_items() if n.lower() == arg.lower()), arg)
                (self.items.add if verb == "give" else self.items.discard)(arg)
                self.given.append(arg if verb == "give" else f"-{arg}")
                self.publish()
                self.tell(f"[aptest] {verb}: {arg}")
            else:
                self.tell("[aptest] !pass !fail !note !next !prev !redo !go <n> !info "
                          "!status !list !clear !give !take !tp !item !trap !deathlink "
                          "!connect !disconnect")

    # Game to us.

    def judge(self, location_id: int) -> None:
        s = self.scenario()
        location = self.data.locations.get(location_id)
        name = location.name if location else f"id {location_id}"
        if location is not None and location.kind == "map_reached":
            return  # every arrival sends one; noise here
        if location_id in self.probe_ids():
            probe = next(r for i, r in s.probes if i == location_id)
            self.tell(f"[aptest] Left-out NPC's death would have counted: "
                      f"{probe.split('|')[5]}")
            self.seen.add(location_id)
            return
        if s is not None and location_id in s.expect:
            if location_id not in self.seen:
                self.tell(f"[aptest] Expected check arrived: {name}. !pass if reachable.")
        else:
            self.tell(f"[aptest] Other check: {name}")
        first = location_id not in self.seen
        self.seen.add(location_id)
        if s is not None and first and location_id in s.trace:
            self.trace_next()

    def judge_complete(self, kind: str, key: str) -> None:
        s = self.scenario()
        if s is not None and key in s.expect_complete:
            self.tell(f"[aptest] Expected {kind} arrived: {key}.")
        else:
            self.tell(f"[aptest] Unexpected {kind}: {key}. Was it meant to be sent?")

    def poll(self) -> None:
        while self.running:
            try:
                events = self.bridge.read_events()
            except OSError:
                events = []
            with self.lock:
                for event in events:
                    if event.kind == "CHECK":
                        self.judge(int(event.arg))
                    elif event.kind == "ACK":
                        self.bridge.acknowledge(int(event.arg))
                    elif event.kind in ("COMPLETE", "GOAL"):
                        self.played.add(event.arg)
                        self.judge_complete(event.kind, event.arg)
                    elif event.kind in ("DEATH", "CHAT"):
                        self.tell(f"[aptest] {event.kind}: " + " | ".join(event.args))
                    elif event.kind == "HELLO":
                        self.publish(force=True)
                    elif event.kind == "APTEST" and event.args:
                        verb = event.args[0]
                        arg = event.args[1] if len(event.args) > 1 else ""
                        where = event.args[2] if len(event.args) > 2 else ""
                        print(f"(from game) {verb} {arg}".rstrip()
                              + (f" @{where}" if where else ""))
                        self.command(verb, arg.strip(), where.strip())
                self.publish()
            time.sleep(0.2)


# Where Steam puts Half-Life on the development machine.
LINUX_GAME_ROOT = Path("/games/SteamLibrary/steamapps/common/Half-Life")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game-root", type=Path,
                        default=os.environ.get("HL_ROOT") or (
                            LINUX_GAME_ROOT if sys.platform.startswith("linux") else None),
                        help="the Half-Life install (or set HL_ROOT; on Linux, "
                             f"defaults to {LINUX_GAME_ROOT})")
    parser.add_argument("--test-dll", type=Path, default=TEST_DLL,
                        help="the test build of hl.dll to swap in (default: %(default)s)")
    parser.add_argument("--unproven", action="store_true",
                        help="only the weapon sources the maps cannot prove reachable")
    parser.add_argument("--find", action="store_true",
                        help="only the !find scenarios")
    parser.add_argument("--trace", action="store_true",
                        help="only the !trace scenarios, in each game")
    parser.add_argument("--parity", action="store_true",
                        help="only the Sven parity scenarios")
    parser.add_argument("--0.4.0", "--completion", dest="v0_4_0",
                        action="store_true",
                        help="only the 0.4.0 scenarios: mission completion and the "
                             "Butterfingers toss (--completion is the old name)")
    parser.add_argument("--0.4.0-2", dest="v0_4_0_2", action="store_true",
                        help="only the 0.4.0-2 scenarios: the charger use fix, "
                             "the pickup checks and the NPC checks")
    parser.add_argument("--npc_witness", action="store_true",
                        help="only the per-map scenarios witnessing every "
                             "scientist and barney death")
    parser.add_argument("--npc_excluded_check", action="store_true",
                        help="only the NPCs left out of Scientistsanity and "
                             "Barneysanity: pass keeps them out, fail puts them back")
    parser.add_argument("--pctest", action="store_true",
                        help="only the precache scenarios: the maps nearest the "
                             "engine's limits, holding every item")
    parser.add_argument("--sweep", action="store_true",
                        help="the pre-release precache check: load every map holding "
                             "every item, unattended, and report each map's slots")
    parser.add_argument("--displacer", action="store_true",
                        help="only the displacer scenarios: the Healsanity and "
                             "Ammosanity checks in each map's displacer Xen room")
    parser.add_argument("--freeplay", action="store_true",
                        help="one open scenario: every mission open and every "
                             "item held, from the hub")
    parser.add_argument("--btest", action="store_true",
                        help="only the scenarios for bugs under investigation")
    parser.add_argument("--from", dest="start_at", type=int, metavar="N",
                        help="with --sweep: sweep again from scenario N (the number "
                             "in aptest_results.txt), results or not")
    parser.add_argument("--transition", action="store_true",
                        help="the transition rando scenarios awaiting a human check")
    parser.add_argument("--maplogic", action="store_true",
                        help="map logic discovery for the transition rando, every "
                             "chapter in rollout order, or those --chapters names")
    parser.add_argument("--transitionfeel", action="store_true",
                        help="the seamless transition transform, with set pairs")
    parser.add_argument("--chapters", type=lambda v: [c for c in v.split(",") if c],
                        default=[], metavar="LIST",
                        help="with --maplogic: only these chapters, by number (N or A:B, Black Mesa Inbound 0), key or name, "
                             "comma separated (still in rollout order)")
    parser.add_argument("--seed-file", type=Path, metavar="SLOT_DATA",
                        help="play one generated seed's slot data (tools/seed_run.py)")
    parser.add_argument("--group", choices=GROUPS + tuple(FORMER_GROUPS),
                        help="the group to run, by name; the same as its own flag")
    parser.add_argument("--clear", action="store_true",
                        help="drop the chosen group's results and exit; nothing is "
                             "launched or swapped")
    args = parser.parse_args(argv)
    if args.game_root is None:
        parser.error("--game-root is required")
    flags = {"find": "find", "trace": "trace", "parity": "parity", "0.4.0": "v0_4_0",
             "0.4.0-2": "v0_4_0_2",
             "npc_witness": "npc_witness", "npc_excluded_check": "npc_excluded_check",
             "pctest": "pctest", "sweep": "sweep", "displacer": "displacer",
             "freeplay": "freeplay", "btest": "btest", "transition": "transition",
             "maplogic": "maplogic", "transitionfeel": "transitionfeel"}
    chosen = [g for g, dest in flags.items() if getattr(args, dest)]
    if args.seed_file is not None:
        chosen.append("seed")
    if args.group is not None:
        named = FORMER_GROUPS.get(args.group, args.group)
        if named not in chosen:
            chosen.append(named)
    if len(chosen) > 1:
        parser.error("pick one group: --group <name>, or one of --find, --trace, "
                     "--parity, --0.4.0, --0.4.0-2, --npc_witness, "
                     "--npc_excluded_check, --pctest, --sweep, --displacer, "
                     "--freeplay, --btest, --transition, --maplogic, "
                     "--transitionfeel, --seed-file")
    args.group = chosen[0] if chosen else "sources"
    if args.start_at is not None and args.group != "sweep":
        parser.error("--from only goes with --sweep")
    if args.chapters and args.group != "maplogic":
        parser.error("--chapters only goes with --maplogic")
    if args.group == "seed" and args.seed_file is None:
        parser.error("the seed group needs --seed-file")

    bridge_module = load_bridge()
    store = bridge_module.find_store_dir(args.game_root)
    if not (store / "checkdata.txt").is_file():
        parser.error(f"{store / 'checkdata.txt'} not found; install the mod first")

    if args.clear:
        data = read_checkdata(store / "checkdata.txt")
        scenarios = select_scenarios(args.group, data, store, args.game_root,
                                     chapters=args.chapters, seed_file=args.seed_file)
        count = clear_results(store / "aptest_results.txt", args.group,
                              {s.title for s in scenarios})
        print(f"Cleared {count} '{args.group}' result(s); "
              "kept in aptest_results_cleared.txt.")
        return 0

    swap = DllSwap(store.parent / "dlls" / "hl.dll", args.test_dll)
    problem = swap.check()
    if problem:
        parser.error(problem)
    newer = swap.stale()
    if newer:
        print(f"Warning: {len(newer)} game source file(s) are newer than the test dll, "
              f"e.g. {newer[0].relative_to(REPO)}. Rebuild with "
              "cmake --build build/game-test.")

    # A closed terminal or a kill still puts the real dll back.
    def stop(signum, frame):
        raise KeyboardInterrupt
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)

    # Two harnesses on one store both append to `aptest_say.txt` and both answer
    # every event, which reads in game as each line twice, interleaved.
    lock = store / "aptest.lock"
    other = running_harness(lock)
    if other is not None:
        parser.error(f"another harness is already running (pid {other}); stop it first")
    lock.write_text(str(os.getpid()), encoding="utf-8")

    swap.swap_in()
    try:
        return run(args, store, bridge_module)
    except KeyboardInterrupt:
        # ^C while the scenarios are still being worked out.
        print("Stopped.")
        return 1
    finally:
        swap.restore()
        lock.unlink(missing_ok=True)


def running_harness(lock: Path) -> int | None:
    """The pid of a live harness holding `lock`, or None. A lock left by one
    that was killed is stale and ignored."""
    try:
        pid = int(lock.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    if pid == os.getpid():
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except (PermissionError, OSError):
        pass  # alive but not ours, or a platform that cannot tell; assume alive
    return pid


def run(args: argparse.Namespace, store: Path, bridge_module) -> int:
    print("Launch Half-Life now (or restart it if it is running) so it loads the "
          "test dll.")
    data = read_checkdata(store / "checkdata.txt")
    harness = Harness(store, bridge_module, args.group,
                      select_scenarios(args.group, data, store, args.game_root,
                                       args.unproven, args.chapters, args.seed_file))
    harness.publish(force=True)
    if args.group == "sweep":
        threading.Thread(target=harness.poll, daemon=True).start()
        try:
            return run_sweep(harness, store, args.start_at)
        except KeyboardInterrupt:
            return 1
        finally:
            harness.running = False
            harness.go_path.unlink(missing_ok=True)
            harness.probes_path.unlink(missing_ok=True)
    print(f"{len(harness.scenarios)} scenarios from {store / 'checkdata.txt'}.")
    print("Drive it from the game: !next to begin, !pass / !fail <note> / !note <text>.")
    harness.status()
    threading.Thread(target=harness.poll, daemon=True).start()

    # The same verbs here, for whoever is at the terminal anyway.
    while True:
        try:
            line = input().strip()
        except KeyboardInterrupt:
            break
        except EOFError:
            # No terminal to read: run on, driven from the game, until ^C.
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                break
        verb, _, arg = line.partition(" ")
        if verb in ("quit", "exit"):
            break
        if verb:
            harness.command(verb, arg.strip())
    harness.running = False
    # A game started later must not load a scenario nobody is running.
    harness.go_path.unlink(missing_ok=True)
    harness.probes_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
