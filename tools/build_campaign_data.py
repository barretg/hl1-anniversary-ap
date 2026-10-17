"""Generate `apworld/half_life/data/campaign.json` from the shipped BSPs.

The Half-Life campaign maps are the source of truth for what a location can be:
we only ever create a check for something that provably exists in the map file.
The generated JSON is committed, so neither the apworld nor the client needs the
game installed -- only this tool does.

Every registered campaign is built from one Half-Life install, since retail
puts each game's directory (`valve`, `gearbox`, `bshift`) side by side under it.

Usage:
    python tools/build_campaign_data.py --game-root "<...>/Half-Life"
    python tools/build_campaign_data.py --maps "<...>/Half-Life/valve/maps"
        (the older form: Half-Life only, and only while it is the only campaign)
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import re
from collections.abc import Iterable
from pathlib import Path

from bsp_entities import (
    CONTENTS_EMPTY,
    CONTENTS_SOLID,
    HULL_CROUCHING,
    ClipHull,
    PointHull,
    brush_model_bounds,
    brush_model_centres,
    load_map,
    origin_of,
)
from campaigns import (
    CAMPAIGNS,
    CAMPAIGNS_BY_KEY,
    KNOWN_CAMPAIGNS,
    KNOWN_CAMPAIGNS_BY_KEY,
    MELEE_ITEMS,
    CHARGER_CLASSNAMES,
    CHARGER_POSITION_GRID,
    HEALING_POOL_CLASSNAMES,
    CLASSNAME_TO_ITEM,
    AMMO_PICKUP_CLASSNAMES,
    BARNEY_CLASSNAMES,
    SCIENTIST_CLASSNAMES,
    SOLDIER_CLASSNAMES,
    CRATE_CLASSNAMES,
    CRATE_SPAWN_OBJECTS,
    ENABLED_LOCATION_TYPES,
    HEAL_PICKUP_CLASSNAMES,
    HUB_ENTRANCE_CLASSNAMES,
    HUB_MAP,
    IGNORED_MONSTERS,
    hub_button_index,
    ITEM_ID_BASE,
    KILL_MILESTONE_FRACTIONS,
    LOCATION_ID_BASE,
    MIN_LOCATIONS_PER_MAP,
    NOTABLE_MONSTERS,
    Campaign,
    dropped_weapon,
    requirement_groups,
    weapon_items,
)
from campaigns.half_life import STARTING_WEAPONS
from transitions_data import build_transitions

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "apworld" / "half_life" / "data" / "campaign.json"

# Append-only registry of every id ever handed out.
#
# Ids used to be positional, which meant changing which location types are
# generated silently reassigned all of them: an existing seed would resolve a
# check to whatever location now happened to sit at that index. Keys here are
# derived from what a location *is*, not where it lands in the list, and an id is
# never reused for something else.
IDS_PATH = REPO_ROOT / "apworld" / "half_life" / "data" / "ids.json"

# The authored lobby map, read from where it ships rather than from a second
# copy: it is committed inside the world package because a zipped `.apworld` has
# to carry it, and one 540 KB binary in the tree is enough.
LOBBY_PATH = (
    REPO_ROOT / "apworld" / "half_life" / "mod" / "files" / "maps" / f"{HUB_MAP}.bsp"
)

SUPPLY_CLASSNAMES = {
    "item_battery": "Battery",
    "item_healthkit": "Health Kit",
}

# `world_items` is Quake-era leftover that the SDK turns into a real pickup at
# spawn time: `CWorldItem::Spawn` creates the entity named by its `type`, copies
# its `target`, `targetname` and `spawnflags` across, and removes itself. The BSP
# therefore says `world_items` where the running game has an `item_suit`.
#
# This matters far more than its two uses suggest. There is no `item_suit` entity
# anywhere in the campaign, so a scan that took the BSP at its word concluded the
# HEV suit was granted by some means it could not see, and Anomalous Materials
# ended up with no suit check at all. It is a `world_items` of type 45, in
# `c1a0d`, and it targets the `hevmaster1` multisource that opens the airlock.
#
# Numbers are the SDK's, from `dlls/items.cpp`.
WORLD_ITEM_TYPES = {
    "42": "item_antidote",
    "43": "item_security",
    "44": "item_battery",
    "45": "item_suit",
}


def resolve_world_item(entity: dict[str, str]) -> dict[str, str]:
    """Rewrite a `world_items` into the entity it becomes at spawn.

    Applied to every entity as it is read, so nothing downstream has to know this
    indirection exists: the generator sees what the running game will see, which
    is also what the game side matches pickups against by classname.
    """
    if entity.get("classname") != "world_items":
        return entity
    real = WORLD_ITEM_TYPES.get(entity.get("type", "").strip())
    if real is None:
        return entity
    return {**entity, "classname": real}


def part_label(chapter_maps: list[str], map_name: str) -> str:
    """`Part 3` for multi-map chapters, empty for single-map ones."""
    if len(chapter_maps) == 1:
        return ""
    return f"Part {chapter_maps.index(map_name) + 1}"


def spawn_point(ents: list[dict[str, str]]) -> tuple[float, float, float] | None:
    """Where players arrive, for numbering things in the order they meet them."""
    for classname in ("info_player_start", "info_player_deathmatch"):
        for entity in ents:
            if entity.get("classname", "") == classname and entity.get("origin"):
                return entity_origin(entity["origin"])
    return None


# How much dearer a unit of height is than a unit of floor, for judging how far
# away something really is. The same weighting `ap_find` uses in game: 800 units
# across a floor is a walk, 800 units up is a hunt for the stairs.
VERTICAL_PENALTY = 3.0


def walk_score(
    origin: tuple[float, float, float], target: tuple[float, float, float]
) -> float:
    dx = target[0] - origin[0]
    dy = target[1] - origin[1]
    dz = target[2] - origin[2]
    return math.hypot(dx, dy) + VERTICAL_PENALTY * abs(dz)


def entity_origin(raw: str) -> tuple[float, float, float]:
    parts = raw.split()
    if len(parts) != 3:
        return (0.0, 0.0, 0.0)
    try:
        return (float(parts[0]), float(parts[1]), float(parts[2]))
    except ValueError:
        return (0.0, 0.0, 0.0)


def charger_key_position(
    position: tuple[float, float, float]
) -> tuple[int, int, int]:
    """A charger's position as its identity: snapped to a coarse grid.

    Identity is position rather than brush model index because the anniversary
    update recompiled single-player maps and a recompile can renumber brush
    models, which would silently repoint every charger id in that map. The grid
    absorbs the difference between the float the compiler wrote and the float the
    running game computes from the entity's absolute bounding box, while staying
    far finer than the distance between two real chargers.
    """
    grid = CHARGER_POSITION_GRID
    return tuple(int(round(value / grid)) * grid for value in position)


def format_position(position: tuple[int, int, int] | tuple[float, float, float]) -> str:
    return " ".join(str(int(round(value))) for value in position)


def brush_model_index(entity: dict[str, str]) -> int:
    """Numeric part of a brush entity's `*N` model, for a deterministic order."""
    model = entity.get("model", "")
    return int(model[1:]) if model[1:].isdigit() else -1


def charger_position(
    entity: dict[str, str], centres: dict[str, tuple[float, float, float]]
) -> tuple[float, float, float] | None:
    """Where a charger actually is: its brush centre plus the entity's `origin`.

    A brush entity has no origin of its own unless the mapper gave it one, so the
    centre of the model the compiler emitted is the position, and the `origin`
    key -- where present -- is the offset the engine will apply on top of it.
    """
    centre = centres.get(entity.get("model", ""))
    if centre is None:
        return None
    offset = entity_origin(entity.get("origin", ""))
    return tuple(centre[i] + offset[i] for i in range(3))


def charger_unit(entity: dict[str, str]) -> tuple[str, str] | None:
    """`(classname, display name)` if this entity is a chargersanity unit.

    The wall units are themselves; a healing pool is a `trigger_hurt` that heals,
    which is one with negative damage. The sign is the whole test, and it has to
    be made here rather than by classname because every hazard in the campaign is
    the same entity.
    """
    classname = entity.get("classname", "")
    if classname in CHARGER_CLASSNAMES:
        return classname, CHARGER_CLASSNAMES[classname]
    if classname in HEALING_POOL_CLASSNAMES:
        try:
            damage = float(entity.get("dmg", "0"))
        except ValueError:
            return None
        if damage < 0:
            return classname, HEALING_POOL_CLASSNAMES[classname]
    return None


# Healsanity's and Ammosanity's trigger types, `{type: placed classnames}`.
PICKUP_TRIGGERS: dict[str, dict[str, str]] = {
    "heal_pickup": HEAL_PICKUP_CLASSNAMES,
    "ammo_pickup": AMMO_PICKUP_CLASSNAMES,
}

# How far apart two crates of one classname must be. The game matches a crate by
# the nearest within half of this, so two closer than it could swap ids.
CRATE_MIN_SEPARATION = 16.0


def point_at(raw: str) -> tuple[int, int, int]:
    """A point entity's `origin` keyvalue, rounded half up to the unit.

    Half up rather than Python's half-to-even, because the game rounds the same
    value with `floor(v + 0.5)` and the two have to agree on every origin.
    """
    return tuple(math.floor(value + 0.5) for value in entity_origin(raw))


def pickup_arg(trigger: dict) -> str:
    """`<classname>@<x y z>[#n]`: the key part, and the game's `<arg>`."""
    ordinal = trigger.get("ordinal", 1)
    return (f"{trigger['classname']}@{trigger['at']}"
            + (f"#{ordinal}" if ordinal > 1 else ""))


def crate_drop(entity: dict[str, str]) -> str | None:
    """The pickup classname a crate drops when broken, or None.

    None for a crate that drops a weapon or nothing, for unbreakable glass,
    and for a pushable that is not breakable.
    """
    classname = entity.get("classname", "")
    if classname not in CRATE_CLASSNAMES:
        return None
    try:
        drop = CRATE_SPAWN_OBJECTS.get(int(entity.get("spawnobject", "0") or 0))
        flags = int(entity.get("spawnflags", "0") or 0)
        material = int(entity.get("material", "0") or 0)
    except ValueError:
        return None
    if drop is None or material == 7:  # matUnbreakableGlass
        return None
    if classname == "func_pushable" and not flags & 128:  # SF_PUSH_BREAKABLE
        return None
    return drop


def breaks_by_trigger_only(entity: dict[str, str], ents: list[dict[str, str]]) -> bool:
    """A crate with `SF_BREAK_TRIGGER_ONLY` that nothing in the map triggers.

    Only `func_breakable` has the flag; a pushable's bit 1 is something else.
    Something that names it as a `target`, or a `multi_manager` keyed on it,
    counts as triggering it.
    """
    if entity.get("classname") != "func_breakable":
        return False
    try:
        if not int(entity.get("spawnflags", "0") or 0) & 1:
            return False
    except ValueError:
        return False
    name = entity.get("targetname", "")
    if not name:
        return True
    return not any(
        e.get("target") == name
        or (e.get("classname") == "multi_manager" and name in e)
        for e in ents
    )


def map_pickups(
    kind: str, ents: list[dict[str, str]], centres: dict[str, tuple[float, float, float]]
) -> list[dict]:
    """Every pickup of this trigger type in a map, before any exclusion.

    Each is `{"classname", "display", "at", "ordinal", "source", "position",
    "drops"}`: `at` is the key position, `position` where it really is, and
    `drops` the classname a crate gives. Ordinals count every entity with the
    same classname and `at` in lump order, as the game does while spawning.
    """
    table = PICKUP_TRIGGERS[kind]
    found: list[dict] = []
    seen: collections.Counter = collections.Counter()
    for entity in ents:
        classname = entity.get("classname", "")
        if classname in table and entity.get("origin"):
            at = point_at(entity["origin"])
            seen[(classname, at)] += 1
            found.append({
                "classname": classname, "display": table[classname], "at": at,
                "ordinal": seen[(classname, at)], "source": "placed",
                "position": entity_origin(entity["origin"]),
            })
            continue
        drop = crate_drop(entity)
        if drop is None or drop not in table or breaks_by_trigger_only(entity, ents):
            continue
        position = charger_position(entity, centres)
        if position is None:
            raise SystemExit(f"{classname} dropping {drop} with no brush model")
        found.append({
            "classname": classname, "display": f"Crate {table[drop]}",
            "at": charger_key_position(position), "ordinal": 1, "source": "crate",
            "position": position, "drops": drop,
        })

    crates = [p for p in found if p["source"] == "crate"]
    for i, a in enumerate(crates):
        for b in crates[i + 1:]:
            if (a["classname"] == b["classname"]
                    and math.dist(a["position"], b["position"]) < CRATE_MIN_SEPARATION):
                raise SystemExit(f"two {a['classname']} crates within "
                                 f"{CRATE_MIN_SEPARATION:g} units at "
                                 f"{format_position(a['position'])}")
    return found


