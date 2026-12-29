// Copyright (c) rAthena Dev Teams - Licensed under GNU GPL
// For more information, see LICENCE in the main folder

#ifndef AWAY_HPP
#define AWAY_HPP

#include <common/cbasetypes.hpp>

struct block_list;
class map_session_data;

/// nostalRE: @away. The handheld's game leaves the screen (sleep, the home screen, a phone call) while the servers run
/// on: the character is saved and stands where it is, out of the monsters' reach. In return it can do nothing: any
/// act of the player ends it (clif_parse, is_atcommand), and nothing is earned meanwhile (pc_gainexp).

void away_start(map_session_data& sd);
void away_stop(map_session_data& sd);

/// The character is away, or fights for one that is: a companion of its party, its homunculus and the like.
bool away_is(const block_list* bl);

/// Is this chat line the @away command itself?
bool away_is_command(const char* message);

#endif /* AWAY_HPP */
