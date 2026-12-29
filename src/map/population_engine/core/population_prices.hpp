// Copyright (c) rAthena Dev Teams - Licensed under GNU GPL
// nostalRE: what a vendor shell asks for an item, as a rule with no map-server state in it, so
// src/test/population_prices_test.cpp checks it on its own.
#pragma once

#include <algorithm>
#include <cstdint>

namespace pop_prices {

/// `base` at the player's price setting (`percent`), but never what an NPC would pay back: they give `npc_pays`, and up
/// to 24% more to a Merchant with Overcharge, so at half price a shop's stock was free zeny. At most `cap`.
inline uint32_t shop_price(uint32_t base, int32_t percent, uint32_t npc_pays, uint32_t cap)
{
	const uint64_t asked = static_cast<uint64_t>(base) * static_cast<uint64_t>(std::max(0, percent)) / 100;
	const uint64_t least = (static_cast<uint64_t>(npc_pays) * 125 + 99) / 100;
	return static_cast<uint32_t>(std::min<uint64_t>(std::max<uint64_t>({ asked, least, 1 }), cap));
}

} // namespace pop_prices