# Scientistsanity's and Barneysanity's trigger types, `{type: classnames}`.
NPC_TRIGGERS: dict[str, dict[str, str]] = {
    "scientist": SCIENTIST_CLASSNAMES,
    "barney": BARNEY_CLASSNAMES,
    "soldier": SOLDIER_CLASSNAMES,
}

# `CBaseMonster::m_iTriggerCondition` values that fire a monster's
# `TriggerTarget` on being hurt or killed: AITRIGGER_TAKEDAMAGE, HALFHEALTH,
# DEATH. Any of them leading to a reload means its death fails the mission.
NPC_HARM_CONDITIONS = {"2", "3", "4"}
# What ends a run when fired.
FAILURE_CLASSNAMES = {"player_loadsaved", "game_end"}
# Keyvalues every entity can have, which a multi_manager's targets are not.
MULTI_MANAGER_KEYS = {"classname", "targetname", "origin", "spawnflags", "wait",
                      "angles", "angle", "master"}
# How many hops of relays and managers a harm trigger is followed through.
FAILURE_CHAIN_DEPTH = 8


def fired_by(entity: dict[str, str]) -> list[str]:
    """The targetnames an entity fires when it is used."""
    names = [entity[k] for k in ("target", "TriggerTarget", "m_iszEntity")
             if entity.get(k)]
    if entity.get("classname") == "multi_manager":
        names += [k.split("#")[0] for k in entity if k not in MULTI_MANAGER_KEYS]
    return names


def leads_to_failure(start: str, by_name: dict[str, list[dict[str, str]]]) -> bool:
    """Whether firing `start` reaches a reload or game end within the depth."""
    seen = {start}
    frontier = [start]
    for _ in range(FAILURE_CHAIN_DEPTH):
        following: list[str] = []
        for name in frontier:
            for entity in by_name.get(name, ()):
                if entity.get("classname") in FAILURE_CLASSNAMES:
                    return True
                for nxt in fired_by(entity):
                    if nxt not in seen:
                        seen.add(nxt)
                        following.append(nxt)
        frontier = following
    return False


# Targetnames that only say what the NPC is ("scientist1", "barney"), which
# would read like a number of our own: numbered like an unnamed one.
GENERIC_NPC_NAME = re.compile(r"(scientist|barney)_?\d*", re.IGNORECASE)


def npc_name(npc: dict) -> str:
    """An NPC's check name: its targetname as words ("fighting_barney" ->
    "Fighting Barney"), or its kind ("Scientist") when it has none or only a
    generic one."""
    words = [w for w in re.split(r"[_\s]+", npc["targetname"]) if w]
    if not words or GENERIC_NPC_NAME.fullmatch(npc["targetname"]):
        return npc["display"]
    return " ".join(w[:1].upper() + w[1:] for w in words)


# The display name of a listed `monster_generic` stand-in, by kind.
GENERIC_NPC_DISPLAY = {"scientist": "Scientist", "barney": "Security Guard",
                       "soldier": "Soldier"}


def map_npcs(kind: str, ents: list[dict[str, str]],
             generics: frozenset[tuple[int, int, int]] = frozenset()) -> list[dict]:
    """Every scientist or barney placed in a map, with why it is out, if it is.

    Each is `{"classname", "display", "at", "ordinal", "position",
    "targetname", "out"}`. `out` is "" for a fair check, "fails" when hurting
    or killing it reloads the game, "removed" when the map can delete it with
    a `killtarget`. Ordinals count like pickups'.
    """
    table = NPC_TRIGGERS[kind]
    by_name: dict[str, list[dict[str, str]]] = {}
    for entity in ents:
        if entity.get("targetname"):
            by_name.setdefault(entity["targetname"], []).append(entity)
    killed = {e["killtarget"] for e in ents if e.get("killtarget")}
    found: list[dict] = []
    seen: collections.Counter = collections.Counter()
    for entity in ents:
        classname = entity.get("classname", "")
        if not entity.get("origin"):
            continue
        if classname == "monster_generic":
            # Counted for ordinals whether listed or not, as the game counts them.
            at = point_at(entity["origin"])
            seen[(classname, at)] += 1
            if at not in generics:
                continue
            display = GENERIC_NPC_DISPLAY[kind]
        elif classname in table:
            at = point_at(entity["origin"])
            seen[(classname, at)] += 1
            display = table[classname]
        else:
            continue
        name = entity.get("targetname", "")
        out = ""
        condition = entity.get("TriggerCondition", "")
        if (condition in NPC_HARM_CONDITIONS
                and entity.get("TriggerTarget")
                and leads_to_failure(entity["TriggerTarget"], by_name)):
            out = "fails"
        elif name and name in killed:
            out = "removed"
        found.append({
            "classname": classname, "display": display, "at": at,
            "ordinal": seen[(classname, at)], "position": entity_origin(entity["origin"]),
            "targetname": name, "out": out,
            # Failing on the first hurt: the hurt is the death worth sending.
            "harm": out == "fails" and condition == "2",
        })
    return found


# Eye height above a train's centre, and how far along its route between
# samples. The centre is a rough floor; the test only proposes candidates.
TRAIN_EYE_RISE = 40.0
TRAIN_SAMPLE_STEP = 64.0
# Where on an NPC a line may land: feet, chest, head above its origin.
NPC_AIM_RISES = (8.0, 36.0, 64.0)


def train_route(ents: list[dict[str, str]], train_name: str,
                centres: dict[str, tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """Eye positions along the route a map's player train follows.

    A `func_tracktrain` puts its origin on each `path_track` in turn, raised
    by its `height`; the player stands in the car, about its brush centre.
    """
    train = next((e for e in ents if e.get("targetname") == train_name
                  and e.get("classname") == "func_tracktrain"), None)
    if train is None:
        raise SystemExit(f"no func_tracktrain named {train_name}")
    # An origin-brush model is compiled relative to its origin, so its centre
    # is already the offset from the path to the middle of the car.
    offset = centres.get(train.get("model", ""), (0.0, 0.0, 0.0))
    by_name = {e["targetname"]: e for e in ents
               if e.get("classname") in ("path_track", "path_corner") and e.get("targetname")}
    # The whole track the train can run on: every path linked to its first,
    # either way round, since a map's arrival track can end at the start node
    # or branch off it through `altpath`.
    links: dict[str, set[str]] = {n: set() for n in by_name}
    for name, path in by_name.items():
        for key in ("target", "altpath"):
            other = path.get(key, "")
            if other in by_name:
                links[name].add(other)
                links[other].add(name)
    start = train.get("target", "")
    component, frontier = {start}, [start]
    while frontier:
        name = frontier.pop()
        for other in links.get(name, ()):
            if other not in component:
                component.add(other)
                frontier.append(other)
    segments = [(entity_origin(by_name[n]["origin"]),
                 entity_origin(by_name[o]["origin"]))
                for n in component if n in by_name
                for o in (by_name[n].get("target", ""), by_name[n].get("altpath", ""))
                if o in component]
    if not segments and start in by_name:
        point = entity_origin(by_name[start]["origin"])
        segments = [(point, point)]
    try:
        height = float(train.get("height", "0") or 0)
    except ValueError:
        height = 0.0
    route: list[tuple[float, float, float]] = []
    for a, b in segments:
        steps = max(1, int(math.dist(a, b) / TRAIN_SAMPLE_STEP))
        for i in range(steps + 1):
            t = i / steps
            p = tuple(x + (y - x) * t for x, y in zip(a, b))
            route.append((p[0] + offset[0], p[1] + offset[1],
                          p[2] + offset[2] + height + TRAIN_EYE_RISE))
    return route


def seen_from_route(hull: PointHull, route: list[tuple[float, float, float]],
                    position: tuple[float, float, float]) -> bool:
    for rise in NPC_AIM_RISES:
        target = (position[0], position[1], position[2] + rise)
        if any(hull.clear_line(eye, target) for eye in route):
            return True
    return False


def weapon_display(classname: str) -> str:
    """Human name for a pickup classname, falling back to a tidied classname."""
    item = CLASSNAME_TO_ITEM.get(classname)
    if item:
        return item
    tidy = classname.replace("weapon_", "").replace("item_", "").replace("_", " ")
    return tidy.title()


class IdRegistry:
    """Append-only map of stable key -> id, persisted across regenerations."""

    def __init__(self, path: Path) -> None:
        self.path = path
        if path.exists():
            self.data: dict[str, dict[str, int]] = json.loads(
                path.read_text(encoding="utf-8")
            )
        else:
            self.data = {}
        self.data.setdefault("locations", {})
        self.data.setdefault("items", {})
        # `{transition id: "<to>|<landmark>|<x y z>"}`, so a BSP update that
        # renumbers a map's changelevels fails the build instead of quietly
        # changing what a seed's transition ids mean.
        self.data.setdefault("transitions", {})

    def pin_transitions(self, transitions: list[dict]) -> None:
        table = self.data["transitions"]
        for record in transitions:
            signature = "{}|{}|{}".format(record["to"], record["landmark"],
                                          " ".join(str(v) for v in record["at"]))
            known = table.setdefault(record["id"], signature)
            if known != signature:
                raise SystemExit(f"transition {record['id']} was {known}, now "
                                 f"{signature}: the map's changelevels moved")

    def get(self, kind: str, key: str, base: int) -> int:
        table = self.data[kind]
        if key not in table:
            # Next free id, never one that has been retired: an id must not come
            # to mean a different location than it did in an existing seed.
            table[key] = base + len(table)
        return table[key]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=1, sort_keys=True) + "\n",
                             encoding="utf-8")

    def fingerprint(self, live: Iterable[str] = ()) -> str:
        """Short digest of the id map *and* of what this build actually ships.

        Written into both the apworld and the game's data file so a mismatched
        pair can be detected instead of quietly sending the wrong checks.

        The registry alone is not enough, because it is append-only: *removing* a
        location leaves it untouched, so the two halves would agree on the
        version while disagreeing on the location set. That is the worse
        direction of the mismatch, since an apworld holding a check the game will
        never send is a seed nobody can finish, and it is exactly what a pass
        over the `map_reached` set would produce.
        """
        payload = json.dumps(
            # Locations and items only: the transition table is pinned in the
            # same file, but adding it must not move every seed's version.
            {"registry": {k: self.data[k] for k in ("items", "locations")},
             "live": sorted(live)}, sort_keys=True
        ).encode("utf-8")
        return hashlib.sha1(payload).hexdigest()[:12]


def location_key(chapter_key: str, map_name: str, trigger: dict,
                 scope: str = "*") -> str:
    """Identity of a location, independent of its wording or list position."""
    kind = trigger["type"]
    if kind == "pickup":
        arg = ",".join(trigger["classnames"])
    elif kind == "kill":
        arg = trigger["classname"]
    elif kind == "kill_count":
        arg = str(trigger["count"])
    elif kind == "chapter_complete":
        arg = trigger["chapter"]
    elif kind == "charger":
        arg = f"{trigger['classname']}@{trigger['at']}"
    elif "fires" in trigger:
        # Before the NPC kinds: a death the map only stages is one of theirs.
        arg = trigger["fires"]
    elif kind in PICKUP_TRIGGERS or kind in NPC_TRIGGERS:
        arg = pickup_arg(trigger)
    elif kind == "weapon_pickup":
        # A campaign-wide location: its identity is the weapon, not where the
        # earliest copy happens to sit. Anchoring the key to the map would
        # renumber it if a nearer pickup were ever found. The scope is the
        # campaign: `*` for Half-Life, which had these before there was more
        # than one, the campaign key for every later one.
        return f"{scope}|*|{kind}|{','.join(sorted(trigger['classnames']))}"
    else:
        arg = ""
    return f"{chapter_key}|{map_name}|{kind}|{arg}"


