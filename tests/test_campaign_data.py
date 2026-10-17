"""Consistency between the generated campaign data and the game's data file.

The whole point of generating both from one source is that the game side and the
apworld can never disagree about a location id. These tests fail loudly if
someone edits one without regenerating the other.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

CAMPAIGN_PATH = REPO / "apworld" / "half_life" / "data" / "campaign.json"
CHECKDATA_PATH = (
    REPO / "apworld" / "half_life" / "mod" / "files"
    / "archipelago" / "checkdata.txt"
)


@pytest.fixture(scope="module")
def campaign() -> dict:
    return json.loads(CAMPAIGN_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def checkdata() -> list[list[str]]:
    records = []
    for line in CHECKDATA_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            records.append(line.split("|"))
    return records


SEALED_SEAM_CHARGERS = {
    # Anomalous Materials Part 2: the charger from the end of Part 1, rebuilt
    # ~900 units past the trigger that takes you back there. Reported from play.
    ("c1a0d", "func_healthcharger", (-436, 604, -184)),
    # Power Up Part 2, the same shape: 60 units past its return trigger.
    ("c2a1b", "func_healthcharger", (-932, 1208, -136)),
}


@pytest.mark.parametrize("map_name,classname,position", sorted(SEALED_SEAM_CHARGERS))
def test_sealed_seam_chargers_are_not_locations(
    campaign: dict, map_name: str, classname: str, position: tuple
) -> None:
    """A charger walled off behind a transition must not be a check.

    Under `accessibility: full` one location nobody can collect holds the entire
    seed. These are derived rather than listed, by `sealed_seam_chargers`, so the
    thing worth pinning is that the derivation still finds the two cases that
    were found by playing.
    """
    for entry in campaign["locations"]:
        trigger = entry["trigger"]
        if trigger["type"] != "charger" or entry["map"] != map_name:
            continue
        at = tuple(int(v) for v in trigger["at"].split())
        assert at != position, f"{entry['name']} is sealed behind a transition"


def test_the_reachable_twin_of_each_sealed_charger_survives(campaign: dict) -> None:
    """Dropping one must never drop the check.

    The dedupe only ever removes a charger that also exists in the map on the
    other side of the transition, so every one of these still has somewhere it
    can be collected. If that stopped being true the seed would quietly lose a
    location instead of gaining a reachable one.
    """
    chargers = [
        entry for entry in campaign["locations"]
        if entry["trigger"]["type"] == "charger"
    ]
    for _, classname, position in SEALED_SEAM_CHARGERS:
        twins = [
            entry for entry in chargers
            if entry["trigger"]["classname"] == classname
            and math.dist(
                [int(v) for v in entry["trigger"]["at"].split()], position
            ) <= 64
        ]
        assert twins, f"no reachable {classname} left near {position}"


# Apprehension Part 3, mounted 110 units above the only floor near it. Reported
# from play as "in the void". Nothing else in the campaign comes close: the next
# furthest charger of the other hundred and ten has somewhere to stand 44 units
# away, well inside the engine's own 64-unit use radius.
UNUSABLE_CHARGERS = {
    ("c2a3b", "func_healthcharger", (-872, 2372, 1212)),
}


@pytest.mark.parametrize("map_name,classname,position", sorted(UNUSABLE_CHARGERS))
def test_chargers_with_nowhere_to_stand_are_not_locations(
    campaign: dict, map_name: str, classname: str, position: tuple
) -> None:
    """A charger no player can press use on must not be a check.

    Worse than a sealed seam duplicate, which at least has a reachable twin: this
    one is the only copy, so under `accessibility: full` it holds the seed with
    nothing to fall back on. Derived by `unusable_chargers`; pinned here because
    the derivation is the only thing standing between the seed and a soft lock.
    """
    for entry in campaign["locations"]:
        trigger = entry["trigger"]
        if trigger["type"] != "charger" or entry["map"] != map_name:
            continue
        at = tuple(int(v) for v in trigger["at"].split())
        assert at != position, f"{entry['name']} has nowhere to stand and use it"


# We've Got Hostiles Part 2: walled in behind its level transition with no twin
# next door. Once a hand-written entry; now derived by `pocketed_chargers`.
POCKETED_CHARGERS = {
    ("c1a3d", "func_healthcharger", (136, -780, 696)),
}


@pytest.mark.parametrize("map_name,classname,position", sorted(POCKETED_CHARGERS))
def test_chargers_only_reachable_through_a_transition_are_not_locations(
    campaign: dict, map_name: str, classname: str, position: tuple
) -> None:
    """A charger only reachable by crossing a level change must not be a check.

    Walking into the transition loads the other map, so like the other two
    cases this one would hold the seed under `accessibility: full`. Pinned
    because nothing but the derivation keeps it out now.
    """
    for entry in campaign["locations"]:
        trigger = entry["trigger"]
        if trigger["type"] != "charger" or entry["map"] != map_name:
            continue
        at = tuple(int(v) for v in trigger["at"].split())
        assert at != position, f"{entry['name']} is only reachable through a transition"


def test_the_gonarch_is_placed_in_every_map_of_its_fight(campaign: dict) -> None:
    """Warping into a mid-mission map must not give an empty arena.

    Gonarch's Lair is three maps and one Gonarch, carried across both transitions
    by the engine. Parts 2 and 3 hold the fight's script and no boss, so a warp
    lands in a room with a door at the end and nothing in it.
    """
    placed = {
        entry["map"]: entry for entry in campaign["carried_monsters"]
    }
    assert set(placed) == {"c4a2a", "c4a2b"}
    for entry in placed.values():
        assert entry["classname"] == "monster_bigmomma"
        assert entry["targetname"] == "big_momma"
        # The path node it starts on is the whole of the mid-mission state.
        assert entry["netname"]


def test_carried_monsters_start_on_a_node_their_map_defines(campaign: dict) -> None:
    """A monster pointed at a node from another map has nowhere to walk.

    `netname` is read during `Spawn` and never looked up again, so getting it
    wrong is a boss that stands still rather than an error anyone would see.
    """
    from bsp_entities import load_map

    maps_dir = Path(
        r"F:\SteamLibrary\steamapps\common\Half-Life\valve\maps"
    )
    if not maps_dir.exists():
        pytest.skip("no Half-Life install to read maps from")

    for entry in campaign["carried_monsters"]:
        names = {
            e.get("targetname")
            for e in load_map(maps_dir / f"{entry['map']}.bsp")
        }
        assert entry["netname"] in names, (
            f"{entry['map']} has no node named {entry['netname']}"
        )


def test_checkdata_carries_every_placement(
    campaign: dict, checkdata: list[list[str]]
) -> None:
    """The game reads checkdata.txt, not campaign.json."""
    records = {row[1] for row in checkdata if row[0] == "M"}
    assert records == {entry["map"] for entry in campaign["carried_monsters"]}


def test_every_mission_has_a_lobby_button(campaign: dict) -> None:
    """A mission with no panel is a mission only the console can reach.

    The generator refuses to build without one, so this is really a guard on the
    generated file having been regenerated after the lobby changed.
    """
    buttons = campaign["hub_buttons"]
    # Half-Life's must be complete; the lobby has no panels for the other games
    # yet, and their missions are reached by command.
    half_life = {c["key"] for c in campaign["chapters"] if c["campaign"] == "half_life"}
    assert {button["chapter"] for button in buttons} >= half_life
    assert len(buttons) == len({button["chapter"] for button in buttons})


def test_lobby_buttons_are_numbered_by_mission_index(campaign: dict) -> None:
    """`chapter_<n>_button` travels to the mission with index `n`.

    The whole mapping rests on this, and it is the kind of thing that silently
    goes one out: a lobby renumbered from 1 would send every panel to the
    mission before the one on its label.
    """
    from campaign_layout import hub_button_index

    by_key = {chapter["key"]: chapter["index"] for chapter in campaign["chapters"]}
    for button in campaign["hub_buttons"]:
        if hub_button_index(button["targetname"]) is None:
            continue  # another game's panel, numbered within that game
        assert hub_button_index(button["targetname"]) == by_key[button["chapter"]]


def test_checkdata_carries_every_lobby_button(
    campaign: dict, checkdata: list[list[str]]
) -> None:
    """The `P` records are how the game learns what a panel is."""
    generated = {(r[1], r[2]) for r in checkdata if r[0] == "P"}
    expected = {(b["targetname"], b["chapter"]) for b in campaign["hub_buttons"]}
    assert generated == expected, "run: python tools/gen_checkdata.py"


def test_location_ids_are_unique(campaign: dict) -> None:
    ids = [entry["id"] for entry in campaign["locations"]]
    assert len(ids) == len(set(ids))


def test_location_names_are_unique(campaign: dict) -> None:
    names = [entry["name"] for entry in campaign["locations"]]
    assert len(names) == len(set(names))


def test_item_ids_and_names_are_unique(campaign: dict) -> None:
    ids = [entry["id"] for entry in campaign["items"]]
    names = [entry["name"] for entry in campaign["items"]]
    assert len(ids) == len(set(ids))
    assert len(names) == len(set(names))


def test_item_and_location_id_spaces_do_not_overlap(campaign: dict) -> None:
    item_ids = {entry["id"] for entry in campaign["items"]}
    location_ids = {entry["id"] for entry in campaign["locations"]}
    assert not item_ids & location_ids


def test_exactly_one_goal_chapter_per_game(campaign: dict) -> None:
    goals = [c["key"] for c in campaign["chapters"] if c["is_goal"]]
    assert goals == [entry["goal_chapter"] for entry in campaign["campaigns"]]
    # The top-level one is Half-Life's, for every reader from before.
    assert campaign["goal_chapter"] == campaign["campaigns"][0]["goal_chapter"] == "c4a3"


def test_the_goal_chapter_has_no_unlock_item(campaign: dict) -> None:
    """Nothing unlocks the finale; finishing missions does."""
    chapter_items = [i for i in campaign["items"] if i.get("group") == "chapter"]
    goals = {entry["goal_chapter"] for entry in campaign["campaigns"]}
    assert not goals & {item["chapter"] for item in chapter_items}
    # Every other mission does have one.
    assert len(chapter_items) == len(campaign["chapters"]) - len(goals)


def test_only_the_finale_completes_on_arrival(campaign: dict) -> None:
    """Every other mission is finished by walking on out of it.

    Arriving on a mission's last map is not finishing it: the map list is in
    reach order, and the last entry is often a dead end the player walks back out
    of -- `c1a1d` in Unforeseen Consequences is a side room, and treating arrival
    there as completion handed the mission over halfway through.

    The finale is the exception because nothing changelevels out of `c5a1`, so
    arriving is the only signal there is. If this ever fails for another chapter,
    that chapter has no forward exit and the map table is wrong.
    """
    arrival = [c["key"] for c in campaign["chapters"] if c["complete_on_arrival"]]
    # Blue Shift's finale ends on `trigger_endsection` instead.
    assert arrival == ["c4a3", "of6a4b"]
    endsection = [c["key"] for c in campaign["chapters"] if c["complete_on"] == "endsection"]
    assert endsection == ["ba_teleport2"]


def test_checkdata_carries_the_completion_rule(
    campaign: dict, checkdata: list[list[str]]
) -> None:
    """The game reads this off the `C` record and has no other way to know."""
    generated = {r[2]: r[6] for r in checkdata if r[0] == "C" and len(r) >= 7}
    expected = {
        c["key"]: "1" if c["complete_on_arrival"] else "0"
        for c in campaign["chapters"]
    }
    assert generated == expected, "run: python tools/gen_checkdata.py"


def test_the_data_version_covers_item_ids(campaign: dict) -> None:
    """The fingerprint has to be taken after every id is assigned.

    It was not: `data_version` was computed while the registry held locations but
    no items, so an unchanged generator produced a different version on its
    second run. In game that reads as the apworld and the mod being different
    builds, and checks stop.
    """
    import json as _json
    from build_campaign_data import IdRegistry

    registry = IdRegistry(REPO / "apworld" / "half_life" / "data" / "ids.json")
    live = (
        [f"L{location['id']}" for location in campaign["locations"]]
        + [f"I{item['id']}" for item in campaign["items"]]
    )
    assert campaign["data_version"] == registry.fingerprint(live)

    # And the registry really does contain the item ids, so the test above is
    # not passing on an empty coincidence.
    ids = _json.loads(
        (REPO / "apworld" / "half_life" / "data" / "ids.json").read_text(
            encoding="utf-8"
        )
    )
    assert len(ids["items"]) == len(campaign["items"])


def test_the_data_version_moves_when_a_location_is_dropped(campaign: dict) -> None:
    """Removing a location has to change the version.

    The registry is append-only, so a dropped location keeps its id there
    forever and the registry alone cannot see the difference. That is the
    dangerous direction: an apworld holding a check the game will never send is
    a seed nobody can finish, and it is what a pass over the `map_reached` set
    would produce.
    """
    from build_campaign_data import IdRegistry

    registry = IdRegistry(REPO / "apworld" / "half_life" / "data" / "ids.json")
    live = (
        [f"L{location['id']}" for location in campaign["locations"]]
        + [f"I{item['id']}" for item in campaign["items"]]
    )
    assert registry.fingerprint(live) != registry.fingerprint(live[1:])


def test_the_intro_chapter_is_a_real_mission(campaign: dict) -> None:
    """`exclude_intro_missions` drops it by key, so a stale key drops nothing."""
    keys = {c["key"] for c in campaign["chapters"]}
    assert campaign["intro_chapter"] in keys
    assert campaign["intro_chapter"] != campaign["goal_chapter"]


def test_maps_belong_to_exactly_one_chapter(campaign: dict) -> None:
    """A map in two missions would give one arrival two owners."""
    seen: set[str] = set()
    for chapter in campaign["chapters"]:
        for map_name in chapter["maps"]:
            assert map_name not in seen, map_name
            seen.add(map_name)


def test_every_chapter_has_a_completion_location(campaign: dict) -> None:
    completions = {
        entry["trigger"]["chapter"]
        for entry in campaign["locations"]
        if entry["trigger"]["type"] == "chapter_complete"
    }
    assert completions == {chapter["key"] for chapter in campaign["chapters"]}


def test_every_location_belongs_to_a_map_of_its_chapter(campaign: dict) -> None:
    maps_by_chapter = {c["key"]: set(c["maps"]) for c in campaign["chapters"]}
    for entry in campaign["locations"]:
        assert entry["map"] in maps_by_chapter[entry["chapter"]], entry["name"]


def test_locations_outnumber_progression_items(campaign: dict) -> None:
    progression = [i for i in campaign["items"] if i["classification"] == "progression"]
    assert len(campaign["locations"]) > len(progression)


def test_traps_exist_and_are_classified_as_traps(campaign: dict) -> None:
    traps = [item for item in campaign["items"] if item.get("group") == "trap"]
    assert {item["name"] for item in traps} == {
        "Scientist Trap", "Headcrab Trap", "Butterfingers Trap",
        "Bot Swarm Trap", "Bunny Hop Trap", "Sticky Key Trap", "Reload Trap",
    }
    for item in traps:
        assert item["classification"] == "trap", item["name"]
        assert item.get("weight", 0) > 0, item["name"]


def test_requirement_groups_reference_real_items(campaign: dict) -> None:
    names = {item["name"] for item in campaign["items"]}
    for group, members in campaign["requirement_groups"].items():
        assert set(members) <= names, group


def test_location_requirements_reference_real_groups(campaign: dict) -> None:
    groups = set(campaign["requirement_groups"])
    for entry in campaign["locations"]:
        if "requires" in entry:
            assert entry["requires"] in groups, entry["name"]


def test_chapter_gates_reference_real_groups(campaign: dict) -> None:
    groups = set(campaign["requirement_groups"])
    for chapter in campaign["chapters"]:
        for name in chapter["gates"].get("strict", []):
            assert name in ("longjump", "suit") or name in groups, chapter["key"]
        for name in chapter["gates"].get("always", []):
            # Equipment by key, or a group needed at every difficulty.
            assert name in ("longjump", "suit") or name in groups, chapter["key"]


# --- checkdata.txt must mirror campaign.json ------------------------------


def test_checkdata_has_every_location(campaign: dict, checkdata: list[list[str]]) -> None:
    generated = {int(r[1]): r[5] for r in checkdata if r[0] == "L"}
    expected = {entry["id"]: entry["name"] for entry in campaign["locations"]}
    assert generated == expected, "run: python tools/gen_checkdata.py"


def test_checkdata_has_every_chapter(campaign: dict, checkdata: list[list[str]]) -> None:
    generated = {r[2]: r[4].split(",") for r in checkdata if r[0] == "C"}
    expected = {chapter["key"]: chapter["maps"] for chapter in campaign["chapters"]}
    assert generated == expected, "run: python tools/gen_checkdata.py"


def test_checkdata_names_the_goal_chapter(campaign: dict, checkdata: list[list[str]]) -> None:
    """The game seals it on a count rather than on an item, so it has to know."""
    goals = [r[1] for r in checkdata if r[0] == "G"]
    assert goals == [campaign["goal_chapter"]], "run: python tools/gen_checkdata.py"


def test_checkdata_locked_classnames_map_to_real_items(
    campaign: dict, checkdata: list[list[str]]
) -> None:
    """Every gate names an item that can arrive, bar the deliberate exception."""
    from campaign_layout import UNRANDOMISED_WEAPON_LOCATIONS

    names = {item["name"] for item in campaign["items"]}
    unreachable = set(UNRANDOMISED_WEAPON_LOCATIONS)
    locked = [(r[1], r[2]) for r in checkdata if r[0] == "K"]
    assert locked
    for classname, item_name in locked:
        assert item_name in names or item_name in unreachable, classname


def test_the_crowbar_is_gated_but_starts_unlocked(
    campaign: dict, checkdata: list[list[str]]
) -> None:
    """Both, and that pair is the mechanism rather than a contradiction.

    Starting weapons are checked before gates, so whichever melee weapon starts
    the run is always yours; the crowbar is the default. The others are items,
    for seeds where Opposing Force's knife or wrench may start instead.
    """
    starting = {r[1] for r in checkdata if r[0] == "S"}
    locked = {r[1]: r[2] for r in checkdata if r[0] == "K"}

    assert "weapon_crowbar" in starting
    assert locked.get("weapon_crowbar") == "Crowbar"
    melee = {i["name"]: i for i in campaign["items"] if i.get("group") == "melee"}
    assert set(melee) == {"Crowbar", "Pipe Wrench", "Combat Knife"}
    assert locked.get("weapon_knife") == "Combat Knife"
    assert locked.get("weapon_pipewrench") == "Pipe Wrench"


def test_every_map_has_a_reached_location(campaign: dict) -> None:
    """One check per map is the backbone of the location set."""
    reached = {
        entry["map"] for entry in campaign["locations"]
        if entry["trigger"]["type"] == "map_reached"
    }
    all_maps = {m for chapter in campaign["chapters"] for m in chapter["maps"]}
    assert reached == all_maps


def test_checkdata_fields_contain_no_delimiters(checkdata: list[list[str]]) -> None:
    """A '|' inside a name would desync the parser on the game side."""
    for record in checkdata:
        assert all("|" not in field for field in record)


def test_some_mission_is_enterable_with_nothing(campaign: dict) -> None:
    """There must always be a legal starting mission.

    One mission is precollected, and every location in the game sits behind a
    mission entrance. If the only open mission were gated on a weapon or on the
    long jump module, sphere one would be empty and fill would have nowhere to
    put its first item.
    """
    ungated = [
        chapter for chapter in campaign["chapters"]
        if not chapter["is_goal"]
        and not chapter["gates"].get("strict")
        and not chapter["gates"].get("always")
    ]
    assert ungated, "every mission is gated; no seed can start"


def test_a_mission_survives_excluding_the_intro(campaign: dict) -> None:
    """`exclude_intro_missions` must not take the only legal start."""
    ungated = [
        chapter for chapter in campaign["chapters"]
        if not chapter["is_goal"]
        and chapter["key"] != campaign["intro_chapter"]
        and not chapter["gates"].get("strict")
        and not chapter["gates"].get("always")
    ]
    assert ungated, "no legal start once the intro is excluded"


# --- chargers -------------------------------------------------------------


def test_charger_triggers_are_keyed_by_position(campaign: dict) -> None:
    """Position, never brush model index.

    Valve recompiles single-player maps from time to time -- the anniversary
    update edited several -- and a recompile renumbers brush models, which would
    silently repoint every charger id in that map. The failure mode is chargers
    that quietly never fire, which is the hardest class of bug to notice.
    """
    chargers = [e for e in campaign["locations"] if e["trigger"]["type"] == "charger"]
    assert chargers

    for entry in chargers:
        trigger = entry["trigger"]
        assert trigger["classname"] in (
            "func_healthcharger",
            "func_recharge",
            # Xen's healing pools, which are the same location type: a
            # `trigger_hurt` with negative damage heals whatever touches it.
            "trigger_hurt",
        )
        assert "model" not in trigger, entry["name"]
        parts = trigger["at"].split()
        assert len(parts) == 3, entry["name"]
        for value in parts:
            assert value.lstrip("-").isdigit(), entry["name"]


def test_charger_keys_are_snapped_to_the_agreed_grid(campaign: dict) -> None:
    """Both halves round the same way or nothing ever matches."""
    from campaign_layout import CHARGER_POSITION_GRID

    for entry in campaign["locations"]:
        trigger = entry["trigger"]
        if trigger["type"] != "charger":
            continue
        for value in trigger["at"].split():
            assert int(value) % CHARGER_POSITION_GRID == 0, entry["name"]


def test_chargers_are_unique_within_a_map(campaign: dict) -> None:
    """Two units the game cannot tell apart would strand the second."""
    seen: set[tuple[str, str, str]] = set()
    for entry in campaign["locations"]:
        trigger = entry["trigger"]
        if trigger["type"] != "charger":
            continue
        key = (entry["map"], trigger["classname"], trigger["at"])
        assert key not in seen, entry["name"]
        seen.add(key)


def test_healing_pools_are_chargers_on_xen(campaign: dict) -> None:
    """Xen's pools are chargersanity checks, matched exactly like a wall unit.

    They are `trigger_hurt` brushes with negative damage, which is what makes
    `CBaseTrigger::HurtTouch` heal instead of hurt. Nowhere but Xen has one, and
    a `trigger_hurt` location appearing anywhere else would mean the sign test in
    `charger_unit` had stopped working and every lava pit in the game had become
    a check.
    """
    pools = [
        entry
        for entry in campaign["locations"]
        if entry["trigger"].get("classname") == "trigger_hurt"
    ]
    assert pools

    xen = {"c4a1", "c4a2", "c4a1a", "c4a3", "ba_xen1",
           # Opposing Force's: the Xen trip out of We Are Not Alone, Vicarious
           # Reality's and Worlds Collide's alien stretches, and Crush Depth's.
           "of3a1", "of3a4", "of4a1", "of6a4b"}
    # The displacer's Xen room, a prefab compiled into later maps and reached
    # only by its self-teleport, so gated on the Displacer.
    displacer_rooms = {"of4a1", "of5a1", "of5a2", "of6a1", "of6a4", "of6a4b"}
    for entry in pools:
        assert entry["trigger"]["type"] == "charger", entry["name"]
        assert "Healing Pool" in entry["name"], entry["name"]
        if entry.get("gates") == {"always": ["displacer"]}:
            assert entry["map"] in displacer_rooms | {"of3a4"}, entry["name"]
            continue
        assert entry["chapter"] in xen, entry["name"]


def test_a_charger_key_is_near_its_own_position(campaign: dict) -> None:
    """The rounded key has to be the same unit the position points at."""
    from campaign_layout import CHARGER_POSITION_GRID

    for entry in campaign["locations"]:
        trigger = entry["trigger"]
        if trigger["type"] != "charger":
            continue
        at = [int(v) for v in trigger["at"].split()]
        for rounded, exact in zip(at, entry["position"]):
            assert abs(rounded - exact) <= CHARGER_POSITION_GRID, entry["name"]


def test_checkdata_charger_args_are_classname_and_position(
    campaign: dict, checkdata: list[list[str]]
) -> None:
    """Exactly what the game builds from the entity a player pressed +use on."""
    generated = {int(r[1]): r[4] for r in checkdata if r[0] == "L" and r[3] == "charger"}
    expected = {
        entry["id"]: f"{entry['trigger']['classname']}@{entry['trigger']['at']}"
        for entry in campaign["locations"]
        if entry["trigger"]["type"] == "charger"
    }
    assert generated == expected, "run: python tools/gen_checkdata.py"


# --- weapons --------------------------------------------------------------


def test_every_weapon_has_exactly_one_first_pickup(campaign: dict) -> None:
    """One check per weapon for the whole run, at its earliest copy."""
    owner = {c["key"]: c["campaign"] for c in campaign["chapters"]}
    seen: set[tuple[str, str]] = set()
    for entry in campaign["locations"]:
        if entry["trigger"]["type"] != "weapon_pickup":
            continue
        # One per game: each has its own first shotgun.
        key = (owner[entry["chapter"]], ",".join(sorted(entry["trigger"]["classnames"])))
        assert key not in seen, entry["name"]
        seen.add(key)


def test_the_crowbar_is_a_location_but_never_an_item(campaign: dict) -> None:
    """You usually start with one; finding each game's own is still a check.

    Its item exists only for seeds where another melee weapon may start the
    run, and an item for the weapon that did start is never placed."""
    names = [
        entry["name"] for entry in campaign["locations"]
        if entry["trigger"]["type"] == "weapon_pickup"
        and "weapon_crowbar" in entry["trigger"]["classnames"]
    ]
    assert names == ["First Crowbar", "Blue Shift: First Crowbar"]


def test_first_pickups_are_at_the_earliest_map_holding_the_weapon(
    campaign: dict,
) -> None:
    """"Vanilla first location" is the whole point; a later map is a bug."""
    order = {
        map_name: (chapter["index"], position)
        for chapter in campaign["chapters"]
        for position, map_name in enumerate(chapter["maps"])
    }
    anchors = {
        entry["name"]: order[entry["map"]]
        for entry in campaign["locations"]
        if entry["trigger"]["type"] == "weapon_pickup"
    }
    # The crowbar and the glock are the first two weapons Half-Life hands over,
    # and the heavy weapons come much later.
    assert anchors["First Crowbar"] <= anchors["First Glock"]
    assert anchors["First Shotgun"] < anchors["First RPG"]
    assert anchors["First Glock"] < anchors["First Gluon Gun"]


def test_first_pickup_is_anchored_to_a_map_that_has_one(campaign: dict) -> None:
    """Logic hangs the check on this map, so a weapon had better be in it."""
    maps_by_chapter = {c["key"]: c["maps"] for c in campaign["chapters"]}

    for entry in campaign["locations"]:
        if entry["trigger"]["type"] != "weapon_pickup":
            continue
        assert entry["map"] in maps_by_chapter[entry["chapter"]], entry["name"]
        assert entry["trigger"]["map"] == entry["map"], entry["name"]


def test_both_spellings_of_a_weapon_unlock_together(campaign: dict) -> None:
    """Retail ships two classnames for a few weapons and its maps use both.

    Gating one spelling and not the other would leave half the pistols in the
    game refused for the whole run, or half of them free.
    """
    by_name = {entry["name"]: entry for entry in campaign["items"]}

    assert set(by_name["Glock"]["classnames"]) == {"weapon_glock", "weapon_9mmhandgun"}
    assert set(by_name["MP5"]["classnames"]) == {"weapon_mp5", "weapon_9mmAR"}
    assert set(by_name[".357 Magnum"]["classnames"]) == {"weapon_357", "weapon_python"}


def test_no_sven_only_weapon_survived_the_port(campaign: dict) -> None:
    """Sven Co-op's own spellings do not exist in retail and could never fire."""
    # `weapon_pipewrench` is real in Opposing Force, so it is not in this list.
    absent = {"weapon_m16", "weapon_medkit", "weapon_spanner"}

    for entry in campaign["items"]:
        assert not absent & set(entry.get("classnames", ())), entry["name"]
    for entry in campaign["locations"]:
        assert not absent & set(entry["trigger"].get("classnames", ())), entry["name"]


