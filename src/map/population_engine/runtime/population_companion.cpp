// Copyright (c) rAthena Dev Teams - Licensed under GNU GPL
// nostalRE: where a player's companions come from: recruited on request, and back each time the player is. Part of
// population_engine.cpp's unit (its "party companions" section says how one plays, joins and leaves).
//
// Who is with a player is kept as character variables of theirs (POP_COMPANION$[0..], population_companion.hpp's
// text), written when one joins or leaves for good. A shell itself never outlives its player's session, nor their stay
// on a map it cannot enter: it is released, and made again from the text once its owner stands where it can.

struct PopHomeSlot {
	pop_companions::Record who;
	int32 shell_id = 0; ///< 0: not on the map
	t_tick back_at = 0; ///< when to try and bring it back
};

static std::unordered_map<uint32, std::vector<PopHomeSlot>> g_pop_companion_homes; ///< by the owner's char id, once read

static constexpr t_tick POP_COMPANION_RETURN_MS = 500;   // how often the missing ones are looked for
static constexpr t_tick POP_COMPANION_RETRY_MS = 10000;  // no room for it, or no shell could be made
static constexpr int32_t POP_COMPANION_GROWTH = 5;       // it catches up with its owner's level in steps of this
static constexpr int32_t POP_COMPANION_MIN_LEVEL = 10;   // the lowest first class: a recruited Novice would do nothing

static int64 pop_companion_variable(size_t index)
{
	return reference_uid(add_str("POP_COMPANION$"), static_cast<uint32>(index));
}

static void pop_companion_home_save(map_session_data &owner)
{
	if (!battle_config.population_engine_companion_persist || !owner.vars_ok)
		return;
	const auto it = g_pop_companion_homes.find(owner.status.char_id);
	for (size_t i = 0; i < MAX_PARTY; i++) {
		const int64 variable = pop_companion_variable(i);
		const std::string text = it != g_pop_companion_homes.end() && i < it->second.size() ? pop_companions::to_text(it->second[i].who) : "";
		const char *old = pc_readregistry_str(&owner, variable);
		if (text != (old != nullptr ? old : ""))
			pc_setregistry_str(&owner, variable, text.c_str());
	}
}

/// The player's companions, read from their variables the first time.
static std::vector<PopHomeSlot> &pop_companion_home(map_session_data &owner)
{
	const auto [it, fresh] = g_pop_companion_homes.try_emplace(owner.status.char_id);
	if (fresh && battle_config.population_engine_companion_persist) {
		for (size_t i = 0; i < MAX_PARTY; i++) {
			const char *text = pc_readregistry_str(&owner, pop_companion_variable(i));
			PopHomeSlot slot;
			if (text != nullptr && pop_companions::from_text(text, slot.who))
				it->second.push_back(std::move(slot));
		}
	}
	return it->second;
}

static PopHomeSlot *pop_companion_home_slot(uint32 owner_char_id, int32 shell_id)
{
	const auto it = g_pop_companion_homes.find(owner_char_id);
	if (it == g_pop_companion_homes.end())
		return nullptr;
	for (PopHomeSlot &slot : it->second)
		if (slot.shell_id == shell_id)
			return &slot;
	return nullptr;
}

static void pop_companion_home_forget(uint32 owner_char_id)
{
	g_pop_companion_homes.erase(owner_char_id);
}

/// The item that shows in a place, 0 when there is none. A two-handed weapon is no shield.
static uint32_t pop_companion_gear_at(const map_session_data &shell, equip_index place, int32 item_type)
{
	const int16 index = shell.equip_index[place];
	if (index < 0 || shell.inventory_data[index] == nullptr || (item_type >= 0 && shell.inventory_data[index]->type != item_type))
		return 0;
	return static_cast<uint32_t>(shell.inventory.u.items_inventory[index].nameid);
}

static pop_companions::Record pop_companion_describe(const map_session_data &shell, const map_session_data &owner)
{
	pop_companions::Record who;
	who.name = shell.status.name;
	who.role = static_cast<pop_companions::Role>(shell.pop.companion_role);
	who.job = static_cast<uint16_t>(shell.status.class_);
	who.male = shell.status.sex == SEX_MALE;
	who.level = shell.status.base_level;
	who.job_level = shell.status.job_level;
	who.behind = pop_companions::levels_behind(who.level, owner.status.base_level);
	who.hair = shell.status.hair;
	who.hair_color = shell.status.hair_color;
	who.clothes_color = shell.status.clothes_color;
	who.gear = { pop_companion_gear_at(shell, EQI_HAND_R, IT_WEAPON), pop_companion_gear_at(shell, EQI_HAND_L, IT_ARMOR),
		pop_companion_gear_at(shell, EQI_HEAD_TOP, -1), pop_companion_gear_at(shell, EQI_HEAD_MID, -1),
		pop_companion_gear_at(shell, EQI_HEAD_LOW, -1), pop_companion_gear_at(shell, EQI_GARMENT, -1) };
	if (shell.pop.build != nullptr)
		who.build = shell.pop.build->name;
	return who;
}