class LocationBuilder:
    """Assigns stable ids and guarantees unique, readable location names."""

    def __init__(self, registry: IdRegistry) -> None:
        self.registry = registry
        self.locations: list[dict] = []
        self._used_names: set[str] = set()

    def add(self, chapter: dict, map_name: str, base_name: str, trigger: dict,
            requires: str | None = None, prefixed: bool = True,
            position: tuple[float, float, float] | None = None,
            scope: str = "*") -> dict:
        # Campaign-wide locations skip the mission prefix: the mission is only
        # where logic hangs them, not where the player will find the thing.
        name = self._unique(f"{chapter['name']}: {base_name}" if prefixed else base_name)
        key = location_key(chapter["key"], map_name, trigger, scope)
        location = {
            "id": self.registry.get("locations", key, LOCATION_ID_BASE),
            "name": name,
            "chapter": chapter["key"],
            "map": map_name,
            "trigger": trigger,
        }
        if requires:
            location["requires"] = requires
        # Where it is in the world, for `ap_find`. Whole units: the command is a
        # compass, and nobody needs a check located to the nearest thousandth.
        if position is not None:
            location["position"] = [int(round(value)) for value in position]
        self.locations.append(location)
        return location

    def _unique(self, name: str) -> str:
        if name not in self._used_names:
            self._used_names.add(name)
            return name
        for suffix in range(2, 100):
            candidate = f"{name} #{suffix}"
            if candidate not in self._used_names:
                self._used_names.add(candidate)
                return candidate
        raise RuntimeError(f"could not make {name!r} unique")


def changelevel_targets(entities: list[dict[str, str]]) -> set[str]:
    """Every map this one can hand the player to, from its `trigger_changelevel`s."""
    return {
        entity["map"]
        for entity in entities
        if entity.get("classname", "") == "trigger_changelevel" and entity.get("map")
    }


def has_forward_exit(
    chapter: dict, chapters: list[dict],
    entities: dict[str, list[dict[str, str]]],
) -> bool:
    """Can this mission be left by walking on into a later one?

    Every mission but the last can: that transition is the moment it is over, and
    the game intercepts it. The last one cannot, which is why it needs a
    different rule -- see `complete_on_arrival` below.

    "Later" matters. Half-Life's transitions are two-way, so a player can walk
    back through the door they came in and land in the previous mission. That is
    leaving the mission too, but it is not finishing it.
    """
    index_of = {
        map_name: c["index"] for c in chapters for map_name in c["maps"]
        if c["campaign"] == chapter["campaign"]
    }
    own = set(chapter["maps"])

    for map_name in chapter["maps"]:
        for target in changelevel_targets(entities[map_name]):
            if target in own:
                continue
            if index_of.get(target, -1) > chapter["index"]:
                return True
    return False


def earliest_map_with(
    chapters: list[dict], entities: dict[str, list[dict[str, str]]],
    classnames: list[str],
) -> tuple[dict, str] | None:
    """First `(chapter, map)` in campaign order that places one of these.

    The anchor every weapon check had before it had sources. Still what names
    the check's map, where that map is still a source, so `ap_find` and the
    tracker keep pointing where they did.
    """
    wanted = set(classnames)
    for chapter in chapters:
        for map_name in chapter["maps"]:
            if any(e.get("classname", "") in wanted for e in entities[map_name]):
                return chapter, map_name
    return None


# How a copy of a weapon gets into the player's hands, best first: lying in the
# map (or spawned there by a maker), dropped by a hostile, dropped by an ally.
COPY_KINDS = ("placed", "hostile", "ally")


def weapon_copy(entity: dict[str, str], wanted: set[str]) -> str | None:
    """Which of `COPY_KINDS` this entity is a copy of one of these weapons by.

    A `monstermaker` whose monster is the weapon spawns it outright: Opposing
    Force hands over the displacer that way, leaving no `weapon_displacer` in
    the map until it fires.
    """
    classname = entity.get("classname", "")
    if classname in wanted:
        return "placed"
    if classname == "monstermaker" and entity.get("monstertype", "") in wanted:
        return "placed"
    drop = dropped_weapon(entity)
    if drop is not None and drop[0] in wanted:
        return "ally" if drop[1] else "hostile"
    return None


def staged_arrivals(ents: list[dict[str, str]]) -> dict[str, str]:
    """Monster targetname -> where a script teleports it into play.

    Opposing Force keeps shock troopers in sealed boxes until a trigger fires a
    `scripted_sequence` with an instant move (`m_fMoveTo` 4) that puts them in
    the level, so their spawn origin is somewhere no player can go.
    """
    arrivals: dict[str, str] = {}
    for e in ents:
        if (e.get("classname") == "scripted_sequence" and e.get("m_fMoveTo") == "4"
                and e.get("m_iszEntity") and e.get("origin")):
            arrivals.setdefault(e["m_iszEntity"], e["origin"])
    return arrivals


def _gate_set(gates: dict[str, list[str]] | None) -> set[tuple[str, str]]:
    return {(mode, group) for mode, groups in (gates or {}).items() for group in groups}


def merge_gates(*records: dict[str, list[str]] | None) -> dict[str, list[str]]:
    """Every requirement of each gates record, in one."""
    merged: dict[str, list[str]] = {}
    for record in records:
        for mode, groups in (record or {}).items():
            have = merged.setdefault(mode, [])
            have.extend(g for g in groups if g not in have)
    return merged


def weapon_sources(
    campaign: Campaign, chapters: list[dict],
    entities: dict[str, list[dict[str, str]]], item_name: str,
    classnames: list[str],
) -> list[dict]:
    """Every mission's first copy of this weapon: each is a way to its check.

    Missions are played in any order, so the first copy in campaign order says
    nothing about which one a player meets first. A mission's maps are walked in
    order and its first copy taken; a copy that asks for more than a later one
    (a source gate, or an ally to kill) does not end the walk, so the later,
    cheaper one is a source too. A hand-placed anchor stands in for its own
    mission with no entity.

    Returned as `{"chapter", "map", "entity", "kind", "gates"}`, `entity` None
    for an anchor.
    """
    wanted = set(classnames)
    forced = campaign.weapon_anchors.get(item_name)
    skip = set(campaign.unreachable_copies.get(item_name, ()))
    found: list[dict] = []
    for chapter in chapters:
        if forced in chapter["maps"]:
            found.append({"chapter": chapter, "map": forced, "entity": None,
                          "kind": "placed", "gates": {}})
            continue
        mine: list[dict] = []
        for map_name in chapter["maps"]:
            if map_name in skip:
                continue
            arrivals = staged_arrivals(entities[map_name])
            copies = [(k, e) for e in entities[map_name]
                      if (k := weapon_copy(e, wanted)) is not None
                      and copy_key(map_name, e) not in skip]
            # A dropper teleported in from a staging box is met where it
            # arrives. Its key stays its spawn origin; short moves are only a
            # script lining it up and keep it where it stands.
            for i, (k, e) in enumerate(copies):
                at = arrivals.get(e.get("targetname", "")) if k != "placed" else None
                if at and math.dist(entity_origin(at), entity_origin(e.get("origin", ""))) > 256:
                    copies[i] = (k, {**e, "_arrival": at})
            copies = [(k, e) for k, e in copies if "_arrival" not in e
                      or copy_key(map_name, {"origin": e["_arrival"]}) not in skip]
            if not copies:
                continue
            kind, entity = min(copies, key=lambda c: COPY_KINDS.index(c[0]))
            gates = campaign.weapon_source_gates.get(map_name, {}).get(item_name, {})
            source = {"chapter": chapter, "map": map_name, "entity": entity,
                      "kind": kind, "gates": gates}
            # Redundant if an earlier copy in this mission needs no more.
            if any(_gate_set(s["gates"]) <= _gate_set(gates)
                   and (s["kind"] != "ally" or kind == "ally") for s in mine):
                continue
            mine.append(source)
            if not gates and kind != "ally":
                break
        found.extend(mine)
    if forced and not any(s["map"] == forced for s in found):
        raise SystemExit(
            f"{campaign.key}: {item_name} anchored to {forced}, "
            "which is in none of its chapters"
        )
    return found


def copy_key(map_name: str, entity: dict[str, str]) -> str:
    """One copy of a weapon, as `unreachable_copies` and `confirmed_copies`
    name it: `map@x y z`, its origin to the unit. A bare map name in those
    lists covers every copy on the map."""
    origin = entity_origin(entity.get("origin", ""))
    return f"{map_name}@" + " ".join(str(int(round(v))) for v in origin)


def source_record(source: dict, extra_gates: dict | None = None) -> dict:
    """One way to a weapon check, as the apworld and the game read it."""
    record: dict = {"chapter": source["chapter"]["key"], "map": source["map"]}
    if source["entity"] is not None:
        entity = source["entity"]
        origin = entity_origin(entity.get("_arrival") or entity.get("origin", ""))
        record["position"] = [int(round(v)) for v in origin]
    if source["kind"] != "placed":
        # Killing something is how this copy is had: `hostile` always counts,
        # `ally` only in a seed with `ally_weapon_drops` on.
        record["drop"] = source["kind"]
    gates = merge_gates(source["gates"], extra_gates)
    if gates:
        record["gates"] = gates
    return record


