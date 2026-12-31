# nostalRE fork of rAthena

This fork carries the rAthena changes used by nostalRE Nova. It is based on
[si-klyde/rathena-nostalre](https://github.com/si-klyde/rathena-nostalre), branch `nostalre`,
commit `a219de876`. The [Nova launcher](https://github.com/mvgiacomello/nostalre-launcher-retroid-pocket-nova/tree/nova)
takes the branch `nova` as its
`server/` submodule and builds the Android app and the desktop servers from it
(`scripts/build-server.sh`, `scripts/build-apk.sh`). The app bundles
login, char and map servers built from this source, together with this tree's
`conf/`, `db/` and `npc/` folders and a SQLite database made from `sql-files/`.

rAthena is licensed under the GNU General Public License version 3
([LICENSE](LICENSE)). These changes are distributed under the same terms.

## Baseline and modifications

- Upstream: [rathena/rathena](https://github.com/rathena/rathena) at
  `d4b8e7b8f16061cc2496d377ac8f777ce72a4f39` (2026-10-06).
- Modified since 2026-10-08: by si-klyde and contributors, Eppy-xDYS among them, on the
  `nostalre` branch until 2026-11-27; by [alvarodms](https://github.com/alvarodms/rathena-nostalre)
  in November 2026; and for the Retroid Pocket Nova by Mauricio Giacomello since 2026-12-29.
  `git diff d4b8e7b8 -- <path>` shows any file's changes, `git log a219de876..nova` those
  since si-klyde's branch.
- Many of the older changes carry a `Ragnarok Solo` comment, after the private project this
  code came from.

Summary:

- Optional embedded SQLite backend instead of MySQL: `ENABLE_SQLITE` CMake
  option, `src/common/sql_sqlite.cpp`, the SQLite amalgamation in
  `3rdparty/sqlite` (public domain), `tools/mysql2sqlite.py`, and the
  `sql-compat-test` tool.
- Saves survive a battery pulled or an app killed: the char-server's connection is
  `synchronous=FULL`, the packets of one character save are one transaction
  (`ChmapifSaveBatch`, `src/char/char_mapif.cpp`), and a char-server told to stop reads
  what the map server still sends first, for 8 s at most (`char_finish_map_saves`).
- A save the database refuses (a full disk) loses nothing while the char-server runs. The map server counts most of it as
  saved and sends it once: storages, variables, quests, achievements, and all of a player who left. So the char-server
  keeps the refused packets, the newest of each thing (`refused_saves`, `src/char/char_mapif.cpp`), and writes them again
  in one transaction before the next save, before any other packet and when it stops. What asks for them meanwhile (a
  login, a storage) is answered inside that transaction, so it is right even when the disk is still full. What the
  char-server itself changed since (an expelled party member) stays. A character is not deleted while some are left.
  They are in memory only: a char-server killed before there is room loses them.
- Query fixes for SQLite operator precedence and trailing-space login IDs.
- `RA_KEEP_CWD` keeps the working directory when binaries live apart from
  `conf/`; overridable CMake output directories for cross builds.
- Monster HP bar for every packet version; packet obfuscation off.
- No version line and no message of the day at login (`display_version`, `conf/motd.txt`).
- Hair style limits per sex and race; elemental ATK never negative.
- Single-player configuration: local-only IPs, instant character delete,
  pincode off, MVP EXP message on, homunculus growth message off.
- NPC and warp positions for current client map data (Renewal Izlude, no
  airship docks).
- Custom NPCs on (`npc/scripts_custom.conf`): Job Master, Warper, Healer
  (free), Stylist, Reset Girl and Recruiter, in Prontera's square. Prontera's Healer
  moved to 162,195, clear of the Ash-Vacuum Warper. `npc/nostalre_off.conf`
  (empty here) takes `delnpc:` lines for the ones the app's player turns off.
- Booster Event (`npc/custom/booster.txt`, off by default: the app adds an `npc:` line
  for it): kRO's 2021 Booster Promotion. A Booster Registration NPC (Prontera 168,300)
  gives each character a Booster Call and Booster Pack (1), and makes a Base Lv 1
  Novice a High Novice (transcended without a rebirth, like kRO's); the Booster Call
  (item 100337, its script was a TODO) summons the Booster Assistant next to the
  player (`duplicate_dynamic`), with the Booster Coin Shop, EXP potion exchange, daily
  hunting and item collection quests (reset at 4:00 server time). A Booster Equipment
  NPC (Prontera 166,300) trades tickets and coins for Metal, Booster, shadow and
  Illusion gear. The shops are barters in `npc/custom/booster_barters.yml`, imported by
  `npc/custom/barters.yml`, so they load even with the event off (nothing opens them).
  Renewal only: Classic has none of the items, so it leaves the import out.
- Hunting Missions (`npc/custom/quests/hunting_missions.txt`, off by default) picks its
  monsters from the loaded mob database: rAthena's asks an SQL table this fork has not got.
- `@away on|off` (`src/map/away.cpp`), for every player: the client sends it when the
  game leaves the screen, as on a handheld put to sleep. The character is saved at once
  and stands where it is; monsters let go of it and of its companions and cannot hurt
  them, and it earns nothing. Any act of the player ends it, as does logging out: a walk,
  an attack, a skill, an item, a click on an NPC, another command. Talk does not, nor do
  the packets a client sends by itself. HP and SP come back meanwhile, as when sitting still, and
  a pet and a homunculus do not get hungrier: one that starves is lost.
- `@gearrefine <equip position> <level>` and `@gearenchant <equip position> <slot> <enchant id, 0 for none>`
  (`src/custom/atcommand.inc`), for GMs: the client's Game Master page. The first sets a worn item's refine to a level, where
  `@refine` adds to it, and says so when the item takes none. Neither takes the item off. The second puts one of the item db's enchants (`SubType:
  Enchant`: INT+3 and the like) into a slot of a worn item, without its cost or its rules, but never over a card.
- Instances for one: no NPC asks for a second party member (Endless Tower, Orc's Memory,
  Nidhoggur's Nest, Sealed Shrine did), and a click on an NPC that books instances makes a
  party of one for a player who has none (`instance_party_of_one`, on;
  `party_for_instance`, `src/map/party.cpp`). The script parser marks those NPCs.
- Job Master offers the 4th job change: its check kept the transcendent bit,
  which no 4th job's class has, so no transcendent 3rd job got the option.

## Population Engine

Fake players ("shells") from the
[Population Engine](https://github.com/YlenXWalker/Population-Engine) by Louis T
Steinhil (GPL-3.0), taken from its commit `2cfb45d` (built on the same rAthena
baseline): `src/map/population_engine*`, `db/population_*.yml`,
`conf/battle/population_engine.conf`, `npc/custom/population/arena.txt`, and the
engine's hooks in rAthena's own files. Left out: its committed `conf/import/`
and `db/import/` trees, the `PACKETVER` define in `src/custom/defines_pre.hpp`
(CMake sets it), the FluxCP `sql-files/population_engine/` table and the build
files we do not use. Our changes carry a `nostalRE` comment:

- `population_engine_enable` (off by default): when off, no yml is read, no
  timer runs, `@populate`/`@reloadpopenginedb` refuse and the arena NPC idles.
  `conf/battle_athena.conf` imports the engine conf before the app's import.
- The FluxCP stats query (MySQL-only syntax, a table we do not ship) is compiled
  out of the SQLite build.
- Shells can join a player's party as companions: `party_invite` on a shell, or a
  whispered "party" (which makes a party for a player without one); "leave" or
  "bye" dismisses one, and so does expelling it. A companion holds a member slot
  on the map server only (`party_companion_add`, `src/map/party.cpp`), so the
  char-server and the database never see it; one record in
  `population_engine.cpp` says whose it is, and every way out goes through
  `population_engine_companion_dismiss`. It follows its owner, across maps too,
  and helps in fights. It reacts to its owner's moves a moment late, trails a
  walking owner at its own distance, and around an owner standing still takes a
  free cell of its own by role (a tank in front, healers, casters and ranged
  weapons behind, the rest at a side), shifting now and then. It is a party member for EXP: Even Share pools its kills
  with the player's (a party made by the whisper starts on Even Share), Each Take
  keeps them its own, and its share is lost. The char-server's
  `party_share_level` gap applies to it too (`party_exp_share_allowed`, read from
  `inter_athena.conf` by the map server as well). Loot priority on its kills goes
  to its owner, like a mercenary's. It can die: Resurrection and the like revive
  it, and if nobody does it gets up next to its owner when they change map or
  after `population_engine_companion_revive_ms`.
  `population_engine_companion_max` sets the limit per player.
- Nothing breaks or strips a shell's gear (`status_calc_pc_sub`): it cannot repair it or
  put it on again. One with a two-handed weapon gets no shield.
- Classic has none of the Paradise gear most of `db/population_gear_sets.yml` is made of, so
  a set names Classic's own under `ClassicWeapon`, `ClassicArmor` and so on, read instead.
- A companion has a role: a tank (Swordman's line) draws the monsters on the others to
  itself, bosses and the undead too, and does not run at low HP; a healer (Acolyte's
  line, but Monks) and a damage dealer (the rest) play as their class does. All fight an
  MVP that is on their party, or that their owner attacks, but start on none by themselves
  (`population_engine_companion_bosses`, on).
- Companions come back (`population_engine_companion_persist`, on). Who is with a player is
  kept in that character's variables `POP_COMPANION$[]` (name, role, job, looks, gear, the
  levels it is behind its owner: `core/population_companion.hpp`, tested in `src/test/`),
  written when one joins or leaves for good ("bye", expelled, the owner leaves the party).
  The shell itself goes with a logout, a restart or a map it cannot enter (WoE,
  battlegrounds, `partylock`), and is made again from them
  (`runtime/population_companion.cpp`). So is one its owner has outgrown by 5 levels: it
  is back at their level, with its next job when due. A shell of the crowd that has its
  name by then goes; when a player or another's companion has it, it gets a new one.
- They enter instances (`population_engine_companion_instances`, on) and count for its
  users. `pc_setpos` on a companion, on any shell in an instance, or within a shell's own
  map moves it at once (`population_engine_shell_warp`): a shell has no client to finish a
  warp, so it was lost when an instance ended, or when a Rogue used Snatch, which takes the
  Rogue along: another shell then took its place in a camp.
- Shells wear clothes colours 0 to 3 (`POP_CLOTHES_COLORS`), which every class has a palette
  for in kRO's data; only third classes and later have all 8.
- The Recruiter (`npc/custom/recruiter.txt`, Prontera 147,190) sends a tank, a healer or a
  damage dealer of the player's level, making a party for a player without one: the script
  commands `companion_recruit(<role>)`, `companion_count()` and `companion_dismiss()`
  (`src/custom/script.inc`).
- `population_engine_max_count` 500.
- `population_engine_map_levels` (on): autosummoned shells take their level from
  the mean level of their map's permanent monsters, with a floor by class (a
  Knight is at least 55, as players change job late; `core/population_levels.hpp`,
  tested in `src/test/`); towns and maps with no monsters use 30-150. A class
  whose floor is clearly above the map steps down (Knight to Swordsman to
  Novice); a first class on a map with monsters from level 50 may step up to a
  second class, and from level 70 always does (Swordsman to Knight or Crusader).
  A second class of the six first classes' lines is transcendent on
  `population_engine_trans_pct` (30) of rolls, and a third class when the level
  rolled in its map's band (a party member's own) is past 99, where a second
  class stops, and only then (Magmarings, 88-106, and towns have some): Knight
  to Rune Knight, Lord Knight to its transcendent Rune Knight. A third class too
  high for its map steps down to its transcendent second class (Rune Knight to
  Lord Knight), which steps down to its second class below 60. A transcendent or
  third class wears its second class's `population_engine.yml` entry when it has
  none, has its own skills from `db/population_skill_db.yml` (3rd jobs pay no
  items, as all shells), stats up to its job's maximum (130 for third classes),
  and rides its own mount: a Rune Knight a dragon, a Mechanic its Mado Gear.
  Monster levels 100-141: Rachel, Niflheim, Splendide, Malangdo, Dicastes and
  Bifrost fields, Kiel, Abyss Lake, Bio Lab, Odin, Juperos, Nidhoggur, Thor,
  Rachel Sanctuary, the Abbey and Dicastes dungeons (`combat_pve`).
  Either way it still counts as its spawn-table job. Stats are fitted to what the
  level has in its era's `statpoint.yml`, gear to what it can wear; a shell below its
  whole weapon pool gets the plainest weapon of that kind its job can wear.
  Off, and arena and `@populate` shells either way: the profile's range or 99/70.
  `@populate levels` lists the shells on your map.
- Personalities (`db/population_personality.yml`, `population_personality_db.cpp`):
  each autosummoned shell rolls a build and a temperament at spawn. A build is
  what a player made of their class and links to the other files: the jobs it is
  for (by weight), a skill set (a `Name:` entry in `db/population_skill_db.yml`,
  whose unnamed entry per job stays the default), a gear set from
  `db/population_gear_sets.yml`, stat ranges, names and chat. A temperament is how
  they play, whatever their class: reaction time when a fight starts, precision
  (the share of choices that are its best, and of dodges it makes), idle
  pauses after a kill, the pause before its next skill (`SkillGapMs`, no less
  than its attack motion), the share of others' monsters it takes anyway
  (`KillSteal`) and how far a camp roamer strays (`Leash`, a share of the map).
  Both weigh the kinds of skill they prefer. A job with no build keeps its
  `population_engine.yml` entry and still gets a temperament. Builds so far:
  Priest (support, battle), Wizard (area, bolts), Knight (two-handed, spear),
  Hunter (traps, arrows). `@populate levels` shows `build/temperament`, reaction,
  precision, the skills and basic attacks it chose and the pauses it took. Shells
  only act within sight of a player, as before.
- `population_engine_scored_skills` (on): a shell weighs its usable skills and a
  basic attack instead of rotating them: the skill's `Rate` as a weight, the
  element against the target, cast time and delay, SP, the monsters an area skill
  would hit, a primed combo finisher, and its personality's `Prefers`. Skill
  entries may say what they are for with `Kind:`. The conditions still decide
  what can be cast. A caster waits out its delay instead of meleeing. A skill cast
  again and again weighs less each time. Off: the old rotation, with
  `population_engine_shell_basic_attack_chance`.
- Shells play beside players as players do (`core/population_manners.hpp`, unit
  tested in `src/test`, run by ctest). They pay SP for their skills (no permanent
  `state.autocast`; an immortal shell loses SP, not HP) and, alone and low on SP
  with nothing to fight, sit until most of it is back. They leave alone a monster
  someone else fights: one after another player or shell, one a nearby player hit,
  or one another shell went for first; one after them or their party they fight.
- Shell parties (`db/population_party.yml`, `population_engine_parties`, on): on
  the maps the file lists (Payon Fields 08 and 09, Geffen Fields 06 and 10, the
  Orc Dungeon's first floor, Veins Field 03, Sograt Desert 17)
  some shells play as a party. A party is a tactic and its slots, each slot a
  duty; the one tactic so far is `camp`: the leader (`anchor`) stands on a camp
  spot, half of them with a recruiting chat room; a `support` by them heals,
  buffs and raises the party's members and nobody else; `roamer`s hunt within
  `Roam` cells of the camp (`map`: anywhere) and walk back when they are hurt, out
  of SP, out of Blessing and Increase Agility or out long enough, wait there to be
  topped up (low on SP they sit, unless a Professor is there, and the priest casts
  Magnificat) and leave again; a `performer` Bard with a Dancer on the next cell keeps songs
  and ensembles up; a `battery` Professor gives SP with Soul Exchange and turns
  its own HP into SP, which the support heals back. Members at the camp fight
  only what attacks the camp, and those with nothing to cast sit down.
  A map entry says how many parties the map holds (scaled by
  `population_engine_density_pct`), where they camp (`Camps`, else a spot by one
  of the map's warps) and how likely the optional slots are there. A party takes
  its members out of the map's shells: as the map fills, the spawner gives its
  next shell to a party with a free place, in the place's class, and the quota
  counts it as the job it was going to be. A map's parties are a level range,
  its entry's `Levels` or from 8 below its monsters to 7 above (Renewal gives
  more EXP for monsters above you); each party takes a window of it 15 levels
  wide at most, so it shares EXP, and each member a level in the window. A member
  too low for its slot's class gets the class below (a second class from 55), so
  where second classes start some parties have them; a second class may be
  transcendent, and a member past 99 is a third class (most of Magmarings'
  95-110; never a performer or a battery, who stays at 99); a performer, a battery or a
  support who would be a Novice is left out. A slot's `SkillSet` and `Build` can
  list several, each member taking the one for its class (`priest_camp` for a
  Priest, `acolyte_camp` for an Acolyte). A party is its own party id on
  its members (in the fake range, so party skills and songs reach the party
  alone: `party_foreachsamemap` takes its members); it is not a real party. A
  player in no party asks to join by entering the leader's chat room or whispering
  "party" to a member; the answer comes a few seconds later, as a player types,
  with a party invite named for the leader ("Ragnar Party"). Taking it makes the
  party (Even Share, the player leads; their own name when the leader's is taken),
  the members take companion slots in it
  and keep their duties, and the leader closes the room. The player sees their
  HP, shares EXP (members' levels count for `party_share_level`; their shares
  are lost) and gets the camp's heals, buffs, songs and Resurrection; the camp
  defends them too. Leaving the map, logging out or leaving the party ends it,
  and the members go back to the party's own id; an expelled member stays out
  until then. A player already in a party is told to leave it first; a member
  invited to a player's party says it is in one. Members tick on any map a player is on,
  seen or not, or the roamers would never come back; they do not take portals.
  A member killed in sight of a healer with Resurrection waits a minute for it;
  any other gets up on its cell at the camp after the party's `Respawn`, the
  same shell (a plain shell's respawn makes a new one). Two skill conditions for
  it, `ally_dead`, `ally_sp_below` and `ally_sp_low`, and five skill sets (`priest_camp`,
  `acolyte_camp`, `professor_battery`, `bard_camp`, `dancer_camp`). `@populate parties` lists the
  map's parties and what each member is doing. Files:
  `config/population_party_db.cpp`, `runtime/population_party.cpp`, and the
  "shell parties" section of `population_engine.cpp`.
- Sages, Professors and Sorcerers cast Dispell only on players: a new skill
  condition, `enemy_is_player`, keeps it for PvP and the arena. Against monsters
  it was mostly wasted SP, and it could even thaw a monster someone had frozen.
- Vendor shells stand in the main towns: one `VendorPlacement:` list at the end
  of `db/population_vendors.yml` (a body entry without `VendorKey`) names the
  maps, Prontera with the most, each with a box around the town centre. Upstream
  put them all on `prt_mk`, which no warp leads to. A vendor's cell keeps 3 cells
  from any NPC or warp and skips `novending`; it holds its stall for a random
  shift (`population_engine_vendor_shift_min_ms`/`_max_ms`, 15-45 min), then a
  new vendor opens elsewhere in the box. Untradeable items are left out of the
  stock (one used to refuse the whole shop), and a shop that still fails is
  logged and its shell released. `@populate vendors` lists the map's shops.
- The app's AI shop settings, each a battle key: `population_engine_vendor_pct`
  (shops per town, apart from density), `_towns` (placement `Tier:` capital,
  main or minor; 12 minor towns added), `_price_pct`, `_loot`/`_supplies`/`_gear`
  (each shop's `Goods:`) and `_cards` (up to 2 non-MVP cards at `CardPrice:` in
  shops marked `CardsBySetting`). A merchant job lists its shops by weight in
  `VendorKeys:` and opens one of the kinds switched on; Alchemists and Creators
  sell potions and buff items, smiths dungeon finds or starter gear. With AI
  shops off, no shop merchants spawn (the pass counted open shops only and kept
  adding sitting merchants up to the cap).
- Shops for one who has nobody to trade with: `materials` (Oridecon, Elunium, steel,
  elemental stones), `catalysts` (gemstones, traps, Alchemist bottles) and `slotted_gear`
  (armour with a card slot). Whatever the price setting, a shop asks at least 125% of what
  an NPC pays (`core/population_prices.hpp`): at half price, stock was free zeny.
- Classic: AI players past 99 stay a second class (there are no third ones), and Renewal's
  items in the shared gear pools are passed over without a warning. Its maps draw players a
  quarter above their monsters (`pop_levels::hunter_level`), not of the monsters' level, as
  Renewal's EXP does; a camp party's levels there are its map's `ClassicLevels`, not `Levels`.

## Two eras

Renewal and Classic (pre-renewal) are two builds of this source, chosen by one flag:

| | Renewal | Classic |
| --- | --- | --- |
| Compiler flag | none | `-DCMAKE_CXX_FLAGS=-DPRERE` |
| Tables, NPCs | `db/re`, `npc/re` | `db/pre-re`, `npc/pre-re` |
| New characters start at | `start_point`: `iz_int`, the ship | `start_point_pre`: `new_1-1`, the Training Grounds |

- **All three servers** are built for the era: the char-server picks the start point and the races (no Doram in Classic),
  and the login-server goes along so nobody mixes sets.
- **`-DPACKETVER=20250716` for both.** It is the client's, and has nothing to do with the era.
- **A build folder for each, libraries included**: give `CMAKE_ARCHIVE_OUTPUT_DIRECTORY` and
  `CMAKE_LIBRARY_OUTPUT_DIRECTORY`. Without them rAthena puts its static libraries in this checkout's `lib/`, and the
  era built last ends up in the other's servers: they start, and read half of each era's tables.
- **One schema** (`sql-files/`), a database for each era. The characters of one mean nothing in the other: other jobs,
  items and skills.
- `conf/` and `db/import/` are read by both. A table entry only one era has goes in a file whose import says
  `Mode: Renewal` or `Mode: Prerenewal`, or under `db/re` or `db/pre-re`.

`tools/ci/nostalre.sh <era>` builds one and fails if a server prints an error or a warning, or reads the other era's
tables. The Population Engine is on in it: as shipped it is off, and then nothing reads its tables.

### Classic's maps are Renewal's

The game data has one map per name, and in a current client that is the Renewal one: Prontera with its church and fields
05 and 08, Izlude, Alberta and Morocc differ from the towns Classic had. What the server calls ground must be what the client draws,
so Classic uses Renewal's:

- **Cells**: `db/pre-re/map_cache.dat` has all entries of `db/re/map_cache.dat`. `gefenia04`, `rag_fes` and `ygg_fruit`
  are in neither: rAthena's own (`db/map_cache.dat`) match kRO's client of 2025-07-16, and the ones that were in
  `db/re` did not.
  After a change to Renewal's cache, make the same one here.
- **NPCs and warps**: Izlude's and Alberta's warps are Renewal's files, loaded by `npc/pre-re/scripts_*.conf`. Classic's
  own NPCs there were moved to ground one can reach, mostly where Renewal has them. The official who sends
  players to Izlude's copies stays away: Classic has nothing in them.
- **The data folder must hold the plain client data** (`data.grf` and its updates), with nothing over its maps. The
  pre-renewal towns that ROenglishRE offers (`prontera`, `prt_church`, `prt_in`, `prt_fild05`, `prt_fild08`, `izlude`,
  `alberta`, `morocc`: `.gat`, `.gnd`, `.rsw`) must not be there: players would walk into walls they cannot see, and NPCs
  would stand in houses and water. To play on them takes a third set: their cells in `db/import/map_cache.dat`, and
  rAthena's own `npc/pre-re` positions back.

`tools/ci/maps.py <era>` checks this without game data, from the caches: a new character starts on ground, warps end on
ground, one can walk to every shop and to everybody in Izlude's houses, and Classic has Renewal's cells.

## Building the Android servers

The app's servers are built at packet version 20250716, with the
Android NDK (r30, `30.0.16248370`), CMake and Ninja. This is Renewal; for Classic use another
build folder and add `-DCMAKE_CXX_FLAGS=-DPRERE`:

```sh
NDK="$ANDROID_NDK_HOME"
cmake -S . -B build-android -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DENABLE_SQLITE=ON -DENABLE_WEB_SERVER=OFF -DPACKETVER=20250716 \
  -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26 \
  -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=BOTH \
  -DHAVE_TLS_EXITCODE=0 -DHAVE_MONOTONIC_CLOCK_EXITCODE=0 \
  -DRT_LIBRARY="$NDK/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/26/libc.so" \
  -DCMAKE_RUNTIME_OUTPUT_DIRECTORY="$PWD/build-android/bin" \
  -DCMAKE_ARCHIVE_OUTPUT_DIRECTORY="$PWD/build-android/lib" \
  -DCMAKE_LIBRARY_OUTPUT_DIRECTORY="$PWD/build-android/lib"
ninja -C build-android login-server char-server map-server
for exe in login-server char-server map-server; do
  "$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip" "build-android/bin/$exe"
done
```

The app ships them renamed as `libloginserver.so`, `libcharserver.so` and
`libmapserver.so`, and Classic's as `libloginserverclassic.so` and so on.

Server data and database, as packed into the app:

```sh
mkdir -p stage
git ls-files -z conf db npc | tar --null -T - -cf - | tar -xf - -C stage
for t in conf/import-tmpl conf/msg_conf/import-tmpl db/import-tmpl; do
  [ -d "stage/${t%-tmpl}" ] || cp -r "stage/$t" "stage/${t%-tmpl}"
done
(cd stage && python3 -m zipfile -c ../server.zip conf db npc)
python3 tools/mysql2sqlite.py sql-files/main.sql sql-files/logs.sql \
  sql-files/web.sql sql-files/roulette_default_data.sql | sqlite3 -bail ragnarok.db
```

At runtime the app sets `RA_KEEP_CWD=1` and `RA_SQLITE_DIR` to the folder
holding `ragnarok.db`.

A host build uses the same CMake options without the toolchain arguments.

## Tags

The `nostalre-v*` tags, the sources of the original app's releases, are in
[si-klyde/rathena-nostalre](https://github.com/si-klyde/rathena-nostalre/tags). This fork's
own are `nova-v*`, one for each release of the Nova launcher.
