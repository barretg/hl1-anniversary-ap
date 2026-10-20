#include "extdll.h"
#include "util.h"
#include "cbase.h"
#include "player.h"

#include "ap_hub.h"

#include "ap_aptest.h"
#include "ap_bots.h"
#include "ap_traps.h"

#include <algorithm>
#include <cstdio>
#include <set>
#include <string>
#include <vector>

#include "ap_bridge.h"
#include "ap_checkdata.h"
#include "ap_locations.h"
#include "ap_menu.h"
#include "ap_main.h"
#include "ap_state.h"
#include "ap_text.h"
#include "ap_transitions.h"
#include "ap_warpsave.h"

namespace ap {

// The authored lobby: one room, a labelled panel per mission, and a pit.
//
// It replaces `stalkyard`, which was a stock deathmatch map picked against three
// criteria a hub can fail on -- no `trigger_changelevel` out of it, nothing that
// hurts you while you stand still, and small enough to reload after every
// mission. This map is ours, so the first holds by construction and the third by
// authoring. The second it breaks on purpose, and that is fine: the pit is a
// joke, and the player has to walk into it.
//
// `HUB_MAP` in tools/campaign_layout.py and `startmap` in liblist.gam are the
// same name; tests/test_mod_install.py fails if they drift apart.
const char* const kHubMap = "ap_lobby_alpha";

namespace {

// The level change we owe the engine, as the whole command line: `map c1a2` for
// a cold start, `load ap<key>_mc1a2` for a warp point. Always deferred, whichever
// it is. See `RequestMap`.
std::string g_pending_command;

// The map we last asked the engine to load. Survives the load, because only the
// level reloads and not the dll, which is what makes it readable on the other
// side as "we meant to be here".
std::string g_intended_map;

// A map we warped into needs its seam doors opened. See `RunSeamDoors`.
bool g_seam_doors_wanted = false;

// Did the last request start the map cold? A `map` warp does; a restored warp
// point does not, and the difference is everything the cold-start patches exist
// to paper over. Read through `LastRequestCold`, right after `WasRequested`.
bool g_intended_cold = true;

// A lobby entrance that has been set off and is counting down: the mission it
// goes to, and when. Empty when nothing is armed. Cleared at every map start by
// `CancelHubWarp`, because the time is on this level's clock and a warp armed in
// the lobby has no business firing in whatever map the player went to instead.
std::string g_hub_warp_chapter;
float g_hub_warp_at = 0.0f;

// "Warping to ..." for the armed warp, held until this time. Empty once said.
//
// A panel's line cannot go out on the frame it is pressed. Pressing use plays
// `common/wpn_select.wav` from the player, and the client parses a packet's
// reliable messages -- the chat line, which starts `misc/talk.wav` -- before its
// unreliable sounds. Both are on the player's own entity, and the talk sound's
// "any channel" is exactly what the use click replaces, so the chat blip was cut
// off before it began. A trigger has no click and says it at once.
std::string g_hub_warp_notice;
float g_hub_warp_notice_at = 0.0f;

// The trigger the player was last inside, and when they last touched it. The
// engine calls a trigger's touch every frame the player stands in it, so this is
// what turns a stream of touches into one arrival: a refusal is said once per
// walk-in rather than sixty times a second.
std::string g_hub_touching;
float g_hub_last_touch = -1.0f;

// Walking into a lobby trigger: long enough to read the line and see where you
// are going, short enough not to feel like the trigger missed.
const float kHubTriggerDelay = 2.0f;

// A panel that sets the map moving first -- chapter 3's elevator, which closes
// before it leaves. Its doors take under a second; this leaves them shut for the
// same two seconds a trigger gives.
const float kHubAnimatedDelay = 3.5f;

// How long a panel's "Warping to ..." waits for the use click to finish.
const float kHubPressNoticeDelay = 0.3f;

// A gap between touches longer than this means the player stepped out and back.
const float kHubTouchGap = 0.5f;

// `ap_nowarps`: the lobby's walk-in triggers do nothing, so the rooms behind them
// can be walked around while testing. For the life of the process rather than
// the level, since every trip back to the hub is a fresh load of it.
bool g_hub_triggers_off = false;

std::string ArgumentTail(int from) {
    std::string text;
    for (int i = from; i < CMD_ARGC(); ++i) {
        if (!text.empty()) {
            text += " ";
        }
        text += CMD_ARGV(i);
    }
    return Trim(text);
}

// What `ap_warp` was asked for: a mission, and optionally which part of it.
//
// `unforeseen 6` is the mission named `unforeseen`, part 6. The part is only
// ever a trailing number with something in front of it, so `ap_warp 5` stays
// mission 5 rather than becoming a part of nothing, and `ap_warp 5 3` is
// mission 5 part 3.
struct WarpRequest {
    std::string where;
    int part = 0;  // 1-based; 0 means "the start of the mission"
};

bool IsNumber(const std::string& text) {
    return !text.empty() &&
           text.find_first_not_of("0123456789") == std::string::npos;
}

// The part a warp names after the mission: `3`, `p3`, `part 3` or `pt 3`, as
// the Sven plugin takes them. Only with something left in front of it, and only
// a part from 1 up.
WarpRequest ParseWarp(const std::string& text) {
    WarpRequest request;
    request.where = text;

    const size_t space = text.find_last_of(" \t");
    if (space == std::string::npos) {
        return request;  // one word: all of it is the mission
    }

    std::string tail = Lower(Trim(text.substr(space + 1)));
    std::string head = Trim(text.substr(0, space));
    if (tail.size() > 1 && tail[0] == 'p' && IsNumber(tail.substr(1))) {
        tail = tail.substr(1);  // `p3`
    } else if (IsNumber(tail)) {
        // `part 3`, `pt 3`: the word goes too, when there is a mission before it.
        const size_t word = head.find_last_of(" \t");
        if (word != std::string::npos) {
            const std::string before = Lower(Trim(head.substr(word + 1)));
            if (before == "part" || before == "pt") {
                head = Trim(head.substr(0, word));
            }
        }
    } else {
        return request;
    }

    const long part = ParseLong(tail, 0);
    if (head.empty() || part <= 0) {
        return request;
    }
    request.where = head;
    request.part = static_cast<int>(part);
    return request;
}

// A map named exactly, `c2a3b` or `of4a2`: its mission, and which part it is.
const Chapter* ChapterByMap(const std::string& text, int& part) {
    const std::string wanted = Lower(Trim(text));
    for (const Chapter& chapter : Data().chapters) {
        for (size_t i = 0; i < chapter.maps.size(); ++i) {
            if (Lower(chapter.maps[i]) == wanted) {
                part = static_cast<int>(i) + 1;
                return &chapter;
            }
        }
    }
    return nullptr;
}

// Has this mission's own completion check been sent?
//
// The completion is a location like any other, so it can arrive from the server
// without the game having played a second of the mission: released, collected,
// or sent by hand from the console. It is also the location the finale's seal
// counts, so this list has to agree with what that seal is waiting on.
//
// Found by the mission key the record carries rather than by map: a completion
// names both, but the key is what says which mission it completes.
bool CompletionFound(const Chapter& chapter) {
    const Snapshot& state = State();
    for (const Location& location : Data().locations) {
        if (location.type != TriggerType::ChapterComplete) continue;
        if (location.chapter != chapter.key) continue;
        return state.checked.find(location.id) != state.checked.end();
    }
    return false;
}

// Is there anything left to find in this mission?
//
// Only what this seed actually contains is counted. Chargesanity off leaves
// every charger id in `checkdata.txt` unclaimed for the whole run, and counting
// those would mean no mission was ever finished.
bool AllFound(const Chapter& chapter) {
    const Snapshot& state = State();
    size_t in_seed = 0;

    for (const Location& location : Data().locations) {
        const Chapter* owner = Data().ChapterOfMap(location.map);
        if (owner == nullptr || owner->key != chapter.key) continue;
        if (!state.InSeed(location.id)) continue;

        ++in_seed;
        if (state.checked.find(location.id) == state.checked.end()) {
            return false;
        }
    }

    // Before the first snapshot everything reads as in-seed and nothing as
    // checked, so this is only ever true once the client has actually spoken.
    return in_seed > 0;
}

// Either answer alone is incomplete. A mission can be emptied of everything the
// seed put in it without its completion ever being sent, when `missions_required`
// is low enough that nothing was waiting on it, and a completion can arrive from
// the server with every charger in the mission still unfound.
bool Finished(const Chapter& chapter) {
    return CompletionFound(chapter) || AllFound(chapter);
}

}  // namespace

bool WarpReachable(const Chapter& chapter) {
    // Transitions mode: a warp is a way back, so only to chapters already
    // walked into (7.4). Their first map's arrival check says so.
    return !TransitionsMode() || chapter.maps.empty() || Visited(chapter.maps.front());
}

bool ChapterIsOpen(const Chapter& chapter) {
    const Snapshot& state = State();
    if (state.ChapterOpen(chapter.key)) {
        return true;
    }
    return chapter.is_goal && chapter.key == Data().goal_chapter && state.goal_open;
}

namespace {

bool Installed(const Chapter& chapter);

// Where a refusal goes. Somebody who typed `ap_warp` is reading the console, and
// `Say` is the answer to a command. Somebody who pressed a panel is looking at
// the room, and a console-only refusal is indistinguishable from a dead button.
void Refuse(bool on_screen, const std::string& text) {
    if (on_screen) {
        Notify(text);
    } else {
        Say(text);
    }
}

// May the player enter this mission at all? Says why not on their behalf.
//
// The one set of rules, asked in one place, so a lobby panel can never become a
// way past a gate `ap_warp` refuses. Everything here is the client's answer
// rather than anything counted locally: deciding "is this open" from a cached
// count is how the two halves drift apart.
bool MissionOpen(const Chapter& chapter, bool on_screen) {
    const Snapshot& state = State();

    if (state.ChapterExcluded(chapter.key)) {
        Refuse(on_screen, chapter.name + " is not in this seed.");
        return false;
    }

    // Another game's mission whose maps this install does not have. Loading it
    // anyway is an engine error and a trip to the main menu.
    if (!Installed(chapter)) {
        const Campaign* campaign = Data().CampaignByKey(chapter.campaign);
        Refuse(on_screen,
               chapter.name + " needs " +
                   (campaign != nullptr ? campaign->name : chapter.campaign) +
                   ", which is not installed. Install it, then run /install in "
                   "the Archipelago client.");
        return false;
    }

    // Not connected means we do not know what is open, and "do not know" has to
    // refuse rather than allow. Warping freely while disconnected and connecting
    // afterwards would put a player inside a mission the seed had locked, with
    // every check in it live the moment the client came up -- which is a way
    // around every gate in the game, reachable by closing one window.
    //
    // `ap_hub` is deliberately still allowed: going home is never a way in.
    if (!state.connected) {
        Refuse(on_screen,
               "The Archipelago client is not connected, so no mission is open "
               "yet. Start it, connect to your room, and try again.");
        return false;
    }

    if (!ChapterIsOpen(chapter)) {
        Refuse(on_screen,
               chapter.name +
                   (chapter.is_goal
                        ? " is still sealed. Finish more missions."
                        : " is locked. Its unlock item has not arrived."));
        return false;
    }

    if (!WarpReachable(chapter)) {
        Refuse(on_screen, "You have not reached " + chapter.name +
                              " yet. Warps only go where this run has been.");
        return false;
    }

    return true;
}

// Does this install have the mission's maps? Half-Life's always; another game's
// only once `/install` has linked them in, which needs the game owned.
bool Installed(const Chapter& chapter) {
    if (chapter.maps.empty()) {
        return true;
    }
    return IS_MAP_VALID(const_cast<char*>(chapter.maps.front().c_str())) != 0;
}

// `<game> <n>`: the game's n-th mission, from 0. Null for anything else.
const Chapter* ChapterInGame(const std::string& text) {
    const size_t space = text.find_last_of(" \t");
    if (space == std::string::npos) {
        return nullptr;
    }
    const std::string number = Trim(text.substr(space + 1));
    const Campaign* campaign = Data().CampaignByName(Trim(text.substr(0, space)));
    if (campaign == nullptr || !IsNumber(number)) {
        return nullptr;
    }
    long wanted = ParseLong(number, -1);
    for (const Chapter& chapter : Data().chapters) {
        if (chapter.campaign == campaign->key && wanted-- == 0) {
            return &chapter;
        }
    }
    return nullptr;
}

// The mission's number within its own game, from 0: what `ChapterInGame` takes,
// so `!warp of 3` and the list agree. The Sven plugin counts from 1 for a game
// with no intro mission; every game here has one, so 0 always.
int RelativeNumber(const Chapter& chapter) {
    int number = 0;
    for (const Chapter& other : Data().chapters) {
        if (&other == &chapter) {
            break;
        }
        if (other.campaign == chapter.campaign) {
            ++number;
        }
    }
    return number;
}

const char* StatusOf(const Chapter& chapter) {
    const Snapshot& state = State();
    // Said instead of "unlocked", and instead of a finale's seal, rather than
    // alongside either: having got into a mission is implied by having emptied
    // it, and this list is read to find where there is still something left. A
    // mission with nothing left in it is done with whether or not its own door
    // is still open.
    if (Finished(chapter) && !state.RemoteComplete(chapter.key)) {
        return "complete";
    }
    if (!Installed(chapter)) {
        return "not installed";
    }
    if (!WarpReachable(chapter)) {
        return "not reached";
    }
    if (chapter.is_goal) {
        return ChapterIsOpen(chapter) ? "OPEN" : "sealed";
    }
    return state.ChapterOpen(chapter.key) ? "unlocked" : "locked";
}

void ListMissions() {
    if (!Data().Loaded()) {
        Say("No checkdata.txt. This is running as ordinary Half-Life.");
        return;
    }
    if (!State().connected) {
        Say("The Archipelago client is not connected yet.");
    }

    // Grouped by game when the seed has more than one, each headed by the
    // short name `ap_warp <game> <n>` takes.
    std::set<std::string> games;
    for (const Chapter& chapter : Data().chapters) {
        if (!State().ChapterExcluded(chapter.key)) {
            games.insert(chapter.campaign);
        }
    }

    std::string heading;
    for (const Chapter& chapter : Data().chapters) {
        // A mission the seed left out is not listed at all. It used to print as
        // "not in this seed", which with `exclude_intro_missions` on meant the
        // list opened with lines about missions nobody can play. The numbering
        // is `chapter.index` rather than a running count, so skipping one does
        // not renumber the rest: `ap_warp 7` still means the same mission.
        if (State().ChapterExcluded(chapter.key)) {
            continue;
        }
        if (games.size() > 1 && chapter.campaign != heading) {
            heading = chapter.campaign;
            const Campaign* campaign = Data().CampaignByKey(heading);
            if (campaign != nullptr) {
                Say(campaign->name + " (" + campaign->shortname + "):");
            }
        }
        const Campaign* campaign = Data().CampaignByKey(chapter.campaign);
        char line[192];
        std::snprintf(line, sizeof(line), "  %2d. %-26s (%s %d)  %s", chapter.index,
                      chapter.name.c_str(),
                      campaign != nullptr ? campaign->shortname.c_str() : "?",
                      RelativeNumber(chapter), MissionLabel(chapter).c_str());
        Say(line);
    }
    Say("Head into a mission from the hub, or !warp <number or name>, plus a "
        "part number to return to somewhere you have been. !hub to come back. "
        "!help for the rest.");
}

void Help() {
    Say("In chat (Y), or in the console without the !:");
    Say("!ap                       every mission and its unlock status");
    Say("!warp <number or name>    travel to an unlocked mission");
    Say("!warp <mission> <part>    to a part of it you have already reached");
    Say("                          the part as 3, p3, part 3 or pt 3");
    Say("!warp <map>               that map's part of its mission: !warp c2a3b");
    Say("!warp <game> <number>     a mission counted within one game: !warp of 3");
    Say("!warp <name>              to a warp point of your own");
    Say("!setwarp                  reset this part's warp point to where you stand");
    Say("!setwarp <name>           make a warp point here, called <name>");
    Say("!warps                    the warp points you have made");
    Say("!hub                      return to the hub");
    Say("!tracker [filter]         every location in the seed, found and not");
    Say("!tracker office           narrowed to a mission or a map name");
    Say("!tracker weapons          each game's weapon checks");
    Say("!find                     point at the nearest check on this map");
    Say("!find <text>              find a check by name, anywhere in the seed");
    Say("!trace [text]             as !find, and draw a path to it; again to stop");
    Say("!menu                     the warp and tracker as a menu: pick with 1-9, 0");
    Say("!labels [npcs|all|off]    names over scientists and guards; bare toggles");
    Say("Names ignore case and punctuation: 'gonarch', 'c4a2', 'Gonarch's Lair'.");
    Say("In the hub, each mission can be entered from the room itself, without typing.");
}

// Go to a map the player is allowed to be on, by the best route there is: a warp
// point if one has been recorded, and a cold `map` if not.
//
// The cold route is the old behaviour and stays the fallback for every case a
// save cannot cover -- the first part of a mission nobody has set a warp point
// on, a run whose saves have been swept, a slot playing on a second machine.
void GoTo(const std::string& map_name) {
    const std::string save = AutoWarpName(map_name);
    if (WarpSaveExists(save)) {
        RequestLoad(save, map_name);
        return;
    }
    RequestMap(map_name);
}

// One of the player's own `!setwarp` points. The gate is the seed's, not the
// disk's: the save says where, and the server still says whether.
void WarpToNamed(const WarpPoint& point) {
    const Chapter* chapter = Data().ChapterOfMap(point.map);
    if (chapter != nullptr) {
        if (!MissionOpen(*chapter, false)) {
            return;
        }
        const int part = PartOf(*chapter, point.map);
        if (part > 1 && !Visited(point.map)) {
            Say("That warp point is in a part of the mission this run has not "
                "reached yet.");
            return;
        }
    }
    Notify("Warping to '" + point.label + "'.");
    RequestLoad(point.save, point.map);
}

void Warp(const std::string& argument) {
    if (!Data().Loaded()) {
        Say("No checkdata.txt, so there is nowhere to warp to.");
        return;
    }
    if (argument.empty()) {
        Say("Usage: ap_warp <number, name, map or warp point> [part], or ap_warp "
            "<game> <number>. A part is 3, p3 or part 3. ap lists them.");
        return;
    }

    WarpRequest request = ParseWarp(argument);

    // A map name is that very part of its mission, through the same part gate
    // below. Asked first, since `ChapterByName` would take it to the mission's
    // first map.
    const Chapter* chapter = ChapterByMap(argument, request.part);
    if (chapter != nullptr) {
        request.where = argument;
    }
    // `of 3`, `bs 2`, `hl 5`: a mission counted within one game, from 0 like
    // the global numbers. With a part after it, `of 3 2`, ParseWarp has taken
    // the part off already and left `of 3`.
    if (chapter == nullptr) {
        chapter = ChapterInGame(request.where);
    }
    if (chapter == nullptr && request.part > 0) {
        chapter = ChapterInGame(argument);
        if (chapter != nullptr) {
            request.part = 0;
        }
    }
    if (chapter == nullptr && IsNumber(request.where)) {
        chapter = Data().ChapterByIndex(
            static_cast<int>(ParseLong(request.where, -1)));
    }
    if (chapter == nullptr) {
        chapter = Data().ChapterByName(request.where);
    }
    // A trailing number that turned out not to be a part -- `ap_warp c2a5 3`
    // where `c2a5 3` is nothing but `c2a5` is something -- has already been
    // handled, but the reverse needs a second look: `ap_warp 1 4` with no
    // mission 1 should not silently become a search for "1 4".
    if (chapter == nullptr && request.part > 0) {
        chapter = Data().ChapterByName(argument);
    }
    if (chapter == nullptr) {
        // Missions first, so a warp point cannot shadow one: `!warp office` is
        // the mission whatever the player has named their own points.
        // Both spellings, because `ParseWarp` has already split a trailing
        // number off: `!warp lab` and `!warp lab 2` should both find `lab`.
        WarpPoint point;
        if (FindNamedWarp(argument, point) ||
            FindNamedWarp(request.where, point)) {
            WarpToNamed(point);
            return;
        }
        Say("No mission, and no warp point of yours, by that number or name.");
        return;
    }

    if (!MissionOpen(*chapter, false)) {
        return;
    }

    if (request.part <= 1) {
        Notify(std::string("Warping to ") + chapter->name + ".");
        if (TransitionsMode()) {
            RequestMap(chapter->maps.front());  // fresh, at its start (7.4)
        } else {
            GoTo(chapter->maps.front());
        }
        return;
    }

    // --- a part of a mission --------------------------------------------

    const int parts = static_cast<int>(chapter->maps.size());
    if (parts == 1) {
        Say(chapter->name + " is one map; there are no parts to warp to.");
        return;
    }
    if (request.part > parts) {
        char line[128];
        std::snprintf(line, sizeof(line), "%s has %d parts.",
                      chapter->name.c_str(), parts);
        Say(line);
        return;
    }

    const std::string& map_name = chapter->maps[request.part - 1];

    // Only somewhere already walked to. A partial warp is a way *back* -- after
    // a death, a reload, or an errand in the hub -- and never a way past the
    // half of a mission you have not played: the checks in a part you skipped to
    // would be free, and the fastest route through a mission would be to warp to
    // its last part.
    //
    // This stays the gate even though the warp point on disk would answer the
    // same question locally. The server's record is the one that survives a
    // reinstall, a second machine and a reset seed handing the same slot back,
    // and a stale save from a previous run must not be a way into a mission this
    // one has not opened.
    if (!Visited(map_name)) {
        char line[160];
        std::snprintf(line, sizeof(line),
                      "You have not reached %s part %d yet. Warp to the mission "
                      "and walk there.",
                      chapter->name.c_str(), request.part);
        Say(line);
        return;
    }

    char line[128];
    std::snprintf(line, sizeof(line), "Warping to %s, part %d.",
                  chapter->name.c_str(), request.part);
    Notify(line);
    GoTo(map_name);
}

void ToHub() {
    Notify("Returning to the hub.");
    RequestMap(kHubMap);
}

// One reply per command, wherever it came from. `BeginReply` holds everything
// the command says until it has finished saying it, so a short answer can go to
// the HUD as well as the console -- which is the only place a player can read it
// without opening the console, and opening the console pauses the game.
struct Reply {
    explicit Reply(const std::string& label) { BeginReply(label); }
    ~Reply() { EndReply(); }
};

void Cmd_Ap() { Reply reply("ap"); ListMissions(); }
void Cmd_ApHelp() { Reply reply("ap_help"); Help(); }
void Cmd_ApWarp() { Reply reply("ap_warp"); Warp(ArgumentTail(1)); }
void Cmd_ApHub() { Reply reply("ap_hub"); ToHub(); }
void Cmd_ApSetWarp() { Reply reply("ap_setwarp"); SetWarp(ArgumentTail(1)); }
void Cmd_ApWarps() { Reply reply("ap_warps"); ListWarps(); }
void Cmd_ApFind() { Reply reply("ap_find"); Find(ArgumentTail(1)); }
void Cmd_ApTagged() { Reply reply("ap_tagged"); ListTagged(); }
void Cmd_ApLabels() { Reply reply("ap_labels"); SetLabels(ArgumentTail(1)); }
void Cmd_ApTrace() {
    // Turning it off says nothing, so not even the empty reply's line.
    const std::string text = ArgumentTail(1);
    if (PathTraceActive() && Trim(text).empty()) {
        StopPathTrace();
        return;
    }
    Reply reply("ap_trace");
    PathTrace(text);
}
void Cmd_ApTracker() {
    Reply reply("ap_tracker");
    Tracker(ArgumentTail(1));
    TrackMission(ArgumentTail(1));
}
void Cmd_ApMenu() { OpenMenu(); }

// A testing switch, and console only: not in `!help`, and not a chat command,
// because a player has no reason to want it. `ap_nowarps` toggles; `1` or `0`
// sets it outright.
void Cmd_ApNoWarps() {
    Reply reply("ap_nowarps");
    const std::string arg = Trim(ArgumentTail(1));
    if (arg == "1" || arg == "0") {
        g_hub_triggers_off = arg == "1";
    } else {
        g_hub_triggers_off = !g_hub_triggers_off;
    }
    if (g_hub_triggers_off) {
        // One already counting down would still go.
        g_hub_warp_chapter.clear();
        g_hub_warp_notice.clear();
        Notify("Hub warp triggers off. ap_nowarps again to turn them back on.");
    } else {
        // Forget where the player is standing, so a trigger they are already
        // inside counts as walked into rather than needing a step out and back.
        g_hub_touching.clear();
        Notify("Hub warp triggers on.");
    }
}

// One place that knows what every command is, whether it arrived from the
// console or from chat. The console names are the long ones (`ap_warp`); chat
// takes the short ones too, because `!warp 3` is what a player will type.
bool Dispatch(const std::string& name, const std::string& rest) {
    // The scenario harness, test builds only. Answered by the harness itself,
    // so no reply of ours ("nothing to report") either.
    if (TestDispatch(name, rest)) {
        return true;
    }
    // `!trace` turning off is silent, which a reply would not be.
    if ((name == "trace" || name == "ap_trace") && PathTraceActive() &&
        Trim(rest).empty()) {
        StopPathTrace();
        return true;
    }
    // The menu on screen is the answer, so no reply line under it.
    if (name == "menu" || name == "ap_menu") {
        OpenMenu();
        return true;
    }
    // Named as the player said it, so the HUD line for a console-length reply
    // names the command they actually typed.
    Reply reply(StartsWith(name, "ap") ? name : "!" + name);
    if (name == "ap") {
        ListMissions();
    } else if (name == "help" || name == "ap_help") {
        Help();
    } else if (name == "warp" || name == "ap_warp") {
        Warp(rest);
    } else if (name == "setwarp" || name == "ap_setwarp") {
        SetWarp(rest);
    } else if (name == "warps" || name == "ap_warps") {
        ListWarps();
    } else if (name == "hub" || name == "ap_hub") {
        ToHub();
    } else if (name == "find" || name == "ap_find") {
        Find(rest);
    } else if (name == "trace" || name == "ap_trace") {
        PathTrace(rest);
    } else if (name == "labels" || name == "label" || name == "ap_labels") {
        SetLabels(rest);
    } else if (name == "tracker" || name == "ap_tracker") {
        Tracker(rest);
        TrackMission(rest);
    } else {
        return false;
    }
    return true;
}

}  // namespace

bool RunCommand(const std::string& name, const std::string& rest) {
    return Dispatch(name, rest);
}

// The status in brackets. A mission the server counts but this machine never
// finished reads as still to play, with a note that the server has it.
std::string MissionLabel(const Chapter& chapter) {
    const bool remote = Finished(chapter) && State().RemoteComplete(chapter.key);
    return std::string("[") + StatusOf(chapter) + "]" + (remote ? " (Remote Complete)" : "");
}

int MissionNumberInGame(const Chapter& chapter) { return RelativeNumber(chapter); }

bool WarpToPoint(const std::string& label) {
    WarpPoint point;
    if (!FindNamedWarp(label, point)) {
        return false;
    }
    Reply reply("!menu");
    WarpToNamed(point);
    return true;
}

void RegisterCommands() {
    static bool registered = false;
    if (registered) {
        return;  // the engine keeps them for the life of the process
    }
    registered = true;

    // The first of our code the engine ever reaches, so the trace starts here.
    TraceReset();
    Trace("GameDLLInit: ap::RegisterCommands");

    // pfnAddServerCommand directly: the SDK has no macro for it, and it takes a
    // non-const name, so the casts are the engine's ABI rather than sloppiness.
    RegisterTestingCvar();

    // Console completion offers the most recently registered match first, so a
    // name that prefixes another (ap_warp/ap_warps, ap_trace/ap_tracker, ap)
    // must come after it, the way the engine's map follows maps.
    g_engfuncs.pfnAddServerCommand((char*)"ap_help", Cmd_ApHelp);
    g_engfuncs.pfnAddServerCommand((char*)"ap_warps", Cmd_ApWarps);
    g_engfuncs.pfnAddServerCommand((char*)"ap_warp", Cmd_ApWarp);
    g_engfuncs.pfnAddServerCommand((char*)"ap_hub", Cmd_ApHub);
    g_engfuncs.pfnAddServerCommand((char*)"ap_setwarp", Cmd_ApSetWarp);
    g_engfuncs.pfnAddServerCommand((char*)"ap_find", Cmd_ApFind);
    g_engfuncs.pfnAddServerCommand((char*)"ap_tagged", Cmd_ApTagged);
    g_engfuncs.pfnAddServerCommand((char*)"ap_labels", Cmd_ApLabels);
    g_engfuncs.pfnAddServerCommand((char*)"ap_tracker", Cmd_ApTracker);
    g_engfuncs.pfnAddServerCommand((char*)"ap_trace", Cmd_ApTrace);
    g_engfuncs.pfnAddServerCommand((char*)"ap_menu", Cmd_ApMenu);
    g_engfuncs.pfnAddServerCommand((char*)"ap_nowarps", Cmd_ApNoWarps);
    RegisterTrapCommands();
    RegisterBotCommands();
    RegisterTestCommands();
    RegisterTransitionCommands();
    g_engfuncs.pfnAddServerCommand((char*)"ap", Cmd_Ap);
    Trace("  commands registered");
}

bool HandleChat(CBasePlayer* player, const std::string& said) {
    // `say` hands the whole line over as one argument, usually quoted, so this
    // is the raw text the player typed rather than anything pre-split.
    std::string text = Trim(said);
    if (text.size() >= 2 && text.front() == '"' && text.back() == '"') {
        text = Trim(text.substr(1, text.size() - 2));
    }
    if (text.empty()) {
        return false;
    }

    // `!` is the prefix, and `/` is accepted because half of everyone types
    // that instead. A line starting with neither is chat: it goes out to the
    // multiworld (the client decides whether to relay it) and the engine still
    // shows it here.
    if (text[0] != '!' && text[0] != '/') {
#ifdef HLAP_TEST_BUILD
        // The harness stands in for the client, so there is no multiworld to
        // chat to: a plain line is a note, recorded where the player stands.
        if (TestDispatch("chat", text)) {
            return true;
        }
#endif
        Wire().Send("CHAT", std::vector<std::string>{
                                Sanitise(STRING(player->pev->netname)), Sanitise(text)});
        return false;
    }
    text.erase(text.begin());

    const size_t space = text.find_first_of(" \t");
    std::string name = Lower(space == std::string::npos ? text
                                                       : text.substr(0, space));
    const std::string rest =
        space == std::string::npos ? std::string() : Trim(text.substr(space + 1));

    if (!Dispatch(name, rest)) {
        // Ours to answer even when it is not a command we have: a player who
        // typed `!warpp` wants to be told, not to have it broadcast to a chat
        // nobody else is in. On the HUD, because a player who mistyped is
        // looking at the game rather than at the console.
        Notify(std::string("No such command: !") + name + ". Try !help.");
    }
    return true;
}

namespace {

// Set a lobby entrance counting down. Refused on the spot when the mission is
// shut, so the player hears why while still standing in front of it; the gate
// is asked a second time when the countdown runs out. A second entrance while
// one is already counting is ignored rather than re-armed, so a player who
// wanders from one trigger into the next goes where they were first told.
void ArmHubWarp(const Chapter& chapter, float delay, float notice_delay) {
    if (!g_hub_warp_chapter.empty()) {
        return;
    }
    if (!MissionOpen(chapter, true)) {
        return;
    }
    g_hub_warp_chapter = chapter.key;
    g_hub_warp_at = gpGlobals->time + delay;
    g_hub_warp_notice = std::string("Warping to ") + chapter.name;
    g_hub_warp_notice_at = gpGlobals->time + notice_delay;
}

}  // namespace

bool PressHubButton(CBasePlayer* player, CBaseEntity* target) {
    if (player == nullptr || target == nullptr || !Data().Loaded()) {
        return false;
    }
    // STRING(0) is the empty string, which no `P` record answers to, so an
    // unnamed brush falls straight through without a special case.
    const Chapter* chapter =
        Data().ChapterOfButton(std::string(STRING(target->pev->targetname)));
    if (chapter == nullptr) {
        return false;
    }

    // A panel with a target of its own sets something in the map going -- the
    // elevator doors -- and the warp waits for it to finish rather than cutting
    // it off. One without counts down like a walk-in trigger.
    ArmHubWarp(*chapter,
               FStringNull(target->pev->target) ? kHubTriggerDelay
                                                : kHubAnimatedDelay,
               kHubPressNoticeDelay);
    // Ours either way: a refused panel has still been answered, and the refusal
    // is on screen. Returning false would let the press fall through to the
    // charger check below it, which is not what a lobby panel is.
    return true;
}

bool TouchHubTrigger(CBaseEntity* toucher, CBaseEntity* trigger) {
    if (toucher == nullptr || trigger == nullptr || !Data().Loaded()) {
        return false;
    }
    const std::string name(STRING(trigger->pev->targetname));
    const Chapter* chapter = Data().ChapterOfButton(name);
    if (chapter == nullptr) {
        return false;
    }
    // Ours from here on, whoever touched it. Letting the game's own touch run
    // would fire a `trigger_once` and delete it, so a refused player could never
    // walk back in once the mission opened.
    if (!(toucher->pev->flags & FL_CLIENT) || g_hub_triggers_off) {
        return true;
    }

    const bool arrived = name != g_hub_touching ||
                         gpGlobals->time - g_hub_last_touch > kHubTouchGap;
    g_hub_touching = name;
    g_hub_last_touch = gpGlobals->time;
    if (arrived) {
        ArmHubWarp(*chapter, kHubTriggerDelay, 0.0f);
    }
    return true;
}

void RunHubWarp() {
    if (!g_hub_warp_notice.empty() && gpGlobals->time >= g_hub_warp_notice_at) {
        Notify(g_hub_warp_notice);
        g_hub_warp_notice.clear();
    }
    if (g_hub_warp_chapter.empty() || gpGlobals->time < g_hub_warp_at) {
        return;
    }
    const Chapter* chapter = Data().ChapterByKey(g_hub_warp_chapter);
    g_hub_warp_chapter.clear();
    // Asked again rather than trusted from when it was armed: the client can
    // drop in the two seconds between, and that has to refuse like any warp.
    if (chapter != nullptr && MissionOpen(*chapter, true)) {
        RequestMap(chapter->maps.front());
    }
}

void CancelHubWarp() {
    g_hub_warp_chapter.clear();
    g_hub_warp_notice.clear();
    g_hub_touching.clear();
    g_hub_last_touch = -1.0f;
}

bool InHub() {
    return Data().ChapterOfMap(CurrentMap()) == nullptr;
}

void RequestMap(const std::string& map_name) {
    if (map_name.empty()) {
        return;
    }
    // Deferred, always. Even from a console command, which looks safe: the
    // engine is midway through its own command dispatch and a level change from
    // inside it is the same crash class as one from inside a level change.
    g_pending_command = "map " + map_name;
    // Where we meant to end up. Anywhere else the engine drops us is somewhere
    // we did not ask to go, which is the question `AuthoriseMap` exists to ask.
    g_intended_map = map_name;
    g_intended_cold = true;
}

void RequestLoad(const std::string& save_name, const std::string& map_name) {
    // An empty map is a save whose map is not known (the aptest harness's): its
    // arrival is not ours, so `AuthoriseMap` asks about it as for any other.
    if (save_name.empty()) {
        return;
    }
    // `load` rather than `map`, and otherwise the same contract: one deferred
    // command, and the map we mean to end up on recorded, so the arrival is
    // recognised as ours rather than as a save the engine restored by itself.
    g_pending_command = "load " + save_name;
    g_intended_map = map_name;
    g_intended_cold = false;
}

void RequestSeamDoors() { g_seam_doors_wanted = true; }

void RunSeamDoors() {
    if (!g_seam_doors_wanted) {
        return;
    }
    // Entities have spawned and the client is up. `ClientReady` is two frames in,
    // which is late enough for the door to have a bounding box and early enough
    // that the player has not tried the button yet.
    if (!ClientReady()) {
        return;
    }
    g_seam_doors_wanted = false;

    CBasePlayer* player = Player();
    if (player == nullptr) {
        return;
    }

    // Open every door that carries a `globalname`.
    //
    // `globalname` is GoldSrc's cross-level state: the engine carries such an
    // entity's state through a `changelevel` so the seam room looks the same on
    // both sides. Our warps use `map`, which starts the level cold with an empty
    // global table, and at a seam that is the difference between a door that is
    // open because you just walked through it and one that has never moved.
    //
    // Office Complex is where it bites. Its entrance is an elevator whose doors
    // are `c1a2_trans_ele1` and `2`, the same pair you ride in `c1a1c`, and the
    // only button that opens them is mastered on a `multisource` that only those
    // doors can satisfy. Cold, that is a deadlock: the mission cannot be started.
    //
    // Opening the door rather than writing the global table is deliberate -- the
    // door's own `DoorHitTop` fires its target, which is what satisfies the
    // multisource and unlocks the button, so the map ends up in exactly the
    // state the transition would have left it in rather than one we imposed.
    //
    // Doors only, and only ones with a globalname, which in practice means seam
    // doors: `globalname` exists to survive a level change, and an entity that
    // needs to is one standing at the join. The `func_breakable` crates and
    // `func_tracktrain` that also carry them are left alone -- a crate that is
    // whole again, or a train parked at its start, is a playable map.
    //
    // And only the ones checkdata lists for this map: those the map you arrive
    // from has too. A `globalname` door only one side has never crossed a seam,
    // so cold is how vanilla finds it. Insecurity's glass doors are that: closed
    // when the tram pulls in, then toggled open by the guard's script, which
    // shut them for good once we had opened them first.
    const std::string map = STRING(gpGlobals->mapname);
    const auto& listed = Data().seam_doors;
    CBaseEntity* entity = nullptr;
    while ((entity = UTIL_FindEntityByClassname(entity, "func_door")) != nullptr) {
        if (FStringNull(entity->pev->globalname)) {
            continue;
        }
        // An older checkdata has no list: every `globalname` door, as before.
        if (!listed.empty() &&
            std::find(listed.begin(), listed.end(),
                      std::make_pair(map, std::string(STRING(entity->pev->globalname)))) ==
                listed.end()) {
            continue;
        }
        // Only a door still at its start. Use toggles, and one already open (a
        // level restored from its transition save) would close and fire its
        // close target: in c1a2 that is the change level back to c1a1c.
        if (static_cast<CBaseToggle*>(entity)->m_toggle_state != TS_AT_BOTTOM) {
            continue;
        }
        // A door given an opener in testing is the opener's to open: its side
        // and its wait on a sequence (c1a0e's airlock, after the cascade).
        const std::string model = STRING(entity->pev->model);
        bool has_opener = false;
        for (const auto& door : State().door_openers) {
            has_opener = has_opener ||
                         (door.first == STRING(gpGlobals->mapname) &&
                          door.second.substr(0, door.second.find(',')) == model);
        }
        if (has_opener) {
            Trace(("  seam door " + std::string(STRING(entity->pev->globalname)) +
                   " left to its opener").c_str());
            continue;
        }
        Trace(("  opening seam door " + std::string(STRING(entity->pev->globalname)))
                  .c_str());
        entity->Use(player, player, USE_ON, 0);
    }

    PlaceCarriedMonsters();
}

void PrecacheCarriedMonsters() {
    // Precaching runs before `Startup`, so on the first map of a session there
    // is nothing loaded yet to look in.
    EnsureData();

    const std::string map = STRING(gpGlobals->mapname);
    for (const CarriedMonster& carried : Data().carried_monsters) {
        if (carried.map != map) {
            continue;
        }
        // Only the maps that list one, rather than every map in the game. A
        // precache slot is not free and the Gonarch is a large model with a
        // dozen sounds behind it.
        Trace(("CWorld::Precache: " + carried.classname).c_str());
        UTIL_PrecacheOther(carried.classname.c_str());
    }
}

void PlaceCarriedMonsters() {
    // Everything below runs only on a map we warped into. Reached the ordinary
    // way, the engine carries the real monster across the transition and a
    // second would be two bosses in one arena.
    const std::string map = STRING(gpGlobals->mapname);

    for (const CarriedMonster& carried : Data().carried_monsters) {
        if (carried.map != map) {
            continue;
        }

        // Already here means the transition brought it, or we have run once
        // before on this map. Either way there is nothing to do.
        if (!carried.targetname.empty() &&
            UTIL_FindEntityByTargetname(nullptr, carried.targetname.c_str()) !=
                nullptr) {
            continue;
        }

        edict_t* edict = CREATE_NAMED_ENTITY(MAKE_STRING(carried.classname.c_str()));
        if (FNullEnt(edict)) {
            Trace(("  could not create " + carried.classname).c_str());
            continue;
        }

        // Set up before spawning, not after: a monster reads its path node and
        // its flags in `Spawn`, and one spawned bare has already decided it has
        // nowhere to walk by the time we could tell it otherwise.
        edict->v.origin = Vector(carried.origin[0], carried.origin[1],
                                 carried.origin[2]);
        edict->v.angles = Vector(0.0f, carried.angle, 0.0f);
        edict->v.targetname = ALLOC_STRING(carried.targetname.c_str());
        edict->v.netname = ALLOC_STRING(carried.netname.c_str());
        edict->v.spawnflags = carried.spawnflags;

        // Its assets came in at `CWorld::Precache`, the same window the traps
        // use. Precaching here would be after the level has started, which the
        // engine refuses with a fatal error.
        DispatchSpawn(edict);

        Trace(("  placed " + carried.classname + " on " + carried.netname).c_str());
    }
}

namespace {

// One entity of the chamber, as `c1a0c` has it: its classname, its origin in
// that map, and the rest of its keyvalues. Copied rather than approximated, so
// what the lobby shows is what the player saw on waking up in the real one.
struct ChamberEntity {
    const char* classname;
    float origin[3];
    const char* const* keyvalues;  // name, value, ..., nullptr
};

// Where `c1a0c`'s chamber sits in the lobby. The lobby's chamber was built from
// the same geometry: the ring of four lights (z 16 there, 376 here), the hum
// sound above the core (1656 625 208 there, -2558 1997 568 here), and the
// floor-to-hum height all agree on this one offset.
const float kChamberOffset[3] = {-4214.0f, 1372.0f, 360.0f};

// Every name here is ours, so nothing in the lobby can trigger or be struck by
// them by accident, and the first is how `DressHubChamber` tells a chamber it
// already dressed -- a quickload in the hub restores these from the save.
const char* const kArcKeys[] = {
    "targetname", "ap_zap_core", "LightningStart", "ap_zap_core",
    "texture", "sprites/lgtning.spr", "StrikeTime", "-1.5", "life", ".5",
    "Radius", "1024", "NoiseAmplitude", "300", "BoltWidth", "35",
    "TextureScroll", "35", "rendercolor", "117 74 2", "renderamt", "100",
    "spawnflags", "1", nullptr};
const char* const kColumnKeys[] = {
    "LightningStart", "ap_zap_a_top", "LightningEnd", "ap_zap_a_bottom",
    "texture", "sprites/lgtning.spr", "StrikeTime", "1", "life", "0",
    "NoiseAmplitude", "0", "BoltWidth", "200", "TextureScroll", "10",
    "rendercolor", "223 227 196", "renderamt", "20", "spawnflags", "1", nullptr};
const char* const kShaftBlueKeys[] = {
    "LightningStart", "ap_zap_d_top", "LightningEnd", "ap_zap_d_bottom",
    "texture", "sprites/lgtning.spr", "StrikeTime", "4", "life", "1",
    "NoiseAmplitude", "80", "BoltWidth", "25", "TextureScroll", "10",
    "rendercolor", "38 49 244", "renderamt", "100", "spawnflags", "1", nullptr};
const char* const kShaftWhiteKeys[] = {
    "LightningStart", "ap_zap_d_top", "LightningEnd", "ap_zap_d_bottom",
    "texture", "sprites/lgtning.spr", "StrikeTime", "5", "life", "1",
    "NoiseAmplitude", "80", "BoltWidth", "30", "TextureScroll", "10",
    "rendercolor", "210 213 253", "renderamt", "100", "spawnflags", "1", nullptr};
const char* const kCrossKeys[] = {
    "LightningStart", "ap_zap_e_top", "LightningEnd", "ap_zap_e_bottom",
    "texture", "sprites/lgtning.spr", "StrikeTime", "5", "life", "2",
    "NoiseAmplitude", "80", "BoltWidth", "30", "TextureScroll", "10",
    "rendercolor", "38 49 244", "renderamt", "200", "spawnflags", "5", nullptr};

const char* const kATop[] = {"targetname", "ap_zap_a_top", nullptr};
const char* const kABottom[] = {"targetname", "ap_zap_a_bottom", nullptr};
const char* const kDTop[] = {"targetname", "ap_zap_d_top", nullptr};
const char* const kDBottom[] = {"targetname", "ap_zap_d_bottom", nullptr};
const char* const kETop[] = {"targetname", "ap_zap_e_top", nullptr};
const char* const kEBottom[] = {"targetname", "ap_zap_e_bottom", nullptr};

const char* const kSpark1[] = {"MaxDelay", "1", nullptr};
const char* const kSpark3[] = {"MaxDelay", "3", nullptr};
const char* const kSpark4[] = {"MaxDelay", "4", nullptr};
const char* const kSpark5[] = {"MaxDelay", "5", nullptr};

// In spawn order: the targets before the beams that look them up, and the arc
// first of all, since it is the name `DressHubChamber` checks for. Coordinates
// are `c1a0c`'s own; a beam's origin is irrelevant to where it draws, so those
// keep theirs only for the sake of matching the source.
const ChamberEntity kChamber[] = {
    {"env_beam", {1664, 626, 136}, kArcKeys},  // `pp`: the core, arcing at walls
    {"info_target", {1632, 604, -28}, kATop},
    {"info_target", {1632, 604, -344}, kABottom},
    {"info_target", {1628, 592, 192}, kDTop},
    {"info_target", {1640, 576, -320}, kDBottom},
    {"info_target", {1628, 732, 192}, kETop},
    {"info_target", {1644, 520, 152}, kEBottom},
    {"env_beam", {1160, 464, -320}, kColumnKeys},     // the faint glow column
    {"env_beam", {1272, 464, -320}, kShaftBlueKeys},  // the shaft to the floor
    {"env_beam", {1320, 464, -320}, kShaftWhiteKeys},
    {"env_beam", {1360, 464, -320}, kCrossKeys},  // random strikes across it
    {"env_spark", {1660, 680, 148}, kSpark1},
    {"env_spark", {1704, 624, 152}, kSpark4},
    {"env_spark", {1696, 496, 280}, kSpark3},
    {"env_spark", {1752, 712, 280}, kSpark3},
    {"env_spark", {1560, 656, 280}, kSpark3},
    {"env_spark", {1548, 632, -336}, kSpark1},
    {"env_spark", {1624, 668, -303}, kSpark5},
};

bool g_chamber_wanted = false;

bool OnHubMap() { return std::string(STRING(gpGlobals->mapname)) == kHubMap; }

void SetKey(edict_t* edict, const char* classname, const char* key,
            const char* value) {
    // Through `DispatchKeyValue`, which is how the engine hands a map's own
    // keyvalues over: the entvars fields first (targetname, rendercolor,
    // spawnflags), then the entity's own `KeyValue` for the rest.
    KeyValueData kvd;
    kvd.szClassName = const_cast<char*>(classname);
    kvd.szKeyName = const_cast<char*>(key);
    kvd.szValue = const_cast<char*>(value);
    kvd.fHandled = FALSE;
    DispatchKeyValue(edict, &kvd);
}

}  // namespace

void PrecacheHubChamber() {
    if (!OnHubMap()) {
        return;
    }
    // By hand for the beams: `UTIL_PrecacheOther("env_beam")` would precache a
    // beam with no texture set, which is a precache of the empty string.
    PRECACHE_MODEL((char*)"sprites/lgtning.spr");
    UTIL_PrecacheOther("env_spark");
}

void RequestHubChamber() { g_chamber_wanted = OnHubMap(); }

void DressHubChamber() {
    if (!g_chamber_wanted) {
        return;
    }
    g_chamber_wanted = false;

    if (UTIL_FindEntityByTargetname(nullptr, "ap_zap_core") != nullptr) {
        return;  // restored from a save made in the hub
    }

    std::vector<CBaseEntity*> spawned;
    for (const ChamberEntity& source : kChamber) {
        edict_t* edict = CREATE_NAMED_ENTITY(MAKE_STRING(source.classname));
        if (FNullEnt(edict)) {
            Trace((std::string("  could not create ") + source.classname).c_str());
            continue;
        }
        edict->v.origin = Vector(source.origin[0] + kChamberOffset[0],
                                 source.origin[1] + kChamberOffset[1],
                                 source.origin[2] + kChamberOffset[2]);
        for (const char* const* kv = source.keyvalues; *kv != nullptr; kv += 2) {
            SetKey(edict, source.classname, kv[0], kv[1]);
        }
        DispatchSpawn(edict);
        CBaseEntity* entity = CBaseEntity::Instance(edict);
        if (entity != nullptr) {
            spawned.push_back(entity);
        }
    }

    // What the engine does for a map's own entities once they have all spawned.
    // The glow column is a server-side beam, and it finds its two ends here;
    // everything else is a no-op.
    for (CBaseEntity* entity : spawned) {
        entity->Activate();
    }
}

bool WasRequested(const std::string& map_name) {
    if (g_intended_map.empty() || g_intended_map != map_name) {
        return false;
    }
    // Consumed, so it answers for exactly one arrival. A stale one left lying
    // around would authorise a later restore into the same map, which is the
    // thing being guarded against.
    g_intended_map.clear();
    return true;
}

bool LastRequestCold() { return g_intended_cold; }

bool InterceptChangeLevel(const std::string& from_map, const std::string& to_map) {
    if (!Data().Loaded()) {
        return false;  // ordinary Half-Life; leave every transition alone
    }
    if (TransitionsMode()) {
        return false;  // one walked world: chapter boundaries are not exits
    }

    const Chapter* from = Data().ChapterOfMap(from_map);
    const Chapter* to = Data().ChapterOfMap(to_map);

    if (from == nullptr) {
        // Leaving the hub or the hazard course by the game's own route. Not a
        // mission boundary, and not ours to take over.
        return false;
    }
    if (to != nullptr && to->key == from->key) {
        return false;  // inside a mission: retail's own transition, untouched
    }

    // Leaving the mission. Whether that means *finishing* it depends on which
    // way the player walked: Half-Life's transitions are two-way, and walking
    // back through the door you came in lands you in the previous mission. That
    // has to be caught -- its checks would fire in a mission that may not even
    // be unlocked -- but it is not an achievement.
    const bool forwards = to != nullptr && to->index > from->index;

    if (forwards && SendChapterComplete(*from)) {
        Notify(from->name + " complete. Returning to the hub.");
    } else if (forwards) {
        Notify(from->name + " could not be recorded: the client is not connected. "
               "Returning to the hub.");
    } else {
        Notify(std::string("That way leads out of ") + from->name +
               ". Returning to the hub.");
    }

    RequestMap(kHubMap);
    return true;
}

bool InterceptEndSection(const std::string& map_name) {
    if (!Data().Loaded()) {
        return false;  // ordinary Half-Life: the game ends as it always did
    }
    const Chapter* chapter = Data().ChapterOfMap(map_name);
    if (chapter == nullptr || !chapter->CompletesOnEndSection()) {
        return false;
    }

    // Blue Shift's finale ends here rather than on a transition: `ba_outro`
    // has nowhere further to go, and retail drops to the main menu. That is the
    // mission finished, and the hub rather than the menu is where the run
    // carries on.
    if (SendChapterComplete(*chapter)) {
        Notify(chapter->name + " complete. Returning to the hub.");
    } else {
        Notify(chapter->name + " could not be recorded: the client is not connected. "
               "Returning to the hub.");
    }
    RequestMap(kHubMap);
    return true;
}

void RunDeferred() {
    if (g_pending_command.empty()) {
        return;
    }
    // The whole command line, built by whoever asked: `map` for a cold start,
    // `load` for a warp point.
    std::string command = g_pending_command + "\n";
    g_pending_command.clear();

    SERVER_COMMAND(&command[0]);
    SERVER_EXECUTE();
}

}  // namespace ap