def build(
    maps_dirs: dict[str, Path], registry: IdRegistry, lobby_path: Path = LOBBY_PATH
) -> dict:
    """Campaign data for the campaigns keyed in `maps_dirs`, in registry order.

    `maps_dirs` maps a campaign key to the directory its BSPs are read from.
    """
    campaigns = [c for c in KNOWN_CAMPAIGNS if c.key in maps_dirs]
    by_key = {c.key: c for c in campaigns}

    # `index` is what `ap_warp <n>` takes in game. Global and in registry order,
    # so Half-Life's stay 0..17 whatever else is built alongside it.
    chapters: list[dict] = []
    bsp_paths: dict[str, Path] = {}
    for campaign in campaigns:
        for key, name, maps in campaign.chapters:
            chapters.append({"key": key, "name": name, "maps": maps,
                             "index": len(chapters), "campaign": campaign.key})
            for map_name in maps:
                bsp_paths[map_name] = maps_dirs[campaign.key] / f"{map_name}.bsp"

    entities: dict[str, list[dict[str, str]]] = {}
    # `*N` -> bounding box centre, per map. The only way to place a brush entity,
    # which is what every charger is.
    centres: dict[str, dict[str, tuple[float, float, float]]] = {}
    # `*N` -> the (mins, maxs) the compiler recorded, which is what says which
    # side of a changelevel something is on. See `sealed_seam_chargers`.
    bounds: dict[
        str, dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]]
    ] = {}
    for map_name, bsp in bsp_paths.items():
        if not bsp.exists():
            raise SystemExit(f"missing map: {bsp}")
        entities[map_name] = [resolve_world_item(e) for e in load_map(bsp)]
        centres[map_name] = brush_model_centres(bsp)
        bounds[map_name] = brush_model_bounds(bsp)

    builder = LocationBuilder(registry)

    sealed = sealed_seam_chargers(chapters, entities, centres, bounds)
    for map_name in sorted(sealed):
        for key in sorted(sealed[map_name]):
            print(f"  sealed behind a transition: {map_name} {key}")

    unusable = unusable_chargers(chapters, entities, bounds, bsp_paths)
    for map_name in sorted(unusable):
        for key in sorted(unusable[map_name]):
            print(f"  nowhere to stand and use it: {map_name} {key}")
        sealed.setdefault(map_name, set()).update(unusable[map_name])

    pocketed = pocketed_chargers(chapters, entities, bounds, bsp_paths)
    for map_name in sorted(pocketed):
        for key in sorted(pocketed[map_name]):
            print(f"  only reachable through a transition: {map_name} {key}")
        sealed.setdefault(map_name, set()).update(pocketed[map_name])

    isolated = isolated_healing_pools(chapters, entities, bounds, bsp_paths)
    location_gates = {m: g for c in campaigns for m, g in c.location_gates.items()}
    for map_name in sorted(isolated):
        for key in sorted(isolated[map_name]):
            # A flood fill cannot see the displacer's teleport, so a "sealed"
            # room on a map with somewhere to teleport to is suspect. The ones
            # confirmed in play carry a gate and are kept.
            if key in location_gates.get(map_name, {}):
                print(f"  healing volume reached by teleport: {map_name} {key}")
                continue
            if any(e.get("classname") == "info_displacer_xen_target"
                   for e in entities[map_name]):
                print(f"  WARNING: sealed healing volume on a displacer map, "
                      f"unconfirmed: {map_name} {key}")
            print(f"  healing volume in a sealed room: {map_name} {key}")
            sealed.setdefault(map_name, set()).add(key)

    enabled = ENABLED_LOCATION_TYPES
    gated_units: set[tuple[str, str]] = set()
    skipped_pickups: set[tuple[str, str, tuple[int, int, int]]] = set()

    # No automatic exclusion for pickups: playtesting found nearly every one
    # a sealed-room fill or a trigger_hurt test dropped reachable, through a
    # door, locker, vent or glass, or once a hazard is off. Curated only.

    for chapter in chapters:
        campaign = by_key[chapter["campaign"]]
        chapter_maps = chapter["maps"]
        for map_name in chapter_maps:
            ents = entities[map_name]
            label = part_label(chapter_maps, map_name)
            suffix = f" ({label})" if label else ""

            # Getting to a part of the campaign is the check. Every map counts,
            # including a mission's first, since entering it at all requires the
            # mission unlock.
            if "map_reached" in enabled:
                builder.add(
                    chapter,
                    map_name,
                    f"{label} Reached" if label else "Reached",
                    {"type": "map_reached", "map": map_name},
                )

            # Every health and HEV charger placed in the map is its own check,
            # identified by where it stands. See `charger_key_position`.
            if "charger" in enabled:
                spawn = spawn_point(ents)
                # Chargers no player will ever press: sealed on the far side of
                # a transition and duplicated in the map that side belongs to,
                # or with nowhere to stand within reach of them. Dropped before
                # the numbering, so the map's remaining chargers close the gap
                # rather than skipping a number; ids key on position, so nothing
                # else moves.
                sealed_here = sealed.get(map_name, set())

                # Grouped by classname first, so the numbering below runs per
                # kind of unit -- "Health Charger 2" is the second health
                # charger, not the second thing on the wall. Healing pools come
                # through the same path as the wall units: they are the same
                # location type, matched the same way, and differ only in that
                # touching one is what fires the check.
                units: dict[str, tuple[str, list]] = {}
                for entity in ents:
                    unit = charger_unit(entity)
                    if unit is None:
                        continue
                    classname, display = unit
                    # A wall unit this game does not let the player use, like
                    # Blue Shift's HEV-style ones.
                    if (classname in CHARGER_CLASSNAMES
                            and classname not in campaign.charger_classnames):
                        continue
                    if f"{classname}:{entity.get('model', '')}" in sealed_here:
                        continue
                    at = charger_position(entity, centres[map_name])
                    if at is not None and (
                        (classname, charger_key_position(at))
                        in campaign.unreachable.get(map_name, set())
                    ):
                        continue
                    if at is None:
                        # No brush model, so nothing in the running game can
                        # ever be matched to it. Silently skipping would hide
                        # a check that simply never fires.
                        raise SystemExit(
                            f"{map_name}: {classname} with no brush model"
                        )
                    units.setdefault(classname, (display, []))[1].append((entity, at))

                for classname in sorted(units):
                    display, found = units[classname]

                    # Numbered by how far they are from where players arrive,
                    # not by compile order, which means nothing in play: Office
                    # Complex's two nearest units came out 5 and 6 because that
                    # is when the compiler happened to emit them, which reads as
                    # a mistake.
                    #
                    # Only the display name depends on this. Ids key on the
                    # position, so renumbering moves nothing.
                    def charger_score(item: tuple[dict[str, str], tuple]) -> tuple:
                        entity, at = item
                        if spawn is None:
                            return (float(brush_model_index(entity)), at)
                        return (walk_score(spawn, at), at)

                    chargers = sorted(found, key=charger_score)
                    keys: set[tuple[int, int, int]] = set()
                    for number, (entity, at) in enumerate(chargers, start=1):
                        rounded = charger_key_position(at)
                        if rounded in keys:
                            # Two units rounding together would share one id and
                            # one of them could never be checked.
                            raise SystemExit(
                                f"{map_name}: two {classname} units share the "
                                f"rounded position {format_position(rounded)}"
                            )
                        keys.add(rounded)

                        count = f" {number}" if len(chargers) > 1 else ""
                        builder.add(
                            chapter,
                            map_name,
                            f"{display}{count}{suffix}",
                            {
                                "type": "charger",
                                "map": map_name,
                                "classname": classname,
                                # What the game matches a pressed entity against.
                                "at": format_position(rounded),
                            },
                            position=at,
                        )
                        gate = location_gates.get(map_name, {}).get(
                            f"{classname}:{entity.get('model', '')}"
                        )
                        if gate:
                            builder.locations[-1]["gates"] = gate
                            gated_units.add((map_name,
                                             f"{classname}:{entity.get('model', '')}"))

            # Healsanity and Ammosanity: every pickup its own check, numbered
            # per kind by distance from where players arrive, like chargers.
            for kind in PICKUP_TRIGGERS:
                if kind not in enabled:
                    continue
                spawn = spawn_point(ents)
                # Numbered before the unreachable ones are dropped, so dropping
                # one never renames the rest of its group.
                skip = campaign.unreachable_pickups.get(map_name, set())
                pickups = map_pickups(kind, ents, centres[map_name])
                skipped_pickups.update(
                    (map_name, p["classname"], p["at"]) for p in pickups
                    if (p["classname"], p["at"]) in skip
                )
                by_display: dict[str, list[dict]] = {}
                for pickup in pickups:
                    by_display.setdefault(pickup["display"], []).append(pickup)
                for display in sorted(by_display):
                    group = sorted(
                        by_display[display],
                        key=lambda p: (walk_score(spawn, p["position"]) if spawn else 0.0,
                                       p["at"], p["ordinal"]),
                    )
                    for number, pickup in enumerate(group, start=1):
                        if (pickup["classname"], pickup["at"]) in skip:
                            continue
                        count = f" {number}" if len(group) > 1 else ""
                        trigger = {
                            "type": kind, "map": map_name,
                            "classname": pickup["classname"],
                            "at": format_position(pickup["at"]),
                            "source": pickup["source"],
                        }
                        if pickup["ordinal"] > 1:
                            trigger["ordinal"] = pickup["ordinal"]
                        if "drops" in pickup:
                            trigger["drops"] = pickup["drops"]
                        builder.add(chapter, map_name, f"{display}{count}{suffix}",
                                    trigger, position=pickup["position"])
                        unit = f"{pickup['classname']}@{format_position(pickup['at'])}"
                        gate = location_gates.get(map_name, {}).get(unit)
                        if gate:
                            builder.locations[-1]["gates"] = gate
                            gated_units.add((map_name, unit))

            # Scientistsanity and Barneysanity: every placed NPC whose death is
            # fair game, numbered per kind like pickups. In an intro map the
            # player never leaves the train, so only an NPC in sight of its
            # route counts, and only with a gun to reach it.
            train = campaign.intro_trains.get(map_name)
            route = hull = None
            for kind in NPC_TRIGGERS:
                if kind not in enabled:
                    continue
                spawn = spawn_point(ents)
                out_here = campaign.unkillable_npcs.get(map_name, set())
                in_here = campaign.killable_npcs.get(map_name, set())
                critical_here = campaign.critical_npcs.get(map_name, set())
                swaps = campaign.swapped_npcs.get(map_name, {})
                stand_ins = {swap[0] for swap in swaps.values()}
                removals = campaign.removal_deaths.get(map_name, set())
                npcs: list[dict] = []
                generics = frozenset(at for k, at in campaign.generic_npcs.get(map_name, ())
                                     if k == kind)
                for npc in map_npcs(kind, ents, generics):
                    key = (npc["classname"], npc["at"])
                    reason = npc["out"]
                    if key in stand_ins:
                        # Tagged as the one it replaces; no check of its own.
                        continue
                    # Deleted to make way for its stand-in, or as its death.
                    if reason == "removed" and (key in swaps or key in removals):
                        reason = ""
                    npc["swap"] = swaps.get(key)
                    npc["removal_death"] = key in removals
                    npc["gates"] = campaign.npc_gates.get(map_name, {}).get(key)
                    moved = campaign.npc_positions.get(map_name, {}).get(key)
                    if moved:
                        npc["position"] = moved
                    # A death that fails the mission still sends first, so a
                    # quicksave makes it a fair check: in, behind its own option.
                    # A swap whose stand-in can be killed safely instead is a
                    # fair check without `include_critical_npcs`.
                    safe = key in swaps and len(swaps[key]) > 3 and swaps[key][3]
                    npc["critical"] = (reason == "fails" and not safe
                                       or key in critical_here)
                    if reason == "fails" and safe:
                        reason = ""
                    if npc["critical"]:
                        reason = ""
                    if key in out_here:
                        reason = "curated"
                    elif not reason and train:
                        if route is None:
                            hull = PointHull(bsp_paths[map_name])
                            route = train_route(ents, train, centres[map_name])
                        if not seen_from_route(hull, route, npc["position"]):
                            reason = "unseen"
                    if reason and (key in in_here or key in critical_here):
                        reason = ""
                    tag = (f"{map_name} {npc['classname']}@{format_position(npc['at'])}"
                           + (f" ({npc['targetname']})" if npc["targetname"] else ""))
                    if reason:
                        print(f"  {kind} left out ({reason}): {tag}")
                        continue
                    if train:
                        print(f"  {kind} seen from the train: {tag}")
                    if npc["critical"]:
                        print(f"  {kind} mission-critical: {tag}")
                    npcs.append(npc)
                # Named by targetname when the map gives one, numbered otherwise;
                # NPCs sharing a name (or none) are numbered among themselves.
                by_display = {}
                parts = campaign.npc_parts.get(map_name, {})
                for npc in npcs:
                    part = parts.get((npc["classname"], npc["at"]))
                    npc["suffix"] = (f" ({part_label(chapter_maps, part)})" if part
                                     else suffix)
                    name = npc["swap"][1] if npc["swap"] else npc_name(npc)
                    by_display.setdefault((name, npc["suffix"]), []).append(npc)
                for display in sorted(by_display):
                    group = sorted(
                        by_display[display],
                        key=lambda p: (walk_score(spawn, p["position"]) if spawn else 0.0,
                                       p["at"], p["ordinal"]),
                    )
                    for number, npc in enumerate(group, start=1):
                        count = f" {number}" if len(group) > 1 else ""
                        trigger = {"type": kind, "map": map_name,
                                   "classname": npc["classname"],
                                   "at": format_position(npc["at"])}
                        if npc["ordinal"] > 1:
                            trigger["ordinal"] = npc["ordinal"]
                        if npc["targetname"]:
                            trigger["targetname"] = npc["targetname"]
                        if npc["critical"]:
                            trigger["critical"] = True
                        if npc["swap"]:
                            (cls, at), _, note = npc["swap"][:3]
                            trigger["aliases"] = [f"{cls}@{format_position(at)}"]
                            trigger["note"] = note
                        if npc["removal_death"]:
                            trigger["removal_death"] = True
                        if npc["harm"] and npc["critical"]:
                            trigger["harm_sends"] = True
                        location = builder.add(chapter, map_name,
                                               f"{display[0]}{count}{npc['suffix']}",
                                               trigger, position=npc["position"])
                        gates = {"always": ["ranged"]} if train else {}
                        for group in (npc["gates"] or {}).get("always", ()):
                            gates.setdefault("always", []).append(group)
                        if gates:
                            location["gates"] = gates

            # One-off map events, sent when the map fires their targetname.
            # Placed where the entity firing it stands, for `ap_find`.
            for category, targetname, base_name in campaign.fired_checks.get(map_name, ()):
                if category not in enabled:
                    continue
                fired = next((e for e in ents if e.get("targetname") == targetname), None)
                if fired is None:
                    raise SystemExit(f"{map_name}: no entity named {targetname}")
                builder.add(
                    chapter,
                    map_name,
                    base_name,
                    {"type": category, "map": map_name, "fires": targetname},
                    position=entity_origin(fired.get("origin", "")),
                )

            # Every distinct pickup classname present in the map becomes one
            # check -- collecting any instance of it fires the check once.
            if "pickup" in enabled:
                pickups = sorted({
                    e.get("classname", "") for e in ents
                    if e.get("classname", "").startswith("weapon_")
                    or e.get("classname", "") in ("item_suit", "item_longjump")
                })
                for classname in pickups:
                    builder.add(
                        chapter,
                        map_name,
                        f"{weapon_display(classname)}{suffix}",
                        {"type": "pickup", "map": map_name, "classnames": [classname]},
                    )

            # First kill of each notable monster actually placed in the map.
            if "kill" in enabled:
                present = sorted({
                    e.get("classname", "") for e in ents
                    if e.get("classname", "") in NOTABLE_MONSTERS
                })
                for classname in present:
                    display, requirement = NOTABLE_MONSTERS[classname]
                    builder.add(
                        chapter,
                        map_name,
                        f"{display} Slain{suffix}",
                        {"type": "kill", "map": map_name, "classname": classname},
                        requires=requirement,
                    )

    # Top up sparse maps so no map is a dead stretch with nothing to find. Only
    # relevant when the entity-derived types are on; with one check per map by
    # definition, no map is sparse.
    if enabled & {"pickup", "kill_count"}:
        by_map: dict[str, int] = collections.Counter(
            location["map"] for location in builder.locations
        )
        for chapter in chapters:
            chapter_maps = chapter["maps"]
            for map_name in chapter_maps:
                ents = entities[map_name]
                label = part_label(chapter_maps, map_name)
                suffix = f" ({label})" if label else ""

                hostiles = [
                    e for e in ents
                    if e.get("classname", "").startswith("monster_")
                    and e.get("classname", "") not in IGNORED_MONSTERS
                ]

                if "pickup" in enabled:
                    for classname, display in SUPPLY_CLASSNAMES.items():
                        if by_map[map_name] >= MIN_LOCATIONS_PER_MAP:
                            break
                        if any(e.get("classname", "") == classname for e in ents):
                            builder.add(
                                chapter,
                                map_name,
                                f"{display}{suffix}",
                                {"type": "pickup", "map": map_name,
                                 "classnames": [classname]},
                            )
                            by_map[map_name] += 1

                if "kill_count" in enabled:
                    for fraction in KILL_MILESTONE_FRACTIONS:
                        if by_map[map_name] >= MIN_LOCATIONS_PER_MAP:
                            break
                        threshold = int(len(hostiles) * fraction)
                        if threshold < 5:
                            continue
                        builder.add(
                            chapter,
                            map_name,
                            f"{threshold} Kills{suffix}",
                            {"type": "kill_count", "map": map_name, "count": threshold},
                        )
                        by_map[map_name] += 1

    # One check per weapon: the first one you pick up. Missions are played in
    # any order, so each mission's own first copy is a source (see
    # `weapon_sources`), placed or dropped by a monster, and logic accepts any
    # of them. The per-map `pickup` type that fired on every copy is what read
    # as noise. The crowbar is here too even though you start with one.
    #
    # Per campaign, since which campaigns a seed includes must not move a check:
    # each game has its own "first shotgun", anchored in its own chapter order.
    # Every weapon any known campaign brings is looked for, built or not: a
    # weapon placed in a game other than the one that brings it is still found
    # there, and the set of checks must not depend on what else is in the build.
    for campaign in campaigns if "weapon_pickup" in enabled else []:
        own = [c for c in chapters if c["campaign"] == campaign.key]
        for item_name, classnames in {
            **weapon_items(KNOWN_CAMPAIGNS), **campaign.optional_items,
            **campaign.unrandomised_weapons,
        }.items():
            sources = weapon_sources(campaign, own, entities, item_name, classnames)
            if not sources:
                continue  # not in the campaign; the check could never fire
            # The check is named and placed by the map it always was, the
            # earliest that places one (or the hand-placed anchor), while that
            # map is still a source. Logic accepts any source.
            old = (
                (None, campaign.weapon_anchors[item_name])
                if item_name in campaign.weapon_anchors
                else earliest_map_with(own, entities, classnames)
            )
            skip = set(campaign.unreachable_copies.get(item_name, ()))
            first = next(
                (s for s in sources if old is not None and s["map"] == old[1]),
                None,
            )
            if first is None and old is not None and old[1] not in skip:
                # Still a real copy, only a later one in a mission that has an
                # earlier source. Kept as a source so the check stays put.
                chapter = next(c for c in own if old[1] in c["maps"])
                wanted = set(classnames)
                first = {"chapter": chapter, "map": old[1],
                         "entity": next(e for e in entities[old[1]]
                                        if e.get("classname", "") in wanted),
                         "kind": "placed",
                         "gates": campaign.weapon_source_gates.get(old[1], {})
                                  .get(item_name, {})}
                sources.append(first)
            if first is None:
                # Never named after a copy only some seeds count.
                first = next((s for s in sources if s["kind"] != "ally"), sources[0])
            if old is not None and first["map"] != old[1]:
                print(f"  {campaign.key}: First {item_name} moves from {old[1]} "
                      f"to {first['map']}")
            sources.remove(first)
            sources.insert(0, first)
            chapter, map_name, placed = first["chapter"], first["map"], first["entity"]
            position = entity_origin(placed.get("origin", "")) if placed else None

            builder.add(
                chapter,
                map_name,
                campaign.display(f"First {item_name}"),
                {"type": "weapon_pickup", "map": map_name,
                 "classnames": list(classnames)},
                prefixed=False,
                position=position,
                scope=campaign.weapon_check_scope,
            )["sources"] = [
                source_record(s, campaign.map_check_gates.get(s["map"]))
                for s in sources
            ]

    # A gate naming no check is a typo or a check some other test dropped.
    if "charger" in enabled and all(kind in enabled for kind in PICKUP_TRIGGERS):
        for map_name, keys in location_gates.items():
            for key in keys:
                if (map_name, key) not in gated_units:
                    raise SystemExit(f"{map_name}: gate on {key}, which is no check")

    # Likewise an unreachable pickup naming no pickup.
    if all(kind in enabled for kind in PICKUP_TRIGGERS):
        for campaign in campaigns:
            for map_name, keys in campaign.unreachable_pickups.items():
                for classname, at in keys:
                    if (map_name, classname, at) not in skipped_pickups:
                        raise SystemExit(f"{map_name}: unreachable {classname} "
                                         f"at {format_position(at)}, which is no pickup")

    # Chapter completion always comes last so it reads last in the list.
    if "chapter_complete" in enabled:
        for chapter in chapters:
            location = builder.add(
                chapter,
                chapter["maps"][-1],
                "Complete",
                {"type": "chapter_complete", "chapter": chapter["key"],
                 "map": chapter["maps"][-1]},
            )
            # Moved after its id is taken, which stays keyed to the last map.
            exit_map = by_key[chapter["campaign"]].complete_maps.get(chapter["key"])
            if exit_map is not None:
                index_of = {m: c["index"] for c in chapters for m in c["maps"]
                            if c["campaign"] == chapter["campaign"]}
                if not any(index_of.get(target, -1) > chapter["index"]
                           for target in changelevel_targets(entities[exit_map])):
                    raise SystemExit(f"{chapter['key']}: completes on {exit_map}, "
                                     "which has no way on")
                location["map"] = exit_map
                location["trigger"]["map"] = exit_map

    # Every id must exist before the fingerprint is taken, and item ids are
    # assigned here. Built into a local first for that reason alone: with the
    # call left inline in the dict below, Python evaluates the values in order,
    # `data_version` came out of a registry that had locations but no items yet,
    # and the version therefore changed on the second run of an unchanged
    # generator -- a mismatch that pauses checks in game and reads as data
    # corruption rather than as a bug in this file.
    items = build_items(chapters, campaigns, registry)

    transitions = build_transitions(
        [m for c in campaigns for m in c.maps], entities, bounds, bsp_paths,
        {k: v for c in campaigns for k, v in c.transition_overrides.items()},
    )
    registry.pin_transitions(transitions)
    map_logic = check_map_logic(
        {k: v for c in campaigns for k, v in c.map_logic.items()}, transitions)

    # What this build actually ships, so that dropping a location moves the
    # version even though the append-only registry keeps its id forever.
    live = (
        [f"L{location['id']}" for location in builder.locations]
        + [f"I{item['id']}" for item in items]
    )

    for chapter in chapters:
        campaign = by_key[chapter["campaign"]]
        chapter["complete_on"] = campaign.complete_on.get(
            chapter["key"],
            "forward_exit" if has_forward_exit(chapter, chapters, entities)
            else "arrival",
        )

    # Top-level goal and intro are the first campaign's: Half-Life's, and what
    # every reader before there was more than one campaign expects there.
    first = campaigns[0]
    return {
        "data_version": registry.fingerprint(live),
        "goal_chapter": first.goal_chapter,
        # The scene-setting mission `exclude_intro_missions` drops.
        "intro_chapter": first.intro_chapter,
        "campaigns": [
            {
                "key": campaign.key,
                "name": campaign.name,
                "game_dir": campaign.game_dir,
                "goal_chapter": campaign.goal_chapter,
                "intro_chapter": campaign.intro_chapter,
                "detect": campaign.detect,
                "short": campaign.short,
                "armour_item": campaign.armour_item,
                # Starting-melee candidates, in preference order: the first is
                # this game's default when the start is not randomised.
                "melee": list(campaign.melee),
                # Transitions mode: the boss fight, the changelevel its win
                # fires, and the closing scene (cut from the world there).
                "boss_map": campaign.boss_map,
                "boss_exit": list(campaign.boss_exit),
                "ending_map": campaign.ending_map,
            }
            for campaign in campaigns
        ],
        "chapters": [
            {
                "key": chapter["key"],
                "name": chapter["name"],
                "maps": chapter["maps"],
                "index": chapter["index"],
                "is_goal": chapter["key"] == by_key[chapter["campaign"]].goal_chapter,
                "gates": by_key[chapter["campaign"]].gates.get(chapter["key"], {}),
                # Gates from a later map on, `{map: gates}`. Only written where
                # a mission has any, so older chapter records are unchanged.
                **({"map_gates": gated} if (gated := {
                    m: by_key[chapter["campaign"]].map_gates[m] for m in chapter["maps"]
                    if m in by_key[chapter["campaign"]].map_gates}) else {}),
                # How the game knows this mission is over.
                #
                # Normally: the player walks on into the next mission, and that
                # transition is intercepted. Arriving on the mission's last map
                # is *not* the same thing -- `c1a1d` is the last map of
                # Unforeseen Consequences only because it is the furthest from
                # the start, and it is a dead-end side room that the player
                # visits and walks back out of.
                #
                # The exception is the mission with nowhere further to go, which
                # is the finale: nothing changelevels out of `c5a1`, so arriving
                # there is the only signal there is, and it is the right one.
                "complete_on_arrival": chapter["complete_on"] == "arrival",
                "campaign": chapter["campaign"],
                # The same, as one of `arrival`, `forward_exit` or `endsection`:
                # a finale can also end on `trigger_endsection` (Blue Shift's).
                "complete_on": chapter["complete_on"],
                # Playable in transitions mode. Only written once true, so
                # older chapter records are unchanged.
                **({"transition_supported": True} if chapter["key"]
                   in by_key[chapter["campaign"]].transition_supported else {}),
            }
            for chapter in chapters
        ],
        "items": items,
        "locations": gate_checks(builder.locations, campaigns),
        "requirement_groups": requirement_groups(campaigns),
        "starting_weapons": STARTING_WEAPONS,
        "hub_map": HUB_MAP,
        "hub_buttons": build_hub_buttons(chapters, campaigns, lobby_path),
        "carried_monsters": carried_monsters(chapters, entities),
        "changelevels": changelevels(chapters, entities, centres),
        "seam_doors": seam_doors(chapters, entities),
        "transitions": transitions,
        # `MAP_LOGIC` (TRANSITION_RANDO.md 3.3): maps split into segments.
        "map_logic": map_logic,
    }


