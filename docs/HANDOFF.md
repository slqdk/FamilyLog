# FamilyLog - handoff

Release notes per version for the next chat, newest first. Read the newest
"Start here" before changing anything.

---

## 0.7.1 - Start here

One line: `/api/madplan/week` is in `readkeys.READ_PATHS`, for SLQ Dashboard's
next 7 days. `madplan.week` has no side effect, and `require_family` still
decides who may read it. Tests at the end of `tests/core/test_read_keys.py`.

---

## 0.7.0 - Start here

Madplan's names, weights, Frida foods and pictures. Read these before
touching the catalogue or the import.

**The catalogue** (`sections/madplan/ingredients.py`): one line per
ingredient - `key | name | group code | grams per piece | Frida food | other
names`. `ALIASES` maps `words.key(name)` to the key and the module refuses to
load when a name belongs to two ingredients. Side tables by key: `DL` (grams
per dl), `EATEN` (share of the bought weight that is eaten), `TIN`, `JAR`,
`PACKET`, `BUNCH`, `SLICE` (what one weighs), `SOME` (a line without an
amount). The Frida food is the exact name in FCDB 6.1 or `-`; it is stored
in `madplan_ingredients.hint`. **A catalogue change reaches an installed
app only through a new migration** that calls `madplan.seed(con)` and
`madplan._auto_match(con)` (copy `_m003_catalogue`). `seed` also moves the
dishes of a family-made ingredient to a new catalogue one of the same name.
Keys are never renamed.

**Names** (`words.py`): `key()` = stemmed words (plural -er/-e, kartoffel/
kartofler, doubled consonants, a few participles); vowel-changing plurals
(gulerod/gulerødder) are written as two names. Whole names only - no
compound or prefix matching anywhere (that was the sødmælk → Letmælk bug).

**A recipe line** (`recipe_import.parse_line`): lead words off ("ca."),
"saft af …" off, `_amount` (fractions, ranges, "2 x", en/et/halv), a size
word, the unit (`WEIGHT`, `VOLUME` × the ingredient's `dl`, `PINCH` = left
out, `COUNT` = the ingredient's piece, `PACK` = per-ingredient table,
`LOOSE`), brackets (a weight in them counts: "à" each, else total), the name
up to the first comma. `match_ingredient` tries the whole name, the name cut
at a connector (" i ", " til ", " eller " …), and both without the words of
`DROP` ("finthakket", "store" - but "hakket" stays before meat), then
`_FORMS` ("laksefileter" → laks) when the base is itself a name. No match:
a new ingredient named as on the page, group from `guess_group`. `_BY_UNIT`:
"1 glas rødkål" is the jar. "1 kylling" is the whole bird. `extra` = the
family's own ingredients (`madplan.own_ingredients()`).

**Plain HTML** (`_plain_html`): `_letters` writes entities out first (ASP.NET
pages: "S&#xE5;dan g&#xF8;r du"); every "Ingredienser" on the page is tried
and the one with the most amount rows wins; `_section` ends at the next
heading of the same level or above, at a method heading, or 40 000
characters; `_rows` stops at the first `_step_like` row after two
ingredients. `_step_like`: a line that begins with an amount is an
ingredient unless the number is a time/heat (`_TIME_FIRST`) or a step number.

