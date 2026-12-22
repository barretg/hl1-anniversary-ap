"""The client's reading of slot data, old seeds and new.

A seed generated before Opposing Force and Blue Shift existed has none of the
new keys, and must play exactly as it did: Half-Life alone, one finale.
"""

import asyncio
import logging
import unittest
from types import SimpleNamespace

from ..client.launcher import (
    HALF_LIFE, HalfLifeCommandProcessor, HalfLifeContext, load_campaign, outgoing_chat,
)


def context() -> HalfLifeContext:
    """The client's state without a connection, a window or a game folder."""
    ctx = HalfLifeContext.__new__(HalfLifeContext)
    ctx.campaign = load_campaign()
    ctx.game_dir = ""
    ctx.goal_chapter = ctx.campaign["goal_chapter"]
    ctx.campaign_of_chapter = {
        c["key"]: c.get("campaign", HALF_LIFE) for c in ctx.campaign["chapters"]
    }
    ctx.missions_required = 17
    ctx.campaigns = [HALF_LIFE]
    ctx.goal_chapters = {HALF_LIFE: ctx.goal_chapter}
    ctx.missions_required_by_campaign = {HALF_LIFE: 17}
    ctx.starting_weapons = ["weapon_crowbar"]
    ctx.death_link_amnesty = 4
    ctx.viewmodel_hands = ""
    ctx.ally_weapon_drops = False
    ctx.completed_missions = set()
    ctx.played_missions = set()
    ctx.unlocked_chapters = set()
    ctx.unlocked_items = set()
    ctx.air_accelerate_received = 0
    ctx.force_melee_throw = False
    ctx.item_by_id = {entry["id"]: entry for entry in ctx.campaign["items"]}
    ctx.bridge = None
    ctx.announced = set()
    return ctx


# Slot data exactly as a seed from before this update wrote it.
OLD_SLOT_DATA = {
    "missions_required": 17,
    "goal_chapter": "c4a3",
    "starting_chapters": ["c1a0"],
    "excluded_chapters": ["c0a0"],
    "excluded_triggers": [],
    "starting_weapons": ["weapon_crowbar"],
    "death_link": False,
    "death_link_amnesty": 4,
    "ammo_relief": False,
    "shuffle_hev_suit": True,
    "shuffle_longjump": False,
    "placed_at_vanilla": ["Long Jump Module"],
}

HALF_LIFE_CHAPTERS = 18


class TestOldSeed(unittest.TestCase):
    def setUp(self) -> None:
        self.ctx = context()
        self.ctx.apply_slot_data(OLD_SLOT_DATA)

    def test_it_is_half_life_alone(self) -> None:
        self.assertEqual(self.ctx.campaigns, [HALF_LIFE])
        self.assertEqual(self.ctx.goal_chapters, {HALF_LIFE: "c4a3"})

    def test_the_other_games_are_not_in_the_seed(self) -> None:
        others = {
            c["key"] for c in self.ctx.campaign["chapters"]
            if c.get("campaign", HALF_LIFE) != HALF_LIFE
        }
        self.assertTrue(others)
        self.assertTrue(others <= self.ctx.excluded_chapters)
        self.assertIn("c0a0", self.ctx.excluded_chapters)

    def test_the_finale_opens_on_seventeen_half_life_missions(self) -> None:
        keys = [c["key"] for c in self.ctx.campaign["chapters"]][:HALF_LIFE_CHAPTERS]
        self.ctx.completed_missions = set(keys[:16])
        self.assertFalse(self.ctx.goal_open)
        self.assertNotIn("c4a3", self.ctx.open_chapters)
        self.ctx.completed_missions = set(keys[:17])
        self.assertTrue(self.ctx.goal_open)
        self.assertIn("c4a3", self.ctx.open_chapters)

    def test_finishing_nihilanth_wins(self) -> None:
        self.assertFalse(self.ctx.run_complete)
        self.ctx.completed_missions.add("c4a3")
        self.assertTrue(self.ctx.run_complete)

    def test_the_suit_is_still_the_only_armour_gate(self) -> None:
        # Shuffled suit: nothing granted up front, as before.
        self.assertNotIn("HEV Suit", self.ctx.always_unlocked)

    def test_ally_drops_stay_off(self) -> None:
        self.assertFalse(self.ctx.ally_weapon_drops)

    def test_butterfingers_still_reissues(self) -> None:
        self.assertTrue(self.ctx.butterfingers_reissue)

    def test_air_acceleration_is_left_to_the_game(self) -> None:
        self.assertIsNone(self.ctx.air_acceleration)
        self.assertEqual(self.ctx.air_accelerate, -1)

    def test_the_flashlight_works_as_before(self) -> None:
        self.assertTrue({"Flashlight", "Night Vision Goggles"} <= self.ctx.always_unlocked)
        self.assertNotIn("Melee Throw", self.ctx.always_unlocked)