def check_map_logic(map_logic: dict[str, dict], transitions: list[dict]) -> dict[str, dict]:
    """The campaign modules' `map_logic`, checked against the transition table:
    every map's transitions are placed in one of its segments, and every edge
    joins two of them."""
    ids = {t["id"]: t["map"] for t in transitions}
    for map_name, logic in map_logic.items():
        segments = logic.get("segments", [])
        if not segments or len(segments) != len(set(segments)):
            raise SystemExit(f"map_logic {map_name}: segments must be a non-empty unique list")
        mine = {i for i, m in ids.items() if m == map_name}
        placed = logic.get("transitions", {})
        if set(placed) != mine:
            raise SystemExit(f"map_logic {map_name}: transitions {sorted(set(placed) ^ mine)} "
                             "are missing or not this map's")
        for tid, segment in placed.items():
            if segment not in segments:
                raise SystemExit(f"map_logic {map_name}: {tid} is in no segment {segment!r}")
        for edge in logic.get("edges", []):
            if edge.get("from") not in segments or edge.get("to") not in segments:
                raise SystemExit(f"map_logic {map_name}: edge {edge} joins unknown segments")
            if edge.get("one_way"):
                check_way_back(map_name, edge)
    return map_logic


def seam_doors(
    chapters: list[dict], entities: dict[str, list[dict[str, str]]]
) -> list[dict]:
    """The `globalname` doors a cold warp into each map should open.

    A `changelevel` carries a global entity's state across, so a seam door you
    just walked through is still open on the far side. A warp is a `map` and
    carries nothing, so the game reopens them. But a door is only a seam door
    if the map you arrive from has it too. Insecurity's glass doors carry a
    `globalname` (for the trip back from `ba_security2`), yet `ba_tram3`, which
    is where you arrive from, has no such door: they start closed and the
    guard's script toggles them open. Opening them first let that toggle shut
    them for good.

    "Arrive from" is the map before this one: one earlier in the same chapter
    that leads here, or, for a chapter's first map, one outside it.
    """
    found: list[dict] = []
    for chapter in chapters:
        chapter_maps = chapter["maps"]
        for index, map_name in enumerate(chapter_maps):
            earlier = set(chapter_maps[:index])
            sources = []
            for other, ents in entities.items():
                if other == map_name:
                    continue
                if index == 0:
                    if other in chapter_maps:
                        continue
                elif other not in earlier:
                    continue
                if any(e.get("classname") == "trigger_changelevel"
                       and e.get("map", "").lower() == map_name for e in ents):
                    sources.append(ents)
            carried = {e.get("globalname", "") for ents in sources for e in ents
                       if e.get("classname") == "func_door"}
            names = sorted({e["globalname"] for e in entities[map_name]
                            if e.get("classname") == "func_door"
                            and e.get("globalname") in carried})
            found.extend({"map": map_name, "globalname": name} for name in names)
    return found
