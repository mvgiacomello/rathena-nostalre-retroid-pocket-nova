// Copyright (c) rAthena Dev Teams - Licensed under GNU GPL
// nostalRE: who a party companion is, as a line of text a player's character keeps (a character variable, saved like
// any other), and what follows from it. No map-server state in here, so src/test/population_companion_test.cpp checks it.
#pragma once

#include <algorithm>
#include <array>
#include <charconv>
#include <cstdint>
#include <string>
#include <string_view>

namespace pop_companions {

/// What it does in a fight: hits (anything), holds the monsters, keeps the party alive.
enum class Role : uint8_t { Damage, Tank, Healer, Count };

/// The places of the gear that shows. The rest is picked again each time it spawns.
enum Gear : size_t { Weapon, Shield, HeadTop, HeadMid, HeadLow, Garment, GearCount };

struct Record {
	std::string name;
	Role role = Role::Damage;
	uint16_t job = 0;
	bool male = true;
	int32_t level = 1, job_level = 1;
	int32_t behind = 0; ///< levels below its owner when it joined (0: none, or above them)
	uint16_t hair = 1, hair_color = 0, clothes_color = 0;
	std::array<uint32_t, GearCount> gear{};
	std::string build; ///< population_personality.yml's name for it (empty: none)
};

static constexpr int32_t MAX_BEHIND = 10; ///< it keeps up: within party_share_level of its owner

/// A character variable holds 254 bytes: a name of 23, a build's and 16 numbers fit well within.
static constexpr size_t MAX_TEXT = 254;

inline std::string to_text(const Record& r)
{
	std::string out = "1"; // the version: a line this program can't read is dropped, not guessed at
	const auto add = [&out](int64_t value) { out += '|' + std::to_string(value); };
	add(static_cast<int64_t>(r.role));
	add(r.job);
	add(r.male ? 1 : 0);
	add(r.level);
	add(r.job_level);
	add(r.behind);
	add(r.hair);
	add(r.hair_color);
	add(r.clothes_color);
	for (const uint32_t item : r.gear)
		add(item);
	out += '|' + r.build + '|' + r.name;
	return out;
}

/// False, and `out` as it was, when `text` is not a whole line of this version.
inline bool from_text(std::string_view text, Record& out)
{
	std::array<int64_t, 10 + GearCount> numbers{};
	for (int64_t& number : numbers) {
		const size_t end = text.find('|');
		if (end == std::string_view::npos || end == 0)
			return false;
		const auto [stop, error] = std::from_chars(text.data(), text.data() + end, number);
		if (error != std::errc() || stop != text.data() + end || number < 0 || number > UINT32_MAX)
			return false;
		text.remove_prefix(end + 1);
	}
	const size_t bar = text.find('|');
	if (bar == std::string_view::npos || bar + 1 == text.size() || text.find('|', bar + 1) != std::string_view::npos)
		return false;
	if (numbers[0] != 1 || numbers[1] >= static_cast<int64_t>(Role::Count) || numbers[2] > UINT16_MAX || numbers[4] < 1
		|| numbers[4] > 999 || numbers[5] < 1 || numbers[5] > 999)
		return false;

	Record r;
	r.role = static_cast<Role>(numbers[1]);
	r.job = static_cast<uint16_t>(numbers[2]);
	r.male = numbers[3] != 0;
	r.level = static_cast<int32_t>(numbers[4]);
	r.job_level = static_cast<int32_t>(numbers[5]);
	r.behind = static_cast<int32_t>(std::min<int64_t>(numbers[6], MAX_BEHIND));
	r.hair = static_cast<uint16_t>(numbers[7]);
	r.hair_color = static_cast<uint16_t>(numbers[8]);
	r.clothes_color = static_cast<uint16_t>(numbers[9]);
	for (size_t i = 0; i < r.gear.size(); i++)
		r.gear[i] = static_cast<uint32_t>(numbers[10 + i]);
	r.build = std::string(text.substr(0, bar));
	r.name = std::string(text.substr(bar + 1));
	out = std::move(r);
	return true;
}

/// How far below its owner it joined.
inline int32_t levels_behind(int32_t level, int32_t owner_level)
{
	return std::clamp(owner_level - level, 0, MAX_BEHIND);
}

/// The level it should be by now: it grows with its owner, as far behind them as it joined, and never shrinks.
inline int32_t level_with(const Record& r, int32_t owner_level)
{
	return std::max(r.level, owner_level - r.behind);
}

} // namespace pop_companions