static void pop_companion_home_add(map_session_data &owner, const map_session_data &shell)
{
	PopHomeSlot slot;
	slot.who = pop_companion_describe(shell, owner);
	slot.shell_id = shell.id;
	pop_companion_home(owner).push_back(std::move(slot));
	pop_companion_home_save(owner);
}

static void pop_companion_home_leave(uint32 owner_char_id, int32 shell_id, bool for_good)
{
	PopHomeSlot *slot = pop_companion_home_slot(owner_char_id, shell_id);
	if (slot == nullptr)
		return;
	if (!for_good) {
		slot->shell_id = 0;
		slot->back_at = gettick() + POP_COMPANION_RETURN_MS;
		return;
	}
	std::vector<PopHomeSlot> &home = g_pop_companion_homes[owner_char_id];
	home.erase(home.begin() + (slot - home.data()));
	if (map_session_data *owner = map_charid2sd(static_cast<int32>(owner_char_id)))
		pop_companion_home_save(*owner);
}

/// The class a companion moves on to: a third class from its second, else the usual one for what it does. The others
/// of a line are open to one sex only (Bard, Dancer) or do something else.
static uint16_t pop_companion_next_job(uint16_t job_id, pop_companions::Role role)
{
	using pop_companions::Role;
	const uint64 mapid = pc_jobid2mapid(job_id);
	int32 next = -1;
	switch (population_class_tier(job_id)) {
	case pop_levels::Tier::Novice:
		next = role == Role::Tank ? JOB_SWORDMAN : role == Role::Healer ? JOB_ACOLYTE : JOB_ARCHER;
		break;
	case pop_levels::Tier::First:
		switch (mapid & MAPID_FIRSTMASK) {
		case MAPID_SWORDMAN: next = role == Role::Tank ? JOB_CRUSADER : JOB_KNIGHT; break;
		case MAPID_ACOLYTE:  next = role == Role::Healer ? JOB_PRIEST : JOB_MONK; break;
		case MAPID_MAGE:     next = JOB_WIZARD; break;
		case MAPID_ARCHER:   next = JOB_HUNTER; break;
		case MAPID_MERCHANT: next = JOB_BLACKSMITH; break;
		case MAPID_THIEF:    next = JOB_ASSASSIN; break;
		}
		break;
	case pop_levels::Tier::Second:
	case pop_levels::Tier::TransSecond:
		next = population_job_of_sex(mapid | JOBL_THIRD, job_id);
		break;
	default:
		break;
	}
	return next > 0 && job_db.exists(next) ? static_cast<uint16_t>(next) : 0;
}

/// Its class at `level`: the one it has, or what that has become by then.
static uint16_t pop_companion_job_at(const pop_companions::Record &who, int32_t level)
{
	uint16_t job = who.job;
	int32_t floor_level, cap;
	for (int32_t step = 0; step < 3; step++) {
		population_class_level_range(job, floor_level, cap);
		const uint16_t next = level > cap ? pop_companion_next_job(job, who.role) : 0;
		if (next == 0)
			break;
		job = next;
	}
	return population_step_down_job(job, level);
}

/// What a shell that a player invites does in a fight: its class says.
static pop_companions::Role pop_companion_role_of(const map_session_data &shell)
{
	const uint64 mapid = shell.class_;
	if ((mapid & MAPID_FIRSTMASK) == MAPID_SWORDMAN)
		return pop_companions::Role::Tank;
	if ((mapid & MAPID_FIRSTMASK) == MAPID_ACOLYTE && (mapid & MAPID_SECONDMASK) != MAPID_MONK)
		return pop_companions::Role::Healer;
	return pop_companions::Role::Damage;
}