WAY_BACK = ("alt", "item", "tp")


def check_way_back(map_name: str, edge: dict) -> None:
    """A one-way edge's way back (3.3). `item` names what crosses back, as
    `always` keys, and a `lip` where the game warns a player without it."""
    way = edge.get("way_back", "tp")
    if way not in WAY_BACK:
        raise SystemExit(f"map_logic {map_name}: edge {edge} has way_back {way!r}")
    if way == "tp":
        ret = edge.get("return", {})
        if len(ret.get("at", ())) != 3 or len(ret.get("to", ())) != 3 or "yaw" not in ret:
            raise SystemExit(f"map_logic {map_name}: tp edge {edge} needs a return "
                             "{at, to, yaw}")
    if way != "item":
        return
    back = edge.get("back")
    if not back or not isinstance(back, list):
        raise SystemExit(f"map_logic {map_name}: item edge {edge} names no `back` items")
    lip = edge.get("lip", {})
    if len(lip.get("at", ())) != 3 or "yaw" not in lip:
        raise SystemExit(f"map_logic {map_name}: item edge {edge} needs a lip {{at, yaw}}")


def changelevels(
    chapters: list[dict],
    entities: dict[str, list[dict[str, str]]],
    centres: dict[str, dict[str, tuple[float, float, float]]],
) -> list[dict]:
    """Every way off a mission map into another campaign map, and every
    `trigger_endsection` volume, for `!trace` to point at a part's "Reached" or
    a mission's "Complete". `to` is empty for an endsection.

    The game cannot read a changelevel's destination itself: the SDK keeps it in
    a field of a class no header declares.
    """
    campaign_maps = {m for chapter in chapters for m in chapter["maps"]}
    found: list[dict] = []
    for chapter in chapters:
        for map_name in chapter["maps"]:
            for entity in entities[map_name]:
                classname = entity.get("classname", "")
                if classname == "trigger_changelevel":
                    to = entity.get("map", "").lower()
                    if to not in campaign_maps or to == map_name:
                        continue
                elif classname == "trigger_endsection":
                    to = ""
                else:
                    continue
                # A named changelevel is use-only: the way on is whatever brush
                # trigger fires it (Office Complex's lift top), when one does.
                name = entity.get("targetname", "")
                firing = [e for e in entities[map_name] if name
                          and e.get("target") == name
                          and e.get("classname", "").startswith("trigger_")
                          and e.get("model", "") in centres[map_name]]
                model = (firing[0] if firing else entity).get("model", "")
                at = centres[map_name].get(model)
                if at is None:
                    continue  # a point entity fired by a script: nowhere to walk to
                record = {"map": map_name, "to": to,
                          "at": [int(round(v)) for v in at]}
                if record not in found:
                    found.append(record)
    return found


# How far apart two copies of the same charger may be and still be one unit.
#
# Valve cuts a chapter into maps by building the seam room into both halves and
# recompiling, so the two copies are the same brush in the same place but their
# bounding boxes are not bit-identical: Anomalous Materials' shared health
# charger comes out 16 units apart in Z and exactly equal in X and Y. Well under
# the 204 units that separate any two chargers of one classname, so a match here
# cannot be two different units.
SEAM_TWIN_RADIUS = 64.0


def landmark_origins(ents: list[dict[str, str]]) -> dict[str, tuple[float, float, float]]:
    return {
        e["targetname"]: entity_origin(e.get("origin", ""))
        for e in ents
        if e.get("classname") == "info_landmark" and e.get("targetname")
    }


def beyond_trigger(
    at: tuple[float, float, float],
    landmark: tuple[float, float, float],
    mins: tuple[float, float, float],
    maxs: tuple[float, float, float],
) -> bool:
    """Is `at` on the far side of this changelevel brush from `landmark`?

    A `trigger_changelevel` is a thin slab across the way through, so the axis it
    is thinnest on is the one you cross it on, and "which side" is a sign along
    that axis. Anything on the far side of it from the landmark is in the next
    map's half of the seam: walking towards it changes level before you arrive.
    """
    extents = [maxs[i] - mins[i] for i in range(3)]
    axis = extents.index(min(extents))
    centre = (mins[axis] + maxs[axis]) / 2

    from_landmark = landmark[axis] - centre
    from_point = at[axis] - centre
    if from_landmark == 0 or from_point == 0:
        return False
    return (from_landmark > 0) != (from_point > 0)


def sealed_seam_chargers(
    chapters: list[dict],
    entities: dict[str, list[dict[str, str]]],
    centres: dict[str, dict[str, tuple[float, float, float]]],
    bounds: dict[str, dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]]],
) -> dict[str, set[str]]:
    """`{map: {"classname:*model"}}` for chargers walled off behind a transition.

    Valve cut each chapter into maps by building the seam room into *both*
    halves, so a charger at the end of one part is rebuilt at the start of the
    next -- on the far side of the trigger that takes you back. Anomalous
    Materials' Part 2 copy is the one that prompted this: 900 units past the
    return trigger, so walking to it loads Part 1 instead. Under
    `accessibility: full` a check nobody can collect holds the whole seed.

    Two conditions, both required, and the pair is what makes this safe to do
    automatically:

      - the charger is on the far side of a `trigger_changelevel` from the
        landmark that transition arrives at, which is the geometry above; and
      - the same charger exists in the map on the other side of that transition,
        found by transforming through the two maps' `info_landmark` origins.

    The second is the important one. It means we only ever drop a *duplicate*, so
    the check still exists on the side that can reach it and nothing is lost from
    the seed. A charger that is merely hard to get to, with no twin, is left
    alone -- this is not a reachability solver, and the 1-D test above would not
    survive being used as one.
    """
    sealed: dict[str, set[str]] = {}
    # `(map, key, twin's map, twin's key)` for every copy dropped.
    twins: list[tuple[str, str, str, str]] = []
    all_maps = {m for chapter in chapters for m in chapter["maps"]}

    for map_name in sorted(all_maps):
        ents = entities[map_name]
        here = landmark_origins(ents)

        for trigger in ents:
            if trigger.get("classname") != "trigger_changelevel":
                continue
            landmark_name = trigger.get("landmark", "")
            other_map = trigger.get("map", "")
            model = trigger.get("model", "")
            if landmark_name not in here or other_map not in all_maps:
                continue
            if model not in bounds[map_name]:
                continue

            landmark = here[landmark_name]
            mins, maxs = bounds[map_name][model]

            # The same landmark seen from the other map, which is what aligns the
            # two coordinate systems. Usually identical, since the maps are cut
            # from one original, but the offset is what makes that not an
            # assumption.
            there = landmark_origins(entities[other_map])
            if landmark_name not in there:
                continue
            shift = [there[landmark_name][i] - landmark[i] for i in range(3)]

            for entity in ents:
                unit = charger_unit(entity)
                if unit is None:
                    continue
                classname = unit[0]
                at = charger_position(entity, centres[map_name])
                if at is None or not beyond_trigger(at, landmark, mins, maxs):
                    continue

                twin = tuple(at[i] + shift[i] for i in range(3))
                for other in entities[other_map]:
                    other_unit = charger_unit(other)
                    if other_unit is None or other_unit[0] != classname:
                        continue
                    other_at = charger_position(other, centres[other_map])
                    if other_at is None:
                        continue
                    distance = math.dist(twin, other_at)
                    if distance <= SEAM_TWIN_RADIUS:
                        key = f"{classname}:{entity.get('model', '')}"
                        sealed.setdefault(map_name, set()).add(key)
                        twins.append((map_name, key, other_map,
                                      f"{classname}:{other.get('model', '')}"))
                        break

    # Two maps joined by more than one transition can each find the other's copy
    # behind one of them: Vicarious Reality's `of4a2` and `of4a3` do, for the
    # pair of units they share. Dropping both would lose the charger, which is
    # the one thing this pass promises not to do, so the earlier map in campaign
    # order keeps its copy.
    order = {m: i for i, m in enumerate(m for c in chapters for m in c["maps"])}
    for map_name, key, other_map, other_key in twins:
        if key in sealed.get(map_name, set()) and other_key in sealed.get(other_map, set()):
            keep = min((map_name, key), (other_map, other_key),
                       key=lambda pair: order[pair[0]])
            sealed[keep[0]].discard(keep[1])

    return {m: keys for m, keys in sealed.items() if keys}


# `PLAYER_SEARCH_RADIUS` from the SDK's `player.cpp`. `CBasePlayer::PlayerUse`
# only ever considers entities inside a sphere this wide around the player's
# origin, and the engine measures that sphere to a brush entity's bounding box
# centre -- which is exactly the position a charger check is keyed on. So this is
# not a guess at what feels reachable: outside it, pressing use cannot reach the
# charger, whatever the player does.
PLAYER_SEARCH_RADIUS = 64.0

# How far out to look for somewhere to stand, and how finely. 8 units is half the
# player's width, so nowhere a body fits is skipped over; 96 is comfortably past
# the radius, so a charger that only just fails is still measured rather than
# reported as infinitely far.
STAND_SEARCH_RADIUS = 96
STAND_SEARCH_STEP = 8


def standing_distance(hull: ClipHull, centre: tuple[float, float, float]) -> float:
    """Distance from `centre` to the nearest place a player could press use from.

    Somewhere to stand means two things, both asked of the compiled clip hull:
    the standing player's body fits there, and it does not fit one step below --
    which is what floor, a ladder rung, a crate top or the surface of water all
    look like from in here. Air with air below it is not standing, it is falling
    past, and while a player can press use mid-jump they cannot count on it.
    """
    best = float("inf")
    lows = [int(centre[i] - STAND_SEARCH_RADIUS) for i in range(3)]
    highs = [int(centre[i] + STAND_SEARCH_RADIUS) for i in range(3)]
    for x in range(lows[0], highs[0] + 1, STAND_SEARCH_STEP):
        for y in range(lows[1], highs[1] + 1, STAND_SEARCH_STEP):
            for z in range(lows[2], highs[2] + 1, STAND_SEARCH_STEP):
                if hull.contents((x, y, z)) != CONTENTS_EMPTY:
                    continue
                if hull.contents((x, y, z - STAND_SEARCH_STEP)) == CONTENTS_EMPTY:
                    continue
                best = min(best, math.dist((x, y, z), centre))
    return best


