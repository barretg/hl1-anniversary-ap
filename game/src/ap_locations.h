// Firing checks.
//
// Four kinds, and each has exactly one moment it can be observed:
//
//   map_reached       ServerActivate, once the map is up
//   chapter_complete  arriving on a mission's last map
//   charger           +use on a func_healthcharger or func_recharge, empty or
//                     not: this is about finding one, not needing it
//   weapon_pickup     the first time a weapon is collected in the run
//
// A check is sent every time it is observed. The server treats a repeat as a
// no-op, which is what makes quicksaves and reloads safe to allow.

#pragma once

#include <string>

class CBaseEntity;
class CBasePlayer;

namespace ap {
struct Chapter;
struct Location;
}

namespace ap {

// The map is up and checkdata has been read. Records what this map owes but
// fires nothing: it runs from `ServerActivate`, before any snapshot for this map
// exists, so there is nothing here that can say whether we are allowed to be on
// it. `AuthoriseMap` answers that and releases the arrival.
void OnMapStart(const std::string& map_name);

// Forget which checks this map has sent, so they can be sent again. The
// scenario harness only (`ap_aptest.cpp`).
void ForgetSentChecks();

// Settle whether this map may fire at all, on the first snapshot that can answer
// it. Called from the poll.
//
// A warp is checked at the warp, but it is not the only way into a mission: the
// engine restores the last save when the player dies, and that save may belong
// to another seed. Dying in the lobby of a new run restored a quicksave from an
// old one and sent its arrival check. A mission the seed has not opened sends
// the player back to the hub instead, having fired nothing.
void AuthoriseMap();

// This mission is over: send its completion check and tell the client. Called
// from the mission-boundary interception, which is where finishing normally
// happens, and from `OnMapStart` for the finale. False, having sent nothing,
// when no check could be sent from here: not live, or the map not authorised.
bool SendChapterComplete(const Chapter& chapter);

// The player pressed +use on something. Only the hub's panels answer here.
void OnPlayerUse(CBasePlayer* player, CBaseEntity* target);

// From the wall chargers' own `Use`, which runs every frame use is held on one,
// not only on the press: walking up with use already held still reaches it.
// Runs before the charger decides between charging and the deny noise, so full,
// empty and suitless all count. Matched against the charger table by classname
// and by where it stands.
void OnChargerUsed(CBaseEntity* user, CBaseEntity* charger);

// From `CBaseTrigger::HurtTouch`, on the branch where the damage is negative.
// Xen's healing pools are `trigger_hurt` brushes that heal, and they are
// chargersanity checks like the wall units -- they are just touched rather than
// pressed, so they cannot come through `OnChargerUsed`.
void OnHealingTouch(CBaseEntity* toucher, CBaseEntity* pool);

// Healsanity and Ammosanity. `OpenPickupTags` and `ClosePickupTags` bracket the
// map's entities spawning; `TagPickup` runs from `DispatchSpawn` for each, before
// its `Spawn` (`spawned` false, for points) and after it (true, for crates), and
// stores the location id of a counted pickup on it. `OnCrateDrop` hands a
// crate's id to what it drops. `OnPickupTouched` sends a touched pickup's id.
void OpenPickupTags();
void ClosePickupTags();
void TagPickup(CBaseEntity* entity, bool spawned);
void OnCrateDrop(CBaseEntity* crate, CBaseEntity* drop);
void OnPickupTouched(CBaseEntity* toucher, CBaseEntity* pickup);

// Scientistsanity and Barneysanity. Scientists and barneys are tagged by
// `TagPickup` like placed pickups; `OnNpcKilled`, from `CBaseMonster::Killed`,
// sends a tagged one's id when the player witnessed the death (see
// `Witnessed` in ap_locations.cpp). A death the map arranged always counts:
// `OnNpcScriptDeath`, from a script's death event, which never reaches `Killed`.
void OnNpcKilled(CBaseEntity* monster, entvars_t* attacker);
// `waiting` while its script still idles for a trigger: the death is held
// until `OnNpcScriptPlay`, when the script plays, so a corpse pose sends only
// once the scene it belongs to happens.
void OnNpcScriptDeath(CBaseEntity* monster, bool waiting);
void OnNpcScriptPlay(CBaseEntity* monster);
// A `killtarget` about to delete `entity`: the death of an NPC whose check is
// marked as dying that way (thrown, then swapped for a corpse).
void OnKillTarget(CBaseEntity* entity);
// Any damage to a monster: sends an NPC whose first hurt fails the mission
// (it never lives to die), when the hurt is witnessed like a death.
void OnNpcHurt(CBaseEntity* monster, entvars_t* attacker);

// `ap_tagged`: every entity in this map carrying a location id, for curating
// which NPCs and pickups count.
void ListTagged();

// `!labels [npcs|all|off]`: each tagged check's name drawn over it by the
// client (see src/client/ap_labels.h). On NPCs by default when the seed has
// Scientistsanity or Barneysanity checks; bare toggles. `RunLabels`
// keeps the client's list in step, every frame; `ResetLabels` at each map
// start, since the client drops its list on every connect.
void SetLabels(const std::string& mode);
void RunLabels();
void ResetLabels();

// A weapon entered the player's inventory.
void OnWeaponCollected(CBasePlayer* player, const std::string& classname);

// Weapons lying within reach that the player already holds. Their touch never
// fires, so without this the crowbar's check could never be sent.
void SweepNearbyPickups();

// Send a check by id, once per map load. Repeats are harmless on the server but
// noisy in the log, and the log is append-only.
void SendCheck(long id);

// Has the player ever been to this map in this seed?
//
// Answered by that map's own `map_reached` check: arriving is what fires it, and
// the client's `checked` list is the durable record of it across sessions. Used
// to keep `ap_warp <mission> <part>` to parts already walked to, so a partial
// warp is a way back rather than a way past.
bool Visited(const std::string& map_name);

// Which part of its mission a map is, 1-based, or 0 for a one-map mission. The
// number the player types after `ap_warp <mission>`.
int PartOf(const Chapter& chapter, const std::string& map_name);

// `ap_find`: with no text, the nearest check on this map the seed still wants,
// as a bearing and a distance. With text, whatever matches by name *anywhere in
// the seed* -- this map is the default, not the limit, since asking where the
// crossbow is from the hub is exactly when the question is worth asking. A match
// elsewhere names its mission and part and hands over the command to get there.
void Find(const std::string& text);

// `ap_trace`: a toggle. Off, it answers exactly as `Find` does with the same
// text, and if the check it names is on this map, draws a line to it along the
// map's node graph, redrawn from wherever the player is until it is turned off
// or the check is collected. On, with no text, it stops drawing and says
// nothing; with text, it retargets.
// Red for health, orange for HEV chargers, blue for weapons.
void PathTrace(const std::string& text);
bool PathTraceActive();
void StopPathTrace();

// Every frame: redraw the trace line when it is due. From `StartFrame`.
void RunPathTrace();

// The beam sprite the trace line draws with. From `PrecacheTraps`.
void PrecachePathTrace();

// `ap_tracker`: every location in the seed, grouped by mission and map, marked
// found or not. An optional filter narrows it to a mission name or a map name;
// the totals stay the seed's either way, so the footer means the same thing
// whether or not anything was filtered out.
// Has this location been found: checked on the server, or sent this session.
bool Collected(const Location& location);

// A `First <weapon>` check: any copy in its game sends it, so it belongs to the
// game rather than to the map it is anchored on.
bool IsWeaponCheck(const Location& location);

// What the tracker puts after a check's name: " [needs Displacer Cannon]" when
// nothing else reaches it, since those rooms are otherwise easy to take for
// missed. "" for every other check.
std::string AccessLabel(const Location& location);

// `Find`'s answer for one location, by id.
void FindById(long id);

// `Find`'s answer for one location, and a trace line to it when it is on this
// map. What picking a check in `!menu` does, as in the Half-Life 2 game.
void TraceById(long id);

void Tracker(const std::string& map_filter);

// How far a weapon may be from the player and still count as collected by the
// sweep. Arm's reach, so it cannot fire across a room through a wall.
constexpr float kPickupSweepRadius = 72.0f;

// How much dearer a unit of height is than a unit of floor when judging how far
// away a check is. 800 units across a floor is a walk; 800 units up is a hunt
// for the stairs. The generator weights `ap_find` the same way.
constexpr float kVerticalPenalty = 3.0f;

}  // namespace ap