def test_optional_equipment_carries_the_classnames_it_gates(campaign: dict) -> None:
    """The client resolves item name -> classnames out of this data.

    `shuffle_longjump: false` is delivered to the game as the *classname* it
    should stop gating, not as an item the player owns, so the mapping has to be
    in campaign.json rather than assumed on either side.
    """
    optional = {
        entry["name"]: entry.get("classnames", ())
        for entry in campaign["items"]
        if entry.get("group") == "optional"
    }

    assert optional, "no optional equipment in the campaign data"
    # The flashlight items have no pickup: the game gates impulse 100 on them.
    pickupless = {"Flashlight", "Night Vision Goggles"}
    for name, classnames in optional.items():
        assert bool(classnames) != (name in pickupless), name


def test_optional_equipment_is_gated_by_classname(
    campaign: dict, checkdata: list[list[str]]
) -> None:
    """Ungating can only cancel a gate that exists in the first place."""
    gated = {record[1] for record in checkdata if record[0] == "K"}

    for entry in campaign["items"]:
        if entry.get("group") != "optional":
            continue
        for classname in entry["classnames"]:
            assert classname in gated, classname


# --- positions ------------------------------------------------------------


def test_placeable_locations_carry_a_position(campaign: dict) -> None:
    """`ap_find` can only point at a check that knows where it is.

    Chargers, weapon pickups and map events (the microwave) are somewhere;
    reaching a map or finishing a mission is not a place, so those carry nothing and `ap_find` says so.
    """
    # Anchored checks have no copy lying in the map: the Shock Roach is only
    # ever dropped by a shock trooper.
    anchored = {"Opposing Force: First Shock Roach"}
    for entry in campaign["locations"]:
        kind = entry["trigger"]["type"]
        if entry["name"] in anchored:
            assert "position" not in entry, entry["name"]
        elif (kind in ("charger", "weapon_pickup", "heal_pickup", "ammo_pickup",
                       "scientist", "barney", "soldier")
              or "fires" in entry["trigger"]):
            assert "position" in entry, entry["name"]
            assert len(entry["position"]) == 3, entry["name"]
            assert all(isinstance(v, int) for v in entry["position"]), entry["name"]
        else:
            assert "position" not in entry, entry["name"]


