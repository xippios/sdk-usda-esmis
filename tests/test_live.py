"""Live smoke tests, one per task, skipped unless XIPPIOS_LIVE_TESTS=1 (conventions §10).

``/add-endpoint`` adds them.

Each task has a live smoke test, keyless, paced by the client at 30 requests a minute:
``list_agencies``, ``get_agency`` (WAOB by its acronym and by its number),
``list_publications``, ``list_publication_details`` (WAOB's publications, one short page,
and page 0 of every publication, from the cache), ``search_publications`` (one short page),
``get_publication``, ``list_releases`` (page 0), ``list_recent_releases`` (page 0, whose last
release has the lower id), ``get_release`` (with its files' links) and
``download_release_file``; one more test checks that page 0 of a publication's releases runs
newest first, so its first row is the latest release. Each checks the shape of what ESMIS
answers today, never a value that changes with the next release.
``list_publications`` sends nothing: its test compares the packaged table's size with
upstream's count today, read from page 0 of ``esmis_api_publication_findAll``. The download
fetches the current WASDE ``.txt``, named by ``name=`` from the latest release, row 0 of
``list_releases``'s page 0, into a temporary directory, and checks the file's size and content
type, never what it says (sdk-core ADR-0020).

Beyond page 0 and a good answer (https://github.com/xippios/sdk-usda-esmis/issues/31): each
release list is walked from a ``since`` on its page 1, so that the walk keeps a release of a
second page and ends by its own rule; an unknown release id, an unknown identifier and one
carrying ``/`` are refused as the tasks say, and one with a space is found; and one older
WASDE ``.txt`` is downloaded from its hashed path. The order by which a walk of WASDE's
releases ends is checked over its pages 0 to 4
(https://github.com/xippios/sdk-usda-esmis/issues/78), and the order past them, and that of
the catalog past its first pages, is held offline on the recorded pages. Publication
654, whose one identifier holds a ``/``, and its releases are read by its number
(https://github.com/xippios/sdk-usda-esmis/issues/22), and so is publication 1443, one of the
two that share the identifier ``AMS_1045``, whose lookup by number no recording holds
(https://github.com/xippios/sdk-usda-esmis/issues/103).

The tests send 27 or 28 requests, counted from the calls, a path read twice once: one each
for the agencies, the publications' count, which ``list_publication_details``'s page 0 reads
again from the cache, WAOB's publications, the search, the publication, WASDE's page 0, the
catalog's page 0 and the October 2026 WASDE, two for the latest WASDE's file, two for
WASDE's pages 1 and 2, two for its pages 3 and 4, two or three for the catalog's pages from 1
on, as many as the releases of two weeks before page 1's newest fill, three for the refusals,
one for the identifier with a space, two for the older file, two for WAOB by each key, two
for publication 654 and its releases and one for publication 1443: at most 112 attempts with
the client's four each. No test looks an acronym up in ESMIS's own list (sdk-core ADR-0074),
since the packaged agency table holds ``WAOB``.

The two packaged tables are held against upstream so: the agency table by core's nightly
comparison, which fetches it through ``api.agency_find_all`` and compares it by acronym
(``LIVE_LISTS``, sdk-core ADR-0055), and the publication table, 101 pages of
``esmis_api_publication_findAll``, by the reference refresh before each release, which walks
it whole, and by the count of ``test_list_publications_live`` (``NO_LIVE_LIST``). Core's
testing plugin prints the requests that the tests sent in one line, ``requests sent by the
live run: <n>``: in the log of ``live.yml``, that line is the tests' part of the count a release
cites (``/release-prep``), which adds the request that the job ``live`` sends before them. Core's
response cache answers a second read of a path within its lifetime, so the tests send fewer
requests than their calls.
"""

import re
from datetime import date
from itertools import pairwise
from pathlib import Path

import pytest
from xippios.core import InvalidRequestError, NotFoundError
from xippios.core.testing.live import *  # noqa: F403

from xippios.usda.esmis import api, tasks
from xippios.usda.esmis._client import BASE_URL
from xippios.usda.esmis.models import Pager, Release
from xippios.usda.esmis.params import AGENCIES

pytestmark = [pytest.mark.live, pytest.mark.anyio]

LIVE_LISTS = {  # each packaged list compared, by its file reference/<name>.json
    "agency": (AGENCIES, api.agency_find_all),
}
NO_LIVE_LIST = {  # each packaged list not compared, with the reason
    "publication": (
        "A fetch walks every page of esmis_api_publication_findAll, 101 requests a night; the "
        "reference refresh before each release walks it whole, and "
        "test_list_publications_live compares its count."
    ),
}

