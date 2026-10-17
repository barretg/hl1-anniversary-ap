#include "ap_checkdata.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>

#include "ap_text.h"

namespace ap {

bool Chapter::HasMap(const std::string& map) const {
    for (const std::string& name : maps) {
        if (name == map) {
            return true;
        }
    }
    return false;
}

bool Chapter::IsLastMap(const std::string& map) const {
    return !maps.empty() && maps.back() == map;
}

static TriggerType TriggerFromName(const std::string& name) {
    if (name == "map_reached") return TriggerType::MapReached;
    if (name == "chapter_complete") return TriggerType::ChapterComplete;
    if (name == "charger") return TriggerType::Charger;
    if (name == "weapon_pickup") return TriggerType::WeaponPickup;
    if (name == "fired") return TriggerType::Fired;
    if (name == "heal_pickup") return TriggerType::HealPickup;
    if (name == "ammo_pickup") return TriggerType::AmmoPickup;
    if (name == "scientist") return TriggerType::Scientist;
    if (name == "barney") return TriggerType::Barney;
    if (name == "soldier") return TriggerType::Soldier;
    return TriggerType::Unknown;
}

// A charger's arg is `<classname>@<x y z>`.
static bool ParseChargerArg(const std::string& arg, Location& out) {
    const size_t at = arg.find('@');
    if (at == std::string::npos) {
        return false;
    }
    out.charger_classname = arg.substr(0, at);
    return ParseVector(arg.substr(at + 1), out.at);
}

// A pickup's arg is `<classname>@<x y z>[#<ordinal>]`.
static bool ParsePickupArg(const std::string& arg, Location& out) {
    const size_t at = arg.find('@');
    if (at == std::string::npos) {
        return false;
    }
    out.pickup_classname = arg.substr(0, at);
    out.crate = out.pickup_classname == "func_breakable" ||
                out.pickup_classname == "func_pushable";
    std::string where = arg.substr(at + 1);
    const size_t hash = where.find('#');
    if (hash != std::string::npos) {
        out.ordinal = static_cast<int>(ParseLong(where.substr(hash + 1)));
        where = where.substr(0, hash);
    }
    return ParseVector(where, out.at);
}

std::string PickupKey(const std::string& map, const std::string& classname,
                      const int at[3], int ordinal) {
    char where[64];
    std::snprintf(where, sizeof(where), "|%d %d %d|%d", at[0], at[1], at[2], ordinal);
    return map + "|" + classname + where;
}

bool CheckData::Load(const std::string& path, const std::string& extra) {
    chapters.clear();
    locations.clear();
    pickup_index.clear();
    gated_classnames.clear();
    starting_weapons.clear();
    changelevels.clear();
    seam_doors.clear();
    transitions.clear();
    format_version = 0;
    data_version.clear();
    goal_chapter.clear();
    campaigns.clear();

    std::ifstream main_file(path.c_str());
    if (!main_file) {
        return false;
    }
    // `extra`'s records read as if they followed the file's own.
    std::stringstream file;
    file << main_file.rdbuf();
    if (!extra.empty()) {
        std::ifstream more(extra.c_str());
        // An empty file inserts nothing, which fails the stream.
        if (more && more.peek() != std::ifstream::traits_type::eof()) {
            file << "\n" << more.rdbuf();
        }
    }
    file.clear();

    std::string line;
    while (std::getline(file, line)) {
        line = Trim(line);
        if (line.empty() || line[0] == '#') {
            continue;
        }

        const std::vector<std::string> f = Split(line, '|');
        const std::string& record = f[0];

        if (record == "V" && f.size() >= 2) {
            format_version = static_cast<int>(ParseLong(f[1]));
        } else if (record == "D" && f.size() >= 2) {
            data_version = f[1];
        } else if (record == "G" && f.size() >= 2) {
            goal_chapter = f[1];
        } else if (record == "C" && f.size() >= 6) {
            Chapter chapter;
            chapter.index = static_cast<int>(ParseLong(f[1]));
            chapter.key = f[2];
            chapter.name = f[3];
            chapter.maps = Split(f[4], ',');
            chapter.is_goal = ParseBool(f[5]);
            // Format 2. Absent in an older file, which reads as false and gives
            // the old behaviour of never completing on arrival.
            chapter.complete_on_arrival = f.size() >= 7 && ParseBool(f[6]);
            // Format 5.
            if (f.size() >= 9) {
                chapter.campaign = f[7];
                chapter.complete_on = f[8];
            }
            chapters.push_back(chapter);
        } else if (record == "N" && f.size() >= 6) {
            Campaign campaign;
            campaign.key = f[1];
            campaign.shortname = f[2];
            campaign.name = f[3];
            campaign.goal_chapter = f[4];
            campaign.armour_item = f[5];
            campaigns.push_back(campaign);
        } else if (record == "L" && f.size() >= 6) {
            Location location;
            location.id = ParseLong(f[1]);
            location.map = f[2];
            location.type = TriggerFromName(f[3]);
            location.name = f[5];

            switch (location.type) {
                case TriggerType::ChapterComplete:
                    location.chapter = f[4];
                    break;
                case TriggerType::WeaponPickup:
                    location.classnames = Split(f[4], ',');
                    break;
                case TriggerType::Fired:
                    location.fires = f[4];
                    break;
                case TriggerType::HealPickup:
                case TriggerType::AmmoPickup:
                case TriggerType::Scientist:
                case TriggerType::Barney:
                case TriggerType::Soldier:
                    if (!ParsePickupArg(f[4], location)) {
                        continue;
                    }
                    break;
                case TriggerType::Charger:
                    if (!ParseChargerArg(f[4], location)) {
                        // A charger we cannot place can never be matched, and
                        // pretending otherwise would hide the failure.
                        continue;
                    }
                    break;
                default:
                    break;
            }

            if (f.size() >= 7) {
                location.has_position = ParseVector(f[6], location.position);
            }
            // Format 6. The position before it may be empty.
            if (f.size() >= 8) {
                location.needs = f[7];
            }
            locations.push_back(location);
        } else if (record == "F" && f.size() >= 5) {
            // Format 6. Always right after its `L`, so the owner is the last
            // location read.
            if (!locations.empty() && locations.back().id == ParseLong(f[1])) {
                Location::Source source;
                source.map = f[2];
                source.has_position = ParseVector(f[3], source.position);
                source.needs = f[4];
                if (f.size() >= 6) {
                    source.drop = f[5];
                }
                locations.back().sources.push_back(source);
            }
        } else if ((record == "A" || record == "H" || record == "R" || record == "X") &&
                   f.size() >= 2) {
            // Right after their `L`, like `F`.
            if (locations.empty() || locations.back().id != ParseLong(f[1])) {
                continue;
            }
            Location& owner = locations.back();
            if (record == "A" && f.size() >= 3) {
                Location parsed;
                if (ParsePickupArg(f[2], parsed)) {
                    Location::Alias alias;
                    alias.classname = parsed.pickup_classname;
                    alias.at[0] = parsed.at[0];
                    alias.at[1] = parsed.at[1];
                    alias.at[2] = parsed.at[2];
                    alias.ordinal = parsed.ordinal;
                    owner.aliases.push_back(alias);
                }
            } else if (record == "H" && f.size() >= 3) {
                owner.note = f[2];
            } else if (record == "R") {
                owner.removal_death = true;
            } else if (record == "X") {
                owner.harm_sends = true;
            }
        } else if (record == "K" && f.size() >= 3) {
            gated_classnames.push_back(std::make_pair(f[1], f[2]));
        } else if (record == "S" && f.size() >= 2) {
            starting_weapons.push_back(f[1]);
        } else if (record == "P" && f.size() >= 3) {
            hub_buttons.push_back(std::make_pair(f[1], f[2]));
        } else if (record == "M" && f.size() >= 8) {
            CarriedMonster monster;
            monster.map = f[1];
            monster.classname = f[2];
            monster.targetname = f[3];
            monster.netname = f[4];
            if (!ParseVector(f[5], monster.origin)) {
                // Nowhere to put it. Placing it at the world origin would be a
                // monster in a wall, so drop the record instead.
                continue;
            }
            monster.angle = static_cast<float>(atof(f[6].c_str()));
            monster.spawnflags = static_cast<int>(ParseLong(f[7]));
            carried_monsters.push_back(monster);
        } else if (record == "T" && f.size() >= 4) {
            Changelevel changelevel;
            changelevel.map = f[1];
            changelevel.to = f[2];
            if (ParseVector(f[3], changelevel.at)) {
                changelevels.push_back(changelevel);
            }
        } else if (record == "O" && f.size() >= 3) {
            seam_doors.push_back(std::make_pair(f[1], f[2]));
        } else if (record == "E" && f.size() >= 14) {
            Transition t;
            t.id = f[1];
            t.map = f[2];
            t.to = f[3];
            t.landmark = f[4];
            t.kind = f[6];
            t.partner = f[7];
            t.two_way = f[8] == "1";
            t.yaw = static_cast<float>(atof(f[10].c_str()));
            t.width = static_cast<float>(atof(f[11].c_str()));
            t.height = static_cast<float>(atof(f[12].c_str()));
            t.use_only = f[13] == "1";
            if (f.size() >= 16) {
                t.changetarget = f[14];
                t.changedelay = static_cast<float>(atof(f[15].c_str()));
            }
            if (f.size() >= 17 && !f[16].empty()) {
                t.has_orb_at = ParseVector(f[16], t.orb_at);
            }
            if (ParseVector(f[5], t.at) && ParseVector(f[9], t.origin)) {
                transitions.push_back(t);
            }
        } else if (record == "O" && f.size() >= 6) {
            ReturnTeleporter tp;
            tp.map = f[1];
            tp.yaw = static_cast<float>(atof(f[4].c_str()));
            tp.label = f[5];
            if (ParseVector(f[2], tp.at) && ParseVector(f[3], tp.to)) {
                return_teleporters.push_back(tp);
            }
        } else if (record == "W" && f.size() >= 6) {
            OneWayLip lip;
            lip.map = f[1];
            for (const std::string& group : Split(f[4], ';')) {
                lip.needs.push_back(Split(group, ','));
            }
            lip.names = f[5];
            if (ParseVector(f[2], lip.mins) && ParseVector(f[3], lip.maxs)) {
                one_way_lips.push_back(lip);
            }
        }
        // Anything else is a record type from a newer generator. Ignored rather
        // than refused: the file is additive by design.
    }

    // After the last push_back, so the pointers stay good.
    for (const Location& location : locations) {
        if ((location.type == TriggerType::HealPickup ||
             location.type == TriggerType::AmmoPickup ||
             location.type == TriggerType::Scientist ||
             location.type == TriggerType::Barney ||
             location.type == TriggerType::Soldier) && !location.crate) {
            const int at[3] = {static_cast<int>(std::floor(location.at[0] + 0.5f)),
                               static_cast<int>(std::floor(location.at[1] + 0.5f)),
                               static_cast<int>(std::floor(location.at[2] + 0.5f))};
            pickup_index[PickupKey(location.map, location.pickup_classname, at,
                                   location.ordinal)] = &location;
            for (const Location::Alias& alias : location.aliases) {
                const int alias_at[3] = {static_cast<int>(std::floor(alias.at[0] + 0.5f)),
                                         static_cast<int>(std::floor(alias.at[1] + 0.5f)),
                                         static_cast<int>(std::floor(alias.at[2] + 0.5f))};
                pickup_index[PickupKey(location.map, alias.classname, alias_at,
                                       alias.ordinal)] = &location;
            }
        }
    }

    return Loaded();
}

const Chapter* CheckData::ChapterOfButton(const std::string& targetname) const {
    if (targetname.empty()) {
        return nullptr;  // most of the map: brushes with no name at all
    }
    for (size_t i = 0; i < hub_buttons.size(); ++i) {
        if (hub_buttons[i].first == targetname) {
            return ChapterByKey(hub_buttons[i].second);
        }
    }
    return nullptr;
}

const Chapter* CheckData::ChapterOfMap(const std::string& map) const {
    for (const Chapter& chapter : chapters) {
        if (chapter.HasMap(map)) {
            return &chapter;
        }
    }
    return nullptr;
}

const Chapter* CheckData::ChapterByKey(const std::string& key) const {
    for (const Chapter& chapter : chapters) {
        if (chapter.key == key) {
            return &chapter;
        }
    }
    return nullptr;
}

const Chapter* CheckData::ChapterByIndex(int index) const {
    for (const Chapter& chapter : chapters) {
        if (chapter.index == index) {
            return &chapter;
        }
    }
    return nullptr;
}

const Chapter* CheckData::ChapterByName(const std::string& text) const {
    const std::string wanted = Simplify(text);
    if (wanted.empty()) {
        return nullptr;
    }

    // An exact name first, so `Xen` does not resolve to whichever mission merely
    // contains those letters.
    for (const Chapter& chapter : chapters) {
        if (Simplify(chapter.name) == wanted) {
            return &chapter;
        }
    }

    // Then a chapter key or one of its map names, which is what someone reading
    // the console output or the data files will reach for: `c1a0c`, `c2a5`.
    for (const Chapter& chapter : chapters) {
        if (Simplify(chapter.key) == wanted) {
            return &chapter;
        }
        for (const std::string& map : chapter.maps) {
            if (Simplify(map) == wanted) {
                return &chapter;
            }
        }
    }

    // Finally anything containing what was typed, so `surface` and `gonarch`
    // work. First match in campaign order wins.
    for (const Chapter& chapter : chapters) {
        if (Simplify(chapter.name).find(wanted) != std::string::npos) {
            return &chapter;
        }
    }
    return nullptr;
}

namespace {

// Half-Life as a file older than format 5 describes it: no `N` record, and its
// finale the `G` record's.
const Campaign& HalfLifeDefault(const std::string& goal) {
    static Campaign half_life;
    half_life.key = "half_life";
    half_life.shortname = "hl";
    half_life.name = "Half-Life";
    half_life.goal_chapter = goal;
    half_life.armour_item = "HEV Suit";
    return half_life;
}

}  // namespace

const Transition* CheckData::TransitionById(const std::string& id) const {
    for (const Transition& transition : transitions) {
        if (transition.id == id) {
            return &transition;
        }
    }
    return nullptr;
}

const Campaign* CheckData::CampaignByKey(const std::string& key) const {
    for (const Campaign& campaign : campaigns) {
        if (campaign.key == key) {
            return &campaign;
        }
    }
    if (key == "half_life") {
        return &HalfLifeDefault(goal_chapter);
    }
    return nullptr;
}

const Campaign* CheckData::CampaignByName(const std::string& text) const {
    const std::string wanted = Simplify(text);
    if (wanted.empty()) {
        return nullptr;
    }
    for (const Campaign& campaign : campaigns) {
        if (Simplify(campaign.key) == wanted || Simplify(campaign.shortname) == wanted ||
            Simplify(campaign.name) == wanted) {
            return &campaign;
        }
    }
    return nullptr;
}

const Campaign& CheckData::CampaignOfMap(const std::string& map) const {
    const Chapter* chapter = ChapterOfMap(map);
    const Campaign* campaign =
        CampaignByKey(chapter != nullptr ? chapter->campaign : "half_life");
    return campaign != nullptr ? *campaign : HalfLifeDefault(goal_chapter);
}

const Location* CheckData::LocationById(long id) const {
    for (const Location& location : locations) {
        if (location.id == id) {
            return &location;
        }
    }
    return nullptr;
}

const Location* CheckData::ChargerAt(const std::string& map,
                                     const std::string& classname,
                                     const float at[3]) const {
    const Location* best = nullptr;
    float best_distance = kChargerMatchRadius;

    for (const Location& location : locations) {
        if (location.type != TriggerType::Charger) continue;
        if (location.map != map) continue;
        if (location.charger_classname != classname) continue;

        const float dx = location.at[0] - at[0];
        const float dy = location.at[1] - at[1];
        const float dz = location.at[2] - at[2];
        const float distance = std::sqrt(dx * dx + dy * dy + dz * dz);
        if (distance <= best_distance) {
            best_distance = distance;
            best = &location;
        }
    }

    return best;
}

const Location* CheckData::PickupAt(const std::string& map,
                                    const std::string& classname,
                                    const int at[3], int ordinal) const {
    const auto found = pickup_index.find(PickupKey(map, classname, at, ordinal));
    return found == pickup_index.end() ? nullptr : found->second;
}

const Location* CheckData::CrateAt(const std::string& map,
                                   const std::string& classname,
                                   const float centre[3]) const {
    const Location* best = nullptr;
    float best_distance = kCrateMatchRadius;
    for (const Location& location : locations) {
        if (!location.crate || location.map != map ||
            location.pickup_classname != classname) {
            continue;
        }
        const float dx = location.at[0] - centre[0];
        const float dy = location.at[1] - centre[1];
        const float dz = location.at[2] - centre[2];
        const float distance = std::sqrt(dx * dx + dy * dy + dz * dz);
        if (distance <= best_distance) {
            best_distance = distance;
            best = &location;
        }
    }
    return best;
}

std::vector<const Location*> CheckData::FiredBy(const std::string& map,
                                                const char* targetname) const {
    std::vector<const Location*> found;
    for (const Location& location : locations) {
        if (location.type == TriggerType::Fired && location.fires == targetname &&
            location.map == map) {
            found.push_back(&location);
        }
    }
    return found;
}

const Location* CheckData::WeaponPickupFor(const std::string& classname,
                                           const std::string& map) const {
    // The map only has to be *a* campaign map, not the one the location is
    // anchored to.
    //
    // "First Shotgun" is one check for the first shotgun of the run, and the
    // generator anchors it to the earliest map that contains one so the apworld
    // has somewhere to put it in the region graph. Requiring the player to pick
    // up that particular copy is a different and much stricter thing: Office
    // Complex alone has five shotguns across four of its maps, and taking any of
    // the other four meant the check never fired at all. The one in the anchor
    // map is not even the one most players walk into first.
    //
    // Widening this cannot make a check available earlier than the anchor,
    // because the anchor *is* the earliest map in campaign order that has one --
    // so nothing comes into reach that logic did not already allow.
    //
    // It does have to be the same game's map: each game has its own "First
    // Crowbar", and a Blue Shift crowbar is not Half-Life's.
    if (ChapterOfMap(map) == nullptr) {
        return nullptr;  // the hub or the hazard course: finding one here is not
                         // finding it in the campaign
    }
    const std::string& game = CampaignOfMap(map).key;

    for (const Location& location : locations) {
        if (location.type != TriggerType::WeaponPickup) continue;
        if (CampaignOfMap(location.map).key != game) continue;
        for (const std::string& name : location.classnames) {
            if (name == classname) {
                return &location;
            }
        }
    }
    return nullptr;
}

std::string CheckData::ItemGating(const std::string& classname) const {
    for (const auto& entry : gated_classnames) {
        if (entry.first == classname) {
            return entry.second;
        }
    }
    return std::string();
}

std::vector<std::string> CheckData::ClassnamesFor(const std::string& item_name) const {
    std::vector<std::string> found;
    for (const auto& entry : gated_classnames) {
        if (entry.second == item_name) {
            found.push_back(entry.first);
        }
    }
    return found;
}

}  // namespace ap
