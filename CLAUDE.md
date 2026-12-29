# nostalRE servers: how to work here

rAthena on SQLite, for one player on a handheld. This is the fork for the Retroid Pocket Nova, built as the `server/`
submodule of its launcher. `NOSTALRE.md` lists what differs from rAthena: keep it up to date.

| Path | What |
| --- | --- |
| `src/common/sql_sqlite.cpp` | The database layer that takes MySQL's place |
| `src/map/population_engine*` | The AI players, their shops, parties and companions |
| `conf/battle/population_engine.conf` | Their settings |
| `npc/custom/`, `npc/scripts_custom.conf` | Helper NPCs and which are on |
| `src/test/` | Unit tests of rules that need no running server |
| `tools/ci/nostalre.sh` | Build and check one era, as CI does |
| `tools/ci/maps.py` | Can a player get to the NPCs and warps of an era? Needs no game data |
| `tools/ci/live.sh`, `tools/ci/live/` | Play on that build: a client with no game, and what the servers made of it |

- **Two builds from one source,** Renewal and Classic (`PRERE`). Both must load every script and table without an error or a
  warning. Give each its own library folder (`NOSTALRE.md`, "Two eras"). Renewal-only things go behind `#ifdef RENEWAL` or
  under `npc/re/` and `db/re/`.
- SQL must run on SQLite. A change in `sql-files/` must also reach saves that already exist.
- The launcher's app writes `conf/import/`, `db/import/` and `npc/nostalre_off.conf` on the device. Leave them empty here.
- The packet version is the client's, 20250716. Changing a packet or data that the client has a table of means running the
  launcher's `make generate`.
- rAthena's own code stays as it is where possible: small hooks there, our code in our files, comments that say why.

Check with `tools/ci/nostalre.sh <era>`, then `tools/ci/live.sh <era>`, for both `renewal` and `classic`, or from the launcher with
`make test-component` and `make test-integration`. The workflows that came from rAthena run only in its repository.
