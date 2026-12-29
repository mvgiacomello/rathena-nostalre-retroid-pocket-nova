// Copyright (c) rAthena Dev Teams - Licensed under GNU GPL
// nostalRE: population_companion.hpp's rules. No framework: each failed check prints its line, the exit code counts them.
#include <cstdio>

#include <map/population_engine/core/population_companion.hpp>

static int failures = 0;
#define CHECK(cond) \
	do { \
		if (!(cond)) { \
			std::printf("%s:%d: CHECK(%s) failed\n", __FILE__, __LINE__, #cond); \
			failures++; \
		} \
	} while (0)

using namespace pop_companions;

static Record ragnar()
{
	Record r;
	r.name = "Ragnar the Bold";
	r.role = Role::Tank;
	r.job = 14;
	r.male = false;
	r.level = 87;
	r.job_level = 45;
	r.behind = 3;
	r.hair = 12;
	r.hair_color = 5;
	r.clothes_color = 300;
	r.gear = { 1405, 2106, 2229, 0, 2269, 2503 };
	r.build = "spear";
	return r;
}

static void test_there_and_back()
{
	const Record r = ragnar();
	Record back;
	CHECK(from_text(to_text(r), back));
	CHECK(back.name == r.name && back.role == r.role && back.job == r.job && back.male == r.male);
	CHECK(back.level == r.level && back.job_level == r.job_level && back.behind == r.behind);
	CHECK(back.hair == r.hair && back.hair_color == r.hair_color && back.clothes_color == r.clothes_color);
	CHECK(back.gear == r.gear && back.build == r.build);

	Record plain = r;
	plain.build.clear();
	CHECK(from_text(to_text(plain), back) && back.build.empty() && back.name == r.name);
}

static void test_the_longest_fits()
{
	Record r = ragnar();
	r.name = std::string(23, 'W');
	r.build = std::string(40, 'b');
	r.job = r.hair = r.hair_color = r.clothes_color = UINT16_MAX;
	r.level = r.job_level = 999;
	r.gear.fill(UINT32_MAX);
	CHECK(to_text(r).size() <= MAX_TEXT);
	Record back;
	CHECK(from_text(to_text(r), back) && back.gear == r.gear);
}

static void test_nonsense_is_refused()
{
	Record out = ragnar();
	const std::string good = to_text(ragnar());
	for (const std::string& bad : { std::string(), std::string("1"), std::string("hello"), "2" + good.substr(1), good + "|x",
			good.substr(0, 20), std::string("1|9|14|0|87|45|3|12|5|300|1405|2106|2229|0|2269|2503|spear|Ragnar"),
			std::string("1|1|14|0|0|45|3|12|5|300|1405|2106|2229|0|2269|2503|spear|Ragnar"),
			std::string("1|1|-4|0|87|45|3|12|5|300|1405|2106|2229|0|2269|2503|spear|Ragnar"),
			std::string("1|1|14|0|87|45|3|12|5|300|1405|2106|2229|0|2269|2503|spear|") })
		CHECK(!from_text(bad, out));
	CHECK(out.name == "Ragnar the Bold"); // untouched
}

static void test_it_grows_with_its_owner()
{
	Record r = ragnar(); // 87, 3 behind
	CHECK(level_with(r, 90) == 87);
	CHECK(level_with(r, 95) == 92);
	CHECK(level_with(r, 40) == 87); // never back down
	CHECK(levels_behind(87, 90) == 3);
	CHECK(levels_behind(99, 90) == 0);
	CHECK(levels_behind(20, 90) == MAX_BEHIND); // one invited far too low catches up
}

int main()
{
	test_there_and_back();
	test_the_longest_fits();
	test_nonsense_is_refused();
	test_it_grows_with_its_owner();
	if (failures == 0)
		std::printf("ok\n");
	return failures;
}
