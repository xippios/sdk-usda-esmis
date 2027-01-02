# sdk-usda-esmis — instructions for Claude Code

`xippios-usda-esmis` wraps USDA ESMIS, the Economics, Statistics, and Market Information
System of USDA's National Agricultural Library, as a typed Python client, an MCP server
and FastAPI routes, built on `xippios-core`. This file holds what an agent needs to work on
the package: what it wraps, its layout, its commands and what only it knows. The documents it
follows, sdk-core's conventions among them, are listed under
[`## Documents` in the README](README.md#documents); read them before you change a file. The
rules that no change breaks stand in `.claude/rules/never.md`, which Claude Code loads with
this file.

## What this package wraps

| | |
| --- | --- |
| Upstream | USDA ESMIS (Economics, Statistics, and Market Information System), https://esmis.nal.usda.gov |
| API base URL | `https://esmis.nal.usda.gov` |
| Documentation | https://esmis.nal.usda.gov/api-documentation, snapshotted in `docs/upstream/` |
| Credentials | none; the API is open |
| Rate limit | 30 requests per minute, burst 1; a self-imposed pace, upstream documents none (sdk-core ADR-0033); enforced client-side in `_client.py` |
| Write tools | no, this package is read-only |

The snapshot listed in `docs/upstream/FETCHED.md` is the reference for names, parameters and
semantics; a wrapper is never written from memory of the API.

## Layout

What this package adds to the family's tree, and its import path, stand in `docs/layout.md`,
imported here:

@docs/layout.md

## Commands

```bash
uv sync --all-extras
uv run pytest                      # offline, replays the fixtures
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pre-commit run --all-files
python3 -I scripts/adr_index.py --check   # the index matches the records in docs/adr/
uv run pytest -m live --tb=short --assert=plain   # needs XIPPIOS_LIVE_TESTS=1

uv run xippios-usda-esmis-mcp   # stdio; add --http for streamable HTTP
```

`.github/workflows/live.yml` runs the live tests nightly at 01:27 UTC, a time derived from
the slug, and on demand; a pull request never runs them.
Its `uv run pytest -m live --tb=short --assert=plain` step reads no secret: the API needs no
key.
A run whose runner the upstream's gateway refuses skips that step, and the workflow starts
again as `README.md` says under Workflows. Such a run says nothing of the tests and is no
live evidence of a release (`/release-prep`, step 3).
The tests send 27 or 28 requests, at most 112 attempts with the client's four, as the
docstring of `tests/test_live.py` counts them from its calls, and the job `live` sends one
request more before them, which asks whether the gateway admits its runner.
Every live run takes `--tb=short --assert=plain`, since the log of `live.yml` is public:
the first keeps a failing test's frame arguments out of it, a raw upstream payload among
them, and the second the values a failed `assert` compares. A live test asserts on shapes
and counts, never on a raw payload.

## Template updates

This repository is generated from sdk-template, at the tag `.copier-answers.yml` records. A
template release reaches it in a pull request of its own, with
`uvx --from 'copier>=9.19' copier update --defaults --vcs-ref=<tag>` (conventions §15). The
update never overwrites a file this package fills, those that `_skip_if_exists` lists in
sdk-template's [`copier.yml`](https://github.com/xippios/sdk-template/blob/main/copier.yml),
and sdk-template's
[CHANGELOG](https://github.com/xippios/sdk-template/blob/main/CHANGELOG.md) says, per
release, what to port into those by hand in the same pull request.

The update writes every other file it renders again, since they are the template's,
`.claude/rules/never.md` among them. This package keeps no text of its own in them, the
docstring of `mcp.py` included: its own words go into a file it fills. A line it has to
add to one, such as a dependency in `pyproject.toml`, the update carries into the new
render, silently where the release leaves the lines around it alone and as a conflict
where it changes them.

## ESMIS specifics

- **Reference.** `docs/upstream/openapi/esmis_public_api.yaml` (OpenAPI 3.0.0, twelve
  GET operations) is the reference for operation names, paths, parameters and schema
  names. Where the live API answers differently, the wire wins for types, and
  `models.py` and `tests/fixtures/` show it. What ESMIS does that the document does not
  state stands in `docs/upstream/OBSERVED.md` once, each note with the probe or the run
  that showed it: the wire's types, the absence answers, the gateway's refusal of a
  network, the identifiers with a `/` or of two publications, the row that the lookup of a
  release answers for each of its agencies, the pages, the order of the catalog, the release
  times, the files, the cache headers, the test releases and the release calendar. This
  section holds what the package does with it and cites a note by its heading.
- **Wrappers.** Every operation sits under `/api/v1/` on `https://esmis.nal.usda.gov`. A
  module and its function are the operationId snake_cased without the constant
  `esmis_api_` prefix (`esmis_api_release_findByPubId` is `api.release_find_by_pub_id`),
  since `xippios.usda.esmis.api` already is that namespace; the tasks name the full
  operationId in `meta.endpoint`. Path parameters are quoted whole (`safe=""`); the id
  parameters are integers, as the document types them, and the models keep each `id` of
  an answer a string ("Every `id` is a string").
- **Pagination.** `tasks.PAGE_SIZE` is 25, a size no documented parameter changes ("A page
  holds 25 items, and a page past the last is empty"), and `pager.total_results` is
  upstream's count, the value for `meta.total` (sdk-core ADR-0034).
  `PublicationResults.pager` takes the `"pager": []` of a search without a query as `()`
  ("`/publication/search` without a query").
- **Order.** `list_recent_releases` walks `/release/findAll` in its id order and ends after
  the first page whose newest release is dated more than `tasks.ORDER_TOLERANCE`, 14 days,
  before `since`: the largest gap between that order and the dates on the two pages first
  recorded. The 24 pages that one walk reads, read on one day, held no release dated after
  the newest of a page before it, so the 14 days stay as a margin
  (`test_no_recorded_page_of_the_catalog_lists_a_release_past_the_tolerance`, on the
  recorded pages 0 to 7, 22 and 23). It refuses a walk from a `since` before 2025-09-12,
  ESMIS's migration, below which the ids do not follow the dates
  (`tasks.CATALOG_ORDER_SINCE`; "`/release/findAll` lists the highest id first"), and the
  live run walks the catalog across its page 1 to the page that ends the walk.
  `list_releases` relies on a publication's releases coming newest first page by page ("A
  publication's releases come newest first page by page"): no page lists a release dated
  after the newest of a page before it. So its walk from `since` ends after the first page
  whose newest release is dated before `since`, and the first row of its `page=0` is the
  latest release, as its docstring says. The live run checks page 0's order
  (`test_page_zero_of_a_publication_is_newest_first`) and the order over WASDE's pages 0
  to 4 (`test_no_page_of_a_publication_lists_a_release_after_the_newest_of_one_before`),
  and `test_no_recorded_page_lists_a_release_after_the_newest_of_a_page_before_it` holds it
  offline on WASDE's recorded pages 0 to 7.
- **Enumerations.** `status`, `subscribable` and `resource_type` of `Publication` are
  `StrEnum`s written by hand in `models.py`, which
  `test_the_enumerations_written_by_hand_follow_the_document` holds against the
  document's `enum`; `frequency` stays `str` ("`frequency` outside its enumeration").
- **Absence and refusals** (`_client.classify`, "Absence answers differ per lookup"). An
  unknown number's HTTP 404 is `NotFoundError`, from `get_release`, from `get_publication`
  and `get_agency` by number, and from `list_releases` by `publication_id`, since ESMIS
  refuses the publication; the empty answer to an unknown name the wrappers return as
  such. `get_publication` raises `NotFoundError` for an identifier ESMIS does not know, and
  `InvalidRequestError` for one that two publications share, naming both numbers and
  `publication_id` ("An identifier that two publications share answers both"); and
  `list_releases`, a list task, returns the empty list for an identifier ESMIS does not know,
  with `meta.total` 0 and a note that names `search_publications`. `list_publications`, which
  answers from the package, refuses an acronym that the packaged agency table lacks with
  `UnknownCode` before any request. `get_agency` and `list_publication_details` look such an
  acronym up in ESMIS's own list, one request of `esmis_api_agency_findAll` for a list that
  core keeps a day for the process (`tasks._look_up_agency`; sdk-core ADR-0074). They go on
  with an acronym that this list holds and refuse with `UnknownCode` one that it lacks too,
  since ESMIS answers an unknown acronym with an empty list. An acronym that either list holds
  and ESMIS's lookup answers with nothing is `get_agency`'s `NotFoundError`. The web server's
  HTML 404 for a path with `%2F` is `InvalidRequestError`, whose message names
  `publication_id`, which opens every publication, 654 among them, whose one identifier holds
  a `/` ("An identifier carrying `/` cannot be looked up"), and `list_publications`, which
  lists the numbers. The gateway's
  HTTP 403 to a network that it does not admit is `AuthError`, the class that core gives the
  status, under the package's own message: the gateway refused the request, and the API takes
  no key, so no credential was rejected ("The gateway answers a network it does not admit with
  HTTP 403"). The rule keys on the answer's `server` header, which names the gateway where
  ESMIS's own recorded answers name `Apache`, and reads neither the body nor the path. Any
  other 403 is core's, whose message quotes upstream's words. A task of two
  keys refuses none or both before any request (`tasks._key`), and so a first argument that
  is no text, as a number by position is, and a number given as a text that is no number
  (`tasks._number`).
- **Release times** ("The zone label of release times"). As
  https://github.com/xippios/sdk-usda-esmis/pull/5 decided, `Release.release_datetime`
  keeps the time as printed, an aware datetime at `+00:00`, and
  `Publication.upcoming_releases` keep their Eastern offsets; the two tasks about one
  release (`get_release`, `download_release_file`) set `meta.published_at` to that time
  with the offset dropped (`.replace(tzinfo=None)`, the printed wall-clock time, never
  converted) and `published_at_naive=True` (sdk-core ADR-0041, decision 2); the list tasks
  leave it empty. `meta.vintage` is the release id.
- **Tasks.** Ten, `tasks.__all__`. `xippios-usda-wasde` 0.3.1 calls
  `list_releases_async("wasde", since=..., until=...)`,
  `list_releases_async("wasde", page=0)`, whose row 0 it takes for the latest release,
  `get_release_async(release_id)` and
  `download_release_file_async(int(release.id), name=..., dest=...)`, its scripts `format=`
  and a later `page` too. It reads `WALK_PAGES`, the `id`, `release_datetime`, `identifier`,
  `title` and `release_files()` of a `Release`, and the `name` and `format` of a
  `ReleaseFile`, which its own model of a release holds in `files` (sdk-core ADR-0021). Of
  `meta` it reads the `retrieved_at` of a list, of a release and of a download, the
  `endpoint` (`esmis_api_release_findByIdentifier`) and the `total` of a list, and the
  `endpoint`, the `published_at`, the `published_at_naive` and the `url` in `request` of a
  download, whose `data.retrieved_at` its scripts read. It matches the opening words of
  core's refusal of a walk, `the walk needs more than`, as text. A change of what it calls or
  reads breaks it.
  What identifies a record is positional, in the order of upstream's path, and every other
  argument is keyword-only (https://github.com/xippios/sdk-usda-esr/issues/60, part 1), a
  number in place of an identifier or an acronym among them
  (https://github.com/xippios/sdk-usda-esmis/issues/88): `list_agencies()`,
  `get_agency(agency_acronym=None, *, agency_id=None)`,
  `list_publications(*, search=None, agency_acronym=None, status=None, frequency=None,
  resource_type=None)`, `list_publication_details(*, agency_acronym=None, page=None)`,
  `search_publications(query, *, page=None)`,
  `get_publication(publication_identifier=None, *, publication_id=None)`,
  `list_releases(publication_identifier=None, *, publication_id=None, since=None,
  until=None, page=None)`, `list_recent_releases(*, since=None, until=None, page=None)`,
  `get_release(release_id)` and `download_release_file(release_id, *, dest, format=None,
  name=None)`. `release_id`, `publication_id` and `agency_id` are `int | str`, so a record's
  `id` goes in as it came out, and `meta.request` holds the number. A paged task
  given `page` returns that page; without it, core's `fetch_pages` walks the pages from 0
  (`page = offset // 25`) under one bound, `tasks.WALK_PAGES`, 24 pages, for Python and
  MCP alike (sdk-core ADR-0034, amendment 2026-11-24;
  https://github.com/xippios/sdk-cashctrl/issues/135, part 4), and upstream's count, never
  the echoed `current_page`: a walk ends at a short page, at upstream's count, and after
  the first page whose newest release is dated before `since` for `list_releases`, or
  more than `tasks.ORDER_TOLERANCE` before it for `list_recent_releases`, by one rule,
  `tasks._newest_before` (Order, above); the stop rule is passed only where `since` is
  given. The bound is the walk's and not the call's: where `list_publication_details` looks an
  acronym up (Absence and refusals, above), it sends one request more, at most 25, and with
  `page` at most 2. A walk that needs more than 24 pages is refused with core's
  `InvalidRequestError`, naming the count, the bound and `page`: after its first request
  where upstream's count shows it, as for `list_releases("wasde")` without `since`,
  `list_recent_releases` without `since`, or with `until` alone, and
  `list_publication_details` of every publication, and after its 24th where a walk from
  `since` reaches no page that ends it within them. Of an agency's publications, ESMIS's
  count is recorded for WAOB alone (`publication_find_by_agency/waob_page0.json`): the
  packaged table counts 2,008 for AMS, more than a walk reads, 2,007 of them listing AMS
  beside one of its programs, and 372 for NASS and 121 for ERS, and what
  `esmis_api_publication_findByAgency` counts for a parent acronym no recording shows. Each
  walk keeps once a row that two pages list, a publication told by its `id` and a release by
  its `id` and its `agency_acronym` (`tasks._release_row`), so it answers a release once for
  each agency that ESMIS prints it for, as a page does
  (https://github.com/xippios/sdk-usda-esmis/issues/110). It refuses a page whose
  `pager.items_per_page` is not 25 (https://github.com/xippios/sdk-usda-esmis/issues/27), and
  `list_recent_releases` names in `meta.notes` the rule that ended its walk. Of the rows that
  ESMIS's lookup of a release answers, one for each of its agencies, `get_release` returns the
  first and names the other agencies in `meta.notes` (`tasks._listed_for`; "The lookup of a
  release answers a row for each of its agencies";
  https://github.com/xippios/sdk-usda-esmis/issues/118), and `download_release_file` reads the
  same row and adds no note.
  `list_recent_releases` walks only from a `since` on or after
  `tasks.CATALOG_ORDER_SINCE`: an older `since` without `page` is refused with
  `InvalidRequestError` before any request, naming `list_releases` and `page` (decided in
  https://github.com/xippios/sdk-usda-esmis/pull/11). With `page` given, `since` and
  `until` only filter that page, whatever their dates. `list_releases` and
  `list_recent_releases` filter `since` and `until` on the printed date of
  `release_datetime`, never converted, by the package's own `tasks._between`, since core
  holds no filter that keeps its bounds' days, and their `meta.total` is upstream's count
  before that filter. Every refusal before the first request says `Nothing was sent.`, one
  after the release lookup says that the release was read and no file requested, and one of an
  acronym that ESMIS's own list lacks, once the call read that list, says that the list was
  read and nothing else sent (conventions §5). `meta.request` omits what the caller left `None`.
- **The cache.** The client keeps upstream's answers in core's response cache for its
  default 300 s, every path (sdk-core ADR-0061, decision 11), so a second call within that
  time sends nothing and its `meta.retrieved_at` is when the first answer was stored; a
  file that `download_release_file` streams is never kept. Most of ESMIS's own answers
  allow a cache an hour ("Answers carry ESMIS's own cache headers").
- **The caps.** Every tool keeps the default cap (200 rows or 64 KB); `MCP_CAPS` gives
  five tools a note of their own that names their parameters for seeing the rest
  (sdk-core ADR-0038, conventions §8): `list_publications` (next item), and the four the
  default can cut when called without `page`, `list_releases` (its note names `since`,
  `until` and `page`), `list_recent_releases` (the same), a broad `search_publications` and
  an agency's `list_publication_details` (each note names `page`), at the sizes the comment
  above `MCP_CAPS` measures. The notes
  carry the cap, so the task docstrings, which are the tool descriptions, never state it
  (sdk-core's handover, "Adopting core 0.3.0",
  https://github.com/xippios/sdk-core/blob/v0.4.1/docs/handover.md), and each description
  stays under 1,000 characters, stating the most requests a call spends (sdk-core
  ADR-0063, decision 9; ADR-0061, decision 8).
- **The packaged tables.** `reference/publication.json` (2523 publications, each the
  eight columns of `PublicationRow`, a projection of `Publication`) and
  `reference/agency.json` (9 agencies, every field) are `PackagedList` files, written by
  `scripts/refresh_reference.py` with `PackagedList.write`, never by hand; `fetched` is
  the UTC time of each table's first request. `list_publications` answers from them
  without a request, `meta` from `PackagedList.meta` (`retrieved_at` the table's
  `fetched`, `endpoint` `esmis_api_publication_findAll`, sdk-core ADR-0041), and refuses
  an `agency_acronym` the agency table lacks by core's `check` on `params.AGENCIES`, the
  agency table's acronyms and titles declared once, with `UnknownCode`, and a `status`,
  `frequency` or `resource_type` that its column never holds by core's `check` on
  `params.publication_column(column)`, the column's values declared once on first use, with
  `UnknownCode` naming every value the column holds
  (https://github.com/xippios/sdk-usda-esmis/issues/41); `list_agencies` and
  `list_publication_details` stay live. `get_agency` and `list_publication_details` await
  core's `look_up` on the same `params.AGENCIES`, which `tasks` hands `api.agency_find_all`
  (sdk-core ADR-0074). Every answer that holds a release or a publication names the agencies of
  the rows that it returns by `params.AGENCIES` in `meta.names`, through the models' `NamedBy`
  (sdk-core ADR-0067), so `get_release` names there the agency of its one row alone.
  `list_publications`, `list_publication_details` and `get_agency` name the acronym asked for
  too, also where no row matches, and `meta.names` names one that the call looked up by the
  title that ESMIS's own list holds for it (sdk-core ADR-0074, decision 4). As
  https://github.com/xippios/sdk-usda-esmis/pull/6 decided, its MCP tool keeps the default
  cap, 200 rows or 64 KB, and is never served the whole table at once; the cap is paged
  (sdk-core ADR-0061, decision 9), since a second run answers from the package and costs
  upstream nothing, so its note names the `offset` that reads the rest, beside its five
  filters. No enum is generated from the tables: the package holds no
  `enums.py`, the document's enums are hand-written in `models.py`, and
  `params.PACKAGED_LISTS` names the two tables, which `scripts/refresh_reference.py`
  declares in its one `LISTS` on core's frame, each a finished `PackagedList` with its
  note. The refresh budget: 102 keyless requests (the agencies, then
  `/publication/findAll` pages 0 to 100, up to upstream's count), each sent once, at 30 a
  minute, about four minutes, run once before each release and committed in a refresh PR
  of its own when a table changed, none when both are unchanged (conventions §12; decided
  in https://github.com/xippios/sdk-usda-esmis/pull/6); the script refuses to write a walk
  whose pages disagree. Core's nightly comparison holds the agency table against upstream
  (`LIVE_LISTS` of `tests/test_live.py`); the publication table, 101 requests a fetch,
  stands in `NO_LIVE_LIST`, held by the refresh before each release and by the count of
  `test_list_publications_live` within a page.
- **A catalog, never a parser** (sdk-core ADR-0020). This package lists publications,
  releases and their files, and downloads a file; it never parses one. Parser packages
  such as `xippios-usda-wasde` depend on its tasks and models, never on `api/` or
  `_client` (sdk-core ADR-0021). `download_release_file` is its one bulk task, named in
  `BULK_TASKS` (written by hand, as the template renders it from v0.3.0) and skipped by
  core's `tool_functions` and `router_from_tasks` (sdk-core ADR-0040): it streams one file
  with core's `download` to the path the caller names, `meta.endpoint` the file's name as
  upstream prints it (sdk-core ADR-0020, amendment 2026-11-18, point c); the file is never
  cached. `dest` is keyword-only and required, as sdk-faostat's
  `download_dataset(dataset_code, *, dest)` has it, so a call without it is Python's
  `TypeError`, and core's `check_dest` refuses a directory or a path in a missing
  directory before the release lookup. The file is chosen by `name` alone (the file of
  that name), `format` alone (the first of that format in upstream order) or both (the
  named file, which must be of that format); a call with neither is refused before the
  lookup, an unknown name is `InvalidRequestError` naming the release's files, and a name
  of another format one naming its format, each saying that the release was read and no
  file requested. A release with an original and a revised file of one format (95621,
  "A release lists one to seven files") is reached by `name` (decided in
  https://github.com/xippios/sdk-usda-esmis/pull/10). A release's files are
  `Release.release_files()`, `ReleaseFile.from_url` on each URL, in upstream order: the
  reading a dependent calls rather than copies (sdk-core ADR-0021); `get_release` answers
  their URLs, and no task lists them beside it. The download budget: one small file for
  the fixture, the WASDE `.txt` of October 2026 (about 120 KB,
  `download_release_file/wasde1026_txt.json`, recorded whole), and two for the nightly run,
  the current WASDE `.txt` and that of release 95560 of September 2018 under the hashed
  path ("`Release.files` paths take two shapes"), each written to a temporary directory.
- **Core.** The package depends on `xippios-core` 0.5.6 from PyPI (`core_version`
  0.5.6, `~=0.5.6`; template v0.5.1), which carries `get_answer` and its `Answer`, the
  one reader of JSON (sdk-core ADR-0037), the walk `fetch_pages` (ADR-0034), the response
  cache (ADR-0040; ADR-0061, decision 11), `check_dest` and the `BULK_TASKS` skip of
  ADR-0040, `check`, `look_up`, which core has since 0.5.6, and `NamedBy` (ADR-0045, ADR-0074,
  ADR-0067), ADR-0041's `published_at_naive`, and the package contract that `mcp.py` builds
  from `tasks.py`, `build()` and `ENV_VARS` (ADR-0063, decisions 7 and 8).