**Frida** (`frida.best_match`, `madplan._frida_for`): catalogue ingredient →
the food it names (`frida.name_key`), else `best_match(pin)` (same first
word, ≥ 60 % of the words), `-` → none. Family-made → `best_match(name,
whole=True)` (begins with the name's last or first word, has every word).
Raw wins over processed, "uspec." over a variety.

**Pictures** (`photos.py`): `process` (Pillow: upright, ≤ 1400 px + 360 px
copy, JPEG, EXIF gone), `stash` → pending token (import preview, swept after
24 h), `adopt` (save with `imageToken`), `store` (own upload). Columns
`madplan_dishes.photo` / `photo_from` (migration 2). Endpoints:
`GET/POST/DELETE /api/madplan/dishes/{id}/photo`, `GET
/api/madplan/import/picture/{token}`. `recipe_import.find_image`: the
recipe data's `image`, else og:image / twitter:image; `fetch_image` goes
through the same guard as the page (`_get`).

**Front page**: `NewDish` holds the link queue (`linksIn`, `MAX_LINKS`);
`DishEdit` takes `onSaved` (queue) and `top`; `afterSave` carries "saved,
but the picture did not come" to `DishPage`; `DishPage` adds/changes/removes
the picture.

**Checked how**: the FCDB names against two public copies of FCDB 6.1
(locally - the dataset is not in the repo): every named food exists, and
all 177 dishes land between 310 and 1520 kcal per person (median 620). The
Arla page only through its visible structure (headings, lists) - raw HTML is
not reachable from the build container, so entity-encoded headings are the
explanation that fits, not a seen fact; the reader no longer depends on
either. Valdemarsro and other sites' imports are still untested for real.

**Left**: a family-made ingredient's shop group cannot be changed in the UI;
dishes saved from a 0.6.5 import are not repaired; Alf does not know the
Madplan.

---

## 0.6.5 - Start here

`recipe_import._plain_html` (step 5 of `find_recipe`): scripts/styles
removed, the section from a heading "Ingredienser" to "Fremgangsmåde" (and
synonyms); li/tr rows (innermost), or block lines starting with an amount;
without such a heading only rows that start with an amount. Name from h1 /
og:title / title, `cookingTime` from "N min" / "N t" before the section,
`recipeYield` from "N personer"; `_plain` and `_servingsGuessed` become
`plain` / `servingsGuessed` in the preview. Built from what WebFetch showed
of Søren's Arla page (no raw HTML available) - the exact markup is not
verified.

---

## 0.6.4 - Start here

`recipe_import`: `_json` uses `strict=False`; `_with_ingredients` also takes
`ingredients`/`ingredientList` with object items (`_line_of`: amount, unit,
name) and groups; step 4 reads `data-*='{...}'` attributes; `minutes()` and
the servings take plain numbers (`cookingTime`, `portions`). The failure
message lists the page's JSON-LD types - the Arla link's result tells what
to aim at next if it still fails.

---

## 0.6.3 - Start here

`recipe_import.find_recipe`: JSON-LD (tolerant `_LD`, `_json` strips
CDATA/comments, `@type` may be a full URL), then microdata (`_microdata`,
also void `<meta itemprop content>`), then `application/json` /
`__NEXT_DATA__` scripts searched for an object with `recipeIngredient`;
the failure message carries the page title/size and flags a robot check.
Fetch uses browser headers (`HEADERS`). Front page: `NewDish` = the dish
form with `ImportBox` on top (`DishEdit` takes `top`); `#/madplan/importer`
still opens it. Dish items carry `kcal` (grams × Frida kcal / 100).
The Arla link that failed in 0.6.2 is NOT re-tested here (no access to
arla.dk from the build container).

---

## 0.6.2 - Start here

`frida._fcdb()`: DTU's FCDB_x.y_Dataset.xlsx (DTU Data, doi 10.11583/DTU.32312844,
CC BY 4.0) - Data_Table rows 1-4 are headers (Danish name, English name,
unit, ParameterID), data from row 5 with name in column A and FoodID in C.
Columns by ParameterID (`FCDB_PARAMS`: kcal 359→356, protein 317→218, carbs
318→172, fat 141), fibre and anything missing by header name; groups from
sheet Food (FoodID / FødevareGruppe); version from sheet Readme into
`credit`, stored in the import info and returned with a dish's nutrition.
The layout was taken from two public converters of the same file, not from
the file itself - Søren's first upload verifies it.

---

## 0.6.1 - Start here