class TestSvenShapedSlotData(unittest.TestCase):
    """The Sven world's spellings read the same, so one parser serves both."""

    def setUp(self) -> None:
        self.ctx = context()
        self.ctx.apply_slot_data({
            **OLD_SLOT_DATA,
            "campaigns": [HALF_LIFE, "opposing_force"],
            "goal_chapters": ["c4a3", "of6a4b"],
            "campaign_missions_required": {HALF_LIFE: 2, "opposing_force": 1},
        })

    def test_a_list_of_finales_maps_to_their_games(self) -> None:
        self.assertEqual(self.ctx.goal_chapters,
                         {HALF_LIFE: "c4a3", "opposing_force": "of6a4b"})

    def test_the_other_seal_name_is_read(self) -> None:
        self.assertEqual(self.ctx.missions_required_by_campaign,
                         {HALF_LIFE: 2, "opposing_force": 1})


class TestEveryGameSeed(unittest.TestCase):
    def setUp(self) -> None:
        self.ctx = context()
        self.ctx.apply_slot_data({
            **OLD_SLOT_DATA,
            "campaigns": [HALF_LIFE, "opposing_force", "blue_shift"],
            "goal_chapters": {HALF_LIFE: "c4a3", "opposing_force": "of6a4b",
                              "blue_shift": "ba_teleport2"},
            "missions_required_by_campaign": {HALF_LIFE: 1, "opposing_force": 1,
                                              "blue_shift": 1},
            "viewmodel_style": "always_barney",
            "ally_weapon_drops": True,
            "butterfingers_reissue": False,
        })

    def test_each_seal_counts_its_own_game(self) -> None:
        self.ctx.completed_missions = {"of1a1"}
        self.assertIn("of6a4b", self.ctx.open_chapters)
        self.assertNotIn("c4a3", self.ctx.open_chapters)
        self.assertNotIn("ba_teleport2", self.ctx.open_chapters)

    def test_the_run_needs_every_finale(self) -> None:
        self.ctx.completed_missions = {"c4a3", "of6a4b"}
        self.assertFalse(self.ctx.run_complete)
        self.ctx.completed_missions.add("ba_teleport2")
        self.assertTrue(self.ctx.run_complete)

    def test_presentation_option(self) -> None:
        self.assertEqual(self.ctx.viewmodel_hands, "blue_shift")

    def test_ally_drops_reach_the_game(self) -> None:
        self.assertTrue(self.ctx.ally_weapon_drops)

    def test_butterfingers_reissue_reaches_the_game(self) -> None:
        self.assertFalse(self.ctx.butterfingers_reissue)


class TestReceivedAbilities(unittest.TestCase):
    def setUp(self) -> None:
        self.ctx = context()
        self.ctx.apply_slot_data({**OLD_SLOT_DATA, "air_acceleration": [10, 100]})
        self.ids = {entry["name"]: entry["id"] for entry in self.ctx.campaign["items"]}

    def test_melee_throw_is_held(self) -> None:
        self.ctx.apply_item(self.ids["Melee Throw"])
        self.assertIn("Melee Throw", self.ctx.held_item_names)

    def test_air_acceleration_climbs_one_step_per_copy(self) -> None:
        self.assertEqual(self.ctx.air_accelerate, 10)
        self.ctx.apply_item(self.ids["Progressive Air Acceleration"])
        self.assertEqual(self.ctx.air_accelerate, 12)
        for _ in range(30):
            self.ctx.apply_item(self.ids["Progressive Air Acceleration"])
        self.assertEqual(self.ctx.air_accelerate, 100)
        self.assertNotIn("Progressive Air Acceleration", self.ctx.held_item_names)