/// Makes the shell for `who` by its owner and puts it in their party. nullptr: not now.
static map_session_data *pop_companion_make(map_session_data &owner, party_data &p, const pop_companions::Record &who)
{
	int32 slot;
	ARR_FIND(0, MAX_PARTY, slot, p.party.member[slot].account_id == 0);
	if (slot == MAX_PARTY)
		return nullptr;
	PopPartySpawn place;
	place.companion = &who;
	place.level = pop_companions::level_with(who, owner.status.base_level);
	place.job = pop_companion_job_at(who, place.level);
	place.build = who.build;
	place.x = owner.x;
	place.y = owner.y;
	map_search_freecell(nullptr, owner.m, &place.x, &place.y, 2, 2, 1);
	if (autosummon_fill_map(owner.m, 1, UINT16_MAX, nullptr, 2, true, &place) == 0)
		return nullptr;

	map_session_data *shell = g_population_engine_pcs.back();
	shell->pop.companion_made = true;
	shell->pop.companion_role = static_cast<uint8>(who.role);
	if (!pop_companion_join(owner, p, *shell)) {
		shell->pop.leaving = true;
		return nullptr;
	}
	return shell;
}

/// One of the crowd took its name while it was away: that one goes (the stale sweep releases it), so that a whisper
/// reaches the companion. False: the name is free, or not to be had (then it gets another one as it spawns).
static bool pop_companion_name_clear(const pop_companions::Record &who)
{
	map_session_data *other = map_nick2sd(who.name.c_str(), false);
	if (other == nullptr || !population_engine_is_population_pc(other->id) || other->pop.companion_owner != 0)
		return false;
	other->pop.leaving = true;
	return true;
}

/// Brings back the companions of one player that are not with them.
static void pop_companions_return_to(map_session_data &owner)
{
	if (owner.prev == nullptr || !owner.state.active || owner.state.warping || owner.state.autotrade || !owner.vars_ok)
		return;
	std::vector<PopHomeSlot> &home = pop_companion_home(owner);
	if (home.empty())
		return;
	if (owner.status.party_id == 0) { // they left it, or it broke up, while away
		home.clear();
		pop_companion_home_save(owner);
		return;
	}
	party_data *p = party_search(owner.status.party_id);
	int32 member = MAX_PARTY;
	if (p != nullptr)
		ARR_FIND(0, MAX_PARTY, member, p->data[member].sd == &owner);
	if (member == MAX_PARTY || pop_companion_map_is_closed(owner.m) || pc_isdead(&owner))
		return;

	const t_tick now = gettick();
	const size_t limit = static_cast<size_t>(std::max(0, battle_config.population_engine_companion_max));
	bool changed = false;
	for (size_t i = 0; i < std::min(home.size(), limit); i++) {
		PopHomeSlot &slot = home[i];
		if (slot.shell_id != 0 || DIFF_TICK(now, slot.back_at) < 0)
			continue;
		if (pop_companion_name_clear(slot.who)) {
			slot.back_at = now + POP_COMPANION_RETURN_MS;
			continue;
		}
		const map_session_data *shell = pop_companion_make(owner, *p, slot.who);
		if (shell == nullptr) {
			slot.back_at = now + POP_COMPANION_RETRY_MS;
			continue;
		}
		const int32_t behind = slot.who.behind;
		if (shell->status.base_level > slot.who.level)
			clif_misceffect(*shell, NOTIFYEFFECT_BASE_LEVEL_UP);
		slot.who = pop_companion_describe(*shell, owner);
		slot.who.behind = behind;
		slot.shell_id = shell->id;
		changed = true;
	}
	if (changed)
		pop_companion_home_save(owner);
}

static int32 pop_companion_owner_collect(map_session_data *sd, va_list ap)
{
	if (!population_engine_is_population_pc(sd->id))
		va_arg(ap, std::vector<int32> *)->push_back(sd->id);
	return 0;
}

static void pop_companions_return()
{
	static t_tick next = 0;
	const t_tick now = gettick();
	if (!g_population_engine_running || DIFF_TICK(now, next) < 0)
		return;
	next = now + POP_COMPANION_RETURN_MS;
	std::vector<int32> players; // first the list: a shell made here goes into the table being walked
	map_foreachpc(pop_companion_owner_collect, &players);
	for (const int32 id : players)
		if (map_session_data *owner = map_id2sd(id))
			pop_companions_return_to(*owner);
}

