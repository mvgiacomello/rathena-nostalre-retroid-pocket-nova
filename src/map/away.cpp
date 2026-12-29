// Copyright (c) rAthena Dev Teams - Licensed under GNU GPL
// For more information, see LICENCE in the main folder

#include "away.hpp"

#include <common/strlib.hpp>
#include <common/timer.hpp>

#include "atcommand.hpp"
#include "battle.hpp"
#include "chrif.hpp"
#include "clif.hpp"
#include "elemental.hpp"
#include "homunculus.hpp"
#include "map.hpp"
#include "mercenary.hpp"
#include "mob.hpp"
#include "pc.hpp"
#include "pet.hpp"
#include "population_engine.hpp"
#include "unit.hpp"

bool away_is( const block_list* bl ){
	if( bl == nullptr )
		return false;

	if( const block_list* master = battle_get_master( bl ); master != nullptr )
		bl = master;

	const map_session_data* sd = BL_CAST( BL_PC, bl );

	if( sd == nullptr )
		return false;
	if( sd->state.away )
		return true;

	const map_session_data* owner = population_engine_companion_owner( sd );

	return owner != nullptr && owner->state.away;
}

/// A monster keeps the target it has until something takes it away: the target being out of its reach does not.
static int32 away_unlock_mob( mob_data* md, va_list ap ){
	const t_tick tick = va_arg( ap, t_tick );

	if( md->target_id != 0 && away_is( map_id2bl( md->target_id ) ) )
		mob_unlocktarget( md, tick );
	if( md->attacked_id != 0 && away_is( map_id2bl( md->attacked_id ) ) )
		md->attacked_id = md->norm_attacked_id = 0;

	return 0;
}

static void away_halt( block_list* bl ){
	if( bl == nullptr )
		return;

	unit_stop_attack( bl );
	unit_stop_walking( bl, USW_FIXPOS );
	unit_skillcastcancel( bl, 0 );
}

void away_start( map_session_data& sd ){
	pc_stop_following( &sd );
	away_halt( &sd );
	away_halt( sd.hd );
	away_halt( sd.md );
	away_halt( sd.ed );
	if( sd.pd != nullptr )
		pet_unlocktarget( sd.pd );

	sd.state.away = 1;
	map_foreachmob( away_unlock_mob, gettick() );

	// Android may stop everything while the game is away: what is saved now is what is left
	chrif_save( &sd, CSAVE_INVENTORY | CSAVE_CART );
}

void away_stop( map_session_data& sd ){
	sd.state.away = 0;
}

bool away_is_command( const char* message ){
	// langtype 10 and 11 clients put a codepage before it, as is_atcommand knows
	if( message[0] == '|' && strlen( message ) >= 4 )
		message += 3;

	return message[0] == atcommand_symbol && strncmpi( message + 1, "away", 4 ) == 0 && !ISALNUM( message[5] );
}