class TestForceMeleeThrow(unittest.TestCase):
    """`/force_melee_throw` turns the throw on for seeds without the item."""

    def force(self, ctx: HalfLifeContext) -> None:
        processor = HalfLifeCommandProcessor.__new__(HalfLifeCommandProcessor)
        processor.ctx = ctx
        processor._cmd_force_melee_throw()

    def test_an_old_seed_can_turn_it_on_and_off(self) -> None:
        ctx = context()
        ctx.apply_slot_data(OLD_SLOT_DATA)
        self.assertNotIn("Melee Throw", ctx.held_item_names)
        self.force(ctx)
        self.assertIn("Melee Throw", ctx.held_item_names)
        self.force(ctx)
        self.assertNotIn("Melee Throw", ctx.held_item_names)

    def test_a_seed_with_the_item_must_find_it(self) -> None:
        ctx = context()
        ctx.apply_slot_data({**OLD_SLOT_DATA, "melee_throw": True})
        self.force(ctx)
        self.assertNotIn("Melee Throw", ctx.held_item_names)


class TestMissingGameWarning(unittest.TestCase):
    """What the client says about a seed's games this install cannot load."""

    def setUp(self) -> None:
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "valve/maps").mkdir(parents=True)
        (self.root / "valve/maps/c0a0.bsp").write_bytes(b"")
        (self.root / "gearbox/maps").mkdir(parents=True)
        (self.root / "gearbox/maps/of1a1.bsp").write_bytes(b"")
        self.ctx = context()
        self.ctx.game_dir = str(self.root)
        self.ctx.campaigns = [HALF_LIFE, "opposing_force", "blue_shift"]

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def warnings(self) -> str:
        with self.assertLogs("Client", level="WARNING") as logs:
            self.ctx.warn_missing_games()
            logging.getLogger("Client").warning("end")
        return "\n".join(logs.output)

    def write_installed(self, of: str) -> None:
        store = self.root / "hlap/archipelago"
        store.mkdir(parents=True, exist_ok=True)
        (store / "installed.txt").write_text(
            f"I|half_life|valve|installed\nI|opposing_force|gearbox|{of}\n"
            "I|blue_shift|bshift|missing\n")

    def test_before_any_install_the_files_decide(self) -> None:
        out = self.warnings()
        self.assertNotIn("Opposing Force", out)
        self.assertIn("Blue Shift, which is not installed", out)

    def test_owned_but_not_linked_asks_for_install(self) -> None:
        self.write_installed("missing")
        self.assertIn("Opposing Force, which is installed but was not linked", self.warnings())

    def test_linked_says_nothing(self) -> None:
        self.write_installed("installed")
        self.assertNotIn("Opposing Force", self.warnings())


class TestLegacyChecks(unittest.TestCase):
    """A check a later release removed, still in an older seed, is sent for the
    player once they have reached the map it was on."""

    REMOVED = 7760052  # We've Got Hostiles, Part 2 (c1a3d)

    def setUp(self) -> None:
        self.ctx = context()
        self.ctx.legacy_sent = set()
        self.ctx.legacy_sources = {}
        self.ctx.reached_id_by_map = {
            entry["map"]: entry["id"] for entry in self.ctx.campaign["locations"]
            if entry["trigger"]["type"] == "map_reached"
        }
        self.reached = self.ctx.reached_id_by_map["c1a3d"]
        self.ctx.checked_locations = set()
        self.ctx.missing_locations = {self.REMOVED, self.reached}

    def test_not_before_the_map_is_reached(self) -> None:
        self.assertEqual(self.ctx.legacy_checks_due([]), [])

    def test_on_reaching_the_map(self) -> None:
        self.assertEqual(self.ctx.legacy_checks_due([self.reached]), [self.REMOVED])

    def test_on_connect_when_reached_long_ago(self) -> None:
        self.ctx.checked_locations = {self.reached}
        self.assertEqual(self.ctx.legacy_checks_due([]), [self.REMOVED])

    def test_once(self) -> None:
        self.ctx.legacy_sent = {self.REMOVED}
        self.assertEqual(self.ctx.legacy_checks_due([self.reached]), [])

    def test_never_for_a_seed_without_it(self) -> None:
        self.ctx.missing_locations = {self.reached}
        self.assertEqual(self.ctx.legacy_checks_due([self.reached]), [])


class TestLegacySources(unittest.TestCase):
    """Lambda Core's suit counted toward First HEV Suit in older seeds only, so
    only they get the check on reaching that map."""

    SUIT = 7760240

    def setUp(self) -> None:
        self.ctx = context()
        self.ctx.legacy_sent = set()
        self.ctx.reached_id_by_map = {
            entry["map"]: entry["id"] for entry in self.ctx.campaign["locations"]
            if entry["trigger"]["type"] == "map_reached"
        }
        self.reached = self.ctx.reached_id_by_map["c3a2d"]
        self.ctx.checked_locations = set()
        self.ctx.missing_locations = {self.SUIT, self.reached}

    def test_old_seed(self) -> None:
        self.ctx.apply_slot_data({})
        self.assertEqual(self.ctx.legacy_checks_due([]), [])
        self.assertEqual(self.ctx.legacy_checks_due([self.reached]), [self.SUIT])

    def test_new_seed(self) -> None:
        self.ctx.apply_slot_data({"lambda_core_suit": False})
        self.assertEqual(self.ctx.legacy_checks_due([self.reached]), [])