`madplan/recipe_import.py`: `POST /api/madplan/import {url}` → a preview
for the dish form, nothing saved. Fetch through `websearch.safe_url` (no
LAN, checked again after redirects), 3 MB, 12 s; `find_recipe` walks the
JSON-LD (`@graph`, lists, `@type` as list) for a Recipe; `parse_line`
turns "1½ kg", "3-4", "2 dl", "1 dåse", "2 fed" into grams (UNITS; a count
uses the ingredient's grams per piece) and `match_ingredient` picks the
Madplan ingredient - the LAST word must fit (the Danish head noun: "røget
paprika" is a paprika), compounds count ("olivenolie" → olie), the name
counts more than the key. Instructions and images are deliberately not
read. NOT verified against the real Valdemarsro page (not reachable from
the build container) - if it is refused (403) or has no JSON-LD, the error
says so.

---

## 0.6.0 - Start here

Madplan (`backend/app/sections/madplan/`, front page `src/home/Madplan.tsx`,
admin `src/sections/madplan/`). The catalogue is code: `ingredients.py`
(key | name | shop group | grams per piece | Frida hint) and `dishes.py`
(name | category | minutes | tags | `key grams, ...` for 4). Migration 1
creates the tables and calls `madplan.seed(con)`; seeding goes by slug, adds
new dishes, refreshes built-in ones nobody edited (`edited = 0`) and leaves
edited, hidden and family dishes alone - a catalogue update is a new
migration that calls `seed` again. No nutrient values in the repo: they come
only from the administrator's Frida import (`frida.py`: xlsx/csv, wide or
long, columns found by name, kJ→kcal) into `madplan_foods`; ingredients get
`frida_id` from `frida.best_match(hint)` unless `frida_manual`. Nutrition per
portion = Σ grams × per-100 g / servings over matched ingredients, with
`matched`/`items`. Access: `require_family` (admin + family; a user account
403). `suggest` (weights = favourites², no repeat 14 days, Mon-Thu ≤ 50 min,
no same category twice running) writes straight into the plan.
`shopping` scales by `madplan_meta.persons`. Tests: `tests/sections/test_madplan.py`
(synthetic Frida, both layouts) and `src/home/madplan.test.tsx`.
NOT verified: the real Frida export's column names and how well the name
matching does on it - Søren's first import is the test.

Chat: `chat.messages()` archives messages from before today's local
midnight, and `view()` drops a finished job from before midnight.

---

## 0.5.0 - Start here

Read keys (`core/readkeys.py`, core migration 4): `Authorization: Bearer flk_...`
in the auth middleware, `_with_read_key` in main.py. One key per person, only
the SHA-256 stored, one row in `read_keys`. All limits are in `readkeys.allows`:
GET only, only the paths in `READ_PATHS`, and the Dagbog's `user` must be the
key's owner. The key acts as its person, so `ledger_for` and friends apply as
usual, and `family_allows` still runs (`/api/read/me` is the one exception, so
a family account's key can ask who it is). A new read path is one line in
`READ_PATHS`; check first that the GET has no side effect (that is why
`/api/fm/places/{pid}` is not on the list: it improves a made-up name).
Settings → Accounts: `POST/DELETE /api/users/{id}/read-key`, `readKey` on the
user list. Tests: `tests/core/test_read_keys.py`.

---

## 0.4.0 - Start here

AI server = SLQ Hub (github.com/slqdk/SLQ-Hub, its `docs/API.md`) or Ollama.
Settings: `aiServer` (`hub` | `ollama`, default `ollama` so nothing changes
until switched), `hubUrl`, `hubKey` (SECRET_KEYS; `public()` gives
`hubKeySet` + `hubKeyHint`). `settings.save` splits a pasted
`.../k/slqhub_.../` line into address + key; `settings.hub_base()` adds port
11434 when none is given (the Hub serves the same app on 8080 too).
`ollama.server()` is the one place that picks base URL + headers: with the
Hub the key goes as `Authorization: Bearer` (the Hub's gate accepts Bearer on
`/api/*`), never in the path, so no error text or log can carry it; errors
say "SLQ Hub" and 401/403/503 have their own wording (`status_reason`).
`jobqueue.LocalBroker` skips the ComfyUI free with the Hub; `keep_alive` is
not sent. The test endpoint is still `/api/settings/test-ollama` with
`{url, server, key}`. The mock refuses a Bearer key that is not `slqhub_` or
contains "revoked" (401). NOT verified against the real Hub yet - the first
real test is Søren's Test button.

---

## 0.3.13 - Start here

Chat.tsx `AnswerText`: no places -> `core/Markdown` (GFM, inside `.hm-md`);
with places the old `parseAnswer` paragraphs with [[id]] pins. The mock's
Økonomi answer now ends with a small Markdown table, and the browser check
asserts it renders as `<table>`.

---

## 0.3.12 - Start here

Alf's fourth route, `money` (route JSON `money`; at most one of places /
family / money). `chat._money()` reuses `ledger_ask._understand_input`,
`ledger.clean_spec`, `ledger.run_spec` and `ledger_ask.result_context` +
`ANSWER_PROMPT` on `ledger.ledger_for(user)` only - another person named
gets a fixed refusal, no Økonomi / no rows a fixed hint (no model call).
The spec is kept in the answer's meta (`spec`, `counted` via the new
`ledger.describe_spec_da`, `matched`), and the last one is the "previous
search" for a follow-up. Tests: `tests/sections/ledger/test_alf_money.py`.

---

## 0.3.11 - Start here

