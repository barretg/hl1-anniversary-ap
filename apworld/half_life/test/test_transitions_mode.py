"""Transitions mode generation (TRANSITION_RANDO.md 9.2 step 5).

No chapter is supported yet, so each case patches a supported set in for the
length of its generation, and lists its chapters explicitly. The default
world tests (everything reachable with all items, something reachable with
none, a fill that completes) run on each.
"""

import unittest
from unittest import mock

from . import HalfLifeTestBase
from ..transitions import ENDING_MAPS, TRANSITIONS_BY_ID, Plan

FIRST_STEP = ["Anomalous Materials", "Nihilanth"]
SEVERAL = ["Anomalous Materials", "Unforeseen Consequences", "Office Complex",
           "We've Got Hostiles", "Power Up", "Nihilanth"]
SUPPORTED = {"half_life": [
    "Anomalous Materials", "Unforeseen Consequences", "Office Complex",
    "We've Got Hostiles", "Power Up", "Nihilanth"],
    "opposing_force": [], "blue_shift": []}
CAMPAIGN = [
    "Anomalous Materials", "Unforeseen Consequences", "Office Complex",
    "We've Got Hostiles", "Blast Pit", "Power Up", "On A Rail", "Apprehension",
    "Residue Processing", "Questionable Ethics", "Surface Tension",
    "Forget About Freeman", "Lambda Core", "Xen", "Gonarch's Lair", "Interloper",
    "Nihilanth"]


class TransitionsTestBase(HalfLifeTestBase):
    chapters: list[str] = FIRST_STEP
    shuffle = "total"
    difficulty = "standard"
    reverse = False
    # The suit, the long jump and the flashlight are in the pool.
    equipment = False

    def setUp(self) -> None:
        supported = dict(SUPPORTED, half_life=sorted(set(SUPPORTED["half_life"] + self.chapters)))
        patch = mock.patch.dict("worlds.half_life.SUPPORTED_CHAPTER_NAMES", supported)
        patch.start()
        self.addCleanup(patch.stop)
        self.options = {"progression_mode": "transitions", "map_shuffle": self.shuffle,
                        "generation_difficulty": self.difficulty,
                        "allow_reverse": self.reverse,
                        "shuffle_hev_suit": self.equipment,
                        "shuffle_longjump": self.equipment,
                        "shuffle_flashlight": self.equipment,
                        "half_life_chapters": self.chapters}
        super().setUp()

    @property
    def plan(self) -> Plan:
        return self.world.transition_plan

    def test_every_transition_is_accounted_for_once(self) -> None:
        plan = self.plan
        seen: list[str] = [t for pair in plan.pairs for t in pair]
        seen += plan.inert + list(plan.one_way)
        self.assertEqual(sorted(seen), sorted(plan.pool))
        for tid in plan.pool:
            self.assertNotIn(TRANSITIONS_BY_ID[tid]["to"], ENDING_MAPS)

    def test_every_exit_is_connected(self) -> None:
        for tid, exit_ in self.world.transition_exits.items():
            self.assertIsNotNone(exit_.connected_region, tid)

    def test_no_unlock_items(self) -> None:
        names = {item.name for item in self.multiworld.itempool}
        self.assertFalse(any(name.endswith("Unlock") for name in names))

    def test_slot_data_names_the_world(self) -> None:
        data = self.world.fill_slot_data()
        self.assertEqual(data["progression_mode"], "transitions")
        self.assertEqual(data["start_map"], self.plan.start_map)
        self.assertIn(data["final_boss"], self.plan.bosses)
        for a, b in data["transition_pairs"]:
            self.assertNotEqual(TRANSITIONS_BY_ID[a].get("partner"), b)


class TestFirstStepOff(TransitionsTestBase):
    shuffle = "off"


class TestFirstStepArea(TransitionsTestBase):
    shuffle = "area"


class TestFirstStepChapterMaps(TransitionsTestBase):
    shuffle = "chapter_maps"


class TestFirstStepTotal(TransitionsTestBase):
    shuffle = "total"

    def test_start_is_the_first_map(self) -> None:
        self.assertEqual(self.plan.start_map, "c1a0")
        self.assertIn("c1a0:0", self.plan.inert)


class TestSeveralTotal(TransitionsTestBase):
    chapters = SEVERAL
    shuffle = "total"


class TestSeveralChapterMaps(TransitionsTestBase):
    chapters = SEVERAL
    shuffle = "chapter_maps"

    def test_chapters_keep_their_own_maps_inside(self) -> None:
        from ..transitions import MAP_CHAPTER, cross_chapter
        for a, b in self.plan.pairs:
            ta, tb = TRANSITIONS_BY_ID[a], TRANSITIONS_BY_ID[b]
            if not cross_chapter(ta) and not cross_chapter(tb):
                self.assertEqual(MAP_CHAPTER[ta["map"]], MAP_CHAPTER[tb["map"]], (a, b))


class TestSeveralTotalReverse(TransitionsTestBase):
    chapters = SEVERAL
    reverse = True


class TestSeveralAreaReverse(TransitionsTestBase):
    chapters = SEVERAL
    shuffle = "area"
    reverse = True


class TestSeveralChaotic(TransitionsTestBase):
    chapters = SEVERAL
    shuffle = "total"
    difficulty = "chaotic"


class TestSeveralTotalEquipment(TransitionsTestBase):
    chapters = SEVERAL
    equipment = True


class TestCampaignArea(TransitionsTestBase):
    chapters = CAMPAIGN
    shuffle = "area"


class TestCampaignTotal(TransitionsTestBase):
    chapters = CAMPAIGN