/// Its owner has outgrown it: time to be made again at its level now.
static bool pop_companion_outgrown(const map_session_data &shell, const map_session_data &owner)
{
	const PopHomeSlot *slot = pop_companion_home_slot(owner.status.char_id, shell.id);
	if (slot == nullptr)
		return false;
	const int32_t level = pop_companions::level_with(slot->who, owner.status.base_level);
	if (level < static_cast<int32_t>(shell.status.base_level) + POP_COMPANION_GROWTH)
		return false;
	int32_t floor_level, cap;
	population_class_level_range(pop_companion_job_at(slot->who, level), floor_level, cap);
	return std::min(level, cap) > static_cast<int32_t>(shell.status.base_level);
}

int32_t population_engine_companion_count(map_session_data &owner)
{
	return owner.vars_ok ? static_cast<int32_t>(pop_companion_home(owner).size()) : 0;
}

void population_engine_companions_dismiss_all(map_session_data &owner)
{
	const uint32 char_id = owner.status.char_id;
	for (const int32 id : pop_companions_where([char_id](const PopCompanion &c) { return c.owner_char_id == char_id; }))
		if (map_session_data *shell = map_id2sd(id))
			population_engine_companion_dismiss(*shell, false, nullptr);
	if (owner.vars_ok) {
		pop_companion_home(owner).clear();
		pop_companion_home_save(owner);
	}
}

/// The player's party is there: the one they asked for joins it.
static void pop_companion_recruit_now(map_session_data &player, party_data &p)
{
	using pop_companions::Role;
	pop_companions::Record who;
	who.role = static_cast<Role>(player.pop.companion_recruit - 1);
	player.pop.companion_recruit = 0;
	who.level = std::max<int32_t>(player.status.base_level, POP_COMPANION_MIN_LEVEL);
	static constexpr uint16_t FIGHTERS[] = { JOB_KNIGHT, JOB_ASSASSIN, JOB_WIZARD, JOB_HUNTER };
	switch (who.role) {
	case Role::Tank:   who.job = JOB_CRUSADER; break;
	case Role::Healer: who.job = JOB_PRIEST; who.build = "priest_support"; break;
	default:           who.job = FIGHTERS[rnd() % ARRAYLENGTH(FIGHTERS)]; break;
	}
	who.job = population_advance_job(who.job, who.level);

	map_session_data *shell = pop_companion_make(player, p, who);
	if (shell == nullptr) {
		clif_displaymessage(player.fd, "Nobody can join you right now. Is there room in your party?");
		return;
	}
	pop_companion_home_add(player, *shell);
	pop_companion_whisper(player, *shell, who.role == Role::Tank ? "I'll keep them off you. Lead the way!"
		: who.role == Role::Healer ? "I'll keep you on your feet. Lead the way!" : "Point me at something. Lead the way!");
}

static bool pop_companion_make_party(map_session_data &player)
{
	char name[NAME_LENGTH];
	// char_name_letters holds for party names too: letters, digits and spaces
	if (player.pop.party_join_fallback)
		safesnprintf(name, sizeof(name), "Party %u", player.status.char_id);
	else
		safesnprintf(name, sizeof(name), "%.17s Party", player.status.name);
	return party_create(player, name, 0, 0) == 1;
}

PopRecruit population_engine_companion_recruit(map_session_data &player, int32_t role)
{
	if (role < 0 || role >= static_cast<int32_t>(pop_companions::Role::Count) || !g_population_engine_running
		|| battle_config.population_engine_companion_max <= 0)
		return PopRecruit::Off;
	if (population_engine_companion_count(player) >= battle_config.population_engine_companion_max)
		return PopRecruit::Enough;
	if (pop_companion_map_is_closed(player.m))
		return PopRecruit::NotHere;
	if (player.party_creating || player.party_joining || player.pop.companion_pending != 0
		|| player.pop.party_join_pending != 0 || player.pop.companion_recruit != 0)
		return PopRecruit::Busy;

	player.pop.companion_recruit = static_cast<uint8>(role + 1);
	if (player.status.party_id != 0) {
		party_data *p = party_search(player.status.party_id);
		int32 i = MAX_PARTY;
		if (p != nullptr)
			ARR_FIND(0, MAX_PARTY, i, p->party.member[i].account_id == 0);
		if (i == MAX_PARTY) {
			player.pop.companion_recruit = 0;
			return p != nullptr ? PopRecruit::PartyFull : PopRecruit::Busy;
		}
		pop_companion_recruit_now(player, *p);
		return PopRecruit::Ok;
	}
	player.pop.party_join_fallback = false;
	if (!pop_companion_make_party(player)) {
		player.pop.companion_recruit = 0;
		return PopRecruit::Busy;
	}
	return PopRecruit::Ok; // population_engine_companion_party_ready goes on
}