def test_checkdata_carries_the_same_positions(
    campaign: dict, checkdata: list[list[str]]
) -> None:
    generated = {
        int(r[1]): r[6] for r in checkdata if r[0] == "L" and len(r) >= 7
    }
    expected = {
        entry["id"]: " ".join(str(v) for v in entry["position"])
        for entry in campaign["locations"]
        if "position" in entry
    }
    assert generated == expected, "run: python tools/gen_checkdata.py"


def test_positions_are_inside_their_map(campaign: dict) -> None:
    """A charger at the origin usually means the brush lookup silently failed."""
    at_origin = [
        entry["name"] for entry in campaign["locations"]
        if entry.get("position") == [0, 0, 0]
    ]
    assert not at_origin, at_origin


# --- the shape of the campaign -------------------------------------------


def test_the_campaign_is_retail_half_life(campaign: dict) -> None:
    """Retail map names, not the Sven Co-op conversion's.

    A stray `hl_c07_a1` would mean the layout table was half-ported, and the
    generator would happily produce a world for maps this game does not have.
    """
    maps = [m for chapter in campaign["chapters"] for m in chapter["maps"]
            if chapter["campaign"] == "half_life"]
    assert maps[0] == "c0a0"
    assert maps[-1] == "c5a1"
    for map_name in maps:
        assert not map_name.startswith("hl_"), map_name


