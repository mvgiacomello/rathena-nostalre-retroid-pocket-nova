// Copyright (c) rAthena Dev Teams - Licensed under GNU GPL
// For more information, see LICENCE in the main folder

/**
 * Custom Atcommands
 * Place the body of custom atcommands in this file.
 * Format:
 *	ACMD_FUNC(command_name)
 *	{
 *		<code>;
 *	}
 **/

#include <algorithm>
#include <functional>

/// nostalRE: @away on|off (away.hpp). Every player has it (conf/groups.yml).
ACMD_FUNC(away)
{
	nullpo_retr(-1, sd);

	if (strcmpi(message, "on") == 0) {
		away_start(*sd);
		clif_displaymessage(fd, "You are away. Your character is saved, and safe from monsters until you act.");
		return 0;
	}
	if (strcmpi(message, "off") == 0) {
		away_stop(*sd);
		return 0;
	}
	clif_displaymessage(fd, "Usage: @away <on|off>");
	return -1;
}

/// nostalRE: the worn item in this place (equip bitmask), or -1 with the player told. The two commands under it are the
/// client's Game Master page's.
static int32 gear_find( const int32 fd, const map_session_data& sd, int32 position ){
	for( int32 j = 0; j < EQI_MAX; j++ ){
		int16 n = sd.equip_index[j];

		if( j != EQI_AMMO && n >= 0 && ( sd.inventory.u.items_inventory[n].equip & position ) )
			return n;
	}
	clif_displaymessage( fd, "You wear nothing there." );
	return -1;
}

/// nostalRE: a worn item with something about it changed. It stays on, where @refine takes it off and puts it on again:
/// that hurts who wears some items, cuts HP to what is left without it, and ends what was cast on a weapon
static void gear_change( map_session_data& sd, int32 n, const std::function<void( struct item& )>& change ){
	struct item& it = sd.inventory.u.items_inventory[n];

	log_pick_pc( &sd, LOG_TYPE_COMMAND, -1, &it );
	change( it );
	log_pick_pc( &sd, LOG_TYPE_COMMAND, 1, &it );
	// the calculation keeps the autobonuses of what is worn, also those this item no longer gives; it adds the rest again
	for( auto* bonuses : { &sd.autobonus, &sd.autobonus2, &sd.autobonus3 } ){
		bonuses->erase( std::remove_if( bonuses->begin(), bonuses->end(), [&it]( const std::shared_ptr<s_autobonus>& bonus ){
			return ( bonus->pos & it.equip ) != 0;
		} ), bonuses->end() );
	}
	// an enchant can be a part of a combo
	sd.combos.clear();
	pc_load_combo( &sd );
	status_calc_pc( &sd, SCO_FORCE );
	// the client knows of no change to an item: gone, new in the same place of the bag, worn
	clif_delitem( sd, n, 1, 3 );
	clif_additem( &sd, n, 1, 0 );
	clif_equipitemack( sd, ITEM_EQUIP_ACK_OK, n, it.equip );
	// which has the client draw this headgear, over a costume too
	if( it.equip & EQP_HELM ){
		clif_changelook( &sd, LOOK_HEAD_BOTTOM, sd.status.head_bottom );
		clif_changelook( &sd, LOOK_HEAD_MID, sd.status.head_mid );
		clif_changelook( &sd, LOOK_HEAD_TOP, sd.status.head_top );
	}
	clif_misceffect( sd, NOTIFYEFFECT_REFINE_SUCCESS );
}

/// nostalRE: @gearrefine <equip position> <level>: to that level, where @refine adds to it
ACMD_FUNC(gearrefine)
{
	int32 position = 0, level = -1;
	nullpo_retr(-1, sd);

	if( !message || sscanf( message, "%11d %11d", &position, &level ) < 2 || level < 0 || level > MAX_REFINE ){
		sprintf( atcmd_output, "Usage: @gearrefine <equip position> <0-%d>", MAX_REFINE );
		clif_displaymessage( fd, atcmd_output );
		return -1;
	}
	int32 n = gear_find( fd, *sd, position );
	if( n < 0 )
		return -1;
	if( sd->inventory_data[n]->flag.no_refine ){
		clif_displaymessage( fd, "This item cannot be upgraded." );
		return -1;
	}
	if( sd->inventory.u.items_inventory[n].refine != level )
		gear_change( *sd, n, [level]( struct item& it ){ it.refine = static_cast<char>( level ); } );
	return 0;
}