class TestOutgoingChat(unittest.TestCase):
    """Game chat goes out as one `Say`, without the player's name in front."""

    def test_the_text_alone(self) -> None:
        self.assertEqual(outgoing_chat(["Gordon", "hello"]), {"cmd": "Say", "text": "hello"})

    def test_an_empty_line_sends_nothing(self) -> None:
        self.assertIsNone(outgoing_chat(["Gordon", "  "]))
        self.assertIsNone(outgoing_chat(["Gordon"]))


class FakeBridge:
    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def queue_event(self, kind: str, payload: str) -> None:
        self.events.append((kind, payload))


class TestDeathReport(unittest.TestCase):
    """A death that goes out as a DeathLink is confirmed in the game."""

    def setUp(self) -> None:
        self.ctx = context()
        self.ctx.bridge = FakeBridge()
        self.ctx.death_link_enabled = True
        self.ctx.server = SimpleNamespace(socket=SimpleNamespace(closed=False))
        self.sent: list[str] = []

        async def send_death(cause: str = "") -> None:
            self.sent.append(cause)

        self.ctx.send_death = send_death

    def report(self, *args: str) -> None:
        asyncio.run(self.ctx.report_death(list(args)))

    def test_a_sent_deathlink_is_announced(self) -> None:
        self.report("Freeman", "a headcrab", "0")
        self.assertEqual(self.sent, ["Freeman died to a headcrab."])
        self.assertEqual(self.ctx.bridge.events, [("CHAT", "DeathLink sent.")])

    def test_a_forgiven_death_sends_nothing(self) -> None:
        self.report("Freeman", "a headcrab", "1")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.ctx.bridge.events, [])

    def test_offline_claims_nothing(self) -> None:
        self.ctx.server = None
        self.report("Freeman", "a headcrab", "0")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.ctx.bridge.events, [])

    def test_deathlink_off_sends_nothing(self) -> None:
        self.ctx.death_link_enabled = False
        self.report("Freeman", "a headcrab", "0")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.ctx.bridge.events, [])


class TestSentLine(unittest.TestCase):
    """A check says in the game what it held, from the scout."""

    def test_from_the_scout(self) -> None:
        from NetUtils import NetworkItem

        ctx = context()
        ctx.bridge = FakeBridge()
        ctx.slot = 1
        ctx.player_names = {1: "Gordon", 2: "Al|yx"}
        ctx.locations_info = {100: NetworkItem(10, 100, 1, 0),
                              200: NetworkItem(20, 200, 2, 0)}
        ctx.item_names = SimpleNamespace(
            lookup_in_slot=lambda code, slot: {10: "Shotgun", 20: "Hook|shot"}[code])
        for location_id in (100, 200, 100, 300):  # a resend, and one never scouted
            ctx.announce_sent(location_id)
        self.assertEqual(ctx.bridge.events, [("CHAT", "Sent Shotgun to yourself"),
                                             ("CHAT", "Sent Hook/shot to Al/yx")])


class TestSlotChange(unittest.TestCase):
    """Finished missions belong to one slot, not to the client run."""

    def setUp(self) -> None:
        self.ctx = context()
        self.ctx.legacy_sent = set()
        self.ctx.goal_sent = False
        self.ctx.state_slot = ""
        self.ctx.checked_locations = set()
        self.ctx.seed_name = "seed-a"
        self.ctx.slot = 1
        self.ctx.forget_other_slot()
        self.ctx.completed_missions.update({"c4a1", "c4a2"})
        self.ctx.goal_sent = True

    def test_a_reconnect_keeps_them(self) -> None:
        self.ctx.forget_other_slot()
        self.assertEqual(self.ctx.completed_missions, {"c4a1", "c4a2"})
        self.assertTrue(self.ctx.goal_sent)

    def test_another_slot_starts_empty(self) -> None:
        self.ctx.slot = 2
        self.ctx.forget_other_slot()
        self.assertEqual(self.ctx.completed_missions, set())
        self.assertFalse(self.ctx.goal_sent)

    def test_another_seed_starts_empty(self) -> None:
        self.ctx.seed_name = "seed-b"
        self.ctx.forget_other_slot()
        self.assertEqual(self.ctx.completed_missions, set())