def test_the_hazard_course_is_not_in_the_campaign(campaign: dict) -> None:
    """A training course rather than a mission, and nothing changelevels to it."""
    maps = {m for chapter in campaign["chapters"] for m in chapter["maps"]}
    assert not any(m.startswith("t0a0") for m in maps)


def test_every_weapon_check_has_sources(campaign: dict) -> None:
    """Each "First ..." check names its anchor first, and every source is a map
    of one of that check's own game's missions."""
    chapters = {c["key"]: c for c in campaign["chapters"]}
    for entry in campaign["locations"]:
        if entry["trigger"]["type"] != "weapon_pickup":
            continue
        sources = entry["sources"]
        assert sources, entry["name"]
        assert sources[0]["map"] == entry["map"], entry["name"]
        assert sources[0]["chapter"] == entry["chapter"], entry["name"]
        for source in sources:
            chapter = chapters[source["chapter"]]
            assert source["map"] in chapter["maps"], entry["name"]
            assert chapter["campaign"] == chapters[entry["chapter"]]["campaign"]
            assert source.get("drop") in (None, "hostile", "ally"), entry["name"]
        # A check only an ally's drop reaches would leave seeds without
        # `ally_weapon_drops`; none does today, and the anchor is never one.
        assert sources[0].get("drop") != "ally", entry["name"]