def unusable_chargers(
    chapters: list[dict],
    entities: dict[str, list[dict[str, str]]],
    bounds: dict[
        str, dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]]
    ],
    bsp_paths: dict[str, Path],
) -> dict[str, set[str]]:
    """`{map: {"classname:*model"}}` for chargers no player can press use on.

    Half-Life's own maps contain a few pieces of scenery that look like
    equipment and are not: a charger set into a wall above a drop, decoration
    from the far side of a room that was never meant to be walked up to.
    Apprehension's Part 3 map has one, 110 units above the only floor near it.
    Under `accessibility: full` a check nobody can collect holds the whole seed,
    and unlike a sealed seam duplicate there is no second copy to fall back on --
    this check simply must not exist.

    The measurement is the engine's own: `PLAYER_SEARCH_RADIUS` against the clip
    hull the compiler built for a standing player. Across the whole campaign it
    separates cleanly -- 110 units for that one, 44 for the next furthest of the
    other hundred and ten -- so the threshold is nowhere near anything real.

    This is deliberately *not* a reachability solver. It asks only whether a
    place to stand exists next to the charger, not whether a player can get to
    that place. A charger behind a locked door passes, and should.

    Wall units only. A healing pool is checked by standing in it, so the use
    radius says nothing about whether a player can reach one, and the test would
    throw out pools the player swims through.
    """
    unusable: dict[str, set[str]] = {}
    all_maps = {m for chapter in chapters for m in chapter["maps"]}

    for map_name in sorted(all_maps):
        hull: ClipHull | None = None
        for entity in entities[map_name]:
            classname = entity.get("classname", "")
            if classname not in CHARGER_CLASSNAMES:
                continue
            model = entity.get("model", "")
            if model not in bounds[map_name]:
                continue
            if hull is None:
                hull = ClipHull(bsp_paths[map_name])
            mins, maxs = bounds[map_name][model]
            centre = tuple((mins[i] + maxs[i]) / 2 for i in range(3))
            if standing_distance(hull, centre) > PLAYER_SEARCH_RADIUS:
                unusable.setdefault(map_name, set()).add(f"{classname}:{model}")

    return unusable


# `trigger_changelevel` spawnflag: fired only by another entity, never by touch.
CHANGELEVEL_USE_ONLY = 2

# How close to a level change a charger must be before it is worth asking
# whether it is walled in behind one. Seam rooms are small; the fill below is
# the real test, this only saves running it across a whole map.
POCKET_SEARCH_RADIUS = 1024.0
# Cells the fill may visit before the space counts as open. A seam room is at
# most a few hundred cells at this grid; anything joined to the rest of the map
# passes this within moments.
POCKET_GRID = 16
POCKET_CELL_LIMIT = 20000


def pocketed_chargers(
    chapters: list[dict],
    entities: dict[str, list[dict[str, str]]],
    bounds: dict[
        str, dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]]
    ],
    bsp_paths: dict[str, Path],
) -> dict[str, set[str]]:
    """`{map: {"classname:*model"}}` for chargers only reachable through a
    `trigger_changelevel`.

    The seam room at the end of a map belongs to the next map, and walking into
    it loads that map. A charger in there cannot be used from this one.
    `sealed_seam_chargers` catches the common case, where the next map has the
    same charger; this catches the rest, like Power Up's, which has no twin.

    The test is a fill of the space a crouched player fits in, from the places
    to stand next to the charger, with every touchable level change as a wall.
    If it runs out, the charger is walled in. It ignores gravity, so a route
    that exists only by climbing still counts as a route: this only ever drops
    what no route reaches.

    A pocket can also be where a player arrives from another map. Lambda Core's
    Part 4 HEV charger is walled in on that map's own side, but coming back from
    Part 5 lands the player right beside it. So a pocket that holds where some
    other map's transition sets the player down is reachable.
    """
    pocketed: dict[str, set[str]] = {}
    all_maps = {m for chapter in chapters for m in chapter["maps"]}
    step = POCKET_GRID

    # Where each map's inbound transitions set the player down: the far map's
    # trigger volume, carried over through the shared landmark. The player is
    # standing at its edge when it fires, so it is widened by a body.
    arrivals: dict[str, list] = {}
    for source in sorted(all_maps):
        here = landmark_origins(entities[source])
        for trigger in entities[source]:
            if trigger.get("classname") != "trigger_changelevel":
                continue
            target, name = trigger.get("map", ""), trigger.get("landmark", "")
            box = bounds[source].get(trigger.get("model", ""))
            if target not in all_maps or name not in here or box is None:
                continue
            there = landmark_origins(entities[target]).get(name)
            if there is None:
                continue
            shift = [there[i] - here[name][i] for i in range(3)]
            arrivals.setdefault(target, []).append((
                tuple(box[0][i] + shift[i] - 32 for i in range(3)),
                tuple(box[1][i] + shift[i] + 32 for i in range(3)),
            ))

    for map_name in sorted(all_maps):
        ents = entities[map_name]
        walls = [
            bounds[map_name][e["model"]] for e in ents
            if e.get("classname") == "trigger_changelevel"
            and e.get("model") in bounds[map_name]
            and not int(e.get("spawnflags", "0") or 0) & CHANGELEVEL_USE_ONLY
        ]
        if not walls:
            continue
        hull: ClipHull | None = None

        def blocked_by_wall(p: tuple[float, float, float]) -> bool:
            """Whether a neighbouring cell of `p` touches a level change."""
            lo = (p[0] - 16 - step, p[1] - 16 - step, p[2] - 18 - step)
            hi = (p[0] + 16 + step, p[1] + 16 + step, p[2] + 18 + step)
            return any(
                all(lo[i] <= box[1][i] and box[0][i] <= hi[i] for i in range(3))
                for box in walls
            )

        def blocked(p: tuple[float, float, float]) -> bool:
            if hull.contents(p, HULL_CROUCHING) == CONTENTS_SOLID:
                return True
            lo = (p[0] - 16, p[1] - 16, p[2] - 18)
            hi = (p[0] + 16, p[1] + 16, p[2] + 18)
            return any(
                all(lo[i] <= box[1][i] and box[0][i] <= hi[i] for i in range(3))
                for box in walls
            )

        for entity in ents:
            classname = entity.get("classname", "")
            model = entity.get("model", "")
            if classname not in CHARGER_CLASSNAMES or model not in bounds[map_name]:
                continue
            mins, maxs = bounds[map_name][model]
            centre = tuple((mins[i] + maxs[i]) / 2 for i in range(3))
            near = min(
                math.dist(centre, tuple(max(b[0][i], min(centre[i], b[1][i]))
                                        for i in range(3)))
                for b in walls
            )
            if near > POCKET_SEARCH_RADIUS:
                continue
            if hull is None:
                hull = ClipHull(bsp_paths[map_name])

            base = tuple(round(c / step) * step for c in centre)
            reach = int(PLAYER_SEARCH_RADIUS // step) + 1
            seeds = [
                (base[0] + dx * step, base[1] + dy * step, base[2] + dz * step)
                for dx in range(-reach, reach + 1)
                for dy in range(-reach, reach + 1)
                for dz in range(-reach, reach + 1)
            ]
            seeds = [
                p for p in seeds
                if math.dist(p, centre) <= PLAYER_SEARCH_RADIUS and not blocked(p)
            ]
            seen = set(seeds)
            queue = collections.deque(seeds)
            while queue and len(seen) <= POCKET_CELL_LIMIT:
                x, y, z = queue.popleft()
                for d in ((step, 0, 0), (-step, 0, 0), (0, step, 0),
                          (0, -step, 0), (0, 0, step), (0, 0, -step)):
                    q = (x + d[0], y + d[1], z + d[2])
                    if q not in seen and not blocked(q):
                        seen.add(q)
                        queue.append(q)
            # Walled in by the world alone is not this check's question: that is a
            # room the grid could not find the way out of, not a charger past a
            # transition.
            bordering = any(
                blocked_by_wall(cell) for cell in seen
            )
            entered = any(
                all(box[0][i] <= cell[i] <= box[1][i] for i in range(3))
                for cell in seen for box in arrivals.get(map_name, ())
            )
            if (seeds and len(seen) <= POCKET_CELL_LIMIT and bordering
                    and not entered):
                pocketed.setdefault(map_name, set()).add(f"{classname}:{model}")

    return pocketed


# How far a healing pool's fill may run before it counts as open. Reaching the
# limit means a region far bigger than any sealed box; the sealed ones found in
# Opposing Force run out below 191000 cells.
POOL_CELL_LIMIT = 200_000


def map_entries(ents: list[dict[str, str]]) -> list[tuple[float, float, float]]:
    """Where a player comes into a map: its starts and its landmarks."""
    return [
        origin for origin in (
            origin_of(e) for e in ents
            if e.get("classname") in ("info_player_start", "info_landmark")
        ) if origin is not None
    ]


def fill_reaches_entry(
    hull: ClipHull,
    entries: list[tuple[float, float, float]],
    seeds: list[tuple[float, float, float]],
    limit: int = POOL_CELL_LIMIT,
) -> bool | None:
    """Fill the space a crouched player fits in from `seeds`, ignoring gravity.

    True if it comes near an entry, False if it runs out without doing so (a
    sealed room), None if it passes `limit` cells first (open level, unproven).
    Seeds are snapped to the `POCKET_GRID`; solid ones are dropped.
    """
    step = POCKET_GRID

    def open_cell(p: tuple[float, float, float]) -> bool:
        return hull.contents(p, HULL_CROUCHING) != CONTENTS_SOLID

    def near_entry(q: tuple[float, float, float]) -> bool:
        return any(abs(q[0] - t[0]) < 48 and abs(q[1] - t[1]) < 48
                   and abs(q[2] - t[2]) < 80 for t in entries)

    seeds = [s for s in seeds if open_cell(s)]
    if any(near_entry(s) for s in seeds):
        return True
    seen = set(seeds)
    queue = collections.deque(seeds)
    while queue and len(seen) < limit:
        x, y, z = queue.popleft()
        for d in ((step, 0, 0), (-step, 0, 0), (0, step, 0),
                  (0, -step, 0), (0, 0, step), (0, 0, -step)):
            q = (x + d[0], y + d[1], z + d[2])
            if q in seen or not open_cell(q):
                continue
            seen.add(q)
            queue.append(q)
            if near_entry(q):
                return True
    return None if queue else False


def point_seeds(position: tuple[float, float, float]) -> list[tuple[float, float, float]]:
    """Grid points around an entity origin a crouched player might occupy.

    Origins sit on floors, in lockers and against walls, so a few cells either
    side and above."""
    step = POCKET_GRID
    return [
        (round(position[0] / step) * step + dx, round(position[1] / step) * step + dy,
         round(position[2] / step) * step + dz)
        for dx in (-step, 0, step) for dy in (-step, 0, step) for dz in (0, step, 2 * step)
    ]


def isolated_healing_pools(
    chapters: list[dict],
    entities: dict[str, list[dict[str, str]]],
    bounds: dict[
        str, dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]]
    ],
    bsp_paths: dict[str, Path],
) -> dict[str, set[str]]:
    """`{map: {"trigger_hurt:*model"}}` for healing volumes nobody can walk to.

    Opposing Force has negative-damage `trigger_hurt`s in sealed rooms no route
    leads into: the same box, at the same size, in `of4a1`, `of5a1` and `of6a1`,
    and another in `of6a4`, `of6a4b` and `of5a2`: a prefab room compiled into
    maps that never open it. Half-Life's and Blue Shift's pools are all real.

    The test fills the space a crouched player fits in, from inside the volume,
    ignoring gravity. A pool whose fill runs out without coming near where the
    player enters the map (a start, a landmark) is sealed. One that runs on
    past `POOL_CELL_LIMIT` is in open level and kept.
    """
    isolated: dict[str, set[str]] = {}
    step = POCKET_GRID
    for map_name in sorted({m for chapter in chapters for m in chapter["maps"]}):
        ents = entities[map_name]
        pools = [e for e in ents if charger_unit(e) is not None
                 and e.get("classname") in HEALING_POOL_CLASSNAMES
                 and e.get("model") in bounds[map_name]]
        if not pools:
            continue
        hull = ClipHull(bsp_paths[map_name])

        for pool in pools:
            lo, hi = bounds[map_name][pool["model"]]
            seeds = [
                (round((lo[0] + (hi[0] - lo[0]) * x / 8) / step) * step,
                 round((lo[1] + (hi[1] - lo[1]) * y / 8) / step) * step,
                 round((lo[2] + 18) / step) * step + dz)
                for x in range(1, 8) for y in range(1, 8) for dz in (0, 16, 32)
            ]
            if fill_reaches_entry(hull, map_entries(ents), seeds) is False:
                isolated.setdefault(map_name, set()).add(
                    f"{pool['classname']}:{pool['model']}"
                )
    return isolated


# The one boss Valve walks from map to map instead of placing in each one, and
# the node entity that says where it should be standing when you arrive. Keyed by
# the monster so adding another is a line rather than a rewrite, though there is
# only one in Half-Life.
CARRIED_MONSTERS = {"monster_bigmomma": "info_bigmomma"}