WASDE = "wasde"
OCTOBER_2026_WASDE = 796099
"""A WASDE release the catalog keeps, its id stable; its files are checked by shape and for a
``.txt`` (``test_get_release_live``)."""

SEPTEMBER_2018_WASDE = 95560
"""A WASDE release from before ESMIS's migration, whose files lie under the hashed
three-segment path (``docs/upstream/OBSERVED.md``, "``Release.files`` paths take two
shapes")."""
SPACED = "Market and Trade Economics Division"
"""An identifier with a space, beside ``PEO`` of the same publication."""
SLASHED = f"{SPACED}/FDS"
"""An identifier carrying ``/``, beside ``FDS`` of the same publication."""
BY_NUMBER_ALONE = 654
"""The publication whose one identifier holds a ``/``, so that its number alone opens it."""
SHARED = ("AMS_1045", 1443)
"""An identifier of two publications, 1443 and 2064, which ``get_publication`` refuses, and the
first of them, which its number opens alone."""
WAOB = ("WAOB", 3)
"""The agency of WASDE, by its acronym and by its number."""


def printed_date(release: Release) -> date:
    return release.release_datetime.date()


async def test_list_agencies_live() -> None:
    result = await tasks.list_agencies_async()
    assert result.data
    assert all(agency.acronym and agency.id.isdigit() for agency in result.data)
    assert result.meta.endpoint == "esmis_api_agency_findAll"
    assert result.meta.total is None


async def test_get_agency_live() -> None:
    acronym, number = WAOB
    by_acronym = await tasks.get_agency_async(acronym)
    by_number = await tasks.get_agency_async(agency_id=number)
    assert by_acronym.data == by_number.data
    assert (by_number.data.acronym, by_number.data.id) == (acronym, str(number))
    assert by_acronym.meta.endpoint == "esmis_api_agency_findByAcronym"
    assert by_number.meta.endpoint == "esmis_api_agency_findById"


PUBLICATION_TOLERANCE = 25
"""How far upstream's count of publications may drift from the packaged table's: a page.

The table is a snapshot: the refresh runs once before each release, and a PR of its own
follows only when a table changed, none when neither table changed. ESMIS lists retired
publications as ``Inactive`` (489 of the packaged table's 2523), so the count moves mostly by
the series it adds; a few new series between releases should not fail the nightly run,
while a page of them means agents miss enough that the refresh is due now."""


async def test_list_publications_live() -> None:
    """The packaged table's size against upstream's ``total_results`` today, within a page."""
    packaged = await tasks.list_publications_async()
    answer = await api.publication_find_all(0)
    assert isinstance(answer.payload.pager, Pager)
    total = answer.payload.pager.total_results
    assert abs(total - len(packaged.data)) <= PUBLICATION_TOLERANCE
    assert packaged.meta.endpoint == "esmis_api_publication_findAll"


async def test_list_publication_details_live() -> None:
    """An agency's publications whole, and page 0 of every publication, each with every field.

    WAOB's list fills one short page, which ends the walk; page 0 of every publication comes
    from the cache, read by ``test_list_publications_live`` before.
    """
    acronym, _ = WAOB
    agency = await tasks.list_publication_details_async(agency_acronym=acronym)
    assert agency.data
    assert agency.meta.total == len(agency.data)
    assert all(acronym in (p.publication_agency_export_1 or ()) for p in agency.data)
    assert agency.meta.endpoint == "esmis_api_publication_findByAgency"
    every = await tasks.list_publication_details_async(page=0)
    assert len(every.data) == tasks.PAGE_SIZE
    assert all(publication.agency_acronym for publication in every.data)
    assert every.meta.endpoint == "esmis_api_publication_findAll"


async def test_search_publications_live() -> None:
    result = await tasks.search_publications_async(WASDE)
    assert any(WASDE in publication.identifier for publication in result.data)
    assert result.meta.total is not None
    assert result.meta.total >= len(result.data)


async def test_get_publication_live() -> None:
    result = await tasks.get_publication_async(WASDE)
    assert WASDE in result.data.identifier
    assert result.meta.request == {"publication_identifier": WASDE}


async def test_list_releases_live() -> None:
    result = await tasks.list_releases_async(WASDE, page=0)
    assert 0 < len(result.data) <= tasks.PAGE_SIZE
    assert all(WASDE in release.identifier for release in result.data)
    assert result.meta.total is not None
    assert result.meta.total >= len(result.data)