/// nostalRE: @gearenchant <equip position> <slot 1-4> <enchant id, 0 for none>: a card is never lost to it
ACMD_FUNC(gearenchant)
{
	int32 position = 0, slot = 0;
	uint32 enchant = 0;
	nullpo_retr(-1, sd);

	if( !message || sscanf( message, "%11d %11d %11u", &position, &slot, &enchant ) < 3 || slot < 1 || slot > MAX_SLOTS ){
		sprintf( atcmd_output, "Usage: @gearenchant <equip position> <slot 1-%d> <enchant id, 0 for none>", MAX_SLOTS );
		clif_displaymessage( fd, atcmd_output );
		return -1;
	}
	auto is_enchant = []( t_itemid id ){
		std::shared_ptr<item_data> data = item_db.find( id );
		return data != nullptr && data->type == IT_CARD && data->subtype == CARD_ENCHANT;
	};
	if( enchant != 0 && !is_enchant( enchant ) ){
		clif_displaymessage( fd, "This is not an enchant." );
		return -1;
	}
	int32 n = gear_find( fd, *sd, position );
	if( n < 0 )
		return -1;
	struct item& it = sd->inventory.u.items_inventory[n];
	// a forged or brewed item, or a pet's: its maker is in the card slots
	if( itemdb_isspecial( it.card[0] ) ){
		clif_displaymessage( fd, "An item with its maker's name takes no enchant." );
		return -1;
	}
	t_itemid now = it.card[slot - 1];
	if( now != 0 && !is_enchant( now ) ){
		clif_displaymessage( fd, "There is a card in this slot." );
		return -1;
	}
	if( now == enchant )
		return 0;
	// what the old one does when it goes and the new one when it comes, which nothing else runs
	std::shared_ptr<item_data> before = item_db.find( now ), after = item_db.find( enchant );
	if( before != nullptr && before->unequip_script )
		run_script( before->unequip_script, 0, sd->id, fake_nd->id );
	gear_change( *sd, n, [slot, enchant]( struct item& it ){ it.card[slot - 1] = enchant; } );
	if( after != nullptr && after->equip_script )
		run_script( after->equip_script, 0, sd->id, fake_nd->id );
	return 0;
}

//ACMD_FUNC(newcommand)
//{
//	clif_displaymessage(fd, "It works!");
//	clif_specialeffect(&sd->bl, EF_HEARTCASTING, AREA);
//	return 0;
//}


/* @populate — population engine (runtime PC shells; alias @fakeplayers) */
/**
 * @reloadpopenginedb — Reload db/population_names.yml, db/population_engine.yml, db/population_chat.yml (does not despawn existing fake PCs).
 */
ACMD_FUNC(reloadpopenginedb)
{
	nullpo_retr(-1, sd);
	if (!battle_config.population_engine_enable) { // nostalRE: master switch
		clif_displaymessage(fd, "Population engine is disabled (population_engine_enable: 0).");
		return -1;
	}

	uint32_t n = 0;
	if (!population_engine_reload_equipment(&n)) {
		clif_displaymessage(fd, "Population engine equipment reload failed (see map-server console).");
		return -1;
	}

	char buf[128];
	snprintf(buf, sizeof(buf), "Population engine equipment reloaded (%u job profiles).", static_cast<unsigned>(n));
	clif_displaymessage(fd, buf);
	return 0;
}