def carried_monsters(
    chapters: list[dict], entities: dict[str, list[dict[str, str]]]
) -> list[dict]:
    """Monsters a mid-mission map expects the *previous* map to have walked in.

    Gonarch's Lair is three maps and one Gonarch. It is placed in Part 1 and
    carried across both transitions by the engine, so Parts 2 and 3 contain the
    fight's script -- the `info_bigmomma` path it follows, the scripted death,
    the trigger that kills it -- and no boss. Reached the way Valve intended
    that is invisible. Warped into, which is the whole point of the hub, Part 3
    is an empty arena with a door at the end.

    What comes back is enough to rebuild it: where the fight is up to when you
    arrive is not a save-game detail, it is a node. Each map's path has exactly
    one entry -- the node no other node in that map targets -- and the Gonarch's
    remaining health, the animation it plays on arrival, and everything after are
    all read from the chain onward from there. Starting it on that node is not an
    approximation of the mid-mission state, it *is* the mid-mission state.

    Derived rather than written down, so a map Valve recompiles with the path
    moved needs no edit here.
    """
    placements: list[dict] = []

    for chapter in chapters:
        chapter_maps = chapter["maps"]
        for index, map_name in enumerate(chapter_maps):
            if index == 0:
                continue
            here = entities[map_name]

            for classname, node_classname in CARRIED_MONSTERS.items():
                if any(e.get("classname") == classname for e in here):
                    continue
                nodes = [e for e in here if e.get("classname") == node_classname]
                if not nodes:
                    continue

                # The one the map's own path never arrives at, which is where the
                # monster must already have been standing.
                arrived_at = {e.get("target", "") for e in nodes}
                entries = [
                    e for e in nodes if e.get("targetname", "") not in arrived_at
                ]
                if len(entries) != 1:
                    raise SystemExit(
                        f"{map_name}: {node_classname} path has "
                        f"{len(entries)} entry nodes, expected exactly one"
                    )
                entry = entries[0]

                # The real one, from whichever earlier map places it. Its name
                # and spawnflags are what the rest of the chapter's scripts
                # address it by, so they are copied rather than invented.
                original = None
                for earlier in chapter_maps[:index]:
                    for candidate in entities[earlier]:
                        if candidate.get("classname") == classname:
                            original = candidate
                            break
                    if original is not None:
                        break
                if original is None:
                    continue

                origin = origin_of(entry)
                if origin is None:
                    raise SystemExit(f"{map_name}: {node_classname} entry has no origin")

                placements.append(
                    {
                        "map": map_name,
                        "classname": classname,
                        "targetname": original.get("targetname", ""),
                        # `netname` is the path node a monster starts on.
                        "netname": entry.get("targetname", ""),
                        "origin": [int(value) for value in origin],
                        "angle": float(entry.get("angle", "0") or 0),
                        "spawnflags": int(original.get("spawnflags", "0") or 0),
                    }
                )

    return placements


def build_hub_buttons(
    chapters: list[dict], campaigns: list[Campaign], lobby_path: Path
) -> list[dict]:
    """`chapter_<n>_button` in the lobby map -> the mission it travels to.

    A "button" is whatever the lobby uses as that mission's entrance: a panel
    pressed with use, or a trigger volume walked into. The game tells the two
    apart by how it is set off, so the record does not need to.

    Read out of the BSP rather than written down here, so the map is the single
    authority on what it contains. Two things this catches at build time that
    would otherwise be found by pressing a panel in game: a button numbered for
    a mission that does not exist, and a mission with no button at all.

    An absent lobby map is not an error. The map is authored separately and a
    checkout without it should still generate usable data; the game falls back
    to the console commands, which are the whole of the v1 hub.

    Each campaign's buttons carry its `hub_button_prefix` and count its own
    missions from 0. Only Half-Life's set must be complete: the lobby has no
    panels for the other games yet, and a mission without one is reached by
    command, so a missing one is reported rather than fatal.
    """
    if not lobby_path.exists():
        print(f"  note: no lobby map at {lobby_path}, so no hub buttons")
        return []

    entrances = [
        entity.get("targetname", "")
        for entity in load_map(lobby_path)
        if entity.get("classname") in HUB_ENTRANCE_CLASSNAMES
    ]
    buttons: list[dict] = []

    for campaign in campaigns:
        by_index = {
            position: chapter["key"]
            for position, chapter in enumerate(
                c for c in chapters if c["campaign"] == campaign.key
            )
        }
        found: list[tuple[int, dict]] = []
        seen: dict[int, str] = {}

        for targetname in entrances:
            index = hub_button_index(targetname, campaign.hub_button_prefix)
            if index is None:
                continue
            if index not in by_index:
                raise ValueError(
                    f"{lobby_path.name}: {targetname} is for mission {index}, "
                    f"but {campaign.name} has only {len(by_index)}"
                )
            if index in seen:
                raise ValueError(
                    f"{lobby_path.name}: {targetname} and {seen[index]} are both "
                    f"for mission {index}"
                )
            seen[index] = targetname
            found.append((index, {"targetname": targetname,
                                  "chapter": by_index[index]}))

        missing = sorted(set(by_index) - set(seen))
        if missing:
            names = ", ".join(by_index[index] for index in missing)
            if campaign.legacy:
                raise ValueError(f"{lobby_path.name}: no button for {names}")
            print(f"  note: {campaign.name} has no lobby button for {names}")

        # By mission order, so the file reads the way the lobby is walked and
        # a diff of it stays legible.
        found.sort(key=lambda pair: pair[0])
        buttons.extend(button for _, button in found)

    return buttons


def gate_checks(locations: list[dict], campaigns: list[Campaign]) -> list[dict]:
    """Attach each campaign's `map_check_gates` to the checks in those maps.

    Arriving on the map stays ungated: that is the point of the gate being on
    the checks rather than the way in.
    """
    gates = {m: g for c in campaigns for m, g in c.map_check_gates.items()}
    for location in locations:
        gate = gates.get(location["map"])
        # A weapon check's sources carry their own map's gate instead.
        if location.get("sources"):
            continue
        if gate and location["trigger"]["type"] != "map_reached":
            location["gates"] = merge_gates(location.get("gates"), gate)
    return locations


def build_items(
    chapters: list[dict], campaigns: list[Campaign], registry: IdRegistry
) -> list[dict]:
    items: list[dict] = []
    by_key = {c.key: c for c in campaigns}

    def add(name: str, classification: str, **extra) -> None:
        # The item's name is already a stable identity.
        items.append({
            "id": registry.get("items", name, ITEM_ID_BASE),
            "name": name,
            "classification": classification,
            **extra,
        })

    for chapter in chapters:
        campaign = by_key[chapter["campaign"]]
        if chapter["key"] == campaign.goal_chapter:
            continue  # opened by mission count, never by an item
        add(
            campaign.display(f"{chapter['name']} Unlock"),
            "progression",
            group="chapter",
            chapter=chapter["key"],
            campaign=campaign.key,
        )

    # `campaign` on a weapon or piece of equipment is the game whose content it
    # needs, which decides whether a seed may contain it.
    for campaign in campaigns:
        for name, classnames in campaign.weapons.items():
            add(name, "progression", group="weapon", classnames=classnames,
                campaign=campaign.key)

    for campaign in campaigns:
        for name, classnames in campaign.optional_items.items():
            # Equipment with no pickup is progression only where a requirement
            # group names it: the flashlight, for Captive Freight's dark part.
            gating = bool(classnames) or any(
                name in group for group in requirement_groups(campaigns).values())
            add(name, "progression" if gating else "useful", group="optional",
                classnames=classnames, campaign=campaign.key,
                armour=name == campaign.armour_item)

    # Starting-melee candidates. At most one starts the run; the others are
    # items when their game is in the seed. Newest, so after the equipment.
    for name, classname in MELEE_ITEMS.items():
        owner = next(c for c in CAMPAIGNS if classname in c.melee)
        if owner.key in by_key:
            add(name, "progression", group="melee", classnames=[classname],
                campaign=owner.key)

    # Abilities behind a YAML toggle, in any seed. Not needed by logic.
    add("Melee Throw", "useful", group="ability")
    # Several copies, each raising sv_airaccelerate a step. See
    # `progressive_air_acceleration`.
    add("Progressive Air Acceleration", "useful", group="ability")

    for name, classnames, weight in (
        ("Ammo Cache", ["ammo_generic"], 40),
        ("Medkit", ["item_healthkit"], 25),
        ("Armor Battery", ["item_battery"], 25),
        ("Health Charge", ["item_healthkit"], 10),
    ):
        add(name, "filler", group="filler", classnames=classnames, weight=weight)

    # Traps replace a share of the filler, set by `trap_percentage`. Each is a
    # nuisance rather than a punishment: nothing here can cost a run.
    for name, weight in (
        ("Scientist Trap", 25),
        ("Headcrab Trap", 25),
        ("Butterfingers Trap", 25),
        # Newest, so last: ids are handed out in order of first appearance, and
        # a seed from before it existed simply never sends one.
        ("Bot Swarm Trap", 25),
        ("Bunny Hop Trap", 25),
        ("Sticky Key Trap", 25),
        ("Reload Trap", 25),
    ):
        add(name, "trap", group="trap", weight=weight)

    return items


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--game-root",
        type=Path,
        help="the Half-Life install, holding valve/, gearbox/, bshift/",
    )
    source.add_argument(
        "--maps",
        type=Path,
        help="path to valve/maps: the older form, meaning Half-Life only",
    )
    parser.add_argument(
        "--only",
        action="append",
        choices=sorted(KNOWN_CAMPAIGNS_BY_KEY),
        help="build just these campaigns (repeatable), for development; "
             "needs --out, since the committed file describes all of them",
    )
    parser.add_argument("--out", type=Path)
    parser.add_argument("--ids", type=Path, default=IDS_PATH)
    parser.add_argument(
        "--transitions",
        action="store_true",
        help="also print the level transition table, for a chapter's audit",
    )
    args = parser.parse_args(argv)

    if args.maps is not None:
        maps_dirs = {"half_life": args.maps}
    else:
        maps_dirs = {
            c.key: args.game_root / c.game_dir / "maps"
            for c in (CAMPAIGNS if args.only is None else KNOWN_CAMPAIGNS)
            if args.only is None or c.key in args.only
        }
    # The committed file is every campaign or nothing: a missing game would
    # otherwise drop its locations from the data without anyone asking.
    partial = sorted(set(CAMPAIGNS_BY_KEY) - set(maps_dirs))
    if partial and args.out is None:
        parser.error(
            f"not building {', '.join(partial)}; pass --out to write a partial "
            "file somewhere other than the committed one"
        )
    for key, maps_dir in maps_dirs.items():
        detect = KNOWN_CAMPAIGNS_BY_KEY[key].detect
        if args.game_root is not None and not (args.game_root / detect).is_file():
            parser.error(f"{key}: {args.game_root / detect} not found; "
                         "is it installed? (--only builds without it)")
    out = args.out or OUT_PATH

    registry = IdRegistry(args.ids)
    if partial and args.ids == IDS_PATH:
        # Seeded from the committed registry but saved beside the output, so a
        # development build cannot hand out ids the committed data never uses.
        registry.path = out.with_suffix(".ids.json")
    known = len(registry.data["locations"])

    data = build(maps_dirs, registry)
    registry.save()

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")

    added = len(registry.data["locations"]) - known
    progression = sum(1 for i in data["items"] if i["classification"] == "progression")
    print(f"wrote {out}")
    print(f"  data version: {data['data_version']}"
          + (f"  ({added} new location ids)" if added else ""))
    print(f"  chapters : {len(data['chapters'])}")
    print(f"  buttons  : {len(data['hub_buttons'])} in {data['hub_map']}")
    print(f"  items    : {len(data['items'])} ({progression} progression)")
    print(f"  locations: {len(data['locations'])}")
    counts = collections.Counter(l["trigger"]["type"] for l in data["locations"])
    for kind, count in counts.most_common():
        print(f"    {kind:18} {count}")
    kinds = collections.Counter(t["kind"] for t in data["transitions"])
    print(f"  transitions: {len(data['transitions'])} ("
          + ", ".join(f"{k} {n}" for k, n in kinds.most_common()) + ")")
    if args.transitions:
        for t in data["transitions"]:
            frame = t["frame"]
            print("    {id:16} -> {to:13} {kind:9} {partner:16} yaw {yaw:5} "
                  "at {origin} {flags}".format(
                      id=t["id"], to=t["to"], kind=t["kind"],
                      partner=t["partner"] or "(one-way)", yaw=frame["yaw"],
                      origin=" ".join(str(int(v)) for v in frame["origin"]),
                      flags=",".join(t.get("flags", ()))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