class TestTransitionsSeed(unittest.TestCase):
    """A transitions mode seed: the world is walked, so every included chapter
    is open, and its pairing reaches the game. A hub seed has none of it."""

    SLOT_DATA = dict(OLD_SLOT_DATA, **{
        "progression_mode": "transitions",
        "map_shuffle": "total",
        "start_map": "c1a0",
        "transition_chapters": ["c1a0", "c4a3"],
        "excluded_chapters": [c["key"] for c in load_campaign()["chapters"]
                              if c["key"] not in ("c1a0", "c4a3")],
        "transition_pairs": [["c1a0:1", "c4a3:0"]],
    })

    def setUp(self) -> None:
        self.ctx = context()

    def test_a_hub_seed_has_no_transitions(self) -> None:
        self.ctx.apply_slot_data(OLD_SLOT_DATA)
        self.assertIsNone(self.ctx.transitions)

    def test_every_included_chapter_is_open(self) -> None:
        self.ctx.apply_slot_data(self.SLOT_DATA)
        self.assertEqual(self.ctx.open_chapters, {"c1a0", "c4a3"})

    def test_the_pairing_is_kept_for_the_game(self) -> None:
        self.ctx.apply_slot_data(self.SLOT_DATA)
        self.assertEqual(self.ctx.transitions["transition_pairs"], [["c1a0:1", "c4a3:0"]])


class TestRemoteCompletions(unittest.TestCase):
    """A completion the server has but this machine never played is remote."""

    def setUp(self) -> None:
        import tempfile
        from pathlib import Path

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Path(self.tmp.name)
        self.ctx = self.fresh()
        self.office = next(
            entry["id"] for entry in self.ctx.campaign["locations"]
            if entry["trigger"]["type"] == "chapter_complete" and entry["chapter"] == "c1a2"
        )

    def fresh(self) -> HalfLifeContext:
        ctx = context()
        ctx.bridge = SimpleNamespace(dir=self.store)
        ctx.legacy_sent = set()
        ctx.goal_sent = False
        ctx.state_slot = ""
        ctx.checked_locations = set()
        return ctx

    def connect(self, ctx: HalfLifeContext, seed: str = "A") -> None:
        ctx.seed_name, ctx.slot = seed, 1
        ctx.forget_other_slot()
        ctx.resume_played_missions()

    def test_a_mission_finished_here_is_not_remote(self) -> None:
        self.connect(self.ctx)
        self.ctx.finished_here("c1a2")
        self.ctx.checked_locations = {self.office}
        self.ctx.sync_completed_missions()
        self.assertEqual(self.ctx.remote_completed, set())
        ctx = self.fresh()
        ctx.checked_locations = {self.office}
        self.connect(ctx)
        self.assertEqual(ctx.remote_completed, set())

    def test_a_collected_mission_is_remote(self) -> None:
        self.connect(self.ctx)
        self.ctx.checked_locations = {self.office}
        self.ctx.sync_completed_missions()
        self.assertEqual(self.ctx.remote_completed, {"c1a2"})
        # Played to its end after all: complete here too.
        self.ctx.finished_here("c1a2")
        self.assertEqual(self.ctx.remote_completed, set())

    def test_new_run_forgets_local_completions(self) -> None:
        self.connect(self.ctx)
        self.ctx.finished_here("c1a2")
        self.ctx.checked_locations = {self.office}
        self.assertTrue(HalfLifeCommandProcessor(self.ctx)._cmd_newrun())
        self.assertEqual(self.ctx.remote_completed, {"c1a2"})
        ctx = self.fresh()
        ctx.checked_locations = {self.office}
        self.connect(ctx)
        self.assertEqual(ctx.remote_completed, {"c1a2"})

    def test_run_under_way_without_a_record_counts_as_played(self) -> None:
        self.ctx.checked_locations = {self.office}
        self.connect(self.ctx)
        self.assertEqual(self.ctx.remote_completed, set())

    def test_completions_are_per_slot(self) -> None:
        self.connect(self.ctx, "A")
        self.ctx.finished_here("c1a2")
        self.connect(self.ctx, "B")
        self.ctx.checked_locations = {self.office}
        self.ctx.sync_completed_missions()
        self.assertEqual(self.ctx.remote_completed, {"c1a2"})