ACMD_FUNC(populate)
{
	nullpo_retr(-1, sd);
	if (!battle_config.population_engine_enable) { // nostalRE: master switch
		clif_displaymessage(fd, "Population engine is disabled (population_engine_enable: 0).");
		return -1;
	}

	char cmd[50], param[256];

	if (!message || !*message) {
		clif_displaymessage(fd, "Usage: @populate <quantity> [map]");
		clif_displaymessage(fd, "  Spawns population-engine PCs (visible shells, no autocombat).");
		clif_displaymessage(fd, "  @populate stop | stats | status  (alias: @fakeplayers)");
		clif_displaymessage(fd, "  @populate timing | timingreset  (wander tick profiler)");
		clif_displaymessage(fd, "  @populate levels  (level, stats and gear of the shells on this map)");
		clif_displaymessage(fd, "  @populate vendors  (shops on this map: cell, NPC clearance, shift left)");
		clif_displaymessage(fd, "  @populate parties  (shell parties on this map: camp, members, what each is doing)");
		return -1;
	}

	const char *msg_ptr = message;
	while (*msg_ptr == ' ' || *msg_ptr == '\t')
		msg_ptr++;
	sscanf(msg_ptr, "%49s %255[^\n]", cmd, param);

	if (strcmpi(cmd, "stop") == 0) {
		if (!population_engine_is_running()) {
			clif_displaymessage(fd, "Population engine is not running");
			return -1;
		}
		population_engine_stop();
		clif_displaymessage(fd, "Population engine stopped and cleaned up");
	} else if (strcmpi(cmd, "stats") == 0) {
		PopulationEngineStats stats = population_engine_get_stats();
		const size_t live_count = population_engine_get_count();
		char msg[256];
		clif_displaymessage(fd, "=== Population engine stats ===");
		snprintf(msg, sizeof(msg), "  Active / created / errors : %zu / %u / %u",
			live_count, stats.total_created, stats.errors);
		clif_displaymessage(fd, msg);
		snprintf(msg, sizeof(msg), "  Chat lines emitted        : %u", stats.chat_lines_emitted);
		clif_displaymessage(fd, msg);
		snprintf(msg, sizeof(msg), "  Walk failures             : %u", stats.walk_failures);
		clif_displaymessage(fd, msg);
		snprintf(msg, sizeof(msg), "  Name blocklist retries    : %u", stats.name_retries);
		clif_displaymessage(fd, msg);
		// Memory estimate: each live bot holds one map_session_data allocation.
		// sizeof is a compile-time constant so this is safe in a sprintf context.
		const size_t est_kb = (live_count * sizeof(map_session_data) + 512) / 1024;
		snprintf(msg, sizeof(msg), "  Est. heap (map_session_data x %zu) : ~%zu KB",
			live_count, est_kb);
		clif_displaymessage(fd, msg);
		clif_displaymessage(fd, "================================");
	} else if (strcmpi(cmd, "levels") == 0) {
		population_engine_report_levels(fd, sd->m);
	} else if (strcmpi(cmd, "vendors") == 0) {
		population_engine_report_vendors(fd, sd->m);
	} else if (strcmpi(cmd, "parties") == 0) {
		population_engine_report_parties(fd, sd->m);
	} else if (strcmpi(cmd, "status") == 0) {
		if (population_engine_is_running())
			clif_displaymessage(fd, "Population engine is RUNNING");
		else
			clif_displaymessage(fd, "Population engine is NOT running");
	} else if (strcmpi(cmd, "timing") == 0) {
		const WanderTimingSnapshot ts = population_engine_path_get_timing_snapshot();
		char msg[256];
		clif_displaymessage(fd, "=== Population wander tick profile ===");
		snprintf(msg, sizeof(msg), "  Ticks recorded / window      : %" PRIu64 " / %" PRIu64,
			ts.ticks_recorded, ts.window_size);
		clif_displaymessage(fd, msg);
		if (ts.window_size == 0) {
			clif_displaymessage(fd, "  (no samples yet \u2014 wait a few seconds)");
		} else {
			snprintf(msg, sizeof(msg), "  Avg total / tick             : %.1f \u00b5s   (%.2f ms)",
				ts.avg_total_us, ts.avg_total_us / 1000.0);
			clif_displaymessage(fd, msg);
			snprintf(msg, sizeof(msg), "    avg map_search_freecell    : %.1f \u00b5s   (%.1f%%)",
				ts.avg_freecell_us,
				ts.avg_total_us > 0 ? 100.0 * ts.avg_freecell_us / ts.avg_total_us : 0.0);
			clif_displaymessage(fd, msg);
			snprintf(msg, sizeof(msg), "    avg fallback path_search   : %.1f \u00b5s   (%.1f%%)",
				ts.avg_fallback_us,
				ts.avg_total_us > 0 ? 100.0 * ts.avg_fallback_us / ts.avg_total_us : 0.0);
			clif_displaymessage(fd, msg);
			snprintf(msg, sizeof(msg), "    avg unit_walktoxy          : %.1f \u00b5s   (%.1f%%)",
				ts.avg_unit_walktoxy_us,
				ts.avg_total_us > 0 ? 100.0 * ts.avg_unit_walktoxy_us / ts.avg_total_us : 0.0);
			clif_displaymessage(fd, msg);
			snprintf(msg, sizeof(msg), "  Avg shells examined/walked   : %.1f / %.1f",
				ts.avg_examined, ts.avg_processed);
			clif_displaymessage(fd, msg);
			snprintf(msg, sizeof(msg), "  Last tick total              : %" PRIu64 " \u00b5s  (proc %u, exam %u)",
				ts.last_total_us, ts.last_processed, ts.last_examined);
			clif_displaymessage(fd, msg);
			snprintf(msg, sizeof(msg), "    last freecell/fallback/uw  : %" PRIu64 " / %" PRIu64 " / %" PRIu64 " \u00b5s",
				ts.last_freecell_us, ts.last_fallback_us, ts.last_unit_walktoxy_us);
			clif_displaymessage(fd, msg);
			snprintf(msg, sizeof(msg), "  Worst tick total             : %" PRIu64 " \u00b5s  (proc %u)",
				ts.worst_total_us, ts.worst_processed);
			clif_displaymessage(fd, msg);
			snprintf(msg, sizeof(msg), "  Calls (cumulative) fc/fb/uw  : %" PRIu64 " / %" PRIu64 " / %" PRIu64,
				ts.freecell_calls, ts.fallback_calls, ts.unit_walktoxy_calls);
			clif_displaymessage(fd, msg);
		}
		clif_displaymessage(fd, "=======================================");
		// pe_perf generic section snapshot (chat/spawn/etc).
		{
			pe_perf::SectionStat sects[pe_perf::kMaxSections];
			size_t n = 0;
			pe_perf::snapshot(sects, n);
			clif_displaymessage(fd, "=== Population perf sections ===");
			if (n == 0) {
				clif_displaymessage(fd, "  (no sections recorded yet)");
			} else {
				char hdr[256];
				snprintf(hdr, sizeof(hdr), "  %-28s %10s %12s %10s %10s %10s",
					"section", "calls", "total_us", "avg_us", "last_us", "worst_us");
				clif_displaymessage(fd, hdr);
				for (size_t i = 0; i < n; ++i) {
					const auto &s = sects[i];
					const double avg = s.calls > 0 ? double(s.total_us) / double(s.calls) : 0.0;
					char row[256];
					snprintf(row, sizeof(row), "  %-28s %10" PRIu64 " %12" PRIu64 " %10.1f %10" PRIu64 " %10" PRIu64,
						s.name ? s.name : "?", s.calls, s.total_us, avg, s.last_us, s.worst_us);
					clif_displaymessage(fd, row);
				}
			}
			clif_displaymessage(fd, "================================");
		}
	} else if (strcmpi(cmd, "timingreset") == 0) {
		population_engine_path_reset_timing();
		pe_perf::reset();
		clif_displaymessage(fd, "Population wander timing reset.");
	} else {
		uint32_t quantity = 0;
		char map_name[32] = "";
		int parsed = sscanf(msg_ptr, "%u %31s", &quantity, map_name);

		if (parsed < 1 || quantity == 0) {
			clif_displaymessage(fd, "Invalid quantity. Usage: @populate <quantity> [map]");
			return -1;
		}
		if (population_engine_is_running()) {
			clif_displaymessage(fd, "Population engine is already running. Stop with @populate stop");
			return -1;
		}
		if (quantity > 5000) {
			clif_displaymessage(fd, "Quantity too large (max 5000)");
			return -1;
		}
		int16_t map_id = sd->m;
		if (map_name[0]) {
			map_id = map_mapname2mapid(map_name);
			if (map_id < 0) {
				clif_displaymessage(fd, "Invalid map name");
				return -1;
			}
		}
		PopulationEngineConfig config;
		config.num_units = quantity;
		config.map_id = map_id;
		config.spread_units = true;
		config.spawn_x = 0;
		config.spawn_y = 0;
		PopulationEngineStats stats;
		if (population_engine_start(config, stats)) {
			char msg[256];
			sprintf(msg, "Population PCs spawned: %u on map %d", stats.total_created, map_id);
			clif_displaymessage(fd, msg);
		} else {
			clif_displaymessage(fd, "Failed to spawn population PCs");
			return -1;
		}
	}
	return 0;
}
