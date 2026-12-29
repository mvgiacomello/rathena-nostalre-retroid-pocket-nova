// Copyright (c) rAthena Dev Teams - Licensed under GNU GPL
// nostalRE: population_prices.hpp's rule. No framework: each failed check prints its line, the exit code counts them.
#include <cstdio>

#include <map/population_engine/core/population_prices.hpp>

static int failures = 0;
#define CHECK(cond) \
	do { \
		if (!(cond)) { \
			std::printf("%s:%d: CHECK(%s) failed\n", __FILE__, __LINE__, #cond); \
			failures++; \
		} \
	} while (0)

using pop_prices::shop_price;

int main()
{
	static constexpr uint32_t CAP = 1000000000;
	CHECK(shop_price(1000, 100, 500, CAP) == 1000);
	CHECK(shop_price(1000, 200, 500, CAP) == 2000);
	CHECK(shop_price(1000, 90, 500, CAP) == 900);
	CHECK(shop_price(0, 100, 0, CAP) == 1); // never free
	CHECK(shop_price(4000000000u, 1000, 0, CAP) == CAP);

	// whatever the setting, nothing to gain by selling it on, with Overcharge's 24% too
	for (uint32_t pays = 0; pays < 3000; pays++)
		for (const int32_t percent : { 0, 10, 25, 50, 100, 130 })
			CHECK(shop_price(pays * 130 / 100, percent, pays, CAP) >= pays * 124 / 100);
	CHECK(shop_price(1300, 50, 1000, CAP) == 1250);

	if (failures == 0)
		std::printf("population_prices: all checks passed\n");
	return failures;
}