async def test_page_zero_of_a_publication_is_newest_first() -> None:
    """The order of page 0, observed only: its row 0 is the latest release.

    Page 0 of a publication's releases runs latest ``release_datetime`` first; the
    order is not documented, so it is checked here, never a date or an id. The order across
    pages, which a walk from ``since`` relies on, is held offline
    (``test_no_recorded_page_lists_a_release_after_the_newest_of_a_page_before_it``).
    """
    answer = await api.release_find_by_identifier(WASDE, 0)
    times = [release.release_datetime for release in answer.payload.results]
    assert len(times) > 1
    assert times == sorted(times, reverse=True)


async def test_a_walk_of_a_publication_crosses_a_page_and_ends_by_since() -> None:
    """WASDE from the date of page 1's newest release: page 0 whole, then page 1's part.

    Both pages come from the cache, so the walk itself asks for the page that ends it, the
    first whose newest release is dated before ``since``. It returns only where a page does
    end it: WASDE's list fills more pages than one walk reads.
    """
    first = await tasks.list_releases_async(WASDE, page=0)
    second = await tasks.list_releases_async(WASDE, page=1)
    since = max(printed_date(release) for release in second.data)
    kept = [r.id for r in [*first.data, *second.data] if printed_date(r) >= since]
    assert len(kept) > len(first.data), "a release of page 1 is from since on"
    result = await tasks.list_releases_async(WASDE, since=since)
    ids = [release.id for release in result.data]
    assert ids[: len(kept)] == kept
    assert len(ids) == len(set(ids))
    assert all(printed_date(release) >= since for release in result.data)
    assert result.meta.total is not None
    assert result.meta.total > tasks.WALK_PAGES * tasks.PAGE_SIZE


async def test_no_page_of_a_publication_lists_a_release_after_the_newest_of_one_before() -> None:
    """The order by which a walk of ``list_releases`` from ``since`` ends, on WASDE's pages 0 to 4.

    No page's newest release is dated after the newest of a page before it, so past the page
    that ends a walk no page holds a release from ``since`` on (``docs/upstream/OBSERVED.md``,
    "A publication's releases come newest first page by page"). Pages 0 to 2 come from the
    cache, read by the walk before, and pages 3 and 4, which held older releases out of place
    when they were recorded, are this test's two requests
    (https://github.com/xippios/sdk-usda-esmis/issues/78).
    """
    pages = [await tasks.list_releases_async(WASDE, page=page) for page in range(5)]
    newest = [max(printed_date(release) for release in page.data) for page in pages]
    assert all(later <= earlier for earlier, later in pairwise(newest))


async def test_list_recent_releases_live() -> None:
    """Page 0 of every release: a full page, the latest catalogued first.

    The ids fall over a page, and not from row to row, as releases of one day stand now and
    then out of the order of their ids (``docs/upstream/OBSERVED.md``, "``/release/findAll``
    lists the highest id first"), so the first and the last are compared alone.
    """
    result = await tasks.list_recent_releases_async(page=0)
    assert len(result.data) == tasks.PAGE_SIZE
    ids = [int(release.id) for release in result.data]
    assert ids[0] > ids[-1]
    assert result.meta.endpoint == "esmis_api_release_findAll"
    assert result.meta.total is not None
    assert result.meta.total >= len(result.data)


async def test_a_walk_of_the_catalog_crosses_a_page_and_ends_by_its_rule() -> None:
    """Every publication from the date of page 1's newest release, to the page that ends it.

    The walk goes past page 1, whose newest release is dated ``since``, and its note names
    the page that ended it, the first whose newest is dated more than the tolerance before.
    The walk relies on the order of the pages, checked here on the first two: page 1 lists no
    release dated further after page 0's newest than the tolerance. A release that ESMIS prints
    for two agencies is two rows in the walk, as on its page, so the rows are compared by id and
    agency (https://github.com/xippios/sdk-usda-esmis/issues/93).
    """
    first = await tasks.list_recent_releases_async(page=0)
    second = await tasks.list_recent_releases_async(page=1)
    since = max(printed_date(release) for release in second.data)
    assert since - max(printed_date(release) for release in first.data) <= tasks.ORDER_TOLERANCE
    listed = [release for release in [*first.data, *second.data] if printed_date(release) >= since]
    result = await tasks.list_recent_releases_async(since=since)
    rows = [(release.id, release.agency_acronym) for release in result.data]
    assert {(release.id, release.agency_acronym) for release in listed} <= set(rows)
    assert len(rows) == len(set(rows))
    assert all(printed_date(release) >= since for release in result.data)
    ended = [re.match(r"The walk ended at page (\d+), ", note) for note in result.meta.notes]
    assert [int(match[1]) > 1 for match in ended if match] == [True]