Alf's third route, `family` (`sections/chat/family.py`): the route JSON has
`family` + `person`; `family.gather(asker, person)` builds the context only
from what the asker can see - `dagbog.person_days`/`stats` (through
`_may_see`) and `cyklus.shared_with` cards (her own `status`/`forecast` when
she asks about herself; her note never). `match()` takes the account's
`name` (core migration 3, `PATCH /api/users/{id} {name}`), a word of it, the
username or "mig". The answer's meta is `{route: "family", searched: names}`;
Chat.tsx shows "Fra Dagbog og Cyklus: …". Dagbog migration 6 sets
`shared = 1` on rows still private with `updated_at` <= migration 5's
`applied_at` (rows re-saved since keep their choice). The mock routes
"haft det / humør / dagbog / cyklus / menstruation" questions to family.

---

## 0.3.10 - Start here

`dagbog.stats`: `coverage` = days / span, span from max(period start, the
person's first day) to min(period end, today). Motion/alkohol/sodavand are
`amounts.<key> = {total, days, perDay, perWeek}` (null when never filled in;
`perWeek` null below `WEEK_FROM` = 7 filled-in days); the old
`*PerWeek` keys are gone. Frontend `AmountKpi` shows the total until then.

---

## 0.3.9 - Start here

Dagbog → Familien is per person (`src/home/DagbogFamily.tsx`, `FamilyPage`):
route `#/dagbog/familien[/<userId>[/statistik]]` (an old `/familien/<date>`
link lands on the family). Backend: `dagbog.person_days` (newest first,
`before` + `limit`, `more`), `month_moods`, `stats` (per-week figures are the
mean of the days the field was filled in × 7; "links" = mood with vs without,
≥3 days each, |diff| ≥ 0.3); all go through `_may_see` - yourself, or family
looking at family (`Forbidden` → 403). Endpoints `/api/dagbog/person`,
`/person/month`, `/stats`. Privacy changed on Søren's word: a day's
`highlight`/`hasPhoto` go to the family when `shared` (column from migration
5, default 1; rows that had a text or photo were set to 0 since they were
written under "kun du kan se"). `shared` is only in the author's own DTO;
`GET /api/dagbog/photo?user=` serves a family member's shared photo.
Migration 5 also adds "Vitaminer" to a saved food list.

---

## 0.3.8 - Start here

Dagbog fields now: mood, mental, exercise (kind `slider`, minutes, step 30,
`format: "hours"`), foods, soda (`slider`), alcohol (`slider`, was `count`),
tags, sick (kind `sick`: `options` + `sickNote`), highlight. `SLIDERS` in
dagbog.py validates min/max/step. Dagbog migration 4 adds the columns
(exercise, soda, sick, sick_note), adds the new fields to hand-set members
and drops "Sodavand" from a saved food list. Frontend `SliderField` handles
every slider (min 1 = a scale, `x/10`; min 0 = an amount with unit;
`hoursText()` for motion). Søren wants statistics on the Dagbog later
("Mønstre" - e.g. mood on days with Sport vs without, vs Økonomi/Cyklus).

---

## 0.3.7 - Start here

Dagbog: `SliderField` in `src/home/Dagbog.tsx` renders scales with max > 5
(Mentalt overskud) as `<input type=range>`; null until touched (pointer-up
or key-up sets the shown value). `dagbog.family()` lists and returns only
`FAMILY_ROLES` = admin + family; `GET /api/dagbog/family` is 403 for a user
account (`is_family`), and the front page hides its Familien tab and menu
item.

---

## 0.3.6 - Start here

`parseAnswer` (familymap/phone/logic.ts) also takes `[id]` - only when the
id is a listed place, otherwise the text stays. `Chat.tsx` `linkNames()`
turns the place name right before a marker (case-insensitive, `**` or `"`
around it allowed) into the link text. Tiles: icon beside the name
(`.hm-tile` is a 2-column grid).

---

## 0.3.5 - Start here

Phone Økonomi (`src/home/Okonomi.tsx`) has tabs and a `PeriodBar`
(`periodRange()`: month/year/12m/all/custom → frm/to). New phone API in
`okonomi_routes.py`: `GET /api/okonomi/overview?frm&to&account` (baseline
only for a whole month), `GET /api/okonomi/trend?months&account`,
`GET /api/okonomi/merchants?q&category`, `/transactions` takes q, frm, to,
account, direction, order, offset; `PUT /api/okonomi/merchant` takes
`category` and/or `name`; `state` has `accounts`. `MerchantSheet` is the one
place a shop is moved/renamed. `.fm-sheet .fm-note` fixes light-on-light
notes inside cards.

---

## 0.3.4 - Start here

Categories: `car` is gone; new keys `car-loan`, `car-tax`, `car-maintenance`,
`fuel`, `gas-station`, `children` (40 in all). `ledger.CATEGORY_GROUPS` is
the picker's sections and order (every key exactly once - tested);
`summary()["categories"]` and `/api/okonomi/data` send `group`, and both
pickers render `<optgroup>`s via `sections/ledger/CategoryOptions.tsx`.
Tankstationer is per purchase, in SQL: `_cat_sql()` maps a `fuel` merchant's
row under `FUEL_MIN_ORE` (300 kr) to `gas-station`; the overview groups by
position (`GROUP BY 1`) because grouping by the alias `category` picked the
column `m.category`. Top merchants and recurring stay merchant-level. Ledger
migration 4 re-runs the rules and sends every merchant still in `car` back
to uncategorised. The categorise prompt has hints for the new keys.

---

## 0.3.3 - Start here

Søren: "Økonomi should be user based - every user with access needs its own
data." Ledger migration 3 adds `ledger_access(user_id)` (family accounts
with Økonomi) and copies 0.3.0's `ledger_viewers` rows into it (now unused,
kept - migrations only add). `ledger.ledger_for(me)` returns `me["id"]` for
admin/user, and for family only when in `ledger_access`; there is no path
to another person's ledger any more. `/api/ledger/viewers` is gone;
`GET/PUT /api/ledger/access {userId, on}` (admin). Phone API additions in
`okonomi_routes.py`: `GET /api/okonomi/data`, `POST /api/okonomi/import`,
`DELETE /api/okonomi/imports/{id}`, `PUT /api/okonomi/merchant`,
`POST /api/okonomi/categorise` - all on the caller's own ledger.
Frontend: `DataSection` in `src/home/Okonomi.tsx`; `OkonomiPage` takes `me`
(the admin-app link only for non-family). Categories are still the code's
`CATEGORIES` (35); Søren is reviewing the list.