def test_checkdata_sources_follow_their_location(checkdata: list[list[str]]) -> None:
    """The game files an `F` under the `L` right before it."""
    owner = None
    seen = 0
    for record in checkdata:
        if record[0] == "L":
            owner = record[1]
        elif record[0] == "F":
            assert record[1] == owner, record
            seen += 1
    assert seen


def released_locations() -> dict[str, dict[int, str]]:
    """`{tag: {id: name}}` for every released `campaign.json` git still has."""
    import subprocess

    try:
        tags = subprocess.run(["git", "-C", str(REPO), "tag", "--list", "v*"],
                              capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return {}
    found: dict[str, dict[int, str]] = {}
    for tag in tags:
        shown = subprocess.run(
            ["git", "-C", str(REPO), "show", f"{tag}:apworld/half_life/data/campaign.json"],
            capture_output=True, text=True,
        )
        if shown.returncode == 0:
            found[tag] = {l["id"]: l["name"] for l in json.loads(shown.stdout)["locations"]}
    return found


def test_released_seeds_keep_every_location(campaign: dict) -> None:
    """A seed from any release must still finish: every id it holds is either a
    live check or a legacy one the client sends for it."""
    sys.path.insert(0, str(REPO / "apworld" / "half_life"))
    from data.legacy import LEGACY_LOCATIONS

    releases = released_locations()
    if not releases:
        pytest.skip("no git history to compare against")
    live = {l["id"] for l in campaign["locations"]}
    for tag, locations in releases.items():
        lost = set(locations) - live - set(LEGACY_LOCATIONS)
        assert not lost, f"{tag}: {sorted(lost)}"


def test_legacy_locations_stay_reserved_and_out_of_new_seeds(campaign: dict) -> None:
    sys.path.insert(0, str(REPO / "apworld" / "half_life"))
    from data.legacy import LEGACY_LOCATIONS

    ids = json.loads((REPO / "apworld" / "half_life" / "data" / "ids.json").read_text())
    live = {l["id"] for l in campaign["locations"]}
    reached = {l["map"] for l in campaign["locations"]
               if l["trigger"]["type"] == "map_reached"}
    for location_id, (name, map_name) in LEGACY_LOCATIONS.items():
        assert location_id not in live, name
        assert location_id in ids["locations"].values(), name
        # Sent once this map's "Reached" check is in, so it must have one.
        assert map_name in reached, name


def test_legacy_names_stay_free_in_the_datapackage(campaign: dict) -> None:
    """A removed check keeps its old name in the datapackage, so no live check
    may take it, as renumbering the rest of its group once did."""
    sys.path.insert(0, str(REPO / "apworld" / "half_life"))
    from data.legacy import LEGACY_LOCATIONS

    live = {l["name"] for l in campaign["locations"]}
    names = [name for name, _ in LEGACY_LOCATIONS.values()]
    assert not live & set(names)
    assert len(names) == len(set(names))


def test_confirmed_copies_are_sources(campaign: dict) -> None:
    """A confirmation naming no source is a typo the harness would never catch."""
    from campaigns import KNOWN_CAMPAIGNS

    sources = set()
    for entry in campaign["locations"]:
        for source in entry.get("sources", ()):
            sources.add((entry["name"], source["map"]))
            if "position" in source:
                at = " ".join(str(v) for v in source["position"])
                sources.add((entry["name"], f"{source['map']}@{at}"))
    for c in KNOWN_CAMPAIGNS:
        for item, keys in c.confirmed_copies.items():
            for key in keys:
                assert (c.display(f"First {item}"), key) in sources, (item, key)
        # And nothing excluded is still a way in.
        for item, keys in c.unreachable_copies.items():
            for key in keys:
                assert (c.display(f"First {item}"), key) not in sources, (item, key)


def test_npc_checks_mark_mission_failures(campaign: dict) -> None:
    # NPCs whose death reloads the game, found by following their harm
    # trigger. Each is marked critical, behind `include_critical_npcs`, and
    # nothing else is. (of3a4's `duketakemforever` is one, but shares a check
    # with a copy that dies safely, so that check is not.)
    failures = {("c2a5f", "barney1"), ("c3a2", "scientist_c3a2"), ("c3a2d", "thesci"),
                ("ba_yard5a", "dr_rosenberg"),
                ("ba_security2", "barney_admin"), ("ba_maint", "bob")}
    npcs = [l for l in campaign["locations"] if l["trigger"]["type"] in ("scientist", "barney", "soldier")]
    present = {(l["map"], l["trigger"].get("targetname")) for l in npcs}
    critical = {(l["map"], l["trigger"].get("targetname")) for l in npcs
                if l["trigger"].get("critical")}
    assert failures <= critical
    # The retinal scanner scientist only opens a door when he dies: a check.
    assert ("c1a0c", "console_guy") in present or not any(
        c["key"] == "c1a0" for c in campaign["chapters"])


def test_npc_checks_have_unique_keys(campaign: dict) -> None:
    seen = set()
    for l in campaign["locations"]:
        t = l["trigger"]
        if t["type"] in ("scientist", "barney", "soldier"):
            # A death the map only stages is keyed by the event that is it.
            key = ((l["map"], t["type"], t["fires"]) if "fires" in t
                   else (l["map"], t["classname"], t["at"], t.get("ordinal", 1)))
            assert key not in seen, l["name"]
            seen.add(key)


def test_intro_npcs_need_a_gun(campaign: dict) -> None:
    intro = {"c0a0", "ba_tram1"}
    for l in campaign["locations"]:
        if l["trigger"]["type"] in ("scientist", "barney", "soldier") and l["chapter"] in intro:
            assert l.get("gates") == {"always": ["ranged"]}, l["name"]