async def test_an_unknown_release_id_is_not_found_live() -> None:
    with pytest.raises(NotFoundError, match="ESMIS has no record at GET"):
        await tasks.get_release_async(999999999)


async def test_an_unknown_identifier_is_not_found_live() -> None:
    with pytest.raises(NotFoundError, match="ESMIS has no publication with the identifier"):
        await tasks.get_publication_async("xippios-no-such-identifier")


async def test_an_identifier_carrying_a_slash_is_refused_live() -> None:
    with pytest.raises(InvalidRequestError, match="does not accept an encoded slash"):
        await tasks.get_publication_async(SLASHED)


async def test_an_identifier_with_a_space_is_found_live() -> None:
    result = await tasks.get_publication_async(SPACED)
    assert SPACED in result.data.identifier


async def test_a_publication_and_its_releases_by_its_number_live() -> None:
    """The publication that no lookup by identifier reaches, and what it released."""
    publication = await tasks.get_publication_async(publication_id=BY_NUMBER_ALONE)
    assert publication.data.id == str(BY_NUMBER_ALONE)
    assert publication.meta.endpoint == "esmis_api_publication_findById"
    releases = await tasks.list_releases_async(publication_id=BY_NUMBER_ALONE)
    assert releases.data
    assert all(set(r.identifier) & set(publication.data.identifier) for r in releases.data)
    assert releases.meta.endpoint == "esmis_api_release_findByPubId"


async def test_a_publication_of_a_shared_identifier_by_its_number_live() -> None:
    """One of the two publications of ``AMS_1045``, which its number opens alone."""
    identifier, number = SHARED
    result = await tasks.get_publication_async(publication_id=number)
    assert result.data.id == str(number)
    assert identifier in result.data.identifier
    assert result.meta.endpoint == "esmis_api_publication_findById"
    assert result.meta.request == {"publication_id": number}


async def test_get_release_live() -> None:
    result = await tasks.get_release_async(OCTOBER_2026_WASDE)
    assert result.data.id == str(OCTOBER_2026_WASDE)
    assert result.data.files
    assert result.meta.vintage == str(OCTOBER_2026_WASDE)
    assert result.meta.published_at == result.data.release_datetime.replace(tzinfo=None)
    assert result.meta.published_at_naive
    files = result.data.release_files()
    for file in files:
        assert file.url.startswith(f"{BASE_URL}/")
        assert file.name.endswith(f".{file.format}")
    assert "txt" in {file.format for file in files}


async def test_download_release_file_live(tmp_path: Path) -> None:
    """The current WASDE ``.txt``, into a temporary directory.

    The latest release is row 0 of ``list_releases``'s page 0; the file is chosen by
    ``name`` and ``format`` from its own file list, which ``Release.release_files()`` reads
    without a request.
    """
    page = await tasks.list_releases_async(WASDE, page=0)
    latest = page.data[0]
    files = latest.release_files()
    txt = next((file for file in files if file.format == "txt"), None)
    formats = sorted({file.format for file in files})
    assert txt is not None, f"the latest WASDE release has no txt file; its formats: {formats}"
    dest = tmp_path / "wasde.txt"
    result = await tasks.download_release_file_async(
        latest.id, dest=dest, format="txt", name=txt.name
    )
    assert result.data.path == dest
    assert result.data.bytes == dest.stat().st_size > 0
    assert (result.data.content_type or "").startswith("text/plain")
    assert result.meta.endpoint == txt.name
    assert result.meta.request["url"] == txt.url
    assert result.meta.request["name"] == txt.name
    assert result.meta.vintage == latest.id
    assert [path.name for path in tmp_path.iterdir()] == ["wasde.txt"]


async def test_a_download_under_the_hashed_path_live(tmp_path: Path) -> None:
    """An older release's ``.txt``, whose URL is the hashed path, comes as a text file.

    Its type is taken to be the one recorded for a recent ``.txt``, ``text/plain``
    (``download_release_file/wasde1026_txt.json``); an HTML page in the file's place, at
    HTTP 200 too, fails the test.
    """
    dest = tmp_path / "wasde.txt"
    result = await tasks.download_release_file_async(SEPTEMBER_2018_WASDE, dest=dest, format="txt")
    hashed = rf"{re.escape(BASE_URL)}/sites/default/release-files/\w+/\w+/\w+/[^/]+\.txt"
    assert re.fullmatch(hashed, str(result.meta.request["url"]))
    assert result.data.bytes == dest.stat().st_size > 0
    assert (result.data.content_type or "").startswith("text/plain")
    assert result.meta.vintage == str(SEPTEMBER_2018_WASDE)