class EquipmentInThePool:
    def test_equipment_is_shuffled(self) -> None:
        self.assertEqual(self.world.fill_slot_data()["shuffled_equipment"],
                         ["Flashlight", "HEV Suit", "Long Jump Module"])


class TestCampaignAreaEquipment(EquipmentInThePool, TransitionsTestBase):
    chapters = CAMPAIGN
    shuffle = "area"
    equipment = True


class TestCampaignChapterMapsEquipment(EquipmentInThePool, TransitionsTestBase):
    chapters = CAMPAIGN
    shuffle = "chapter_maps"
    equipment = True


class TestCampaignTotalEquipment(EquipmentInThePool, TransitionsTestBase):
    chapters = CAMPAIGN
    equipment = True


class TestCampaignTotalReverseEquipment(EquipmentInThePool, TransitionsTestBase):
    chapters = CAMPAIGN
    reverse = True
    equipment = True


class TestCampaignChaoticEquipment(EquipmentInThePool, TransitionsTestBase):
    chapters = CAMPAIGN
    difficulty = "chaotic"
    equipment = True


def tracker_rebuild(test: HalfLifeTestBase):
    """The world Universal Tracker makes from the seed's slot data, every option
    of its own left at the default."""
    from argparse import Namespace

    from BaseClasses import CollectionState, MultiWorld
    from test.general import gen_steps
    from worlds import AutoWorld

    multiworld = MultiWorld(1)
    multiworld.game[1] = test.game
    multiworld.player_name = {1: "Tester"}
    multiworld.set_seed(12345)
    args = Namespace()
    for name, option in test.world.options_dataclass.type_hints.items():
        setattr(args, name, {1: option.from_any(option.default)})
    multiworld.set_options(args)
    multiworld.re_gen_passthrough = {test.game: test.world.fill_slot_data()}
    multiworld.state = CollectionState(multiworld)
    for step in gen_steps:
        if step == "pre_fill":
            break
        AutoWorld.call_all(multiworld, step)
    return multiworld.worlds[1]


def in_logic(world, names: list[str]) -> set[str]:
    """What a player holding exactly these items can reach."""
    from BaseClasses import CollectionState

    state = CollectionState(world.multiworld)
    for name in names:
        state.collect(world.create_item(name), prevent_sweep=True)
    state.sweep_for_advancements()
    return {loc.name for loc in world.multiworld.get_locations(1) if loc.can_reach(state)}


class TrackerLogicMatches:
    """The rebuilt world agrees with the seed as its items come in one by one."""

    def test_the_tracker_has_the_same_logic(self) -> None:
        again = tracker_rebuild(self)
        self.assertEqual(again.available_item_names, self.world.available_item_names)
        self.assertEqual(again.vanilla_placements, self.world.vanilla_placements)
        items = sorted(i.name for i in self.multiworld.itempool if i.advancement)
        for held in range(len(items) + 1):
            self.assertEqual(in_logic(again, items[:held]),
                             in_logic(self.world, items[:held]), items[:held])


class TestTrackerRebuildsThePairs(TrackerLogicMatches, TransitionsTestBase):
    chapters = SEVERAL
    shuffle = "total"

    def test_passthrough_connects_the_same_way(self) -> None:
        again = tracker_rebuild(self)
        self.assertEqual(again.transition_plan.start_map, self.plan.start_map)
        mine = {tid: e.connected_region.name for tid, e in self.world.transition_exits.items()}
        theirs = {tid: e.connected_region.name for tid, e in again.transition_exits.items()}
        self.assertEqual(mine, theirs)


class TestTrackerCampaignEquipment(TrackerLogicMatches, TransitionsTestBase):
    chapters = CAMPAIGN
    shuffle = "total"
    equipment = True


class TestTrackerHubLoose(TrackerLogicMatches, HalfLifeTestBase):
    options = {"logic_difficulty": "loose", "shuffle_hev_suit": True,
               "shuffle_longjump": True, "shuffle_flashlight": True}


class TestTrackerHubStrict(TrackerLogicMatches, HalfLifeTestBase):
    options = {"logic_difficulty": "strict", "shuffle_hev_suit": False,
               "shuffle_longjump": False, "shuffle_flashlight": False}


class TestWayBack(unittest.TestCase):
    """A one-way edge's reverse (3.3): free with a teleporter, absent with
    another route back, and gated on the item that crosses it back."""

    def world(self, pool: set[str]):
        from types import SimpleNamespace

        from ..options import LogicDifficulty
        return SimpleNamespace(player=1, available_item_names=pool, options=SimpleNamespace(
            logic_difficulty=SimpleNamespace(value=LogicDifficulty.option_loose)))

    def test_each_way_back(self) -> None:
        from ..transitions import way_back_rule

        world = self.world({"Long Jump Module"})
        edge = {"from": "a", "to": "b", "one_way": True}
        self.assertIsNone(way_back_rule(world, edge))
        self.assertIs(way_back_rule(world, dict(edge, way_back="alt")), False)
        rule = way_back_rule(world, dict(edge, way_back="item", back=["longjump"]))
        has = mock.Mock(**{"has_any.return_value": True})
        lacks = mock.Mock(**{"has_any.return_value": False})
        self.assertTrue(rule(has))
        self.assertFalse(rule(lacks))

    def test_an_item_not_in_the_pool_crosses_nothing_back(self) -> None:
        from ..transitions import way_back_rule

        edge = {"from": "a", "to": "b", "one_way": True, "way_back": "item", "back": ["longjump"]}
        self.assertIs(way_back_rule(self.world(set()), edge), False)