---

## 0.3.2 - Start here

Søren reversed "no migration": `app/sections/familymap/atlas_import.py`
(entry `python -m app.import_atlas`, wrapper `app/import_atlas.py`) imports
SLQ's Atlas from a copy of SLQ's app.db (read through a private temp copy,
so WAL files in a read-only folder are fine) plus its familymap/photos
folder. FamilyMap migration 5 adds `fm_import_map(kind, src_id, dst_id,
src_user)` - places/reviews/photos already imported are recognised on a
re-run. Places: mapped → update when SLQ is newer (or SLQ locked and ours
not); unmapped OSM/Google with the same (source, source_id) → merged; else
new. Reviews: inserted once; user by username, NULL ("slettet bruger") when
no account, filled in on a later run. Photos: files copied under their own
names (renamed on a clash, never overwritten); missing files are counted
and left out. Wishlists INSERT OR IGNORE (waiting when no account);
fm_localities INSERT OR IGNORE by osm_id; fm_settings not copied. Dry run =
the same transaction rolled back. Tests: tests/sections/familymap/test_atlas_import.py
(synthetic data only). Docs: CONTAINER.md section 6.

---

## 0.3.1 - Start here

`predict.day_map` replaces the bare kinds: per day `kind` (now also
`possible` - `uncertainty()` days either side of a coming period, from the
spread of her cycles, growing one day per cycle ahead), `cycleDay`, `phase`,
`chance` (lav/middel/høj around ovulation). `day_kinds` wraps it.
`predict.toggle_day` rebuilds her periods from the bled days with one day
flipped (calendar edit mode, `POST /api/cyklus/period/toggle`).
`cyklus.forecast_for(phase, pattern, use_diary)` = the mood/behaviour
forecast (`PROFILES` per phase, nudged by her top logged items; Dagbog
mood/overskud only for her own view). `GET /api/cyklus/dayinfo` explains one
of her days. Viewers: `GET /api/cyklus/shared/calendar|day?owner=` through
`_share_settings` (must be shared + female), a window of 21 days back to 120
ahead, fertile kinds/phase hidden and no `chance` without `share_fertile`,
no log/note/Dagbog. Frontend: `ScrollStrip` (weeks as snap columns, scrolls
to the selected day's week, keeps it on resize), `SharedDays`,
`ForecastCard`, `CyklusCalendar` (Måned/År, `DaySheet`, edit mode).
Also fixed a race in LedgerView's Ask (first askState overwrote a new ask).

---

## 0.3.0 - Start here

**Gender**: core migration 2 adds `users.gender` ('' | female | male);
`user_dto` carries it, so `request.state.user["gender"]` is live per request.
`PATCH /api/users/{uid}` (admin) sets it; `POST /api/users` takes it too.

**Økonomi read access**: ledger migration 2 `ledger_viewers(user_id PK,
owner_id)` - family account → one admin/user ledger. `ledger.ledger_for(me)`
decides whose ledger the phone page reads. The phone API is
`ledger/okonomi_routes.py` under `/api/okonomi/` (the ledger section's
`family_prefixes`); `/api/ledger/*` stays closed to family. `ledger_ask.submit`
takes `ledger_uid`: the ask slot is the asker's, the search the owner's
(`a["_ledger"]`). `okonomi_routes._ask` drops an answer whose ledger is not
the one the person may read now; `PUT /api/ledger/viewers` and clearing the
ledger forget viewers' asks too (review finding).

**Cyklus** (`sections/cyklus/`): `predict.py` is pure calendar arithmetic
(tested on its own): averages of the last six plausible cycles (15-60 days)
else her setting else 28; ovulation 14 days before the next start; fertile
= ovulation -5..+1; PMS = last 5 days; an un-ended period counts to her
usual length or the last flow day logged (max 10); 75+ days without a
start = `stale`, no forecast. `cyklus.py` holds the DB, validation, Danish
texts (`PHASES`) and `shared_with(viewer)` - the only path to another
person's cycle; it returns status always, fertile only with
`share_fertile`, today's log and symptom patterns only with
`share_details`, never the note or her Dagbog averages. Unshared fertile
days map to follicular/luteal. All own endpoints need gender female.
Frontend: `src/home/Cyklus.tsx` (`.cy-*` classes in home.css, own pink
tokens on `.cy-page`), `src/home/Okonomi.tsx` (`.ok-*`). Routes
`#/okonomi[/YYYY-MM]`, `#/cyklus`, `#/cyklus/dag/<day>`,
`#/cyklus/kalender[/<month>]`, `#/cyklus/deling`.

An independent review (privacy) found the "mid" label leak, stale Alf
answers after an access change, Dagbog averages in the shared pattern,
loose bool/list parsing and the "150 days late" case; all fixed with
regression tests. Known limit: the admin can reset a password and sign in
as her (said in HELP).

---

## 0.2.2 - Start here

`mental` is now 1-10: `SCALES` entries carry `max` (mood 5, mental 10),
`save_entry` validates against it, and the front page renders `f.max`
buttons (`.hm-scale-long` = two rows of five). The family-week detail has
the max hard-coded in `SCALE_KEYS` (`['mental', 'Mentalt overskud', 10]`)
because it does not load the config - change both if a scale changes.
Dagbog migration 3 doubles stored `mental` values <= 5 and appends
"Børnepasning" to an admin-saved `tags` list; `DEFAULT_TAGS` has it too.

---

## 0.2.1

Dagbog changes from Søren's first look (read 0.2.0 below for the rest):
fields are now `mood`, `mental` (1-5), `foods` (list, like `tags`), `alcohol`,
`tags`, `highlight`. Sleep/energy/food-scale were removed from `FIELDS`;
their columns stay (additive migrations) and are not written or sent.
Dagbog migration 2 adds `foods` and gives `foods` to members who had `food`.
Both lists come from `choice_list("tags"|"foods")` (admin-saved or
`DEFAULT_TAGS`/`DEFAULT_FOODS`). The front page treats `tags` and `foods`
the same way (chips). The save bar is solid now.

---

## 0.2.0

**What changed.** A mobile front page for the whole family at **/**, in
Alf's Atlas's look: Alf to talk to, tiles for Alf's Atlas, the Dagbog and
(admin/user only) Økonomi. A new **Dagbog** section. The admin app moved
from `/` to **/app/** (hash navigation: `/app/#ledger`, `#familymap`,
`#dagbog`, `#settings`). Family accounts now land on the front page.

**Three Vite pages** (`frontend/vite.config.ts`):
`/` = `index.html` → `src/home/` (HomeApp, Chat, Dagbog, logic, home.css on
top of the Atlas's `fm.css`); `/app/` = `app/index.html` → `src/main.tsx` (the
shell); `/fm/` = Alf's Atlas. First run (no accounts) sends `/` to `/app/`.

**Alf (`backend/app/sections/chat/`)** - `/api/chat/{state,send,stop,new}`.
One conversation per person in `chat_messages` (`archived` = after "Ny
samtale"). A message is one queue job: a JSON **route** call (places or
not, plus the message rewritten to stand alone using the last 8 turns);
places → `familymap_ask.gather()` (Spørg Alf's search, split out of
`run()` unchanged) and `ANSWER_PROMPT` with the last 4 turns; otherwise
`GENERAL_PROMPT` with the history. Model: `settings.role_model("chat")`
(FamilyMap's own chat override does not apply here). Answers keep `[[id]]`;
the page links them to `/fm/#/sted/<id>`.

**Dagbog (`backend/app/sections/dagbog/`)** - one row per person per day in
`dagbog_entries`: mood, sleep, energy, mental, food (1-5), alcohol (units),
tags (from the admin's list), highlight + one photo. **Privacy rule (Søren):
the family sees everything except the highlight text and photo**, which only
the author ever gets - enforced in `_entry_dto(own=...)` and in the photo
endpoints, which only read the signed-in person's own rows (the admin
included). Fields per person in `dagbog_members` (admin: Dagbog → Settings);
a field that is off is not stored. Photos under `/data/dagbog/photos/<uid>/`,
EXIF stripped (FamilyMap's `_process`). `Section.on_user_deleted` (new)
removes them when an account is deleted.

**Family access** is now `/api/fm/`, `/api/chat/`, `/api/dagbog/` (from the
sections' `family_prefixes`); `/api/dagbog/admin/...` checks admin itself.

**Found and fixed:** in this FastAPI (0.14x) included routers are not in
`app.routes`, so 0.1.0's "every route refuses family" test only saw the
shell's routes. It now reads all paths from the OpenAPI schema.

**Verify**: pytest 239+, vitest 34, tsc, vite build, browser check 40 checks
(first run → /app/, Settings, Økonomi, FamilyMap, the family's phone: Atlas,
front page chat general + places, Dagbog with photo, family week as admin
without the private text, the Økonomi tile).

**Open / next**: the Dagbog has no history or trends view beyond the week;
Alf's general answers have no web search; a desktop layout for the front
page is the phone layout centred.

---

## 0.1.0

**What it is.** A standalone, self-hosted household app (FastAPI + React +
SQLite) split out of SLQ Companion 2.67.2. Two sections, Økonomi and
FamilyMap, ported with their logic and tests unchanged; more sections come
later and plug in the same way. Name: **FamilyLog** (`backend/app/meta.py`,
the one place), technical id `familylog`, host `familylog.slq.dk`, host port
8081 in its own Proxmox LXC `30.11.0.108` (Docker; SLQ stays on `30.11.0.66`).
Repo: github.com/slqdk/FamilyLog (private).

**Layout**

```
backend/app/
  main.py          shell API: auth, users, settings, help, diagnostics; mounts every section
  meta.py          APP_DISPLAY_NAME, APP_ID, APP_VERSION (from /VERSION)
  core/            db, auth, settings, migrations, jobqueue (+broker), ollama, comfy,
                   telemetry (Steps), websearch, logs, help, sections (the Section type)
  sections/
    __init__.py    SECTIONS = [ledger, familymap, chat, dagbog]   <- the backend registry
    chat/          Alf on the front page (0.2.0)
    dagbog/        the Dagbog (0.2.0)
    ledger/        __init__ (SECTION + migrations), ledger.py, ledger_ask.py, ledger_routes.py
    familymap/     __init__ (SECTION + migrations), familymap*.py (six modules)
backend/tests/     core/, sections/ledger/, sections/familymap/, sections/test_end_to_end.py
frontend/
  index.html, app/index.html, fm/index.html   three Vite pages: / front page, /app/ admin, /fm/ Atlas
  src/home/                          the front page: HomeApp, Chat, Dagbog (0.2.0)
  src/App.tsx                        the admin shell at /app/ (nav from the registry, settings, help, account)
  src/core/                          api, types, LoginScreen, SettingsPage, HelpPanel, StepTree, Markdown
  src/sections/registry.ts           SECTIONS = [ledgerSection, familyMapSection, dagbogSection]
  src/sections/dagbog/               the Dagbog's settings in the admin app (0.2.0)
  src/sections/ledger/               index.ts, LedgerView(+test), api.ts, ledger.css
  src/sections/familymap/            index.ts, FamilyMapAdmin, api.ts, familymap.css, phone/ (the /fm/ page)
tools/  container.py (update.sh), mock_ollama.py, browser_check/{run.py,check_all.py}
deploy/container/  docker-compose.yml, docker-compose.override.example.yml
docs/   CHANGELOG, HANDOFF, HELP (served as /api/help), CONTAINER
```

**Adding a section** (e.g. `meals`):
1. `backend/app/sections/meals/` with `__init__.py` exporting
   `SECTION = Section(id="meals", title=…, router=…, migrations=[(1, "…", fn)], …)`;
   add it to `backend/app/sections/__init__.py`. Its migrations are numbered
   from 1 and recorded as `("meals", n)`; never renumber.
2. `frontend/src/sections/meals/index.ts` exporting a `SectionDef`
   (id, title, helpId `nav.meals`, tabs, render); add it to `registry.ts`.
3. Help entries in `docs/HELP.md` for every `data-help` id (`meals.*`,
   `nav.meals`) - `tests/core/test_help.py` fails otherwise.
4. Model work goes through `jobqueue.submit(key, kind, gen, factory)` and
   `ollama.stream_chat`; pick the model with `settings.role_model(role)`.
   A family account reaches only prefixes listed in `family_prefixes`.

**How SLQ's dependencies were replaced**
- `db.py` → `core/db.py`: `data_dir()` (env `APP_DATA_DIR`), `connect()`, WAL.
- `auth.py` → `core/auth.py`: same scrypt format, sessions, lockout,
  `family_allows` (prefixes from the registry). Dropped: sync tokens,
  project ownership, profiles, "trust this machine".
- `ollama.py` → `core/settings.py` (settings.json + `APP_*` env pins, roles)
  and `core/ollama.py` (`tags`, `list_models`, `stream_chat`; no warm-up,
  pulls or tools).
- `jobqueue.py` → `core/jobqueue.py`: same queue, plus a **broker** each job
  passes through. `LocalBroker.acquire()` frees ComfyUI VRAM when
  `comfyFreeFirst` is on (a "Free GPU (ComfyUI)" step in Steps). An SLQ
  broker goes in `_BROKERS` and `settings.BROKERS` when SLQ's GPU-job API
  exists. Stop during the broker still runs the job's own cleanup (tested).
- `imagegen.free_vram` → `core/comfy.py` (free_vram, system_stats, ping).
  The sections no longer call it themselves.
- `telemetry.py` → `core/telemetry.py`, `persist()` only finishes the
  recorder (no chat turns here).
- `websearch.py`, `logs.py`, `help.py` → `core/`, essentially as they were.

**Model roles.** Settings → Ollama has chat, vision, categorise
(categorise falls back to chat; vision never falls back). Section
overrides stay: Økonomi's per-person `ledger_settings.model` (overrides
both its roles) and FamilyMap's `chatModel` / `visionModel` (empty = role).
`ledger.get_settings()` now returns `model`, `categoriseModel`, `override`,
`chatRole`; `fm.chat_model()` / `fm.vision_model()` resolve FamilyMap's.

**Decisions taken (Søren, 2026-10-17)**: no migration tool - nothing is
carried over from SLQ, he moves data and accounts by hand; name FamilyLog;
host familylog.slq.dk. Own LXC `30.11.0.108` (Søren). Defaults chosen without asking: port 8081; SLQ's account limit (3, family not counted) kept.

**Verify before every release** (all were green for 0.1.0):

    cd backend && pip install -r requirements-dev.txt && python -m pytest -q     # 225 tests
    cd frontend && npm ci && npx vitest run && npx tsc --noEmit && npx vite build   # 26 tests
    python3 tools/browser_check/run.py      # real browser, real backend, mock Ollama (27 checks)

**Not verified in 0.1.0**: the Docker image was never built (Docker Hub is
blocked in the build sandbox), so the Dockerfile, compose files and
`update.sh` have not run against Docker; `tools/container.py`'s pure
functions are unit-tested only. No real Ollama, ComfyUI, Nominatim,
Overpass or web search was reached - all model and map calls in tests are
the mock or replaced functions. NPM and the `/fm/` redirect are documented,
not tried.

**Next**: first deploy on 30.11.0.108 and check `update.sh` end to end
(a second `update.sh --force` exercises backup + restart); then the
`/fm/` move; then the next section when Søren specifies it.
