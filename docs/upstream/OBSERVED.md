# What ESMIS does but never documents

Notes, written by hand, on what the live API and the ESMIS site do that no page of this
snapshot states (sdk-core's conventions §3). The OpenAPI document,
`openapi/esmis_public_api.yaml`, is the reference for names and parameters; where the
live API answers differently, the wire wins for types, and `models.py` and
`tests/fixtures/` follow it. `scripts/refresh_upstream.py` neither writes nor checks this
file, and `FETCHED.md` lists it in a row of its own.

Each note ends with its probe: the date, the operation or the page, and the sample. A
sample recorded as a fixture is named by its path under `tests/fixtures/`. A walk of
every publication is kept as the packaged table of its day, whose `note` describes the
walk: that of 2027-01-02 as the table that the package ships,
`src/xippios/usda/esmis/reference/publication.json`, and that of 2026-10-27, which the
later one replaced, by its URL at the commit that holds it,
https://github.com/xippios/sdk-usda-esmis/blob/0cacb99c92884834ff0195a2a6ab62950e502108/src/xippios/usda/esmis/reference/publication.json.
A page of the snapshot of 2026-10-27, which a later capture replaced, is named by its URL
at the commit that holds it. A run of the live tests that a note rests on is named by its
URL.

## Types and fields

### Every `id` is a string

Every `id` in an answer is a JSON string of digits, where the document types it as an
integer. The walk of every `/publication/findAll` page found 2522 publications with
distinct ids, each a string of digits.

Probe: 2026-10-27, `esmis_api_publication_findAll`, pages 0 to 100, one request a page;
samples `publication_find_all/page0.json` and the 2522 ids of the packaged table of that day.

### `agency`, `identifier` and `agency_acronym` are arrays

`Publication.agency`, `.identifier` and `.agency_acronym` are arrays of strings, where
the document types each as a string.

Probe: 2026-10-27, `esmis_api_publication_findAll`, pages 0 to 100; sample
`publication_find_all/page0.json`, whose first publication, 2425, lists two agencies,
two identifiers and two acronyms.

### `agency_acronym` comes from one operation alone

`agency_acronym` is absent on the publications that the four other publication
operations answer, which carry `publication_agency_export_1` instead.
`/publication/findAll` carried `agency_acronym` on all 2522 publications of the walk and
`publication_agency_export_1` on none.

Probe: 2026-10-27, `esmis_api_publication_findAll`, pages 0 to 100, and
`esmis_api_publication_findById`, `esmis_api_publication_findByIdentifier`,
`esmis_api_publication_findByAgency` and `esmis_api_publication_search`; samples
`publication_find_all/page0.json`, `publication_find_by_id/1659.json`,
`publication_find_by_identifier/wasde.json`, `publication_find_by_agency/waob_page0.json`
and `publication_search/wasde_page0.json`.

### `frequency` outside its enumeration

`Publication.frequency` printed `""` on one publication of the walk, 1172, a value the
document's enumeration does not list. `status`, `subscribable` and `resource_type` held
only the document's values: 2033 `Active` and 489 `Inactive`, 2068 `Yes` and 454 `No`, and
2404 `Report`, 78 `Statistical bulletin` and 40 `Dataset` of 2522 publications.

Probe: 2026-10-27, `esmis_api_publication_findAll`, pages 0 to 100; sample the row of
publication 1172 in the packaged table of that day.

### The list answers carry three more keys

The list answers have `filters`, `sorters` and `system` (`{"page_key": "page"}`) beside
`pager` and `results`.

Probe: 2026-10-27, the list operations; samples `publication_find_all/page0.json` and
`release_find_all/page0.json`.

### `upcoming_releases` print an Eastern offset

`Publication.upcoming_releases` is `[]` on most publications: the walk found items on
24 of 2522, 67 in all, each printed with an Eastern offset (`2026-10-28T15:00:00-0400`
and `2026-11-04T15:00:00-0500` for publication 1863), where `release_datetime` prints
`+0000`. The document lists no operation for the release calendar.

Probe: 2026-10-27, `esmis_api_publication_findAll`, pages 0 to 100, and
`esmis_api_publication_findById` for 1863; sample `publication_find_by_id/1863.json`.

## Answers and refusals

### `/publication/search` without a query

`/publication/search` without `query`, or with an empty one, answers 200 with
`"pager": []` and empty results, although the document makes `query` required.

Probe: 2026-10-27, `esmis_api_publication_search`; samples
`publication_search/no_query.json` and `publication_search/empty_query.json`.

### Absence answers differ per lookup

An unknown id answers HTTP 404 `{"message": ""}` at `/agency/findById`,
`/publication/findById`, `/release/findById` and `/release/findByPubId`. An unknown name
answers 200 with nothing: `/agency/findByAcronym` an empty array,
`/publication/findByAgency`, `/publication/findByIdentifier` and
`/release/findByIdentifier` empty results with every pager count 0.

Probe: 2026-10-27, the eight lookups named; samples `agency_find_by_id/unknown.json`,
`publication_find_by_id/unknown.json`, `release_find_by_id/unknown.json`,
`release_find_by_pub_id/unknown.json`, `agency_find_by_acronym/unknown.json`,
`publication_find_by_agency/unknown.json`, `publication_find_by_identifier/unknown.json`
and `release_find_by_identifier/unknown.json`.

### The gateway answers a network it does not admit with HTTP 403

A request from a network that the gateway in front of ESMIS refuses is answered with HTTP 403
and a page of HTML. The gateway sends the page and not ESMIS: its `server` header is
`Microsoft-Azure-Application-Gateway/v2`, where ESMIS's own recorded answers carry `Apache`. The
page is titled `Agricultural Research Service - HTTP 403 Error` and says "You don’t have
permission to access this site. This site is limited to authorized personnel only." Neither the
page nor a recorded header names a network or a key.

The refusal is read as one of the network and not of the request. A run of sdk-usda-wasde's
live tests from the region `canadaeast` sent 4 requests through this package's tasks, two to
`/release/findByIdentifier` for `wasde` and one each to `/release/findById` for 95621 and 95659.
Each got HTTP 403, and the opening of the page that the error's message quoted is that of the
recorded page. The same tests at the same commit were answered from `eastus` the night before
and from `centralus` the night after, with 12 requests each. This package's own were answered
from `eastus` an hour before the refused run and from `us-west-2` the night after, with 27 each.
No key is part of it: the OpenAPI document names no key and no security scheme, and none of
these requests carried one.

Which networks the gateway refuses is not known: the three regions answered are in the United
States and the refused one is in Canada, and neither the page nor a page of this snapshot says
more. Not known either is whether the gateway sends this page for another cause, and what it
answers at a file's address, which no recording shows.

Probe: 2026-12-28, `esmis_api_release_findById` for 95621, one request without a key from a
network that the gateway refuses; sample `release_find_by_id/refused_network.json`, beside
`release_find_by_id/95621.json`, the same request answered on 2026-10-28. The refused run is
https://github.com/xippios/sdk-usda-wasde/actions/runs/52044734816 of 2026-12-27, at 02:31 UTC,
whose log names the runner's region in its line `Region:`. The runs that were answered are
https://github.com/xippios/sdk-usda-wasde/actions/runs/51884153105 of 2026-12-26 (`eastus`),
https://github.com/xippios/sdk-usda-esmis/actions/runs/52038201483 of 2026-12-27 (`eastus`),
https://github.com/xippios/sdk-usda-esmis/actions/runs/52202574837 of 2026-12-28 (`us-west-2`)
and https://github.com/xippios/sdk-usda-wasde/actions/runs/52210041796 of 2026-12-28
(`centralus`).

### Answers carry ESMIS's own cache headers

Of the 23 answers of HTTP 200 recorded under `/api/v1/` on 2026-10-27 and 2026-10-28, 21
carry `cache-control: max-age=3600, public` and an `x-drupal-cache` header, whatever the
operation: `HIT` on 9,
which Drupal answered from its cache, and `MISS` on 12, which it rendered anew, as
publication 1659 is a `HIT` and publication 1863 a `MISS` of `/publication/findById`. The
other two, the searches without a query and with an empty one, carry `must-revalidate,
no-cache, private` and `x-drupal-cache: UNCACHEABLE (response policy)`. The four answers
to an unknown id, HTTP 404, carry `must-revalidate, no-cache, private` and
`x-drupal-cache: UNCACHEABLE (no cacheability)`. So a cache between may keep most answers
for an hour; how long ESMIS's answer lags a new release is not recorded.

Probe: 2026-10-27 and 2026-10-28, the 28 answers recorded under `/api/v1/` for every
wrapper; samples `publication_find_by_id/1659.json` (`HIT`),
`publication_find_by_id/1863.json` (`MISS`), `publication_search/no_query.json` and
`publication_search/empty_query.json`, and `release_find_by_id/unknown.json`.

### An identifier carrying `/` cannot be looked up

An identifier carrying `/` (`Market and Trade Economics Division/FDS`) cannot be looked
up: the web server answers `%2F` in a path with its own HTML 404, the same page on the
publication lookup and on the release lookup, and a raw slash is no route. A space is no
obstacle: `Market and Trade Economics Division`, which publication 627 lists beside `PEO`,
answers that publication on the one lookup and its twelve releases on the other. Of the 71
publications of the walk with an identifier that holds `/`, 70 have another without it
(`FDS` beside `Market and Trade Economics Division/FDS`), and publication 654 has none: its
one identifier is `Market Trade Economic Division/SSS-yearbook`. By its number 654 answers
as any other: the publication (`Sugar and Sweeteners Yearbook: Report`, `Inactive`), and its
three releases, 339342 of 2004-08-31, 339343 of 2003-07-21 and 339344 of 2002-06-28, a PDF
each.

Probe: 2026-10-27, `esmis_api_publication_findByIdentifier` for
`Market and Trade Economics Division/FDS`, quoted whole; sample
`publication_find_by_identifier/with_slash.json`, and the 71 rows of the packaged table of
that day with an identifier that holds `/`, publication 654's among them. On 2026-12-03, one
request each and without a key: `esmis_api_release_findByIdentifier`, page 0, for the same
identifier, quoted whole; both lookups for `Market and Trade Economics Division`; and, for 654,
`esmis_api_publication_findById` and `esmis_api_release_findByPubId`, page 0; samples
`release_find_by_identifier/with_slash.json`,
`publication_find_by_identifier/with_space.json`,
`release_find_by_identifier/with_space.json`, `publication_find_by_id/654.json` and
`release_find_by_pub_id/654_page0.json`.

### An identifier that two publications share answers both

`/publication/findByIdentifier` answers an identifier that two publications list with
both: `AMS_1045` answered publications 1443, which lists `AMS_1045` alone, and 2064, which
lists `MD_DA530` and `AMS_1045`, both titled `Dry Whey - Central U.S.`, with
`total_results` 2. `/release/findByIdentifier` answers the releases of both publications
in one list: for `AMS_1045` it counted 706 on 29 pages, and its page 0 held, latest first,
release 794730 of 2025-09-26, which carries `AMS_1045` alone, before releases 420677 to
420688 of 2025-08-18 back to 2025-06-02, which carry both identifiers. A release stood on
the list once for each agency acronym of its publication, `AMS` and `AMS-DA`, the two rows
alike but for `agency_acronym`, and the pager counts rows: the page's 25 rows held twelve
releases twice, 794730 to 420687, and the last, 420688, once, in its last row. The packaged
table of 2026-10-27 lists 94 identifiers that two publications share.

By its number each publication answers its own releases alone. `/release/findByPubId` counted
2 for 1443, the two rows of 794730, and 704 on 29 pages for 2064, whose page 0 held releases
of both identifiers alone: together the 706 of the shared list. Which of a release's two rows
comes first is not fixed: each answer by number held them the other way round than the shared
list.

Probe: 2026-11-26, `esmis_api_publication_findByIdentifier` and
`esmis_api_release_findByIdentifier`, page 0, for `AMS_1045`, one request each and
without a key, which kept no answer; on 2026-11-27 the same two requests once more, which
answered as on the day before; samples
`publication_find_by_identifier/AMS_1045_2026_11_27.json` and
`release_find_by_identifier/AMS_1045_2026_11_27_page0.json`, and the rows of
publications 1443 and 2064 in the packaged table of 2026-10-27, which list the identifier. On
2026-12-03, `esmis_api_release_findByPubId`, page 0, for 1443 and 2064, one request each and
without a key; samples `release_find_by_pub_id/1443_page0.json` and
`release_find_by_pub_id/2064_page0.json`.

### The lookup of a release answers a row for each of its agencies

`/release/findById` answered release 794730, a `Dry Whey - Central U.S.` of publication 1443,
with two rows and `total_results` 2, one row for each agency acronym of the publication. The
rows were alike but for `agency_acronym`, `AMS` in the first and `AMS-DA` in the second. Which
comes first is not fixed from one operation to another: the release list by publication 1443's
number held them the other way round ("An identifier that two publications share answers
both"). The WASDE releases 796099 and 95621, of one agency, were answered with one row each.

Probe: 2027-01-02, `esmis_api_release_findById` for 794730, one request without a key; sample
`release_find_by_id/794730.json`, beside `release_find_by_id/796099.json` of 2026-10-27 and
`release_find_by_id/95621.json` of 2026-10-28. On 2026-12-28 the same request, which kept no
answer, was answered with the same two rows
(https://github.com/xippios/sdk-usda-esmis/issues/118).

## Paging and order

### A page holds 25 items, and a page past the last is empty

`page` is 0-based and a page holds 25 items, as the document's defaults say. The
document does not say that the page size is fixed, and no parameter changes it, nor that
a page past the last answers empty results with `current_page` clamped to the last page.

Probe: 2026-10-27, `esmis_api_publication_findAll`, page 500 of 101; sample
`publication_find_all/page500.json`, which answers `current_page` 100.

### `/release/findAll` lists the highest id first

`/release/findAll` comes highest id first, the newest created, for the releases
catalogued since ESMIS's migration, whose first WASDE release is 791996 of 2025-09-12,
with `release_datetime` only mostly in that order: page 0 of 2026-10-27 runs
2026-10-26, 2026-10-09, 2026-10-23, and page 1 of 2026-10-28 runs 2026-10-09,
2026-09-28, 2026-10-07. 14 days, release 796123 against 796122, is the largest gap on
those two pages, which `list_recent_releases` takes as its walk's tolerance. Below the
migration the ids do not follow the dates: WASDE's 96165 to 96171 run May, April, March,
February, August, July and June 2025, and 95511 of 2022-08-12 and 95621 of 2013-08-12
sit above 95482 of 2025-01-10, so `list_recent_releases` refuses a walk from a `since`
before 2025-09-12.

The 24 pages that one walk reads, all of 2026-12-03, ran page by page as follows, by the
printed dates of their releases:

| Page | Newest | Oldest | Page | Newest | Oldest |
| --- | --- | --- | --- | --- | --- |
| 0 | 2026-12-02 | 2026-11-19 | 12 | 2026-04-22 | 2026-04-01 |
| 1 | 2026-11-18 | 2026-10-28 | 13 | 2026-04-01 | 2026-03-13 |
| 2 | 2026-10-27 | 2026-10-09 | 14 | 2026-03-13 | 2026-02-27 |
| 3 | 2026-10-09 | 2026-09-24 | 15 | 2026-02-27 | 2024-05-16 |
| 4 | 2026-09-23 | 2026-09-01 | 16 | 2026-02-11 | 2026-01-27 |
| 5 | 2026-09-01 | 2026-08-19 | 17 | 2026-01-27 | 2025-01-22 |
| 6 | 2026-08-18 | 2026-07-29 | 18 | 2026-01-07 | 2025-12-19 |
| 7 | 2026-07-28 | 2026-07-08 | 19 | 2025-12-19 | 2025-12-01 |
| 8 | 2026-07-07 | 2026-06-16 | 20 | 2025-11-28 | 2025-11-10 |
| 9 | 2026-06-22 | 2026-05-29 | 21 | 2025-09-30 | 2025-09-30 |
| 10 | 2026-05-28 | 2026-05-06 | 22 | 2025-09-30 | 2025-09-30 |
| 11 | 2026-05-06 | 2026-04-22 | 23 | 2025-09-30 | 2025-09-30 |

No page held a release dated after the newest of a page before it. The measure of the order,
by how many days a release of a later page is dated after the newest release of an earlier
one, is 0 days, which pages 21 to 23 reach, all of one day; of every other two pages, the
later one's newest is dated at least 14 days before the earlier one's. So a walk that ended
at the first page whose newest release is dated before `since` would have missed none of
these releases, and the tolerance of 14 days is a margin. The walk shows one day's list and
24 pages of it, nothing of a deeper page or of a later day, on which a release catalogued
more than the tolerance ahead of its date could still be missed.

Within the pages the order is looser. Three releases stood far above their date: the `test`
releases 795777 and 795773 of 2024-05-16 on page 15, among releases of February 2026, and
795730, a `weather_weekly` of 2025-01-22, on page 17, between one of 2026-01-13 and one of
2026-01-12: about 21 months and almost a year after their dates. They are those pages' oldest
dates, and a walk that ended by a page's oldest release would go no further than page 15. No
other release is dated more than the 14 days of 796123 against 796122 before one listed below
it.
The ids rose now and then, on ten of the 24 pages and each time between releases of one day
(796065 after 796063, both of 2026-09-18). A release stood once for each agency acronym of
its publication, as on a publication's list ("An identifier that two publications share
answers both"): 795611 for `AMS` and for `AMS-LPS`, and pages 21 to 23 held 75 rows of 38
releases.

Probe: 2026-10-27 and 2026-10-28, `esmis_api_release_findAll`, pages 0 and 1; samples
`release_find_all/page0.json` and `release_find_all/page1.json`. Below the migration,
`esmis_api_release_findByIdentifier` for `wasde`, pages 0 and 1, on 2026-10-27, and
`esmis_api_release_findById` for 95621 on 2026-10-28; samples
`release_find_by_identifier/wasde_page0.json`,
`release_find_by_identifier/wasde_page1.json` and `release_find_by_id/95621.json`. On
2026-12-03 between 09:30 and 09:32 UTC, `esmis_api_release_findAll`, pages 0 to 23 in one
walk, one request each and without a key; samples `release_find_all/2026_12_03_page0.json` to
`release_find_all/2026_12_03_page7.json`, `release_find_all/2026_12_03_page22.json` and
`release_find_all/2026_12_03_page23.json`, two of the three pages that reach the measure;
pages 8 to 21 not recorded.

### The catalog's count and the span of a page

Page 0 of `/release/findAll` counted 1,542,025 releases on 61,681 pages on 2026-10-27,
page 1 counted 1,542,028 on 61,682 a day later, and each of the first 24 pages 1,542,077 on
61,684 on 2026-12-03.

A page of 25 spanned two to three weeks of release dates down to November 2025: pages 0 to 20
of 2026-12-03 ran from 2026-12-02 back to 2025-11-10, 18 days a page, the three releases
catalogued long after their date aside. Pages 21 to 23 held releases of one day, 2025-09-30,
all of `AMS`. So the 24 pages of one walk of `list_recent_releases` reached every `since`
from 2025-10-15 on, thirteen months and a half back, which its description rounds down to
about a year, and ended before ESMIS's migration: a walk from a `since` of 2025-09-12 to
2025-10-14 would have needed a 25th page, which the bound refuses. Toward the migration the
ids lie denser: WASDE's new ids run 791996 (2025-09-12) to 795643 (2025-11-14), 3,647 ids in
two months, against 456 from there to 796099 (2026-10-09) in the eleven months after.

Probe: 2026-10-27 and 2026-10-28, `esmis_api_release_findAll`, pages 0 and 1, and
`esmis_api_release_findByIdentifier` for `wasde`, page 0; samples
`release_find_all/page0.json`, `release_find_all/page1.json` and
`release_find_by_identifier/wasde_page0.json`. On 2026-12-03, `esmis_api_release_findAll`,
pages 0 to 23, the walk of the note before this one; samples
`release_find_all/2026_12_03_page0.json` and `release_find_all/2026_12_03_page23.json`.

### `/release/findAll` lists test releases

`/release/findAll` lists, among the others, releases whose identifier is `test` and whose
title is `Test DDO`, under the agency `NASS`: page 0 of 2026-10-27 held three, 796113
(2026-10-21), 796105 (2026-10-14) and 796098 (2026-09-28), each with three files named
`test26` (`.pdf`, `.zip` and `.txt`), and page 1 of 2026-10-28 held 796098 again, the
catalog three releases longer. `list_recent_releases` returns the test releases as
ESMIS lists them. The first 24 pages of 2026-12-03 held eleven: the three above, five more of
November 2026 on pages 0 and 1 (796165, 796162, 796161, 796159 and 796137), and 795777,
795773 and 795769 on pages 15 and 16, of which 795777 and 795773 list no file.

The packaged table of 2026-10-27 lists no publication with the identifier `test`. That of
2027-01-02 lists one, in its first row: 796215, titled `TEST OASB`, under the agency `NASS`,
with the frequency `Other` and the status `Active`. Whether the test releases are its
releases was not asked.

Probe: 2026-10-27 and 2026-10-28, `esmis_api_release_findAll`, pages 0 and 1; samples
`release_find_all/page0.json` and `release_find_all/page1.json`, and the 2522 rows of the
packaged table of 2026-10-27. On 2026-12-03, `esmis_api_release_findAll`, pages 0 to 23;
samples `release_find_all/2026_12_03_page0.json` to
`release_find_all/2026_12_03_page3.json`, which hold eight of the eleven. On 2027-01-02,
`esmis_api_publication_findAll`, pages 0 to 100, one request a page and without a key; sample
the row of publication 796215 in the packaged table of that day.

### A publication's releases come newest first page by page

A publication's releases (`/release/findByIdentifier`) come latest `release_datetime`
first page by page, whatever their ids, and not release by release. WASDE's list held 704
releases on 29 pages on 2026-11-27, each id once, 25 a page and 4 on the last. Pages 0 to 2
and 5 to 28 ran in date order, and pages 3 and 4 did not: 21 older releases stood there,
missing from pages 10 to 12 and 16, where their dates would put them. Page 3 lists release
95866 of 1995-01-31 between those of 2019-08-12 and 2019-07-11 and ends with 95733 of
2004-11-12 and 95735 of 2004-09-10; page 4 opens with eighteen releases of 2002-03-08 to
2006-05-12 before those of 2018-11-08 back to 2018-05-10, among which 95559 of 2018-10-11
comes before 95558 of 2018-11-08.

What held on all 29 pages is that each page's newest release is dated before the newest
of the page before it. So page 0 opens with the latest release, and past the first page
whose newest release is dated before a date, no page holds a release from that date on. A
walk that ends at that page, as `list_releases` from `since` does, reached every release
from `since` on for every date the list holds, checked offline against all 29 pages: it
requests 6 pages for a `since` of 2018-06-01, 8 for 2015-10-01, 10 for 2010-07-01, 18 for
1995-02-01 and 24 for 1982-02-12, and needs a 25th, past its bound, for any `since` before
1982-02-12. A walk that ends at the first page whose oldest release is dated before `since`
ends at page 3 for any `since` from 1995-02-01 to 2020-08-12, and so missed releases from a
`since` of 1995-02-01 to 2018-11-08. A release filed on a later page with a date after the
newest of an earlier page would break the order; the probe saw none, and it read WASDE's
list alone. On 2026-10-27 the list counted 703 releases on 29 pages, and its pages 0 and 1
ran in date order.

Probe: 2026-11-27, `esmis_api_release_findByIdentifier` for `wasde`, pages 0 to 28 between
06:17 and 06:19 UTC and pages 3 and 4 once before them at 05:56 UTC, 31 requests without a
key, which kept no answer whole; pages 0 to 7, the pages a walk from 2015-10-01 reads,
recorded at 14:07 UTC that day, one request each, each body as the probe had read it;
samples `release_find_by_identifier/wasde_2026_11_27_page0.json` to
`release_find_by_identifier/wasde_2026_11_27_page7.json`, pages 8 to 28 not recorded. On
2026-10-27, pages 0 and 1; samples `release_find_by_identifier/wasde_page0.json` and
`release_find_by_identifier/wasde_page1.json`.

### Publication lists follow no id order

`/publication/findAll` page 0 lists ids 2425, 1801, 1861, 1922, and
`/publication/search?query=wasde` 1762, 1831, 1154.

Probe: 2026-10-27, `esmis_api_publication_findAll`, page 0, and
`esmis_api_publication_search` for `wasde`; samples `publication_find_all/page0.json`
and `publication_search/wasde_page0.json`.

## Release times and files

### `release_datetime` prints a zone with no colon

`release_datetime` is `YYYY-MM-DDTHH:MM:SS+0000`, a zone with no colon.

Probe: 2026-10-27, `esmis_api_release_findById` for 796099; sample
`release_find_by_id/796099.json`, `2026-10-09T12:00:00+0000`.

### The zone label of release times

The API prints `release_datetime` with `+0000` and the release page its `datetime` with
`Z` (`2026-10-09T12:00:00+0000` and `datetime="2026-10-09T12:00:00Z"` for the October
2026 WASDE), while the release calendar, whose settings say
`timeZone: "America/New_York"`, puts the WASDE releases that
`/release/findByIdentifier/wasde` (page 0) prints as `2025-09-12T12:00:00+0000` and
`2025-12-09T12:00:00+0000` at `2025-09-12T12:00:00-04:00` and
`2025-12-09T12:00:00-05:00`, and the October release's own file answers
`HEAD /sites/default/release-files/796099/wasde1026.txt` with
`Last-Modified: Fri, 09 Oct 2026 16:01:00 GMT`, 12:01 Eastern. The `+0000` and `Z` label
is contradicted by upstream's own calendar and file timestamps, which fit a noon Eastern
wall-clock time. The tasks keep `release_datetime` as printed, and those about one
release put its wall-clock time, the `+0000` dropped, into `meta.published_at` with
`published_at_naive` set (sdk-core ADR-0041, decision 2; `CLAUDE.md`, Release times).

Probe: 2026-10-27, the release page of the October 2026 WASDE,
https://github.com/xippios/sdk-usda-esmis/blob/046ed468f76e53403e01462dd65dea17b72f348d/docs/upstream/pages/release-wasde.md;
the release calendar's settings and events, from its full page, excerpted at
https://github.com/xippios/sdk-usda-esmis/blob/046ed468f76e53403e01462dd65dea17b72f348d/docs/upstream/pages/release-calendar.md;
`esmis_api_release_findByIdentifier` for `wasde`, page 0, sample
`release_find_by_identifier/wasde_page0.json`; and a `HEAD` of the file, whose
`Last-Modified` the recorded download `download_release_file/wasde1026_txt.json`
answers too.

### `Release.files` paths take two shapes

Every file of a recorded release is an absolute URL on `https://esmis.nal.usda.gov`.
Recent releases use `/sites/default/release-files/{release id}/{name}.{ext}`
(`/sites/default/release-files/796099/wasde1026.txt`), older ones the hashed
three-segment path the document's example shows
(`/sites/default/release-files/8336h188j/2514qk05k/j0991c960/prog3925.pdf`). An id says
nothing of it: 795641, catalogued after the migration and dated 2025-09-30, has the hashed
path, as every release on pages 21 to 23 of `/release/findAll` on 2026-12-03, where those of
pages 0 to 20 have the other.

Probe: 2026-10-27 and 2026-10-28, `esmis_api_release_findById` for 796099 and 95621;
samples `release_find_by_id/796099.json` and `release_find_by_id/95621.json`, and the
files of the 97 releases recorded under `tests/fixtures/` on those days. On 2026-11-27,
the files of the 200 releases on WASDE's pages 0 to 7, which take the same two shapes;
samples `release_find_by_identifier/wasde_2026_11_27_page0.json` to
`release_find_by_identifier/wasde_2026_11_27_page7.json`. On 2026-12-03, the 1,496 files of
the 563 releases on pages 0 to 23 of `esmis_api_release_findAll`; samples
`release_find_all/2026_12_03_page0.json` and `release_find_all/2026_12_03_page23.json`.

### A release lists one to seven files

The 97 releases recorded on 2026-10-27 and 2026-10-28 hold one to six files each: 50 four,
WASDE's PDF, TXT, XLS and XML; 42 three, a PDF, a TXT and a ZIP; the four of
`weather_weekly` one PDF; and release 95621, the WASDE of 2013-08-12, six, an original and
a revised file of each of three formats (`ORIGwasde-08-12-2013.xml` before
`wasde-08-12-2013.xml`). WASDE's pages 0 to 7 of 2026-11-27 hold one release of seven,
95622 of 2013-07-11, which lists an `ORIG`, an `R1` and a plain file of the PDF and the
XLS beside one XML, in this order: `R1wasde-07-11-2013.pdf`, `wasde-07-11-2013.xml`,
`ORIGwasde-07-11-2013.xls`, `wasde-07-11-2013.pdf`, `R1wasde-07-11-2013.xls`,
`ORIGwasde-07-11-2013.pdf` and `wasde-07-11-2013.xls`. So the first file of a format can
be a revision, as 95622's PDF is, or the original, as its XLS and 95621's XML are. They
hold three older releases with other files too: 95715 a
`wasde-05-12-2006_Revisions.doc` beside a TXT and a PDF, 95616 one file,
`wasde-01-23-2014.asc`, and 95866 a `readme.txt` with `95501.zip`. No answer states a
file's size.

Two test releases list no file, 795777 and 795773 (`Test DDO`), of the 563 releases on the
first 24 pages of `/release/findAll` on 2026-12-03; 448 of the others list three, 100 one and
13 four.

Probe: 2026-10-27 and 2026-10-28, `esmis_api_release_findAll`, pages 0 and 1,
`esmis_api_release_findByIdentifier` for `wasde`, pages 0 and 1, and
`esmis_api_release_findById` for 95621; samples `release_find_all/page0.json`,
`release_find_all/page1.json`, `release_find_by_identifier/wasde_page0.json`,
`release_find_by_identifier/wasde_page1.json` and `release_find_by_id/95621.json`. On
2026-11-27, `esmis_api_release_findByIdentifier` for `wasde`, pages 0 to 7; samples
`release_find_by_identifier/wasde_2026_11_27_page3.json` (95866),
`release_find_by_identifier/wasde_2026_11_27_page4.json` (95715) and
`release_find_by_identifier/wasde_2026_11_27_page7.json` (95622 and 95616). On 2026-12-03,
`esmis_api_release_findAll`, pages 0 to 23, of which page 15, with the two of no file, is not
recorded.

## The release calendar

### The calendar draws on another field than the API

The release calendar page held 3776 events, drawn from a `publication_upcoming_releases`
field (each event's `startField`), while the API's `Publication.upcoming_releases` lists
67 upcoming releases on 24 publications. Every calendar event is classed
`fc-event-past`, future ones included, and WASDE's events stop at 2025-12-09.

Probe: 2026-10-27, the full page https://esmis.nal.usda.gov/release-calendar, 1,290,689
bytes, excerpted at
https://github.com/xippios/sdk-usda-esmis/blob/046ed468f76e53403e01462dd65dea17b72f348d/docs/upstream/pages/release-calendar.md,
whose row in that commit's `FETCHED.md` holds the full page's sha256; the 67 releases
from `esmis_api_publication_findAll`, pages 0 to 100.
