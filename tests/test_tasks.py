"""Replay tests on recorded fixtures, at least one per task (conventions §10).

``/add-endpoint`` and ``/record-fixture`` add them.

Every task is replayed against the answers recorded for the wrappers on 2026-10-27, and
every tool but the bulk task is called end to end through the MCP server. Each answer a
test builds, or changes in memory, says where it comes from and names its kind where it is
built (conventions §10).
``list_publications`` answers from the packaged tables in ``reference/`` and sends
nothing: its tests mount no fixture and check that no request left; ``list_publication_details``
replays the pages of publications recorded for the wrappers that day
(``publication_find_all/page0.json`` and ``page500.json``, and
``publication_find_by_agency/waob_page0.json``). Four answers
were recorded for the tasks: WASDE's release page 1 (``release_find_by_identifier/
wasde_page1.json``), whose ids from before ESMIS's migration do not follow the dates,
the October 2026 WASDE ``.txt`` (``download_release_file/wasde1026_txt.json``), the
exchange the download replays, and, on 2026-10-28, the WASDE of 2013-08-12
(``release_find_by_id/95621.json``), whose original and revised files of one format the
download's choice by ``format`` and ``name`` is tested on, without a download, and page 1
of every release (``release_find_all/page1.json``), which the walk of
``list_recent_releases`` crosses into. WASDE's release pages 0 to 7 recorded on 2026-11-27
(``release_find_by_identifier/wasde_2026_11_27_page0.json`` to ``_page7.json``) are the
pages the walks of ``list_releases`` from ``since`` cross, the two that hold older releases
out of place among them, and the two answers recorded that day for ``AMS_1045``, an
identifier that two publications share
(``publication_find_by_identifier/AMS_1045_2026_11_27.json`` and
``release_find_by_identifier/AMS_1045_2026_11_27_page0.json``), are what ``get_publication``
refuses and what ``list_releases`` answers for it. Pages 0 to 7, 22 and 23 of every release,
recorded on 2026-12-03 in one walk (``release_find_all/2026_12_03_page0.json`` and on), hold
the order by which the walk of ``list_recent_releases`` ends. The last two of them print
their releases for two agencies, and ``serve_as_the_whole_catalog`` serves their rows as a
catalog of its own. The answers recorded that day for an identifier with a ``/`` and for one
with a space (``with_slash.json`` and ``with_space.json``) are the refusal and the two
lookups. The answers recorded by a publication's number, 1659 on 2026-10-27 and 654, 1443 and
2064 on 2026-12-03 (``publication_find_by_id`` and ``release_find_by_pub_id``), are what
``get_publication`` and ``list_releases`` answer for a ``publication_id``. The lookup of
release 794730, recorded on 2027-01-02 (``release_find_by_id/794730.json``), prints the
release for two agencies, of which ``get_release`` answers the first and names the other. No
recording holds an agency that ESMIS added after the package was built, so the tests of the
look-up read ``newer_agency``, the recorded list of agencies with a tenth added in memory, and
give recorded publications its acronym, as each says. The download is checked by path, size and
content type, never by what the file says (sdk-core ADR-0020).
"""

import importlib
import inspect
import json
import re
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from importlib import resources
from itertools import combinations, pairwise
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
import respx
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from mcp.client import Client
from mcp.server.mcpserver.utilities.func_metadata import func_metadata
from pydantic import TypeAdapter
from xippios.core import (
    Downloaded,
    InvalidRequestError,
    MemoryCache,
    NotFoundError,
    PackagedList,
    Result,
    ResultCap,
    UnknownCode,
    UpstreamModel,
    check_dest,
    fetch_pages,
)
from xippios.core.mcp import cap_result, tool_name
from xippios.core.testing import (
    ReplayFixture,
    assert_projection,
    assert_time_between,
    load_fixture,
    mcp_call,
    mcp_call_text,
    recorded_query,
    sent_urls,
)

from xippios.usda.esmis import _client, tasks
from xippios.usda.esmis._client import BASE_URL, SOURCE, client
from xippios.usda.esmis.http import router
from xippios.usda.esmis.mcp import server
from xippios.usda.esmis.models import (
    Agency,
    Pager,
    Publication,
    PublicationResults,
    PublicationRow,
    Release,
    ReleaseFile,
    ReleaseResults,
)

FIXTURES = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).resolve().parents[1]
API = f"{BASE_URL}/api/v1"
WASDE_RELEASES = f"{API}/release/findByIdentifier/wasde"
ALL_RELEASES = f"{API}/release/findAll"
WASDE_TXT = f"{BASE_URL}/sites/default/release-files/796099/wasde1026.txt"
FORMATS = {"pdf", "txt", "xls", "xml", "zip", "doc", "asc"}
"""Every format of a file of a release that a recording holds, ``.doc`` and ``.asc`` on two
older WASDE releases (``docs/upstream/OBSERVED.md``, "A release lists one to seven files")."""
OCTOBER_PRINTED = datetime(2026, 10, 9, 12, 0)
"""The October 2026 WASDE's ``release_datetime`` as printed, its ``+0000`` dropped."""
PACKAGE = "xippios.usda.esmis"
PUBLICATIONS = 2523
"""Publications in ``reference/publication.json``, as ``list_publications``'s docstring
counts them; a refresh of the table updates both."""
RECORDED_PUBLICATIONS = 2522
"""Upstream's count on the recorded pages of every publication, ``publication_find_all/
page0.json`` and ``page500.json``; a refresh of the table leaves it as it is."""
PACKAGED_FETCHED = "2027-01-02T17:19:01Z"
"""The publication table's ``fetched``, as written."""
FILE_KEYS = {"param", "endpoint", "fetched", "note", "records"}
"""The keys a packaged file may hold (sdk-core ADR-0041, decision 5)."""
NOTHING_SENT = "Nothing was sent."
"""The sentence after the first of each refusal before a request (conventions §5)."""
WAOB = {"WAOB": "World Agricultural Outlook Board"}
"""The agency of every WASDE release, as ``meta.names`` names it by the packaged list."""
SEARCH_BY_KEYWORD = (
    "search_publications (over MCP, the tool usda_esmis_search_publications) finds "
    "identifiers by keyword"
)
"""How a refusal of an unknown identifier names the task to call instead (conventions §8)."""


def recorded_body(endpoint: str, case: str) -> Any:
    """A recorded answer's body, decoded as upstream sent it."""
    return json.loads(load_fixture(FIXTURES / endpoint / f"{case}.json").response.content)


def recorded[T](type_: type[T], endpoint: str, case: str) -> T:
    """A recorded answer, parsed as the wrapper parses it.

    The parsed recording is an input of the test, not an answer from ESMIS: no route serves
    it and no ``classify`` reads it, and a test compares it or hands it straight to the code
    under test, ``Release.release_files()`` and the walks' stop rules among them (conventions
    §10; sdk-core ADR-0064, decision 3).
    """
    return TypeAdapter(type_).validate_python(recorded_body(endpoint, case))


def releases_of(case: str) -> list[Release]:
    return recorded(ReleaseResults, "release_find_by_identifier", case).results


NOVEMBER = [f"wasde_2026_11_27_page{page}" for page in range(8)]
"""WASDE's release pages 0 to 7, recorded on 2026-11-27, of 704 releases on 29 pages."""
SHARED = "AMS_1045_2026_11_27"
"""The answers recorded on 2026-11-27 for ``AMS_1045``, an identifier of publications 1443 and
2064: the publication lookup, and page 0 of the release list, ``SHARED + "_page0"``."""


def recorded_releases(endpoint: str, case: str) -> list[Release]:
    """The releases of a recorded answer that lists them."""
    return recorded(ReleaseResults, endpoint, case).results


def recent_of(case: str) -> list[Release]:
    """A recorded page of every release (``esmis_api_release_findAll``)."""
    return recorded(ReleaseResults, "release_find_all", case).results


CATALOG = [f"2026_12_03_page{page}" for page in (*range(8), 22, 23)]
"""Ten of the 24 pages of every release (``release_find_all``) that one walk reads: the first
eight, and the last two, which hold the largest of ``dated_after_an_earlier_page`` over the 24
(``docs/upstream/OBSERVED.md``, "``/release/findAll`` lists the highest id first")."""
SPACED = "Market and Trade Economics Division"
"""An identifier with a space and no ``/``, beside ``PEO`` of publication 627."""
SLASHED = f"{SPACED}/FDS"
"""An identifier carrying ``/``, beside ``FDS`` of the same publication."""


def printed_date(release: Release) -> date:
    return release.release_datetime.date()


def rows_of(releases: Sequence[Release]) -> list[tuple[str, str]]:
    """Each release's id with its agency, which tell apart the rows that ESMIS prints of it."""
    return [(release.id, release.agency_acronym) for release in releases]


def serve_as_the_whole_catalog(
    respx_mock: respx.MockRouter, *pages: Sequence[dict[str, Any]]
) -> list[respx.Route]:
    """Serve ``pages``, each the ``results`` of one, as ``esmis_api_release_findAll``'s only ones.

    NOT RECORDED: rows of the catalog's pages 22 and 23 as recorded on 2026-12-03, served as
    its pages 0 and 1 under a pager changed in memory to count them alone, a form upstream was
    not seen to send (conventions §10, kind 4). These two are the catalog's recorded pages
    that print a release for two agencies, and a walk from page 0 reaches them only over
    pages 8 to 21, which no recording holds.
    """
    total = sum(len(page) for page in pages)
    counts = {"items_per_page": 25, "total_pages": len(pages), "total_results": total}
    return [
        respx_mock.get(ALL_RELEASES, params={"page": str(number)}).respond(
            json={"results": page, "pager": {"current_page": number} | counts}
        )
        for number, page in enumerate(pages)
    ]


def dated_after_an_earlier_page(pages: Sequence[Sequence[Release]]) -> timedelta:
    """By how much a release on a later page is dated after the newest of an earlier page.

    The largest over every pair of pages, and nothing where no later page holds a later date.
    The walk of ``list_recent_releases`` ends at a page whose newest release is dated more
    than ``tasks.ORDER_TOLERANCE`` before ``since``, so it reaches every release from any
    ``since`` on exactly where this is at most that tolerance.
    """
    newest = [max(printed_date(release) for release in page) for page in pages]
    gaps = [later - earlier for earlier, later in combinations(newest, 2)]
    return max([timedelta(0), *gaps])


def call_form(task: Callable[..., object]) -> str:
    """A task's signature as a caller writes the call: its parameters' kinds and defaults."""
    signature = inspect.signature(task)
    parameters = [
        parameter.replace(annotation=parameter.empty) for parameter in signature.parameters.values()
    ]
    return str(signature.replace(parameters=parameters, return_annotation=signature.empty))


CALL_FORMS = {
    "list_agencies": "()",
    "get_agency": "(agency_acronym=None, *, agency_id=None)",
    "list_publications": (
        "(*, search=None, agency_acronym=None, status=None, frequency=None, resource_type=None)"
    ),
    "list_publication_details": "(*, agency_acronym=None, page=None)",
    "search_publications": "(query, *, page=None)",
    "get_publication": "(publication_identifier=None, *, publication_id=None)",
    "list_releases": (
        "(publication_identifier=None, *, publication_id=None, since=None, until=None, page=None)"
    ),
    "list_recent_releases": "(*, since=None, until=None, page=None)",
    "get_release": "(release_id)",
    "download_release_file": "(release_id, *, dest, format=None, name=None)",
}
"""Each task's call form: what identifies a record by position, in the order of upstream's
path, and every filter and every argument of the package's own by name (sdk-core ADR-0061,
decision 5; https://github.com/xippios/sdk-usda-esr/issues/60, part 1). A number that takes
the place of the identifier or the acronym goes by name
(https://github.com/xippios/sdk-usda-esmis/issues/88)."""


@pytest.mark.parametrize(("name", "form"), CALL_FORMS.items(), ids=CALL_FORMS)
def test_the_arguments_that_name_a_record_come_first_and_the_rest_by_name(
    name: str, form: str
) -> None:
    assert sorted(CALL_FORMS) == sorted(tasks.__all__)
    assert call_form(getattr(tasks, name)) == form
    assert call_form(getattr(tasks, f"{name}_async")) == form


UNTYPED: Any = tasks
"""The tasks without their types, for the calls that their signatures refuse."""

BY_POSITION: dict[str, Callable[[Path], object]] = {
    "get_agency": lambda _: UNTYPED.get_agency(None, 3),
    "list_publications": lambda _: UNTYPED.list_publications("wheat"),
    "list_publication_details": lambda _: UNTYPED.list_publication_details("WAOB"),
    "get_publication": lambda _: UNTYPED.get_publication(None, 1659),
    "search_publications": lambda _: UNTYPED.search_publications("wasde", 0),
    "list_releases": lambda _: UNTYPED.list_releases("wasde", date(2026, 1, 1)),
    "list_recent_releases": lambda _: UNTYPED.list_recent_releases(date(2026, 10, 20)),
    "download_release_file": lambda dest: UNTYPED.download_release_file(796099, "txt", dest),
    "download_release_file-without-dest": lambda _: UNTYPED.download_release_file(
        796099, format="txt"
    ),
}
"""Calls that pass a filter, a number or an argument of the package's own by position, and
the download without its ``dest``."""


@pytest.mark.parametrize("call", BY_POSITION.values(), ids=BY_POSITION)
def test_a_filter_by_position_is_refused_before_any_request(
    respx_mock: respx.MockRouter, tmp_path: Path, call: Callable[[Path], object]
) -> None:
    with pytest.raises(TypeError):
        call(tmp_path / "wasde1026.txt")
    assert respx_mock.calls.call_count == 0
    assert list(tmp_path.iterdir()) == []


def test_list_agencies(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("agency_find_all", "all")
    before = datetime.now(UTC)
    result = tasks.list_agencies()
    after = datetime.now(UTC)
    assert result.data == recorded(list[Agency], "agency_find_all", "all")
    assert [agency.acronym for agency in result.data][:4] == ["FAS", "ERS", "WAOB", "NASS"]
    assert result.meta.source == SOURCE
    assert result.meta.endpoint == "esmis_api_agency_findAll"
    assert result.meta.request == {}
    assert (result.meta.total, result.meta.vintage, result.meta.published_at) == (None,) * 3
    assert_time_between(result.meta.retrieved_at, before, after)
    assert sent_urls(route) == [f"{API}/agency/findAll"]


AGENCY_LOOKUPS: list[tuple[dict[str, Any], tuple[str, str], str, str, dict[str, Any]]] = [
    (
        {"agency_acronym": "WAOB"},
        ("agency_find_by_acronym", "waob"),
        "esmis_api_agency_findByAcronym",
        f"{API}/agency/findByAcronym/WAOB",
        {"agency_acronym": WAOB},
    ),
    (
        {"agency_id": 3},
        ("agency_find_by_id", "3"),
        "esmis_api_agency_findById",
        f"{API}/agency/findById/3",
        {},
    ),
]
"""WAOB by each key: the call, its recording, the operation, the request and ``meta.names``,
which names the acronym asked for, as the record's own ``title`` does."""


@pytest.mark.parametrize(
    ("key", "fixture", "operation", "url", "names"), AGENCY_LOOKUPS, ids=["acronym", "number"]
)
def test_get_agency(
    replay_fixture: ReplayFixture,
    key: dict[str, Any],
    fixture: tuple[str, str],
    operation: str,
    url: str,
    names: dict[str, Any],
) -> None:
    route = replay_fixture(*fixture)
    result = tasks.get_agency(**key)
    assert [result.data] == recorded(list[Agency], *fixture)
    assert (result.data.id, result.data.acronym) == ("3", "WAOB")
    assert result.data.title == WAOB["WAOB"]
    assert result.meta.endpoint == operation
    assert result.meta.request == key
    assert result.meta.names == names
    assert (result.meta.total, result.meta.vintage, result.meta.published_at) == (None,) * 3
    assert sent_urls(route) == [url]


def test_get_agency_by_an_unknown_number_is_not_found(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("agency_find_by_id", "unknown")
    with pytest.raises(NotFoundError) as caught:
        tasks.get_agency(agency_id=999999999)
    assert str(caught.value) == (
        "ESMIS has no record at GET /api/v1/agency/findById/999999999 (HTTP 404)"
    )
    assert len(sent_urls(route)) == 1


def test_get_agency_whose_acronym_esmis_dropped_is_not_found(
    replay_fixture: ReplayFixture,
) -> None:
    """A code that the packaged list holds and ESMIS's answer lacks is ``NotFoundError``
    (conventions §5).

    NOT RECORDED at this acronym: ``agency_find_by_acronym/unknown.json``, the empty list that
    ESMIS answers an acronym it does not know with, served for ``WAOB``, as for an acronym that
    it dropped since the table was fetched (conventions §10, kind 3).
    """
    route = replay_fixture(
        "agency_find_by_acronym", "unknown", url=f"{API}/agency/findByAcronym/WAOB"
    )
    with pytest.raises(NotFoundError) as caught:
        tasks.get_agency("WAOB")
    assert str(caught.value) == (
        "ESMIS has no agency 'WAOB': GET /api/v1/agency/findByAcronym/WAOB answered no result"
    )
    assert len(sent_urls(route)) == 1


AGENCY_LIST = f"{API}/agency/findAll"
NEWER, NEWER_TITLE = "AMS-NEW", "Program added since"
"""The agency that ``newer_agency`` adds to ESMIS's list, which the packaged table lacks."""
NEWER_LOOKUP = f"{API}/agency/findByAcronym/{NEWER}"
NEWER_PUBLICATIONS = f"{API}/publication/findByAgency/{NEWER}"
LOOKED_UP = (
    f"The call looked up agency {NEWER!r} in ESMIS's own list of agencies "
    "(esmis_api_agency_findAll), which holds it."
)
"""The last sentence of a refusal that a task makes after its own requests, once the call looked
``NEWER`` up. It claims no request for the list, which an earlier call may have read."""

BY_ACRONYM: dict[str, Callable[[str], Result[Any]]] = {
    "get_agency": lambda acronym: tasks.get_agency(acronym),
    "list_publication_details": lambda acronym: tasks.list_publication_details(
        agency_acronym=acronym
    ),
    "list_publication_details-page": lambda acronym: tasks.list_publication_details(
        agency_acronym=acronym, page=0
    ),
}
"""Each call that looks an acronym up, by its task, the walk and the one page apart."""


def urls_sent(respx_mock: respx.MockRouter) -> list[str]:
    """Every URL that the test's calls sent, over every route, in order."""
    return [str(call.request.url) for call in respx_mock.calls]


@pytest.fixture
def newer_agency(respx_mock: respx.MockRouter) -> respx.Route:
    """ESMIS's list of agencies with one that it added since, and the lookup of that agency.

    NOT RECORDED: ``agency_find_all/all.json`` and ``agency_find_by_acronym/waob.json`` as
    recorded on 2026-10-27, WAOB's record added to the first and changed in the second under
    an id, an acronym and a title of this test's own, forms upstream was not seen to send
    (conventions §10, kind 4).

    Returns:
        The route of the list, whose ``sent_urls`` says whether a look-up read it.
    """
    (waob,) = recorded_body("agency_find_by_acronym", "waob")
    added = waob | {"id": "10", "acronym": NEWER, "title": NEWER_TITLE}
    respx_mock.get(NEWER_LOOKUP).respond(json=[added])
    listed = [*recorded_body("agency_find_all", "all"), added]
    return respx_mock.get(AGENCY_LIST).respond(json=listed)


def serve_the_newer_agency_s_publications(respx_mock: respx.MockRouter, rows: int) -> None:
    """Serve ``rows`` publications of the newer agency, at most 25 of them on every page.

    NOT RECORDED: ``publication_find_by_agency/waob_page0.json`` as recorded on 2026-10-27, in
    memory its two publications given the newer acronym and repeated, and its pager's counts
    changed to ``rows``, a form upstream was not seen to send (conventions §10, kind 4).
    """
    body = recorded_body("publication_find_by_agency", "waob_page0")
    both = [row | {"publication_agency_export_1": [NEWER]} for row in body["results"]]
    body["results"] = [both[number % 2] for number in range(min(rows, 25))]
    body["pager"] |= {"total_results": rows, "total_pages": -(-rows // 25)}
    respx_mock.get(NEWER_PUBLICATIONS).respond(json=body)


def test_get_agency_admits_an_agency_that_esmis_added(
    newer_agency: respx.Route, respx_mock: respx.MockRouter
) -> None:
    """The acronym costs the one request for ESMIS's list, the lookup follows, and the answer
    names the agency by that list (conventions §5; sdk-core ADR-0074, decisions 1 and 4)."""
    result = tasks.get_agency(NEWER)
    assert urls_sent(respx_mock) == [AGENCY_LIST, NEWER_LOOKUP]
    assert (result.data.id, result.data.acronym, result.data.title) == ("10", NEWER, NEWER_TITLE)
    assert result.meta.endpoint == "esmis_api_agency_findByAcronym"
    assert result.meta.request == {"agency_acronym": NEWER}
    assert result.meta.names == {"agency_acronym": {NEWER: NEWER_TITLE}}
    assert result.meta.notes == []


def test_get_agency_whose_newer_acronym_the_lookup_lacks_names_esmis_s_list(
    newer_agency: respx.Route, respx_mock: respx.MockRouter
) -> None:
    """ESMIS's list holds the acronym and its lookup answers nothing: the refusal names both
    (conventions §5; https://github.com/xippios/sdk-usda-esmis/issues/143), in the same words
    where the list was kept from an earlier call, as on the second call, which sends nothing.
    ``test_get_agency_whose_acronym_esmis_dropped_is_not_found`` holds the words for a packaged
    acronym.

    NOT RECORDED at this acronym: ``agency_find_by_acronym/unknown.json``, the empty list that
    ESMIS answers an acronym its lookup does not know with, served for the newer one
    (conventions §10, kind 3).
    """
    unknown = recorded_body("agency_find_by_acronym", "unknown")
    respx_mock.get(NEWER_LOOKUP).respond(json=unknown)
    for _ in range(2):
        with pytest.raises(NotFoundError) as caught:
            tasks.get_agency(NEWER)
        assert str(caught.value) == (
            f"ESMIS has no agency {NEWER!r}: GET /api/v1/agency/findByAcronym/{NEWER} answered no "
            f"result. {LOOKED_UP}"
        )
        assert caught.value.source == SOURCE
        assert urls_sent(respx_mock) == [AGENCY_LIST, NEWER_LOOKUP]


@pytest.mark.parametrize("call", ["list_publication_details", "list_publication_details-page"])
def test_list_publication_details_admits_an_agency_that_esmis_added(
    newer_agency: respx.Route, respx_mock: respx.MockRouter, call: str
) -> None:
    """The name of the look-up stands for the acronym asked for and for the publications' own,
    which the packaged table does not name, so no note says that one has no name (sdk-core
    ADR-0074, decision 4)."""
    serve_the_newer_agency_s_publications(respx_mock, 2)
    result = BY_ACRONYM[call](NEWER)
    assert urls_sent(respx_mock) == [AGENCY_LIST, f"{NEWER_PUBLICATIONS}?page=0"]
    assert [publication.id for publication in result.data] == ["1659", "1699"]
    assert result.meta.endpoint == "esmis_api_publication_findByAgency"
    assert result.meta.request["agency_acronym"] == NEWER
    assert result.meta.total == 2
    newer = {NEWER: NEWER_TITLE}
    assert result.meta.names == {"agency_acronym": newer, "publication_agency_export_1": newer}
    assert result.meta.notes == []


@pytest.mark.parametrize(
    ("call", "acronym", "closest"),
    [
        ("get_agency", "waob", "WAOB (World Agricultural Outlook Board)"),
        ("list_publication_details", "ers", "ERS (Economic Research Service)"),
        ("list_publication_details-page", "ers", "ERS (Economic Research Service)"),
    ],
    ids=BY_ACRONYM,
)
def test_an_acronym_that_esmis_s_list_lacks_too_is_refused_once_it_was_read(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    call: str,
    acronym: str,
    closest: str,
) -> None:
    """ESMIS answers an unknown acronym with nothing (``agency_find_by_acronym/unknown.json``,
    ``publication_find_by_agency/unknown.json``), so the task asks for no record: the refusal
    names the day on which ESMIS's list was read and that list's closest acronym
    (conventions §5; sdk-core ADR-0074, decision 2)."""
    replay_fixture("agency_find_all", "all")
    before = datetime.now(UTC)
    with pytest.raises(UnknownCode) as caught:
        BY_ACRONYM[call](acronym)
    refusal = caught.value
    assert isinstance(refusal.fetched, datetime)
    assert_time_between(refusal.fetched, before, datetime.now(UTC))
    assert str(refusal) == (
        f"{acronym!r} is not an agency_acronym in the agency list as upstream serves it (read "
        f"{refusal.fetched:%Y-%m-%d}). The list was read and nothing else was sent. Did you mean "
        f"{closest}? ESMIS answers an acronym that it does not know with an empty list."
    )
    assert urls_sent(respx_mock) == [AGENCY_LIST]


@pytest.mark.parametrize("call", BY_ACRONYM)
def test_the_closest_acronyms_are_those_of_esmis_s_own_list(
    newer_agency: respx.Route, respx_mock: respx.MockRouter, call: str
) -> None:
    with pytest.raises(UnknownCode) as caught:
        BY_ACRONYM[call]("AMS-NE")
    assert caught.value.closest[0] == (NEWER, NEWER_TITLE)
    assert urls_sent(respx_mock) == [AGENCY_LIST]


def test_esmis_s_list_is_read_once_a_day(
    newer_agency: respx.Route, respx_mock: respx.MockRouter
) -> None:
    """Whichever task reads it, and for a refusal too, which then sends nothing. The response
    cache is emptied after the first call, so what answers is the kept list and not the answer
    of 300 seconds (sdk-core ADR-0074, decision 1)."""
    serve_the_newer_agency_s_publications(respx_mock, 2)
    tasks.get_agency(NEWER)
    assert isinstance(_client.config.cache, MemoryCache)
    _client.config.cache.clear()
    details = tasks.list_publication_details(agency_acronym=NEWER, page=0)
    assert details.meta.names["agency_acronym"] == {NEWER: NEWER_TITLE}
    with pytest.raises(UnknownCode) as caught:
        tasks.get_agency("waob")
    assert NOTHING_SENT in str(caught.value)
    assert sent_urls(newer_agency) == [AGENCY_LIST]
    assert urls_sent(respx_mock) == [AGENCY_LIST, NEWER_LOOKUP, f"{NEWER_PUBLICATIONS}?page=0"]


@pytest.mark.parametrize("call", BY_ACRONYM)
def test_a_packaged_acronym_sends_no_request_for_esmis_s_list(
    newer_agency: respx.Route, replay_fixture: ReplayFixture, call: str
) -> None:
    replay_fixture("agency_find_by_acronym", "waob")
    replay_fixture("publication_find_by_agency", "waob_page0")
    assert BY_ACRONYM[call]("WAOB").meta.names["agency_acronym"] == WAOB
    assert sent_urls(newer_agency) == []


def test_list_publications_refuses_a_newer_acronym_by_the_packaged_table_alone(
    newer_agency: respx.Route, respx_mock: respx.MockRouter
) -> None:
    """It answers from the package, so it sends nothing and reads no list that a look-up of
    another task kept (sdk-core ADR-0074, decision 3)."""
    assert tasks.get_agency(NEWER).data.acronym == NEWER
    before = urls_sent(respx_mock)
    with pytest.raises(UnknownCode) as caught:
        tasks.list_publications(agency_acronym=NEWER)
    assert caught.value.fetched == PackagedList.load(PACKAGE, "agency").fetched
    assert NOTHING_SENT in str(caught.value)
    assert urls_sent(respx_mock) == before


@pytest.mark.parametrize(
    ("call", "requests"),
    [
        ("get_agency", 2),
        ("list_publication_details", 25),
        ("list_publication_details-page", 2),
    ],
    ids=BY_ACRONYM,
)
def test_one_call_sends_the_most_requests_that_its_description_states(
    newer_agency: respx.Route, respx_mock: respx.MockRouter, call: str, requests: int
) -> None:
    """The look-up with the one lookup, with the 24 pages of a walk, and with the one page, each
    request in the client's four attempts at most (conventions §8; sdk-core ADR-0061,
    decision 8)."""
    serve_the_newer_agency_s_publications(respx_mock, tasks.WALK_PAGES * tasks.PAGE_SIZE)
    BY_ACRONYM[call](NEWER)
    sent = urls_sent(respx_mock)
    assert sent[0] == AGENCY_LIST
    assert len(sent) == requests
    description = (getattr(tasks, call.split("-")[0]).__doc__ or "").split("Args:")[0]
    stated = re.findall(r"(\d+) requests, (\d+) attempts", " ".join(description.split()))
    assert (str(requests), str(requests * _client.config.retry.max_attempts)) in stated


@pytest.mark.anyio
async def test_the_tools_that_look_an_acronym_up_name_esmis_s_list() -> None:
    """In the description and on the argument's own line, which an agent reads in the schema
    (conventions §8). ``list_publications`` names no such list, since it reads none."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    for task in ("get_agency", "list_publication_details", "list_publications"):
        tool = tools[f"usda_esmis_{task}"]
        argument = tool.input_schema["properties"]["agency_acronym"]["description"]
        for text in (tool.description or "", argument):
            assert (f"``{tasks.AGENCY_LIST}``" in text) is (task != "list_publications"), task


def packaged_file(name: str) -> dict[str, Any]:
    """``reference/<name>.json`` as written, read as JSON, not through ``PackagedList``."""
    text = resources.files(PACKAGE).joinpath("reference", f"{name}.json").read_text("utf-8")
    payload: dict[str, Any] = json.loads(text)
    return payload


def test_list_publications_answers_the_whole_table_without_a_request(
    respx_mock: respx.MockRouter,
) -> None:
    table = PackagedList.load(PACKAGE, "publication")
    result = tasks.list_publications()
    assert len(result.data) == len(table.records) == PUBLICATIONS
    assert result.data == table.parse(PublicationRow, source=SOURCE), "upstream order"
    assert result.meta.source == SOURCE
    assert result.meta.endpoint == "esmis_api_publication_findAll"
    assert result.meta.retrieved_at == table.fetched, "the table's fetch time (sdk-core ADR-0041)"
    assert result.meta.retrieved_at == datetime.fromisoformat(PACKAGED_FETCHED)
    assert result.meta.request == {}, "filters left None are omitted"
    assert (result.meta.vintage, result.meta.published_at, result.meta.total) == (None,) * 3
    assert not result.meta.published_at_naive
    agencies = PackagedList.load(PACKAGE, "agency").parse(Agency, source=SOURCE)
    assert result.meta.names == {
        "agency_acronym": {agency.acronym: agency.title for agency in agencies}
    }, "every agency of the table, by the packaged agency list"
    assert result.meta.notes == []
    assert respx_mock.calls.call_count == 0


@pytest.mark.parametrize(
    ("search", "ids"),
    [
        ("wasde", ["1659"]),
        ("WASDE", ["1659"]),
        ("1659", ["1659"]),
        ("CropProg", ["2179"]),
    ],
)
def test_list_publications_search_matches_id_identifier_and_title(
    search: str, ids: list[str]
) -> None:
    result = tasks.list_publications(search=search)
    assert [row.id for row in result.data] == ids
    assert result.meta.request == {"search": search}


def test_list_publications_search_keeps_every_field_on_its_own() -> None:
    result = tasks.list_publications(search="wheat")
    assert len(result.data) == 30, "the docstring's count"
    for row in result.data:
        fields = [row.id, *row.identifier, row.title]
        assert any("wheat" in field.casefold() for field in fields), row.id
    assert tasks.list_publications(search="xippios-matches-nothing").data == []


@pytest.mark.parametrize(("acronym", "count"), [("ERS", 121), ("WAOB", 2), ("AMS-LPS", 1424)])
def test_list_publications_by_agency_acronym(acronym: str, count: int) -> None:
    result = tasks.list_publications(agency_acronym=acronym)
    assert len(result.data) == count
    assert all(acronym in (row.agency_acronym or []) for row in result.data)
    assert result.meta.request == {"agency_acronym": acronym}


def test_the_agency_counts_the_readme_quotes_are_the_packaged_table_s() -> None:
    """The README quotes AMS's, NASS's and ERS's counts as the packaged table holds them, since
    ``esmis_api_publication_findByAgency`` is recorded for WAOB alone: 2,007 of the 2,008 rows
    that list AMS list one of its programs beside it, so ESMIS's count of AMS may differ.
    """
    ams = tasks.list_publications(agency_acronym="AMS").data
    beside = [row for row in ams if any(a.startswith("AMS-") for a in row.agency_acronym or [])]
    assert (len(ams), len(beside)) == (2008, 2007)
    counts = {a: len(tasks.list_publications(agency_acronym=a).data) for a in ("NASS", "ERS")}
    assert counts == {"NASS": 372, "ERS": 121}
    readme = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    assert "counts 2,008 publications for AMS, 372 for NASS and 121 for ERS" in readme
    assert "2,007 of the 2,008 rows that list AMS list it beside one of its programs" in readme


@pytest.mark.parametrize("search", [None, "xippios-matches-nothing"])
def test_list_publications_names_the_acronym_asked_for(search: str | None) -> None:
    """``meta.names`` names the agency asked for, by its title, also where no row matches."""
    result = tasks.list_publications(search=search, agency_acronym="ERS")
    assert bool(result.data) is (search is None)
    assert result.meta.names["agency_acronym"]["ERS"] == "Economic Research Service"
    if not result.data:
        assert result.meta.names == {"agency_acronym": {"ERS": "Economic Research Service"}}


def test_list_publications_with_both_filters() -> None:
    result = tasks.list_publications(search="wheat", agency_acronym="ERS")
    assert len(result.data) == 6
    assert result.meta.request == {"search": "wheat", "agency_acronym": "ERS"}
    by_search = tasks.list_publications(search="wheat").data
    by_agency = tasks.list_publications(agency_acronym="ERS").data
    assert result.data == [row for row in by_agency if row in by_search], "both, upstream order"


COLUMN_FILTERS: list[tuple[str, str, int]] = [
    ("status", "Active", 2034),
    ("status", "Inactive", 489),
    ("frequency", "Monthly", 178),
    ("frequency", "", 1),
    ("resource_type", "Dataset", 40),
    ("resource_type", "Statistical bulletin", 78),
]
"""A filter on a column of the packaged table, a value the column holds and the rows that hold
it, as ``models.py`` counts them (https://github.com/xippios/sdk-usda-esmis/issues/41)."""


@pytest.mark.parametrize(("column", "value", "count"), COLUMN_FILTERS)
def test_list_publications_keeps_the_rows_whose_column_equals_the_value(
    respx_mock: respx.MockRouter, column: str, value: str, count: int
) -> None:
    result = tasks.list_publications(**{column: value})
    assert len(result.data) == count
    assert all(getattr(row, column) == value for row in result.data)
    assert result.meta.request == {column: value}
    assert respx_mock.calls.call_count == 0


def test_the_empty_frequency_is_publication_1172_s() -> None:
    assert [row.id for row in tasks.list_publications(frequency="").data] == ["1172"]


def test_list_publications_with_every_filter() -> None:
    """Each filter keeps its rows, and together they keep the rows that each keeps."""
    filters = {"search": "wasde", "agency_acronym": "WAOB", "status": "Active"}
    filters |= {"frequency": "Monthly", "resource_type": "Report"}
    result = tasks.list_publications(**filters)
    assert [row.id for row in result.data] == ["1659"]
    assert result.meta.request == filters
    ers = tasks.list_publications(agency_acronym="ERS", status="Active", resource_type="Dataset")
    by_agency = tasks.list_publications(agency_acronym="ERS").data
    active = tasks.list_publications(status="Active").data
    datasets = tasks.list_publications(resource_type="Dataset").data
    assert len(ers.data) == 5
    assert ers.data == [row for row in by_agency if row in active and row in datasets]


HELD = {
    "status": "'Active', 'Inactive'",
    "frequency": (
        "'Other', 'Monthly', 'Weekly', 'Daily', 'Bi-weekly', 'Annually', 'Not specified', "
        "'Seasonal', ''"
    ),
    "resource_type": "'Report', 'Dataset', 'Statistical bulletin'",
}
"""The values each column holds in the packaged table, in the order of their first rows."""


@pytest.mark.parametrize(
    ("column", "value"),
    [("status", "active"), ("frequency", "monthly"), ("resource_type", "Statistical Bulletin")],
)
def test_list_publications_refuses_a_value_its_column_never_holds(
    respx_mock: respx.MockRouter, column: str, value: str
) -> None:
    """A value is compared exactly, so one the column never holds would keep no row: it is
    refused with the values the column holds, before the table is filtered
    (https://github.com/xippios/sdk-usda-esmis/issues/41)."""
    with pytest.raises(UnknownCode) as caught:
        tasks.list_publications(search="wheat", **{column: value})
    refusal = caught.value
    assert (refusal.param, refusal.value, refusal.list_name) == (column, value, "publication")
    assert str(refusal) == (
        f"{value!r} is not a {column} in the packaged publication list "
        f"(fetched {PACKAGED_FETCHED[:10]}). "
        f"{NOTHING_SENT} The packaged table's {column} is one of {HELD[column]}. "
        f"list_publications keeps the rows whose {column} equals the value exactly, so a value "
        "that the table never holds would keep none. If upstream added it since, the packaged "
        "list is out of date."
    )
    assert respx_mock.calls.call_count == 0


@pytest.mark.parametrize(
    ("acronym", "closest"),
    [
        ("ers", [("ERS", "Economic Research Service")]),
        (
            "AMS-LP",
            [
                ("AMS-LPS", "Livestock, Poultry and Seed Program"),
                ("AMS-SC", "Specialty Crops Program"),
                ("AMS-DA", "Dairy Program"),
            ],
        ),
        ("XYZ", []),
    ],
)
def test_list_publications_refuses_an_acronym_the_agency_table_lacks(
    respx_mock: respx.MockRouter, acronym: str, closest: list[tuple[str, str]]
) -> None:
    agencies = PackagedList.load(PACKAGE, "agency")
    with pytest.raises(UnknownCode) as caught:
        tasks.list_publications(search="wheat", agency_acronym=acronym)
    refusal = caught.value
    assert isinstance(refusal, InvalidRequestError)
    assert (refusal.param, refusal.value) == ("agency_acronym", acronym)
    assert refusal.list_name == "agency"
    assert refusal.fetched == agencies.fetched
    assert list(refusal.closest) == closest
    message = str(refusal)
    assert message.startswith(
        f"{acronym!r} is not an agency_acronym in the packaged agency list "
        f"(fetched {agencies.fetched:%Y-%m-%d}). {NOTHING_SENT}"
    )
    assert "list_publications keeps the publications that list the acronym exactly" in message
    for code, name in closest:
        assert f"{code} ({name})" in message
    assert respx_mock.calls.call_count == 0


def test_the_packaged_files_hold_the_four_keys_and_a_note() -> None:
    files: list[tuple[str, str, type[UpstreamModel]]] = [
        ("publication", "esmis_api_publication_findAll", PublicationRow),
        ("agency", "esmis_api_agency_findAll", Agency),
    ]
    for name, endpoint, model in files:
        raw = packaged_file(name)
        assert set(raw) == FILE_KEYS, name
        table = PackagedList.load(PACKAGE, name)
        assert (table.param, table.endpoint) == (name, endpoint)
        assert table.note
        assert table.fetched.tzinfo is UTC
        rows = table.parse(model, source=SOURCE)
        for row, record in zip(rows, raw["records"], strict=True):
            assert set(record) == set(model.model_fields), "every field, null included"
            assert row.dump_upstream() == record, "records under upstream's names"
    assert packaged_file("publication")["fetched"] == PACKAGED_FETCHED


def test_the_packaged_tables_agree() -> None:
    publications = PackagedList.load(PACKAGE, "publication").parse(PublicationRow, source=SOURCE)
    agencies = PackagedList.load(PACKAGE, "agency").parse(Agency, source=SOURCE)
    ids = [row.id for row in publications]
    assert len(set(ids)) == len(ids) == PUBLICATIONS
    acronyms = {agency.acronym for agency in agencies}
    assert len(agencies) == len(acronyms) == 9
    # Every acronym a publication lists is in the agency table, so the refusal of an
    # acronym the table lacks never hides a publication.
    listed = {acronym for row in publications for acronym in row.agency_acronym or []}
    assert listed == acronyms


def test_publication_row_is_a_projection_of_publication() -> None:
    page = recorded(PublicationResults, "publication_find_all", "page0").results
    for publication in page:
        assert_projection(PublicationRow.project(publication), publication)


def test_every_publication_but_654_has_an_identifier_without_a_slash() -> None:
    """What the texts on an identifier with ``/`` say, counted in the packaged table."""
    publications = PackagedList.load(PACKAGE, "publication").parse(PublicationRow, source=SOURCE)
    slashed = [row for row in publications if any("/" in name for name in row.identifier)]
    alone = [row for row in slashed if all("/" in name for name in row.identifier)]
    assert (len(slashed), len(alone)) == (71, 1)
    assert [(row.id, row.identifier) for row in alone] == [
        ("654", ["Market Trade Economic Division/SSS-yearbook"])
    ]


CAP_NOTE = (
    f"showing 200 of {PUBLICATIONS} rows (cap: 200 rows or 65536 bytes); filter with search "
    "(text of an id, an identifier or a title), agency_acronym (as list_agencies spells it), "
    "status, frequency or resource_type to narrow the list; continue with offset=200"
)
"""The note of the MCP tool called without a filter: the default cap, paged, with its note."""


def test_the_python_task_returns_the_whole_table_the_tool_caps() -> None:
    cap = tasks.MCP_CAPS["list_publications"]
    assert (cap.max_rows, cap.max_bytes) == (ResultCap().max_rows, ResultCap().max_bytes)
    assert cap.paged, "a packaged answer: a continuation costs upstream nothing"
    result = tasks.list_publications()
    whole = json.dumps(result.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))
    assert len(result.data) == PUBLICATIONS, "Python callers get the whole table"
    cut = json.loads(cap_result(result, cap))
    assert cut["data"] == json.loads(whole)["data"][:200]
    assert cut["note"] == CAP_NOTE


CAPPED_PARAMETERS = {
    "list_publications": ["search", "agency_acronym", "status", "frequency", "resource_type"],
    "list_releases": ["since", "until", "page"],
    "search_publications": ["page"],
    "list_recent_releases": ["since", "until", "page"],
    "list_publication_details": ["page"],
}
"""The tools with a cap of their own, and the parameters each cap's note names."""


def test_five_tools_keep_the_default_cap_with_a_note_naming_their_parameters() -> None:
    assert set(tasks.MCP_CAPS) == set(CAPPED_PARAMETERS)
    paged = [name for name, cap in tasks.MCP_CAPS.items() if cap.paged]
    assert paged == ["list_publications"], "the one tool whose second run sends no request"
    default = ResultCap()
    for name, named in CAPPED_PARAMETERS.items():
        cap = tasks.MCP_CAPS[name]
        assert (cap.max_rows, cap.max_bytes) == (default.max_rows, default.max_bytes), name
        assert cap.note is not None
        parameters = inspect.signature(getattr(tasks, name)).parameters
        for parameter in named:
            assert re.search(rf"\b{parameter}\b", cap.note), (name, parameter)
            assert parameter in parameters, "a note never promises a filter the tool lacks"


@pytest.mark.parametrize(
    ("task", "call", "fixture", "note"),
    [
        (
            "list_releases",
            lambda: tasks.list_releases("wasde", page=0),
            ("release_find_by_identifier", "wasde_page0"),
            "showing 10 of 25 rows (cap: 10 rows or 65536 bytes); bound the release dates "
            "with since and until (e.g. 2026-01-01), or pass page (0 for the newest 25 "
            "releases, then 1, 2, ...) to see the rest",
        ),
        (
            "search_publications",
            lambda: tasks.search_publications("wasde"),
            ("publication_search", "wasde_page0"),
            "showing 5 of 7 rows (cap: 5 rows or 65536 bytes); pass page (0, 1, 2, ...; 25 "
            "publications a page) to see the rest",
        ),
        (
            "list_recent_releases",
            lambda: tasks.list_recent_releases(page=0),
            ("release_find_all", "page0"),
            "showing 10 of 25 rows (cap: 10 rows or 65536 bytes); narrow the window with "
            "since and until (e.g. 2026-10-20), or pass page (0 for the 25 newest catalogued "
            "releases, then 1, 2, ...) to see the rest",
        ),
        (
            "list_publication_details",
            lambda: tasks.list_publication_details(page=0),
            ("publication_find_all", "page0"),
            "showing 10 of 25 rows (cap: 10 rows or 65536 bytes); pass page (0, 1, 2, ...; 25 "
            "publications a page) to see the rest",
        ),
    ],
    ids=["list_releases", "search_publications", "list_recent_releases", "details"],
)
def test_a_cut_list_carries_its_tools_note(
    replay_fixture: ReplayFixture,
    task: str,
    call: Callable[[], Result[Any]],
    fixture: tuple[str, str],
    note: str,
) -> None:
    replay_fixture(*fixture)
    result = call()
    rows = int(note.split()[1])
    cap = ResultCap(max_rows=rows, note=tasks.MCP_CAPS[task].note)
    cut = json.loads(cap_result(result, cap))
    assert len(cut["data"]) == rows
    assert cut["note"] == note


@pytest.mark.anyio
async def test_no_tool_description_states_the_cap() -> None:
    """The cap's advice is in the notes of ``MCP_CAPS``, never in a tool's description."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    for name in tasks.__all__:
        if name in tasks.BULK_TASKS:
            continue
        description = tools[tool_name(SOURCE, getattr(tasks, name))].description or ""
        for text in ("200 rows", "64 KB", "65536"):
            assert text not in description, (name, text)


def test_search_publications_collects_every_page(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("publication_search", "wasde_page0", match_params=["query", "page"])
    result = tasks.search_publications("wasde")
    assert result.data == recorded(PublicationResults, "publication_search", "wasde_page0").results
    assert [publication.id for publication in result.data][-1] == "1659"
    assert result.meta.endpoint == "esmis_api_publication_search"
    assert result.meta.request == {"query": "wasde"}, "page left None is omitted"
    assert result.meta.total == 7
    # A short first page is the last: one request, never page 1.
    assert sent_urls(route) == [f"{API}/publication/search?query=wasde&page=0"]


def test_search_publications_one_page(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("publication_search", "wasde_page0", match_params=["query", "page"])
    result = tasks.search_publications("wasde", page=0)
    assert len(result.data) == 7
    assert result.meta.request == {"query": "wasde", "page": 0}
    assert result.meta.total == 7
    assert sent_urls(route) == [f"{API}/publication/search?query=wasde&page=0"]


@pytest.mark.parametrize("query", ["", "   "])
def test_search_publications_refuses_an_empty_query(
    replay_fixture: ReplayFixture, query: str
) -> None:
    route = replay_fixture("publication_search", "empty_query")
    with pytest.raises(InvalidRequestError) as caught:
        tasks.search_publications(query)
    assert str(caught.value).startswith(f"query must not be empty or blank. {NOTHING_SENT}")
    assert sent_urls(route) == [], "refused before anything is sent"


@pytest.mark.anyio
async def test_a_page_of_another_size_stops_the_walk(respx_mock: respx.MockRouter) -> None:
    """NOT RECORDED: page 0 of ``publication_search`` for ``wasde`` as recorded on 2026-10-27,
    its pager's ``items_per_page`` changed in memory from 25 to 50, a form upstream was not
    seen to send (conventions §10, kind 4): the walk counts its offsets in pages of 25, so it
    refuses rather than skip or repeat items, naming what it sent. A refusal from an answer
    that parses, which tells the caller to pass ``page``, is ``InvalidRequestError``
    (conventions §5)."""
    body = recorded_body("publication_search", "wasde_page0")
    body["pager"]["items_per_page"] = 50
    route = respx_mock.get(f"{API}/publication/search").respond(json=body)
    with pytest.raises(InvalidRequestError) as caught:
        await tasks.search_publications_async("wasde")
    assert str(caught.value).startswith(
        "ESMIS answered page 0 of GET /api/v1/publication/search in pages of 50 items, where "
        "the walk counts 25"
    )
    assert caught.value.source == SOURCE
    assert sent_urls(route) == [f"{API}/publication/search?query=wasde&page=0"]


WAOB_PUBLICATIONS = f"{API}/publication/findByAgency/WAOB"


@pytest.mark.parametrize("page", [None, 0], ids=["walked", "page"])
def test_list_publication_details_of_an_agency_with_every_field(
    replay_fixture: ReplayFixture, page: int | None
) -> None:
    """WAOB's two publications fill one short page, which ends a walk, each with the fifteen
    fields of ``Publication``: the agency's acronym stands in ``publication_agency_export_1``
    and ``agency_acronym`` is absent, as on every publication operation but
    ``esmis_api_publication_findAll`` (``docs/upstream/OBSERVED.md``, "``agency_acronym`` comes
    from one operation alone")."""
    route = replay_fixture("publication_find_by_agency", "waob_page0", match_params=["page"])
    arguments: dict[str, Any] = {"agency_acronym": "WAOB", "page": page}
    result = tasks.list_publication_details(**arguments)
    case = ("publication_find_by_agency", "waob_page0")
    assert result.data == recorded(PublicationResults, *case).results
    assert [publication.id for publication in result.data] == ["1659", "1699"]
    assert len(Publication.model_fields) == 15
    for publication in result.data:
        assert len(publication.model_dump()) == 15
        assert all((publication.keywords, publication.description, publication.subject))
        assert publication.publication_agency_export_1 == ["WAOB"]
        assert publication.agency_acronym is None
    assert result.meta.endpoint == "esmis_api_publication_findByAgency"
    assert result.meta.request == {
        key: value for key, value in arguments.items() if value is not None
    }
    assert result.meta.total == 2
    assert result.meta.names == {"agency_acronym": WAOB, "publication_agency_export_1": WAOB}
    assert (result.meta.vintage, result.meta.published_at) == (None, None)
    assert sent_urls(route) == [f"{WAOB_PUBLICATIONS}?page=0"]


@pytest.mark.parametrize(("page", "count"), [(0, 25), (500, 0)])
def test_list_publication_details_one_page_of_every_publication(
    replay_fixture: ReplayFixture, page: int, count: int
) -> None:
    """A page past the last answers nothing, upstream's count kept (``docs/upstream/
    OBSERVED.md``, "A page holds 25 items, and a page past the last is empty")."""
    case = ("publication_find_all", f"page{page}")
    route = replay_fixture(*case, match_params=["page"])
    result = tasks.list_publication_details(page=page)
    assert result.data == recorded(PublicationResults, *case).results
    assert len(result.data) == count
    assert all(publication.agency_acronym for publication in result.data)
    assert result.meta.endpoint == "esmis_api_publication_findAll"
    assert result.meta.request == {"page": page}
    assert result.meta.total == RECORDED_PUBLICATIONS
    assert sent_urls(route) == [f"{API}/publication/findAll?page={page}"]


def test_list_publication_details_without_page_is_refused_past_the_bound(
    replay_fixture: ReplayFixture,
) -> None:
    """Every publication fills 101 pages, more than the 24 that one call fetches."""
    route = replay_fixture("publication_find_all", "page0", match_params=["page"])
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_publication_details()
    assert str(caught.value) == (
        "the walk needs more than the 24 pages that one call fetches: upstream counts 2,522 "
        "records on 101 pages of 25, and the walk reached page 1 of 101 after 1 request. It "
        "returns nothing; pass page to fetch one page at a time."
    )
    assert caught.value.source == SOURCE
    assert sent_urls(route) == [f"{API}/publication/findAll?page=0"], "one request, then refused"


@pytest.mark.parametrize(
    ("acronym", "operation", "case", "look_up"),
    [
        (None, "findAll", ("publication_find_all", "page0"), ""),
        ("WAOB", "findByAgency/WAOB", ("publication_find_by_agency", "waob_page0"), ""),
        (
            NEWER,
            f"findByAgency/{NEWER}",
            ("publication_find_by_agency", "waob_page0"),
            f" {LOOKED_UP}",
        ),
    ],
    ids=["every-agency", "packaged", "looked-up"],
)
def test_list_publication_details_refuses_a_page_of_another_size(
    newer_agency: respx.Route,
    respx_mock: respx.MockRouter,
    acronym: str | None,
    operation: str,
    case: tuple[str, str],
    look_up: str,
) -> None:
    """The refusal names ESMIS's own list of agencies where the call looked the acronym up, and
    keeps its words for a packaged one and for the walk over every agency (conventions §5;
    https://github.com/xippios/sdk-usda-esmis/issues/143).

    NOT RECORDED: page 0 of every publication and of WAOB's as recorded on 2026-10-27, the
    pager's ``items_per_page`` changed in memory from 25 to 50, a form upstream was not seen to
    send, and WAOB's served for the newer acronym too (conventions §10, kind 4).
    """
    body = recorded_body(*case)
    body["pager"]["items_per_page"] = 50
    respx_mock.get(f"{API}/publication/{operation}").respond(json=body)
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_publication_details(agency_acronym=acronym)
    assert str(caught.value) == (
        f"ESMIS answered page 0 of GET /api/v1/publication/{operation} in pages of 50 items, "
        "where the walk counts 25: the walk would skip or repeat items, so it returns nothing; "
        f"pass page to read one page as upstream pages it.{look_up}"
    )
    assert caught.value.source == SOURCE
    assert len(sent_urls(newer_agency)) == (1 if look_up else 0)
    assert urls_sent(respx_mock)[-1] == f"{API}/publication/{operation}?page=0"


def test_get_publication(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("publication_find_by_identifier", "wasde")
    result = tasks.get_publication("wasde")
    (expected,) = recorded(PublicationResults, "publication_find_by_identifier", "wasde").results
    assert result.data == expected
    assert (result.data.id, result.data.identifier) == ("1659", ["wasde"])
    assert result.meta.endpoint == "esmis_api_publication_findByIdentifier"
    assert result.meta.request == {"publication_identifier": "wasde"}
    assert (result.meta.total, result.meta.vintage, result.meta.published_at) == (None,) * 3
    assert sent_urls(route) == [f"{API}/publication/findByIdentifier/wasde"]


@pytest.mark.parametrize(
    ("publication_id", "identifier"),
    [(1659, "wasde"), (654, "Market Trade Economic Division/SSS-yearbook")],
    ids=["1659", "654"],
)
def test_get_publication_by_its_number(
    replay_fixture: ReplayFixture, publication_id: int, identifier: str
) -> None:
    """654 is the one publication that no lookup by identifier reaches
    (``docs/upstream/OBSERVED.md``, "An identifier carrying ``/`` cannot be looked up")."""
    route = replay_fixture("publication_find_by_id", str(publication_id))
    result = tasks.get_publication(publication_id=publication_id)
    case = ("publication_find_by_id", str(publication_id))
    assert [result.data] == recorded(PublicationResults, *case).results
    assert (result.data.id, result.data.identifier) == (str(publication_id), [identifier])
    assert result.meta.endpoint == "esmis_api_publication_findById"
    assert result.meta.request == {"publication_id": publication_id}
    assert (result.meta.total, result.meta.vintage, result.meta.published_at) == (None,) * 3
    assert sent_urls(route) == [f"{API}/publication/findById/{publication_id}"]


def test_a_publication_by_an_unknown_number_is_not_found(replay_fixture: ReplayFixture) -> None:
    """ESMIS answers an unknown number with HTTP 404 on both lookups, where it answers an
    unknown identifier with nothing (``docs/upstream/OBSERVED.md``, "Absence answers differ per
    lookup"), so ``list_releases`` refuses the one and lists nothing for the other."""
    publication = replay_fixture("publication_find_by_id", "unknown")
    releases = replay_fixture("release_find_by_pub_id", "unknown")
    with pytest.raises(NotFoundError) as caught:
        tasks.get_publication(publication_id=99999999)
    assert str(caught.value) == (
        "ESMIS has no record at GET /api/v1/publication/findById/99999999 (HTTP 404)"
    )
    with pytest.raises(NotFoundError) as caught:
        tasks.list_releases(publication_id=999999999)
    assert str(caught.value) == (
        "ESMIS has no record at GET /api/v1/release/findByPubId/999999999 (HTTP 404)"
    )
    assert len(sent_urls(publication)) == len(sent_urls(releases)) == 1


ONE_OF_TWO: dict[str, tuple[str, str, str]] = {
    "get_agency": ("agency_acronym", "WAOB", "agency_id"),
    "get_publication": ("publication_identifier", "wasde", "publication_id"),
    "list_releases": ("publication_identifier", "wasde", "publication_id"),
}
"""Each task that takes one of two keys of its record: the text's name with a value, and the
number's name."""


@pytest.mark.parametrize("task", ONE_OF_TWO)
def test_none_or_both_of_the_two_keys_is_refused_before_any_request(
    respx_mock: respx.MockRouter, task: str
) -> None:
    text, value, number = ONE_OF_TWO[task]
    for keys, given in (({}, "neither was given"), ({text: value, number: 3}, "both were given")):
        with pytest.raises(InvalidRequestError) as caught:
            getattr(tasks, task)(**keys)
        assert str(caught.value) == (
            f"pass exactly one of {text} and {number}: {given}. {NOTHING_SENT}"
        )
        assert caught.value.source == SOURCE
    assert respx_mock.calls.call_count == 0


BY_POSITION_A_NUMBER: dict[str, tuple[Callable[[], object], str, str, int]] = {
    "get_publication": (
        lambda: UNTYPED.get_publication(1659),
        "publication_identifier",
        "publication_id",
        1659,
    ),
    "list_releases": (
        lambda: UNTYPED.list_releases(1659, page=0),
        "publication_identifier",
        "publication_id",
        1659,
    ),
    "get_agency": (lambda: UNTYPED.get_agency(3), "agency_acronym", "agency_id", 3),
}
"""A number passed by position, where the identifier or the acronym stands, as in 0.4.0: each
call, the argument it fills, the keyword the number goes by and the number."""


@pytest.mark.parametrize("task", BY_POSITION_A_NUMBER)
def test_a_number_by_position_is_refused_before_any_request(
    respx_mock: respx.MockRouter, task: str
) -> None:
    """A number goes by its keyword alone (https://github.com/xippios/sdk-usda-esmis/issues/88),
    so the first argument is the text that 0.4.0 took there, never read as the number."""
    call, text, number, value = BY_POSITION_A_NUMBER[task]
    with pytest.raises(InvalidRequestError) as caught:
        call()
    assert type(caught.value) is InvalidRequestError, "no code was checked"
    assert str(caught.value) == (
        f"{text} ({value!r}) is not a text. {NOTHING_SENT} A number goes by its name, {number}."
    )
    assert caught.value.source == SOURCE
    assert respx_mock.calls.call_count == 0


def test_get_publication_refuses_an_identifier_that_two_publications_share(
    replay_fixture: ReplayFixture,
) -> None:
    """ESMIS answers ``AMS_1045`` with publications 1443 and 2064, its pager counting 2
    (``docs/upstream/OBSERVED.md``, "An identifier that two publications share answers both")."""
    route = replay_fixture("publication_find_by_identifier", SHARED)
    publications = recorded(PublicationResults, "publication_find_by_identifier", SHARED)
    assert [publication.id for publication in publications.results] == ["1443", "2064"]
    with pytest.raises(InvalidRequestError) as caught:
        tasks.get_publication("AMS_1045")
    assert str(caught.value) == (
        "ESMIS answered GET /api/v1/publication/findByIdentifier/AMS_1045 with 2 publications, "
        "1443 and 2064, so the identifier names no one publication and none is returned; pass "
        "publication_id=1443 or publication_id=2064 in its place."
    )
    assert caught.value.source == SOURCE
    assert sent_urls(route) == [f"{API}/publication/findByIdentifier/AMS_1045"]


def test_get_publication_unknown_is_not_found(replay_fixture: ReplayFixture) -> None:
    replay_fixture("publication_find_by_identifier", "unknown")
    with pytest.raises(NotFoundError) as caught:
        tasks.get_publication("xippios-no-such-identifier")
    message = str(caught.value)
    assert "'xippios-no-such-identifier'" in message
    assert "GET /api/v1/publication/findByIdentifier/xippios-no-such-identifier" in message
    assert message.endswith(SEARCH_BY_KEYWORD), "names the task and its tool (conventions §8)"
    assert BASE_URL not in message, "a message names the path, never the host"


def test_get_publication_with_a_slash_is_refused(replay_fixture: ReplayFixture) -> None:
    replay_fixture("publication_find_by_identifier", "with_slash")
    with pytest.raises(InvalidRequestError, match="encoded slash") as caught:
        tasks.get_publication(SLASHED)
    message = str(caught.value)
    assert "Pass the publication's number as publication_id" in message
    named = re.findall(r"\b(?:list|get|search|download)_[a-z_]+", message)
    assert named == ["list_publications"], "a lookup that a task has, and no other"


def test_list_releases_with_a_slash_is_refused(replay_fixture: ReplayFixture) -> None:
    """The release lookup meets the web server's refusal as the publication lookup does."""
    route = replay_fixture("release_find_by_identifier", "with_slash")
    with pytest.raises(InvalidRequestError, match="encoded slash") as caught:
        tasks.list_releases(SLASHED, page=0)
    assert "/api/v1/release/findByIdentifier/" in str(caught.value)
    assert "Pass the publication's number as publication_id" in str(caught.value)
    assert caught.value.source == SOURCE
    assert len(sent_urls(route)) == 1


def test_an_identifier_with_a_space_is_looked_up_as_any_other(
    replay_fixture: ReplayFixture,
) -> None:
    quoted = "Market%20and%20Trade%20Economics%20Division"
    publication = replay_fixture("publication_find_by_identifier", "with_space")
    releases = replay_fixture("release_find_by_identifier", "with_space")
    found = tasks.get_publication(SPACED)
    assert (found.data.id, found.data.identifier) == ("627", ["PEO", SPACED])
    listed = tasks.list_releases(SPACED, page=0)
    assert listed.data == releases_of("with_space")
    assert (len(listed.data), listed.meta.total, listed.meta.notes) == (12, 12, [])
    assert sent_urls(publication) == [f"{API}/publication/findByIdentifier/{quoted}"]
    assert sent_urls(releases) == [f"{API}/release/findByIdentifier/{quoted}?page=0"]


def test_the_texts_on_a_slash_name_the_number() -> None:
    """Each text of an argument that asks for an identifier without ``/`` names
    ``publication_id``, the way to any publication, 654 among them, whose one identifier
    holds a ``/``, as the packaged table counts it."""
    for task in (tasks.get_publication, tasks.list_releases):
        arguments = (task.__doc__ or "").split("Args:")[1]
        identifier = arguments.split("publication_identifier:")[1].split("publication_id:")[0]
        assert "without ``/``" in identifier, task.__name__
        assert "``publication_id``" in identifier, task.__name__
        assert "``654``" in arguments.split("publication_id:")[1], task.__name__


def test_list_releases_one_page(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("release_find_by_identifier", "wasde_page0", match_params=["page"])
    result = tasks.list_releases("wasde", page=0)
    assert result.data == releases_of("wasde_page0")
    assert result.meta.endpoint == "esmis_api_release_findByIdentifier"
    assert result.meta.request == {"publication_identifier": "wasde", "page": 0}
    assert result.meta.total == 703, "upstream's count for the whole publication"
    assert (result.meta.vintage, result.meta.published_at) == (None, None)
    assert sent_urls(route) == [f"{WASDE_RELEASES}?page=0"]


def test_list_releases_by_the_publication_s_number(replay_fixture: ReplayFixture) -> None:
    """WASDE by its number: the releases that its identifier lists, from the other operation."""
    route = replay_fixture("release_find_by_pub_id", "1659_page0", match_params=["page"])
    result = tasks.list_releases(publication_id=1659, page=0)
    assert result.data == recorded_releases("release_find_by_pub_id", "1659_page0")
    assert result.data == releases_of("wasde_page0")
    assert result.meta.endpoint == "esmis_api_release_findByPubId"
    assert result.meta.request == {"publication_id": 1659, "page": 0}
    assert (result.meta.total, result.meta.notes) == (703, [])
    assert sent_urls(route) == [f"{API}/release/findByPubId/1659?page=0"]


def test_list_releases_of_publication_654(replay_fixture: ReplayFixture) -> None:
    """A walk by number, on the publication that no identifier reaches: three releases on one
    page, which upstream's count ends."""
    route = replay_fixture("release_find_by_pub_id", "654_page0", match_params=["page"])
    result = tasks.list_releases(publication_id=654)
    assert [release.id for release in result.data] == ["339342", "339343", "339344"]
    assert result.meta.request == {"publication_id": 654}
    assert result.meta.total == 3
    assert sent_urls(route) == [f"{API}/release/findByPubId/654?page=0"]


def test_a_walk_by_number_answers_a_release_once_for_each_agency_as_its_page_does(
    replay_fixture: ReplayFixture,
) -> None:
    """Publication 1443's whole list is release 794730, which ESMIS prints for ``AMS-DA`` and
    for ``AMS``: the walk answers both rows, as many as upstream counts, and ``page=0`` the
    same two (https://github.com/xippios/sdk-usda-esmis/issues/93)."""
    route = replay_fixture("release_find_by_pub_id", "1443_page0", match_params=["page"])
    walked = tasks.list_releases(publication_id=1443)
    assert rows_of(walked.data) == [("794730", "AMS-DA"), ("794730", "AMS")]
    assert walked.meta.total == 2
    assert walked.data == tasks.list_releases(publication_id=1443, page=0).data
    assert sent_urls(route) == [f"{API}/release/findByPubId/1443?page=0"], "once, then the cache"


def test_list_releases_by_number_keeps_the_two_publications_of_a_shared_identifier_apart(
    replay_fixture: ReplayFixture,
) -> None:
    """``AMS_1045`` lists the releases of 1443 and 2064 in one list, and each number its own
    alone: both together hold the 706 rows of the shared list (``docs/upstream/OBSERVED.md``,
    "An identifier that two publications share answers both")."""
    replay_fixture("release_find_by_pub_id", "1443_page0", match_params=["page"])
    replay_fixture("release_find_by_pub_id", "2064_page0", match_params=["page"])
    first = tasks.list_releases(publication_id=1443, page=0)
    second = tasks.list_releases(publication_id=2064, page=0)
    assert {tuple(release.identifier) for release in first.data} == {("AMS_1045",)}
    assert {tuple(release.identifier) for release in second.data} == {("MD_DA530", "AMS_1045")}
    assert (first.meta.total, second.meta.total) == (2, 704)


def test_a_walk_by_number_keeps_the_bound_and_the_stop_rule(replay_fixture: ReplayFixture) -> None:
    """WASDE by its number: without ``since`` its 29 pages are refused after the first request,
    and from a ``since`` after page 0's newest release, of 2026-10-09, the walk ends there."""
    route = replay_fixture("release_find_by_pub_id", "1659_page0", match_params=["page"])
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_releases(publication_id=1659)
    assert str(caught.value) == (
        "the walk needs more than the 24 pages that one call fetches: upstream counts 703 "
        "records on 29 pages of 25, and the walk reached page 1 of 29 after 1 request. It "
        "returns nothing; pass page to fetch one page at a time."
    )
    result = tasks.list_releases(publication_id=1659, since=date(2026, 10, 10))
    assert (result.data, result.meta.total, result.meta.notes) == ([], 703, [])
    assert result.meta.request == {"publication_id": 1659, "since": date(2026, 10, 10)}
    assert sent_urls(route) == [f"{API}/release/findByPubId/1659?page=0"], "once, then the cache"


def test_a_walk_by_number_refuses_a_page_of_another_size(respx_mock: respx.MockRouter) -> None:
    """NOT RECORDED: page 0 of ``release_find_by_pub_id`` for 654 as recorded on 2026-12-03, its
    pager's ``items_per_page`` changed in memory from 25 to 50, a form upstream was not seen to
    send (conventions §10, kind 4): the refusal names the request by the number."""
    body = recorded_body("release_find_by_pub_id", "654_page0")
    body["pager"]["items_per_page"] = 50
    respx_mock.get(f"{API}/release/findByPubId/654").respond(json=body)
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_releases(publication_id=654)
    assert str(caught.value).startswith(
        "ESMIS answered page 0 of GET /api/v1/release/findByPubId/654 in pages of 50 items"
    )


def test_list_releases_writes_no_note_for_a_number_without_releases(
    respx_mock: respx.MockRouter,
) -> None:
    """An unknown number is a 404, so the empty list says that the publication has no release,
    and the note on an unknown identifier stays out.

    NOT RECORDED: page 0 of ``release_find_by_pub_id`` for 654 as recorded on 2026-12-03, its
    releases and its counts taken out in memory, a form upstream was not seen to send
    (conventions §10, kind 4).
    """
    body = recorded_body("release_find_by_pub_id", "654_page0")
    body["results"] = []
    body["pager"] |= {"total_pages": 0, "total_results": 0}
    respx_mock.get(f"{API}/release/findByPubId/654").respond(json=body)
    result = tasks.list_releases(publication_id=654)
    assert (result.data, result.meta.total, result.meta.notes) == ([], 0, [])


def test_list_releases_answers_a_page_of_a_shared_identifier_as_esmis_lists_it(
    replay_fixture: ReplayFixture,
) -> None:
    """A page given is answered as upstream sends it (decision 6 of
    https://github.com/xippios/sdk-usda-esmis/pull/66): for ``AMS_1045`` the releases of both
    its publications, a release listed once for each agency acronym of its publication, so
    the page's 25 rows hold twelve releases twice and the last, 420688, once
    (``docs/upstream/OBSERVED.md``, "An identifier that two publications share answers
    both")."""
    case = f"{SHARED}_page0"
    route = replay_fixture("release_find_by_identifier", case, match_params=["page"])
    result = tasks.list_releases("AMS_1045", page=0)
    assert result.data == releases_of(case)
    assert len(result.data) == 25
    rows = Counter(release.id for release in result.data)
    assert sorted(rows.values()) == [1] + [2] * 12, "twelve releases twice, one once"
    assert [id_ for id_, count in rows.items() if count == 1] == ["420688"]
    assert result.data[-1].id == "420688", "in the page's last row"
    assert [(release.id, release.agency_acronym) for release in result.data[:2]] == [
        ("794730", "AMS"),
        ("794730", "AMS-DA"),
    ]
    assert result.data[0].identifier == ["AMS_1045"], "publication 1443's identifier"
    assert {tuple(release.identifier) for release in result.data[2:]} == {
        ("MD_DA530", "AMS_1045")
    }, "publication 2064's identifiers"
    assert result.meta.total == 706, "upstream's count of rows, both publications' together"
    assert result.meta.notes == []
    assert result.meta.request == {"publication_identifier": "AMS_1045", "page": 0}
    assert sent_urls(route) == [f"{API}/release/findByIdentifier/AMS_1045?page=0"]


def test_list_releases_walks_to_the_first_page_whose_newest_release_is_before_since(
    replay_fixture: ReplayFixture,
) -> None:
    routes = [
        replay_fixture("release_find_by_identifier", case, match_params=["page"])
        for case in NOVEMBER[:3]
    ]
    since = date(2024, 1, 1)
    result = tasks.list_releases("wasde", since=since)
    walked = [release for case in NOVEMBER[:3] for release in releases_of(case)]
    assert result.data == [release for release in walked if printed_date(release) >= since]
    assert len(result.data) == 34
    assert (result.data[0].id, result.data[-1].id) == ("796142", "95494")
    assert printed_date(result.data[-1]) == date(2024, 1, 12)
    assert result.meta.request == {"publication_identifier": "wasde", "since": since}
    assert result.meta.total == 704, "may exceed len(data) after the date filter"
    # Page 1's oldest release (2022-09-12) is before since, its newest (2024-09-12) is not:
    # the walk goes on. Page 2's newest (2022-08-12) is before since: the walk ends there,
    # one page past the last release it keeps, with no request for page 3.
    assert [sent_urls(route) for route in routes] == [
        [f"{WASDE_RELEASES}?page={page}"] for page in range(3)
    ]


def test_a_walk_from_since_reaches_the_releases_past_the_pages_out_of_place(
    replay_fixture: ReplayFixture,
) -> None:
    """WASDE's pages 3 and 4 hold older releases out of place, so their oldest are dated
    before 2015-10-01 while pages 4 to 6 still list releases from then on, the October 2015
    WASDE on page 6 (https://github.com/xippios/sdk-usda-esmis/issues/67). The walk ends at
    page 7, the first whose newest release (2014-02-10) is dated before ``since``."""
    routes = [
        replay_fixture("release_find_by_identifier", case, match_params=["page"])
        for case in NOVEMBER
    ]
    since = date(2015, 10, 1)
    result = tasks.list_releases("wasde", since=since)
    walked = [release for case in NOVEMBER for release in releases_of(case)]
    assert result.data == [release for release in walked if printed_date(release) >= since]
    assert len(result.data) == 135
    october = [release for release in result.data if printed_date(release) < date(2015, 11, 1)]
    assert [(release.id, printed_date(release)) for release in october] == [
        ("95595", date(2015, 10, 9))
    ]
    assert result.meta.total == 704
    assert [sent_urls(route) for route in routes] == [
        [f"{WASDE_RELEASES}?page={page}"] for page in range(8)
    ]


def test_a_walk_from_since_is_refused_where_24_pages_do_not_end_it(
    replay_fixture: ReplayFixture,
) -> None:
    """A walk from ``since`` runs its stop rule, so core refuses it at the bound, not before.

    NOT RECORDED at pages 8 to 23: ``release_find_by_identifier/wasde_2026_11_27_page7.json``
    replayed at its own path for the other pages, where its newest release, dated 2014-02-10,
    never ends a walk from 1982-02-11, a test that asserts what was sent and the refusal
    (conventions §10, kind 3). On WASDE's whole list page 23's newest release is dated
    1982-02-11, so such a walk needs a 25th page (``docs/upstream/OBSERVED.md``, "A
    publication's releases come newest first page by page").
    """
    routes = [
        replay_fixture("release_find_by_identifier", case, match_params=["page"])
        for case in NOVEMBER[:7]
    ]
    rest = replay_fixture("release_find_by_identifier", NOVEMBER[7])
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_releases("wasde", since=date(1982, 2, 11))
    assert str(caught.value) == (
        "the walk needs more than the 24 pages that one call fetches: upstream counts 704 "
        "records on 29 pages of 25, and the walk reached page 24 of 29 after 24 requests. It "
        "returns nothing; pass page to fetch one page at a time."
    )
    assert caught.value.source == SOURCE
    assert [url for route in routes for url in sent_urls(route)] + sent_urls(rest) == [
        f"{WASDE_RELEASES}?page={page}" for page in range(24)
    ]


def test_no_recorded_page_lists_a_release_after_the_newest_of_a_page_before_it() -> None:
    """The order the walk of ``list_releases`` from ``since`` relies on, on the pages recorded.

    Each page's newest release is dated before the newest of the page before it, while pages
    3 and 4 are out of date order: 95866 of 1995-01-31 stands on page 3 among releases of
    2019, and page 4 opens with eighteen of 2002 to 2006 (``docs/upstream/OBSERVED.md``, "A
    publication's releases come newest first page by page").
    """
    pages = [[printed_date(release) for release in releases_of(case)] for case in NOVEMBER]
    newest = [max(dates) for dates in pages]
    assert all(later < earlier for earlier, later in pairwise(newest))
    in_order = [dates == sorted(dates, reverse=True) for dates in pages]
    assert in_order == [True, True, True, False, False, True, True, True]
    assert date(1995, 1, 31) in pages[3]
    assert {day.year for day in pages[4][:18]} <= set(range(2002, 2007))
    assert {day.year for day in pages[4][18:]} == {2018}


def test_the_description_of_list_releases_names_its_rule_and_the_dates_it_cannot_walk() -> None:
    """The tool's description says where a walk from ``since`` ends, and the text of ``since``
    which WASDE dates the bound leaves to ``page``, as ``docs/upstream/OBSERVED.md`` counts
    them under "A publication's releases come newest first page by page"."""
    description, arguments = (tasks.list_releases.__doc__ or "").split("Args:")
    flat = " ".join(description.split())
    assert "the first page whose newest release is dated before it" in flat
    assert "newest first" not in flat.split(".")[0], "the summary claims no order of the list"
    since = " ".join(arguments.split("since:")[1].split("until:")[0].split())
    assert "one page past the last release it keeps" in since
    assert "for a ``since`` before 1982-02-12" in since


def test_list_releases_keeps_the_printed_dates_between_since_and_until(
    replay_fixture: ReplayFixture,
) -> None:
    route = replay_fixture("release_find_by_identifier", "wasde_page0", match_params=["page"])
    second = replay_fixture("release_find_by_identifier", "wasde_page1", match_params=["page"])
    since, until = date(2025, 1, 1), date(2025, 12, 31)
    result = tasks.list_releases("wasde", since=since, until=until)
    assert [release.id for release in result.data] == [
        release.id
        for release in releases_of("wasde_page0")
        if since <= printed_date(release) <= until
    ]
    assert len(result.data) == 11
    assert {printed_date(release).year for release in result.data} == {2025}
    assert result.meta.request == {
        "publication_identifier": "wasde",
        "since": since,
        "until": until,
    }
    # Page 0's newest release (2026-10-09) is not before since, page 1's (2024-08-12) is:
    # two requests, and until ends nothing of the walk.
    assert sent_urls(route) == [f"{WASDE_RELEASES}?page=0"]
    assert sent_urls(second) == [f"{WASDE_RELEASES}?page=1"]


def test_list_releases_without_since_or_page_is_refused_past_the_bound(
    replay_fixture: ReplayFixture,
) -> None:
    """WASDE's 703 releases fill 29 pages, more than the 24 that one call fetches."""
    route = replay_fixture("release_find_by_identifier", "wasde_page0", match_params=["page"])
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_releases("wasde")
    assert str(caught.value) == (
        "the walk needs more than the 24 pages that one call fetches: upstream counts 703 "
        "records on 29 pages of 25, and the walk reached page 1 of 29 after 1 request. It "
        "returns nothing; pass page to fetch one page at a time."
    )
    assert caught.value.source == SOURCE
    assert tasks.WALK_PAGES == 24
    assert sent_urls(route) == [f"{WASDE_RELEASES}?page=0"], "one request, then the refusal"


def test_the_latest_release_is_the_first_row_of_page_zero(replay_fixture: ReplayFixture) -> None:
    """Page 0 of a publication's releases runs latest ``release_datetime`` first, and no later
    page lists a release dated after its newest, as observed."""
    replay_fixture("release_find_by_identifier", "wasde_page0", match_params=["page"])
    result = tasks.list_releases("wasde", page=0)
    assert result.data[0] == max(result.data, key=lambda release: release.release_datetime)
    assert result.data[0].id == "796099"
    assert result.meta.names == {"agency_acronym": WAOB}


def test_list_releases_unknown_identifier_is_empty(replay_fixture: ReplayFixture) -> None:
    """The empty list and a note that says what upstream counted, where upstream answers so."""
    route = replay_fixture("release_find_by_identifier", "unknown")
    result = tasks.list_releases("nope-nope")
    assert result.data == []
    assert result.meta.total == 0, "as the pager says"
    assert result.meta.notes == [
        "ESMIS counts no release for the identifier 'nope-nope', as it answers an identifier "
        f"it does not know; {SEARCH_BY_KEYWORD}."
    ]
    assert sent_urls(route) == [f"{API}/release/findByIdentifier/nope-nope?page=0"]


def test_list_releases_writes_no_note_where_upstream_counts_releases(
    replay_fixture: ReplayFixture,
) -> None:
    """A date filter that keeps no release is the package's own: upstream counted 703."""
    replay_fixture("release_find_by_identifier", "wasde_page0", match_params=["page"])
    result = tasks.list_releases("wasde", since=date(2026, 10, 10), until=date(2026, 10, 11))
    assert (result.data, result.meta.total, result.meta.notes) == ([], 703, [])


def test_list_releases_refuses_since_after_until(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("release_find_by_identifier", "wasde_page0")
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_releases("wasde", since=date(2026, 1, 1), until=date(2025, 1, 1))
    assert str(caught.value) == (
        f"since (2026-01-01) is after until (2025-01-01): no release can lie between them. "
        f"{NOTHING_SENT}"
    )
    assert sent_urls(route) == []


def test_list_recent_releases_one_page(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("release_find_all", "page0", match_params=["page"])
    result = tasks.list_recent_releases(page=0)
    assert result.data == recent_of("page0")
    assert len(result.data) == 25
    ids = [int(release.id) for release in result.data]
    assert ids == sorted(ids, reverse=True), "the latest catalogued first"
    assert result.meta.endpoint == "esmis_api_release_findAll"
    assert result.meta.request == {"page": 0}
    assert result.meta.total == 1542025, "upstream's count of every release"
    assert (result.meta.vintage, result.meta.published_at) == (None, None)
    assert sent_urls(route) == [f"{ALL_RELEASES}?page=0"]


def test_list_recent_releases_one_page_keeps_the_printed_dates_between_since_and_until(
    replay_fixture: ReplayFixture,
) -> None:
    route = replay_fixture("release_find_all", "page0", match_params=["page"])
    since, until = date(2026, 10, 20), date(2026, 10, 22)
    result = tasks.list_recent_releases(since=since, until=until, page=0)
    assert [release.id for release in result.data] == [
        release.id for release in recent_of("page0") if since <= printed_date(release) <= until
    ]
    assert len(result.data) == 8
    assert {printed_date(release) for release in result.data} == {
        date(2026, 10, 20),
        date(2026, 10, 21),
        date(2026, 10, 22),
    }
    assert result.meta.request == {"since": since, "until": until, "page": 0}
    assert result.meta.total == 1542025, "before the date filter"
    # page given: that page alone, whatever its dates.
    assert sent_urls(route) == [f"{ALL_RELEASES}?page=0"]


def test_list_recent_releases_walks_until_a_page_is_newest_more_than_14_days_before_since(
    replay_fixture: ReplayFixture,
) -> None:
    """The walk goes on past a page whose oldest release is before ``since``.

    The two pages were recorded a day apart, ``release_find_all/page0.json`` on 2026-10-27
    and ``page1.json`` on 2026-10-28: three releases catalogued in between moved 796100,
    796099 and 796098 from the end of page 0 to the head of page 1, so both pages list them.
    ``since`` lies after their dates (2026-10-09 and 2026-09-28), so the filter drops them,
    as it drops every release of page 1.
    """
    first = replay_fixture("release_find_all", "page0", match_params=["page"])
    second = replay_fixture("release_find_all", "page1", match_params=["page"])
    since = date(2026, 10, 24)
    result = tasks.list_recent_releases(since=since)
    walked = recent_of("page0") + recent_of("page1")
    assert result.data == [release for release in walked if printed_date(release) >= since]
    assert [release.id for release in result.data] == ["796124"]
    assert all(printed_date(release) >= since for release in result.data)
    assert result.meta.endpoint == "esmis_api_release_findAll"
    assert result.meta.request == {"since": since}
    assert result.meta.total == 1542028, "page 1's count, the last page fetched"
    assert result.meta.notes == [
        "The walk ended at page 1, the first page whose newest release is dated more than 14 "
        "days before since (2026-10-24); a release catalogued on a later page is not listed, "
        "and page reads it."
    ]
    # Page 0's oldest release (2026-09-28) is before since, where a rule on a page's oldest
    # would stop; its newest (2026-10-26) is not 14 days before since, so the walk goes on.
    # Page 1's newest (2026-10-09) is 15 days before since: the walk ends there, with no
    # request for page 2, which no route answers and the plugin refuses.
    assert sent_urls(first) == [f"{ALL_RELEASES}?page=0"]
    assert sent_urls(second) == [f"{ALL_RELEASES}?page=1"]


def test_a_walk_keeps_a_release_that_two_pages_list_once(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """NOT RECORDED: page 1 of ``release_find_all`` as recorded on 2026-10-28, its pager's
    ``total_results`` changed in memory to 50 so that the walk ends there by upstream's
    count, a form upstream was not seen to send (conventions §10, kind 4); page 0 is
    replayed as recorded. Both pages list 796100, 796099 and 796098: three releases
    catalogued between the two recordings moved them from the end of page 0 to the head of
    page 1, and the walk keeps each once."""
    first = replay_fixture("release_find_all", "page0", match_params=["page"])
    body = recorded_body("release_find_all", "page1")
    body["pager"]["total_results"] = 50
    second = respx_mock.get(ALL_RELEASES, params={"page": "1"}).respond(json=body)
    result = tasks.list_recent_releases(since=date(2026, 9, 28))
    ids = [release.id for release in result.data]
    for repeated in ("796100", "796099", "796098"):
        assert ids.count(repeated) == 1, repeated
    assert len(ids) == len(set(ids))
    assert result.meta.notes == ["The walk ended at the last page of esmis_api_release_findAll."]
    assert sent_urls(first) == [f"{ALL_RELEASES}?page=0"]
    assert sent_urls(second) == [f"{ALL_RELEASES}?page=1"]


def test_a_walk_of_the_catalog_answers_a_release_once_for_each_agency_as_its_pages_do(
    respx_mock: respx.MockRouter,
) -> None:
    """The 50 rows of the catalog's recorded pages 22 and 23 hold 26 releases, each for ``AMS``
    and for ``AMS-LPS`` but the first and the last, which the pages' edges cut: the walk
    answers every row, as the pages do (https://github.com/xippios/sdk-usda-esmis/issues/93)."""
    pages = [recorded_body("release_find_all", case)["results"] for case in CATALOG[-2:]]
    routes = serve_as_the_whole_catalog(respx_mock, *pages)
    result = tasks.list_recent_releases(since=date(2025, 9, 30))
    assert result.data == [release for case in CATALOG[-2:] for release in recent_of(case)]
    assert len(result.data) == result.meta.total == 50
    rows = Counter(release.id for release in result.data)
    assert Counter(rows.values()) == {2: 24, 1: 2}
    by_page = [tasks.list_recent_releases(page=page).data for page in range(2)]
    assert result.data == by_page[0] + by_page[1]
    assert [sent_urls(route) for route in routes] == [
        [f"{ALL_RELEASES}?page={page}"] for page in range(2)
    ], "once, then the cache"


def test_a_walk_keeps_a_row_that_two_pages_list_once_beside_the_release_s_other_row(
    respx_mock: respx.MockRouter,
) -> None:
    """A row catalogued between two requests moves page 0's last row to the head of page 1, as
    three moved between the recordings of 2026-10-27 and 2026-10-28: release 795616's row for
    ``AMS-LPS``, which both pages then list, is kept once, and its row for ``AMS`` beside it."""
    first, second = (recorded_body("release_find_all", case)["results"] for case in CATALOG[-2:])
    serve_as_the_whole_catalog(respx_mock, first, [first[-1], *second[:-1]])
    result = tasks.list_recent_releases(since=date(2025, 9, 30))
    assert result.data == recent_of(CATALOG[-2]) + recent_of(CATALOG[-1])[:-1]
    assert rows_of(result.data)[23:25] == [("795616", "AMS"), ("795616", "AMS-LPS")]
    assert (len(result.data), result.meta.total) == (49, 50), "upstream counts the row twice"


@pytest.mark.parametrize("name", ["list_releases", "list_recent_releases"])
def test_the_description_of_a_release_list_names_what_tells_a_release_s_rows_apart(
    name: str,
) -> None:
    """A release that ESMIS prints for several agencies is several records, alike but for one
    field, which the tool's description names
    (https://github.com/xippios/sdk-usda-esmis/issues/110)."""
    description = (getattr(tasks, name).__doc__ or "").split("Args:")[0]
    assert "``agency_acronym``" in description


@pytest.mark.parametrize(
    ("case", "since", "last"),
    [
        ("page0", date(2026, 11, 9), False),
        ("page0", date(2026, 11, 10), True),
        ("page0", date(2026, 10, 10), False),
        ("page1", date(2026, 10, 23), False),
        ("page1", date(2026, 10, 24), True),
    ],
)
def test_the_stop_rule_needs_a_page_newest_more_than_14_days_before_since(
    case: str, since: date, last: bool
) -> None:
    """Page 0's newest release is dated 2026-10-26, page 1's 2026-10-09.

    ``list_recent_releases`` ends its walk 14 days before ``since``: 14 days walks on, 15
    ends the walk; page 0's release of 2026-09-28, before 2026-10-10, ends nothing.
    """
    rule = tasks._newest_before(since - tasks.ORDER_TOLERANCE)
    assert rule(recent_of(case)) is last
    assert rule([]) is False, "an empty page ends the walk anyway"


@pytest.mark.parametrize(
    ("since", "last"),
    [(date(2020, 7, 11), True), (date(2020, 7, 10), False), (date(1995, 2, 1), False)],
)
def test_the_stop_rule_of_list_releases_reads_a_page_s_newest_release(
    since: date, last: bool
) -> None:
    """WASDE's page 3 as recorded, ``NOVEMBER[3]``, runs 2020-07-10 back to 2018-12-11 with
    three older releases out of place, 95866 of 1995-01-31 among them: its newest ends a walk
    from a later ``since``, and its oldest ends none."""
    assert tasks._newest_before(since)(releases_of(NOVEMBER[3])) is last
    assert tasks._newest_before(since)([]) is False, "an empty page ends the walk anyway"


def test_the_tolerance_covers_the_order_recorded() -> None:
    """On the first two pages of findAll recorded, no release is dated more than 14 days before
    one catalogued earlier, the gap the tolerance is taken from; what the walk relies on is the
    order of the pages (next test).
    """
    dated = {
        int(release.id): printed_date(release)
        for case in ("page0", "page1")
        for release in recent_of(case)
    }
    gaps = {
        later: max(
            (dated[earlier] - dated[later] for earlier in dated if earlier < later),
            default=timedelta(0),
        )
        for later in dated
    }
    largest = max(gaps.values())
    assert largest == timedelta(days=14) == tasks.ORDER_TOLERANCE, "796123 against 796122"
    assert {later for later, gap in gaps.items() if gap > timedelta(0)} == {796123, 796098}
    assert gaps[796098] == timedelta(days=9)


def test_no_recorded_page_of_the_catalog_lists_a_release_past_the_tolerance() -> None:
    """The order the walk of ``list_recent_releases`` from ``since`` relies on, on the pages
    recorded: no page lists a release dated even a day after the newest of a page before it,
    where the tolerance allows 14 (``docs/upstream/OBSERVED.md``, "``/release/findAll`` lists
    the highest id first"; https://github.com/xippios/sdk-usda-esmis/issues/29)."""
    pages = [recent_of(case) for case in CATALOG]
    assert dated_after_an_earlier_page(pages) == timedelta(0)
    assert timedelta(0) < tasks.ORDER_TOLERANCE
    newest = [max(printed_date(release) for release in page) for page in pages]
    assert newest[-2:] == [date(2025, 9, 30)] * 2, "the largest over the 24: the same day"


def test_a_walk_of_the_recorded_catalog_reaches_every_release_from_since_on(
    replay_fixture: ReplayFixture,
) -> None:
    """Five pages of one walk of ESMIS's, ``since`` the day of the October 2026 WASDE.

    The walk ends at page 4, the first whose newest release (2026-09-23) is dated more than 14
    days before ``since``, and none of the three pages recorded after it holds a release from
    ``since`` on. The releases of that day stand on two pages.
    """
    routes = [
        replay_fixture("release_find_all", case, match_params=["page"]) for case in CATALOG[:5]
    ]
    since = date(2026, 10, 9)
    result = tasks.list_recent_releases(since=since)
    first_eight = [release for case in CATALOG[:8] for release in recent_of(case)]
    assert result.data == [release for release in first_eight if printed_date(release) >= since]
    of_the_day = [
        sum(printed_date(release) == since for release in recent_of(case)) for case in CATALOG[:5]
    ]
    assert of_the_day == [0, 0, 3, 1, 0]
    assert result.meta.notes == [
        "The walk ended at page 4, the first page whose newest release is dated more than 14 "
        "days before since (2026-10-09); a release catalogued on a later page is not listed, "
        "and page reads it."
    ]
    assert [sent_urls(route) for route in routes] == [
        [f"{ALL_RELEASES}?page={page}"] for page in range(5)
    ]


def test_the_last_page_a_walk_reads_is_newer_than_the_migration() -> None:
    """No walk reaches ``CATALOG_ORDER_SINCE``: page 23, the last one it reads, lists releases
    dated after it alone, and a walk from that very day does not end there, so core refuses it
    at its 24th page and no such walk returns a short list."""
    last = recent_of(CATALOG[-1])
    assert CATALOG[-1].endswith(f"page{tasks.WALK_PAGES - 1}")
    assert min(printed_date(release) for release in last) > tasks.CATALOG_ORDER_SINCE
    ends = tasks._newest_before(tasks.CATALOG_ORDER_SINCE - tasks.ORDER_TOLERANCE)
    assert ends(last) is False


def test_a_page_of_the_catalog_lists_a_release_once_for_each_agency(
    replay_fixture: ReplayFixture,
) -> None:
    """ESMIS lists a release once for each agency acronym of its publication, and ids do not
    fall from row to row; a page given by number is answered as it is listed
    (``docs/upstream/OBSERVED.md``, "``/release/findAll`` lists the highest id first")."""
    case = CATALOG[-1]
    replay_fixture("release_find_all", case, match_params=["page"])
    result = tasks.list_recent_releases(page=23)
    assert result.data == recent_of(case)
    rows = Counter(release.id for release in result.data)
    assert Counter(rows.values()) == {2: 12, 1: 1}, "the page's end cuts the last one's rows"
    assert {release.agency_acronym for release in result.data} == {"AMS", "AMS-LPS"}
    ids = [int(release.id) for release in result.data]
    assert ids != sorted(ids, reverse=True)


def test_the_description_of_list_recent_releases_says_how_far_back_a_walk_reaches() -> None:
    """The 24 pages recorded in one walk span more than a year, where the description had
    estimated eleven months from two pages."""
    description = " ".join((tasks.list_recent_releases.__doc__ or "").split("Args:")[0].split())
    assert "96 attempts with the client's retries, about a year back." in description
    assert "an estimate" not in description


@pytest.mark.parametrize(("days", "reached"), [(0, True), (14, True), (15, False)])
def test_the_walk_reaches_a_release_up_to_the_tolerance_after_an_earlier_page(
    days: int, reached: bool
) -> None:
    """What the measure says of the stop rule, at the tolerance and a day past it.

    Page 1 as recorded is followed by a page whose one release is dated ``days`` after page
    1's newest. Each page is an input of the test, not an answer from ESMIS.
    """
    earlier = recent_of("page1")
    newest = max(release.release_datetime for release in earlier)
    late = earlier[-1].model_copy(update={"release_datetime": newest + timedelta(days=days)})
    assert dated_after_an_earlier_page([earlier, [late]]) == timedelta(days=days)
    assert (timedelta(days=days) <= tasks.ORDER_TOLERANCE) is reached
    ends = tasks._newest_before(printed_date(late) - tasks.ORDER_TOLERANCE)
    assert ends(earlier) is not reached, "a walk from the late release's date ends before it"


def test_the_bound_is_the_first_wasde_release_of_the_new_ids() -> None:
    """Below ESMIS's migration the ids do not follow the dates; above it they do.

    WASDE as recorded: the ids jump from 96171 (2025-06-12) to 791996 (2025-09-12); every
    old id is dated before the bound, and among them a higher id can carry an older date.
    """
    wasde = releases_of("wasde_page0") + releases_of("wasde_page1")
    wasde += recorded(ReleaseResults, "release_find_by_id", "95621").results
    dated = {int(release.id): printed_date(release) for release in wasde}
    new = {id_: day for id_, day in dated.items() if id_ >= 791996}
    old = {id_: day for id_, day in dated.items() if id_ < 791996}
    assert max(old) == 96171
    assert min(new) == 791996
    assert min(new.values()) == new[791996] == tasks.CATALOG_ORDER_SINCE
    assert max(old.values()) == dated[96169] == date(2025, 8, 12)
    by_id = [day for _, day in sorted(new.items(), reverse=True)]
    assert by_id == sorted(by_id, reverse=True), "the new ids follow the dates"
    assert [dated[id_].month for id_ in range(96165, 96172)] == [5, 4, 3, 2, 8, 7, 6]
    assert dated[95511] == date(2022, 8, 12)
    assert dated[95621] == date(2013, 8, 12)
    assert dated[95482] == date(2025, 1, 10), "a lower id with a later date than both"


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            {"since": date(2026, 10, 24), "until": date(2026, 10, 20)},
            "since (2026-10-24) is after until (2026-10-20)",
        ),
        (
            {"since": date(2026, 10, 24), "until": date(2026, 10, 20), "page": 0},
            "since (2026-10-24) is after until (2026-10-20)",
        ),
        ({"since": date(2025, 9, 11)}, "since (2025-09-11) is before 2025-09-12"),
        (
            {"since": date(2025, 9, 11), "until": date(2025, 9, 30)},
            "since (2025-09-11) is before 2025-09-12",
        ),
        (
            {"since": date(2025, 9, 11), "until": date(2025, 9, 1)},
            "since (2025-09-11) is after until (2025-09-01)",
        ),
    ],
    ids=[
        "since-after-until",
        "since-after-until-with-page",
        "since-before-the-bound",
        "since-before-the-bound-with-until",
        "since-after-until-before-the-bound",
    ],
)
def test_list_recent_releases_refuses_before_any_request(
    respx_mock: respx.MockRouter, arguments: dict[str, Any], message: str
) -> None:
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_recent_releases(**arguments)
    text = str(caught.value)
    assert text.startswith(message)
    assert f". {NOTHING_SENT} " in text or text.endswith(f". {NOTHING_SENT}")
    assert caught.value.source == SOURCE
    if message.endswith("is before 2025-09-12"):
        assert (
            "Use list_releases (over MCP, the tool usda_esmis_list_releases) for one "
            "publication's older releases, pass page"
        ) in text, "names the task and its tool (conventions §8)"
        assert "pass page to read older pages" in text
    assert respx_mock.calls.call_count == 0, "refused before any request"


def test_a_walk_from_since_is_refused_after_24_requests(replay_fixture: ReplayFixture) -> None:
    """A walk from ``since`` runs its stop rule, so core refuses it at the bound, not before.

    NOT RECORDED at pages 1 to 23: page 0 of ``release_find_all`` as recorded on 2026-10-27,
    replayed at its own path for the other pages, where its newest release, dated
    2026-10-26, never ends a walk from 2026-10-24, a test that asserts what was sent and the
    refusal (conventions §10, kind 3).
    """
    route = replay_fixture("release_find_all", "page0")
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_recent_releases(since=date(2026, 10, 24))
    assert str(caught.value) == (
        "the walk needs more than the 24 pages that one call fetches: upstream counts "
        "1,542,025 records on 61,681 pages of 25, and the walk reached page 24 of 61,681 after "
        "24 requests. It returns nothing; pass page to fetch one page at a time."
    )
    assert sent_urls(route) == [f"{ALL_RELEASES}?page={page}" for page in range(24)]


@pytest.mark.parametrize(
    "arguments", [{}, {"until": date(2026, 10, 23)}], ids=["neither", "until-alone"]
)
def test_list_recent_releases_without_since_is_refused_after_its_first_request(
    replay_fixture: ReplayFixture, arguments: dict[str, Any]
) -> None:
    """Without ``since`` the walk has no stop, and the catalog's 61,681 pages pass the bound.

    ``until`` bounds nothing of the walk, which starts at the newest catalogued release.
    """
    route = replay_fixture("release_find_all", "page0", match_params=["page"])
    with pytest.raises(InvalidRequestError) as caught:
        tasks.list_recent_releases(**arguments)
    assert str(caught.value) == (
        "the walk needs more than the 24 pages that one call fetches: upstream counts "
        "1,542,025 records on 61,681 pages of 25, and the walk reached page 1 of 61,681 after "
        "1 request. It returns nothing; pass page to fetch one page at a time."
    )
    assert sent_urls(route) == [f"{ALL_RELEASES}?page=0"]


@pytest.mark.parametrize("since", [date(2025, 9, 12), date(2025, 9, 11)])
def test_with_page_any_since_only_filters_the_page(
    replay_fixture: ReplayFixture, since: date
) -> None:
    """The bound is the walk's: with ``page`` given, ``since`` filters that page alone."""
    route = replay_fixture("release_find_all", "page0", match_params=["page"])
    result = tasks.list_recent_releases(since=since, page=0)
    assert result.data == recent_of("page0"), "every release of page 0 is dated after since"
    assert result.meta.request == {"since": since, "page": 0}
    assert sent_urls(route) == [f"{ALL_RELEASES}?page=0"]


def test_list_recent_releases_returns_esmis_s_test_releases(replay_fixture: ReplayFixture) -> None:
    """ESMIS's catalog lists test releases among the others, and the task returns them as listed.

    ``release_find_all/page0.json`` holds three, the identifier ``test`` and the title
    ``Test DDO`` (``docs/upstream/OBSERVED.md``, "``/release/findAll`` lists test releases"),
    and the tool's description names them (https://github.com/xippios/sdk-usda-esmis/issues/32).
    """
    replay_fixture("release_find_all", "page0")
    result = tasks.list_recent_releases(page=0)
    test = [(item.id, item.title) for item in result.data if item.identifier == ["test"]]
    assert test == [("796113", "Test DDO"), ("796105", "Test DDO"), ("796098", "Test DDO")]
    description = (tasks.list_recent_releases.__doc__ or "").split("Args:")[0]
    assert '``"test"``' in description
    assert '``"Test DDO"``' in description


@pytest.mark.anyio
async def test_the_walk_stops_at_total_pages_without_a_request_past_it() -> None:
    """A full last page ends the walk by upstream's count: no request for the page after.

    The pager of one full page is an input of the test, not an answer from ESMIS.
    """
    full = releases_of("wasde_page0")
    pager = Pager(current_page=0, items_per_page=25, total_pages=1, total_results=25)
    asked: list[int] = []

    async def fetch(offset: int) -> tuple[Sequence[Release], int | None]:
        asked.append(offset // tasks.PAGE_SIZE)
        return tasks._page(pager, full, 0, "GET /api/v1/release/findByIdentifier/wasde")

    items, total = await fetch_pages(
        fetch, page_size=tasks.PAGE_SIZE, most=tasks.WALK_PAGES, paging="page"
    )
    assert (items, total, asked) == (full, 25, [0])


def test_get_release(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("release_find_by_id", "796099")
    result = tasks.get_release(796099)
    (expected,) = recorded(ReleaseResults, "release_find_by_id", "796099").results
    assert result.data == expected
    assert result.data.release_datetime == datetime(2026, 10, 9, 12, 0, tzinfo=UTC)
    assert result.meta.endpoint == "esmis_api_release_findById"
    assert result.meta.vintage == "796099"
    assert (result.meta.published_at, result.meta.published_at_naive) == (OCTOBER_PRINTED, True)
    assert result.meta.request == {"release_id": 796099}
    assert result.meta.total is None
    assert result.meta.names == {"agency_acronym": WAOB}, "by the packaged agency list"
    assert result.meta.notes == [], "ESMIS prints the release for one agency"
    assert result.data.files == [
        f"{BASE_URL}/sites/default/release-files/796099/wasde1026.{kind}"
        for kind in ("pdf", "txt", "xls", "xml")
    ], "each file's URL, in upstream order"
    assert sent_urls(route) == [f"{API}/release/findById/796099"]


def test_get_release_names_the_other_agency_of_a_release_in_a_note(
    replay_fixture: ReplayFixture,
) -> None:
    """ESMIS answers the lookup of release 794730 with a row for ``AMS`` and one for
    ``AMS-DA``: the task answers the first as it stands, and the note names the other
    (https://github.com/xippios/sdk-usda-esmis/issues/118)."""
    route = replay_fixture("release_find_by_id", "794730")
    first, second = recorded_releases("release_find_by_id", "794730")
    assert rows_of([first, second]) == [("794730", "AMS"), ("794730", "AMS-DA")]
    result = tasks.get_release(794730)
    assert result.data == first
    assert result.meta.notes == [
        "ESMIS prints release 794730 once for each of its agencies: this answer is its row "
        "for AMS, and it is listed for AMS-DA too."
    ]
    assert result.meta.names == {"agency_acronym": {"AMS": "Agricultural Marketing Service"}}, (
        "the agency of the row answered (conventions §4)"
    )
    assert result.meta.total is None
    assert sent_urls(route) == [f"{API}/release/findById/794730"]


def test_get_release_names_every_other_agency_of_a_release(respx_mock: respx.MockRouter) -> None:
    """NOT RECORDED: ``release_find_by_id/794730.json`` as recorded on 2027-01-02, a third row
    added in memory under another agency and the pager's count with it, a form upstream was not
    seen to send (conventions §10, kind 4): no recorded release has more than two agencies."""
    body = recorded_body("release_find_by_id", "794730")
    body["results"].append(body["results"][0] | {"agency_acronym": "AMS-LPS"})
    body["pager"]["total_results"] = 3
    respx_mock.get(f"{API}/release/findById/794730").respond(json=body)
    (note,) = tasks.get_release(794730).meta.notes
    assert note.endswith("its row for AMS, and it is listed for AMS-DA and AMS-LPS too.")


def route_answer(task: str, params: dict[str, Any]) -> tuple[int, Any]:
    """The status and the body of the HTTP route of ``task``, whose request to ESMIS is replayed."""
    app = FastAPI()
    app.include_router(router)
    answer = TestClient(app).get(f"/{SOURCE}/{task}", params=params)
    return answer.status_code, answer.json()


def test_a_release_id_goes_in_as_it_came_out(replay_fixture: ReplayFixture, tmp_path: Path) -> None:
    """``Release.id`` is a text, which the tasks that take a release id read as the number."""
    replay_fixture("release_find_by_identifier", "wasde_page0", match_params=["page"])
    route = replay_fixture("release_find_by_id", "796099")
    replay_fixture("download_release_file", "wasde1026_txt")
    latest = tasks.list_releases("wasde", page=0).data[0]
    assert latest.id == "796099"
    assert tasks.get_release(latest.id) == tasks.get_release(796099)
    file = tasks.download_release_file(latest.id, dest=tmp_path / "wasde.txt", format="txt")
    assert (file.meta.vintage, file.meta.request["release_id"]) == ("796099", 796099)
    assert sent_urls(route) == [f"{API}/release/findById/796099"]


NUMBERS: dict[str, tuple[str, str, dict[str, Any], tuple[str, str]]] = {
    "get_release": ("release_id", "796099", {}, ("release_find_by_id", "796099")),
    "get_publication": ("publication_id", "1659", {}, ("publication_find_by_id", "1659")),
    "list_releases": (
        "publication_id",
        "654",
        {"page": 0},
        ("release_find_by_pub_id", "654_page0"),
    ),
    "get_agency": ("agency_id", "3", {}, ("agency_find_by_id", "3")),
}
"""Each task that takes a record's number: its argument, a record's ``id`` as ESMIS prints it,
what the call passes beside it, and the recording that answers."""


@pytest.mark.anyio
@pytest.mark.parametrize("task", NUMBERS)
async def test_the_tool_and_the_route_take_an_id_as_a_number_or_as_its_text(
    replay_fixture: ReplayFixture, task: str
) -> None:
    """One answer, ``meta.request`` included, whichever form goes in; the HTTP route reads
    every query parameter from a text (https://github.com/xippios/sdk-usda-esmis/issues/30)."""
    param, text, others, fixture = NUMBERS[task]
    replay_fixture(*fixture)
    direct = await getattr(tasks, f"{task}_async")(**{param: int(text)}, **others)
    expected = direct.model_dump(mode="json")
    assert expected["meta"]["request"] == {param: int(text), **others}
    assert await getattr(tasks, f"{task}_async")(**{param: text}, **others) == direct
    for value in (text, int(text)):
        arguments = {param: value, **others}
        payload = await mcp_call(server, f"usda_esmis_{task}", arguments)
        status, body = route_answer(task, arguments)
        assert status == 200
        for served in (payload, body):
            assert served["data"] == expected["data"]
            assert served["meta"]["request"] == expected["meta"]["request"]


@pytest.mark.anyio
@pytest.mark.parametrize("text", [" 796099 ", "0796099", "+796099", "796_099", "796099.0"])
async def test_the_tool_and_the_route_read_every_text_that_0_4_0_read(
    replay_fixture: ReplayFixture, text: str
) -> None:
    """The tool and the route of 0.4.0 took an integer, so pydantic read these texts as one, and
    a call that was answered stays answered (sdk-core ADR-0039, decision 1)."""
    route = replay_fixture("release_find_by_id", "796099")
    payload = await mcp_call(server, "usda_esmis_get_release", {"release_id": text})
    status, body = route_answer("get_release", {"release_id": text})
    assert status == 200
    assert payload["meta"]["request"] == body["meta"]["request"] == {"release_id": 796099}
    assert sent_urls(route) == [f"{API}/release/findById/796099"]


TEXTS_OF_LIST_RELEASES: dict[str, tuple[str, dict[str, Any]]] = {
    "null-page": ("null", {"page": 0}),
    "null-walk": ("null", {}),
    "null-since": ("null", {"since": date(2026, 1, 1)}),
    "null-spaced": (" null ", {"page": 0}),
    "array": ("[1]", {"page": 0}),
    "object": ("{}", {"page": 0}),
    "array-of-a-text": ('["wasde"]', {"page": 0}),
    "object-of-a-number": ('{"a": 1}', {"page": 0}),
}
"""Texts as ``publication_identifier`` of ``list_releases``, with what the call passes beside
each: eight that read as JSON ``null``, an array or an object, which 0.4.0's tool answered with
the empty list and its note. The empty text is ``SENT_FOR_THE_EMPTY_TEXT``'s."""

TEXTS_OF_GET_PUBLICATION = {
    "null": "null",
    "null-spaced": " null",
    "array": "[1]",
    "object": "{}",
}
"""Texts as ``publication_identifier`` of ``get_publication``: four that read as JSON, which
0.4.0's tool refused with ``NotFoundError`` after its request. The empty text is
``SENT_FOR_THE_EMPTY_TEXT``'s."""


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("text", "others"), TEXTS_OF_LIST_RELEASES.values(), ids=TEXTS_OF_LIST_RELEASES
)
async def test_list_releases_takes_every_text_as_the_identifier_as_0_4_0_did(
    replay_fixture: ReplayFixture, text: str, others: dict[str, Any]
) -> None:
    """The tool hands the text on as the identifier, as the route and Python do and as 0.4.0's
    tool did, so a call that was answered stays answered (sdk-core ADR-0039, decision 1). The
    MCP layer reads a text as JSON first unless the argument is typed ``str`` alone
    (https://github.com/xippios/sdk-usda-esmis/issues/103).

    NOT RECORDED at these identifiers: ``release_find_by_identifier/unknown.json``, ESMIS's
    answer to ``nope-nope``, served at each text's path, which the text gives its segment as
    ``nope-nope`` does, as ESMIS answers every identifier it does not know alike
    (``docs/upstream/OBSERVED.md``, "Absence answers differ per lookup"; conventions §10,
    kind 3).
    """
    url = f"{API}/release/findByIdentifier/{quote(text, safe='')}"
    route = replay_fixture("release_find_by_identifier", "unknown", url=url)
    direct = await tasks.list_releases_async(text, **others)
    assert (direct.data, direct.meta.total) == ([], 0)
    assert direct.meta.request == {"publication_identifier": text, **others}
    assert direct.meta.endpoint == "esmis_api_release_findByIdentifier"
    (note,) = direct.meta.notes
    assert note.startswith(f"ESMIS counts no release for the identifier {text!r}, ")
    expected = direct.model_dump(mode="json")["meta"]
    payload = await mcp_call(server, "usda_esmis_list_releases", expected["request"])
    status, body = route_answer("list_releases", expected["request"])
    assert status == 200
    for served in (payload, body):
        assert served["data"] == []
        assert served["meta"]["request"] == expected["request"]
        assert served["meta"]["notes"] == [note]
    assert sent_urls(route) == [f"{url}?page=0"], "one request, the cache answering the others"


@pytest.mark.anyio
@pytest.mark.parametrize("text", TEXTS_OF_GET_PUBLICATION.values(), ids=TEXTS_OF_GET_PUBLICATION)
async def test_get_publication_takes_every_text_as_the_identifier_as_0_4_0_did(
    replay_fixture: ReplayFixture, text: str
) -> None:
    """The tool hands the text on as the identifier and raises ``NotFoundError``, as the route
    and Python do and as 0.4.0's tool did, never ``InvalidRequestError``
    (https://github.com/xippios/sdk-usda-esmis/issues/103).

    NOT RECORDED at these identifiers: ``publication_find_by_identifier/unknown.json``, ESMIS's
    empty answer to an identifier it does not know, served at each text's path, which the text
    gives its segment as the recorded identifier does, as ESMIS answers every such identifier
    alike (``docs/upstream/OBSERVED.md``, "Absence answers differ per lookup"; conventions §10,
    kind 3).
    """
    path = f"/api/v1/publication/findByIdentifier/{quote(text, safe='')}"
    route = replay_fixture("publication_find_by_identifier", "unknown", url=f"{BASE_URL}{path}")
    refusal = (
        f"ESMIS has no publication with the identifier {text!r}: GET {path} answered no "
        f"result; {SEARCH_BY_KEYWORD}"
    )
    with pytest.raises(NotFoundError) as caught:
        await tasks.get_publication_async(text)
    assert str(caught.value) == refusal
    arguments = {"publication_identifier": text}
    assert await mcp_call_text(server, "usda_esmis_get_publication", arguments) == (
        f"error: NotFoundError: {refusal}"
    )
    status, body = route_answer("get_publication", arguments)
    assert (status, body["title"], body["detail"]) == (404, "NotFoundError", refusal)
    assert sent_urls(route) == [f"{BASE_URL}{path}"], "one request, the cache answering the others"


SENT_FOR_THE_EMPTY_TEXT: dict[str, tuple[dict[str, Any], str]] = {
    "list_releases": ({"page": 0}, f"{API}/release/findByIdentifier/?page=0"),
    "get_publication": ({}, f"{API}/publication/findByIdentifier/"),
}
"""Each task that takes ``publication_identifier``: what the call passes beside the empty text,
and the request it sends for it, whose path ends where the identifier's segment would stand."""


class Unanswered(Exception):
    """What a route raises in place of an answer, for a request whose answer no recording shows."""


@pytest.mark.anyio
@pytest.mark.parametrize("task", SENT_FOR_THE_EMPTY_TEXT)
async def test_the_empty_text_is_sent_as_the_identifier_as_0_4_0_sent_it(
    respx_mock: respx.MockRouter, task: str
) -> None:
    """Python, the tool and the route send the empty text as the identifier, as 0.4.0 did, so no
    text stands for the key left out (https://github.com/xippios/sdk-usda-esmis/issues/103).

    The test asserts what was sent and nothing else. The path holds no segment for the
    identifier, and no recording shows what ESMIS answers there, so the route raises
    ``Unanswered`` in place of an answer and none is served as ESMIS's
    (https://github.com/xippios/sdk-usda-esmis/issues/105).
    """
    others, sent = SENT_FOR_THE_EMPTY_TEXT[task]
    route = respx_mock.get(sent.partition("?")[0]).mock(side_effect=Unanswered)
    arguments = {"publication_identifier": "", **others}
    with pytest.raises(Unanswered):
        await getattr(tasks, f"{task}_async")(**arguments)
    async with Client(server) as mcp_client:
        tool_answer = await mcp_client.call_tool(f"usda_esmis_{task}", arguments)
    assert tool_answer.is_error, "the tool answers nothing either"
    with pytest.raises(Unanswered):
        route_answer(task, arguments)
    assert sent_urls(route) == [sent] * 3, "one request for each, no answer to cache"


BY_NUMBER_654: dict[str, tuple[dict[str, Any], tuple[str, str], str]] = {
    "get_publication": (
        {"publication_id": 654},
        ("publication_find_by_id", "654"),
        f"{API}/publication/findById/654",
    ),
    "list_releases": (
        {"publication_id": 654, "page": 0},
        ("release_find_by_pub_id", "654_page0"),
        f"{API}/release/findByPubId/654?page=0",
    ),
}
"""Each task called by publication 654's number: the arguments, the recording that answers and
the request it sends."""


@pytest.mark.anyio
@pytest.mark.parametrize("task", BY_NUMBER_654)
async def test_a_null_identifier_beside_the_number_is_the_identifier_left_out(
    replay_fixture: ReplayFixture, task: str
) -> None:
    """A client that writes a key it does not use as ``null`` calls by number as one that leaves
    the key out (https://github.com/xippios/sdk-usda-esmis/pull/104, finding 1); a route takes no
    ``null``, so its key is left out."""
    by_number, fixture, sent = BY_NUMBER_654[task]
    route = replay_fixture(*fixture)
    tool = f"usda_esmis_{task}"
    left_out = await mcp_call(server, tool, by_number)
    null = await mcp_call(server, tool, {"publication_identifier": None, **by_number})
    status, body = route_answer(task, by_number)
    assert status == 200
    assert null["data"] == left_out["data"] == body["data"]
    assert null["meta"]["request"] == left_out["meta"]["request"] == by_number
    assert sent_urls(route) == [sent], "one request, the cache answering the others"


@pytest.mark.anyio
@pytest.mark.parametrize("task", BY_NUMBER_654)
async def test_a_null_identifier_alone_is_refused_as_neither_key(
    respx_mock: respx.MockRouter, task: str
) -> None:
    """A ``null`` identifier without the number is the call that gives neither key."""
    text = await mcp_call_text(server, f"usda_esmis_{task}", {"publication_identifier": None})
    assert text == (
        "error: InvalidRequestError: pass exactly one of publication_identifier and "
        f"publication_id: neither was given. {NOTHING_SENT}"
    )
    assert respx_mock.calls.call_count == 0


@pytest.mark.parametrize("task", BY_NUMBER_654)
def test_the_mcp_layer_reads_the_identifier_as_a_text_alone(task: str) -> None:
    """The argument model that the MCP SDK builds from the task types the identifier ``str``
    alone, the validator of a ``null`` in its metadata, so that its reading of a text as JSON
    first keeps each text a text (https://github.com/xippios/sdk-usda-esmis/issues/103)."""
    metadata = func_metadata(getattr(tasks, task))
    assert metadata.arg_model.model_fields["publication_identifier"].annotation is str
    texts = {text for text, _ in TEXTS_OF_LIST_RELEASES.values()} | {
        *TEXTS_OF_GET_PUBLICATION.values(),
        "",
    }
    for text in sorted(texts):
        arguments = {"publication_identifier": text}
        assert metadata.pre_parse_json(arguments) == arguments, text


@pytest.mark.anyio
async def test_the_tools_publish_the_identifier_as_an_optional_text() -> None:
    """Both tools' schemas type the identifier a string, as 0.4.0's did, no longer required."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    for task in BY_NUMBER_654:
        schema = tools[f"usda_esmis_{task}"].input_schema
        published = dict(schema["properties"]["publication_identifier"])
        assert published.pop("description")
        assert published == {"default": None, "title": "Publication Identifier", "type": "string"}
        assert "publication_identifier" not in schema.get("required", [])


@pytest.mark.anyio
@pytest.mark.parametrize("text", ["abc", "", "796099.5", "wasde"])
@pytest.mark.parametrize("task", [*NUMBERS, "download_release_file"])
async def test_a_text_that_is_no_number_is_refused_before_any_request(
    respx_mock: respx.MockRouter, tmp_path: Path, task: str, text: str
) -> None:
    param = NUMBERS[task][0] if task in NUMBERS else "release_id"
    refusal = (
        f"{param} ({text!r}) is not a number. {NOTHING_SENT} Pass the id that the record "
        "prints, as a number or as its text."
    )
    arguments: dict[str, Any] = {param: text}
    if task in tasks.BULK_TASKS:
        arguments |= {"dest": tmp_path / "wasde1026.txt", "format": "txt"}
    with pytest.raises(InvalidRequestError) as caught:
        await getattr(tasks, f"{task}_async")(**arguments)
    assert str(caught.value) == refusal
    assert caught.value.source == SOURCE
    assert caught.value.__cause__ is None
    if task not in tasks.BULK_TASKS:
        assert await mcp_call_text(server, f"usda_esmis_{task}", arguments) == (
            f"error: InvalidRequestError: {refusal}"
        )
        status, body = route_answer(task, arguments)
        assert (status, body["title"], body["detail"]) == (422, "InvalidRequestError", refusal)
    assert respx_mock.calls.call_count == 0


def test_the_texts_of_the_numbers_name_both_forms() -> None:
    for task in (*NUMBERS, "download_release_file"):
        param = NUMBERS[task][0] if task in NUMBERS else "release_id"
        arguments = (getattr(tasks, task).__doc__ or "").split("Args:")[1]
        text = " ".join(arguments.split(f"{param}:")[1].split())
        assert "as a number or as its text" in text[:120], task


def test_the_files_of_a_release_are_get_release_s_answer() -> None:
    """No task lists a release's files beside ``get_release``, whose answer holds their URLs
    and whose ``Release.release_files()`` reads their names and formats in Python."""
    package = importlib.import_module(PACKAGE)
    assert "list_release_files" not in tasks.__all__
    assert "list_release_files" not in package.__all__
    assert not hasattr(tasks, "list_release_files")
    assert not hasattr(tasks, "list_release_files_async")


def test_a_second_call_within_the_cache_lifetime_sends_no_request(
    replay_fixture: ReplayFixture,
) -> None:
    """Core's response cache keeps every path for its default 300 s (sdk-core ADR-0061, 11)."""
    assert isinstance(_client.config.cache, MemoryCache)
    assert dict(_client.config.cache.lifetimes) == {"/": 300.0}
    route = replay_fixture("release_find_by_id", "796099")
    first = tasks.get_release(796099)
    second = tasks.get_release(796099)
    assert second.data == first.data
    assert second.meta.retrieved_at == first.meta.retrieved_at, "when the answer was stored"
    assert sent_urls(route) == [f"{API}/release/findById/796099"], "one request for two calls"


def test_get_release_unknown_is_not_found(replay_fixture: ReplayFixture) -> None:
    replay_fixture("release_find_by_id", "unknown")
    with pytest.raises(NotFoundError, match="HTTP 404"):
        tasks.get_release(999999999)


def test_release_files_reads_each_file_s_url_name_and_format() -> None:
    """``Release.release_files()`` on the release that ``get_release(796099)`` answers."""
    (release,) = recorded(ReleaseResults, "release_find_by_id", "796099").results
    assert release.release_files() == [
        ReleaseFile(
            url=f"{BASE_URL}/sites/default/release-files/796099/wasde1026.{kind}",
            name=f"wasde1026.{kind}",
            format=kind,
        )
        for kind in ("pdf", "txt", "xls", "xml")
    ]


AUGUST_2013 = [
    ("3t945q76s/bk128b299/g732d935k/ORIGwasde-08-12-2013.xls", "xls"),
    ("3t945q76s/bk128b299/rb68xc267/ORIGwasde-08-12-2013.pdf", "pdf"),
    ("3t945q76s/bk128b299/4t64gn45n/wasde-08-12-2013.pdf", "pdf"),
    ("3t945q76s/bk128b299/tx31qj070/ORIGwasde-08-12-2013.xml", "xml"),
    ("3t945q76s/bk128b299/41687h848/wasde-08-12-2013.xls", "xls"),
    ("3t945q76s/bk128b299/wm117p338/wasde-08-12-2013.xml", "xml"),
]
"""The files of release 95621, the WASDE of 2013-08-12, as recorded: paths under
``/sites/default/release-files/`` and formats, in upstream order, an original and a
revised file of each format."""
AUGUST_2013_LISTING = (
    "ORIGwasde-08-12-2013.xls (xls), ORIGwasde-08-12-2013.pdf (pdf), "
    "wasde-08-12-2013.pdf (pdf), ORIGwasde-08-12-2013.xml (xml), "
    "wasde-08-12-2013.xls (xls), wasde-08-12-2013.xml (xml)"
)
"""Release 95621's files as a refusal names them."""
READ_95621 = (
    "The release was read by GET /api/v1/release/findById/95621, and no file was requested."
)
"""What a refusal of a choice says was sent: the release lookup, and no file."""


def august_2013() -> Release:
    (release,) = recorded(ReleaseResults, "release_find_by_id", "95621").results
    return release


def august_2013_file(name: str) -> ReleaseFile:
    (path,) = [path for path, _ in AUGUST_2013 if path.endswith(f"/{name}")]
    return ReleaseFile.from_url(f"{BASE_URL}/sites/default/release-files/{path}")


def test_release_files_keep_an_original_and_a_revised_file_in_upstream_order() -> None:
    files = august_2013().release_files()
    assert files == [
        ReleaseFile(
            url=f"{BASE_URL}/sites/default/release-files/{path}",
            name=path.rsplit("/", 1)[-1],
            format=kind,
        )
        for path, kind in AUGUST_2013
    ]
    xml = [file.name for file in files if file.format == "xml"]
    assert xml == ["ORIGwasde-08-12-2013.xml", "wasde-08-12-2013.xml"]


def test_get_release_of_an_original_and_a_revised_file(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("release_find_by_id", "95621")
    result = tasks.get_release(95621)
    assert result.data == august_2013()
    assert result.meta.vintage == "95621"
    assert result.meta.published_at == datetime(2013, 8, 12, 12, 0)
    assert result.meta.published_at_naive
    assert result.meta.request == {"release_id": 95621}
    assert sent_urls(route) == [f"{API}/release/findById/95621"]


@pytest.mark.parametrize(
    ("format", "name", "chosen"),
    [
        ("xml", None, "ORIGwasde-08-12-2013.xml"),
        ("pdf", None, "ORIGwasde-08-12-2013.pdf"),
        (None, "wasde-08-12-2013.xml", "wasde-08-12-2013.xml"),
        (None, "ORIGwasde-08-12-2013.xls", "ORIGwasde-08-12-2013.xls"),
        ("xml", "wasde-08-12-2013.xml", "wasde-08-12-2013.xml"),
        ("xml", "ORIGwasde-08-12-2013.xml", "ORIGwasde-08-12-2013.xml"),
    ],
    ids=["format-first-xml", "format-first-pdf", "name", "name-orig", "both", "both-orig"],
)
def test_the_file_is_chosen_by_format_name_or_both(
    format: str | None, name: str | None, chosen: str
) -> None:
    assert tasks._select(august_2013(), format, name) == august_2013_file(chosen)


@pytest.mark.parametrize(
    ("format", "name", "message"),
    [
        (
            "pdf",
            "wasde-08-12-2013.xml",
            f"release 95621's file 'wasde-08-12-2013.xml' has the format 'xml', not 'pdf'. "
            f"{READ_95621} Pass format='xml' or leave format out.",
        ),
        (
            None,
            "wasde-08-12-2013.txt",
            f"release 95621 has no file named 'wasde-08-12-2013.txt'; its files: "
            f"{AUGUST_2013_LISTING}. {READ_95621}",
        ),
        (
            "xml",
            "WASDE-08-12-2013.xml",
            f"release 95621 has no file named 'WASDE-08-12-2013.xml'; its files: "
            f"{AUGUST_2013_LISTING}. {READ_95621}",
        ),
        (
            "txt",
            None,
            f"release 95621 has no 'txt' file; its formats: xls, pdf, xml. {READ_95621}",
        ),
    ],
    ids=["name-of-another-format", "unknown-name", "name-as-spelt", "no-such-format"],
)
def test_a_choice_the_release_cannot_serve_is_refused(
    format: str | None, name: str | None, message: str
) -> None:
    with pytest.raises(InvalidRequestError) as caught:
        tasks._select(august_2013(), format, name)
    assert str(caught.value) == message
    assert caught.value.source == SOURCE


RECORDED_RELEASES = [
    ("release_find_all", "page0"),
    ("release_find_all", "page1"),
    *(("release_find_all", case) for case in CATALOG),
    ("release_find_by_id", "796099"),
    ("release_find_by_id", "95621"),
    ("release_find_by_id", "794730"),
    ("release_find_by_identifier", "wasde_page0"),
    ("release_find_by_identifier", "wasde_page1"),
    *(("release_find_by_identifier", case) for case in NOVEMBER),
    ("release_find_by_identifier", f"{SHARED}_page0"),
    ("release_find_by_identifier", "with_space"),
    *(("release_find_by_pub_id", f"{number}_page0") for number in (654, 1443, 1659, 2064)),
]
"""Every recorded answer that lists releases with their files."""


@pytest.mark.parametrize(("endpoint", "case"), RECORDED_RELEASES)
def test_every_recorded_file_has_a_name_and_a_known_format(endpoint: str, case: str) -> None:
    for release in recorded_releases(endpoint, case):
        files = release.release_files()
        assert files == [ReleaseFile.from_url(url) for url in release.files]
        assert [file.url for file in files] == release.files, "verbatim, in upstream order"
        for file in files:
            assert file.url.endswith(f"/{file.name}")
            assert "/" not in file.name
            assert file.name.lower().endswith(f".{file.format}"), "AMS_1045.PDF among them"
            assert file.format in FORMATS, file.url


def test_the_texts_on_formats_give_examples_and_name_every_recorded_one() -> None:
    """The description of ``get_release`` and the docstring of ``ReleaseFile`` name every
    format a recording holds, and the description gives them as examples, so that no text
    reads as the whole list (https://github.com/xippios/sdk-usda-esmis/issues/76)."""
    recorded = {
        file.format
        for endpoint, case in RECORDED_RELEASES
        for release in recorded_releases(endpoint, case)
        for file in release.release_files()
    }
    assert recorded == FORMATS
    description = " ".join((tasks.get_release.__doc__ or "").split("Args:")[0].split())
    model = " ".join((ReleaseFile.__doc__ or "").split("Attributes:")[0].split())
    assert sorted(f for f in FORMATS if f'``"{f}"``' not in description) == []
    assert sorted(f for f in FORMATS if f"``{f}``" not in model) == []
    assert 'e.g. ``"pdf"``' in description, "examples, not the whole list"


JULY_2013 = [
    "R1wasde-07-11-2013.pdf",
    "wasde-07-11-2013.xml",
    "ORIGwasde-07-11-2013.xls",
    "wasde-07-11-2013.pdf",
    "R1wasde-07-11-2013.xls",
    "ORIGwasde-07-11-2013.pdf",
    "wasde-07-11-2013.xls",
]
"""The files of release 95622, the WASDE of 2013-07-11, in upstream order, as page 7 of
``NOVEMBER`` lists them: its first PDF is the revision ``R1``, its first XLS the original."""


def july_2013() -> Release:
    (release,) = [release for release in releases_of(NOVEMBER[7]) if release.id == "95622"]
    return release


def test_release_files_of_95622_list_a_revision_first() -> None:
    assert [file.name for file in july_2013().release_files()] == JULY_2013


@pytest.mark.parametrize(
    ("format", "name", "chosen"),
    [
        ("pdf", None, "R1wasde-07-11-2013.pdf"),
        ("xls", None, "ORIGwasde-07-11-2013.xls"),
        ("xml", None, "wasde-07-11-2013.xml"),
        *((None, name, name) for name in JULY_2013),
    ],
    ids=["format-pdf-revision", "format-xls-original", "format-xml", *JULY_2013],
)
def test_format_alone_takes_the_first_file_listed_and_name_any_other(
    format: str | None, name: str | None, chosen: str
) -> None:
    """``format`` alone takes the file ESMIS lists first, a revision or an original, and
    ``name`` reaches each file (https://github.com/xippios/sdk-usda-esmis/issues/77)."""
    assert tasks._select(july_2013(), format, name).name == chosen


@pytest.mark.parametrize(
    ("url", "name", "format"),
    [
        (WASDE_TXT, "wasde1026.txt", "txt"),
        (
            f"{BASE_URL}/sites/default/release-files/3t945q76s/bk128b299/wm117p338/"
            "wasde-08-12-2013.xml",
            "wasde-08-12-2013.xml",
            "xml",
        ),
        (f"{BASE_URL}/sites/default/release-files/1/REPORT.PDF", "REPORT.PDF", "pdf"),
        (f"{BASE_URL}/sites/default/release-files/1/latest", "latest", ""),
    ],
    ids=["recent-path", "hashed-path", "upper-case-extension", "no-extension"],
)
def test_release_file_from_url_reads_the_name_and_format(url: str, name: str, format: str) -> None:
    """The last path segment as printed; its extension lowercased, ``""`` without one."""
    assert ReleaseFile.from_url(url) == ReleaseFile(url=url, name=name, format=format)


type Download = Callable[[Path], Result[Downloaded]]
"""A call of the download, ``dest`` given."""

DOWNLOADS: list[tuple[Download, dict[str, Any]]] = [
    (lambda dest: tasks.download_release_file(796099, dest=dest, format="txt"), {"format": "txt"}),
    (
        lambda dest: tasks.download_release_file(796099, dest=dest, name="wasde1026.txt"),
        {"name": "wasde1026.txt"},
    ),
    (
        lambda dest: tasks.download_release_file(
            796099, dest=dest, format="txt", name="wasde1026.txt"
        ),
        {"format": "txt", "name": "wasde1026.txt"},
    ),
]
"""The file chosen by ``format``, by ``name`` and by both, each with what ``meta.request``
holds beside the release id and the URL."""


@pytest.mark.parametrize(("download", "chosen_by"), DOWNLOADS, ids=["format", "name", "both"])
def test_download_release_file(
    replay_fixture: ReplayFixture,
    tmp_path: Path,
    download: Download,
    chosen_by: dict[str, Any],
) -> None:
    release = replay_fixture("release_find_by_id", "796099")
    file = replay_fixture("download_release_file", "wasde1026_txt")
    recorded_file = load_fixture(FIXTURES / "download_release_file" / "wasde1026_txt.json").response
    dest = tmp_path / "wasde1026.txt"
    before = datetime.now(UTC)
    result = download(dest)
    after = datetime.now(UTC)
    assert isinstance(result.data, Downloaded)
    assert result.data.path == dest
    assert result.data.bytes == dest.stat().st_size == len(recorded_file.content) == 122378
    assert result.data.content_type == "text/plain"
    assert result.data.last_modified == "Fri, 09 Oct 2026 16:01:00 GMT"
    assert result.meta.endpoint == "wasde1026.txt", "the file's name as upstream prints it"
    assert result.meta.vintage == "796099"
    assert (result.meta.published_at, result.meta.published_at_naive) == (OCTOBER_PRINTED, True)
    assert result.meta.request == {"release_id": 796099, **chosen_by, "url": WASDE_TXT}
    assert result.meta.retrieved_at <= result.data.retrieved_at, "the older of the two times"
    assert_time_between(result.meta.retrieved_at, before, after)
    assert sent_urls(release) == [f"{API}/release/findById/796099"]
    assert sent_urls(file) == [WASDE_TXT]
    assert [path.name for path in tmp_path.iterdir()] == ["wasde1026.txt"], "no part file"


def test_a_download_dates_its_answer_by_the_older_release_lookup(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """A task that assembles several answers gives the oldest of their times (conventions
    §4): read within the cache's 300 s, the release lookup is the stored answer, whose time is
    before the file's (https://github.com/xippios/sdk-usda-esmis/issues/73)."""
    release = replay_fixture("release_find_by_id", "796099")
    replay_fixture("download_release_file", "wasde1026_txt")
    read = tasks.get_release(796099)
    result = tasks.download_release_file(796099, dest=tmp_path / "wasde1026.txt", format="txt")
    assert result.meta.retrieved_at == read.meta.retrieved_at, "when the lookup was stored"
    assert result.meta.retrieved_at < result.data.retrieved_at, "before the file was complete"
    assert sent_urls(release) == [f"{API}/release/findById/796099"], "one lookup, then the cache"


def test_download_release_file_refuses_a_format_the_release_lacks(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    replay_fixture("release_find_by_id", "796099")
    download = replay_fixture("download_release_file", "wasde1026_txt")
    with pytest.raises(InvalidRequestError) as caught:
        tasks.download_release_file(796099, dest=tmp_path / "wasde1026.zip", format="zip")
    assert str(caught.value) == (
        "release 796099 has no 'zip' file; its formats: pdf, txt, xls, xml. The release was "
        "read by GET /api/v1/release/findById/796099, and no file was requested."
    )
    assert sent_urls(download) == []
    assert list(tmp_path.iterdir()) == []


def test_download_release_file_refuses_neither_format_nor_name(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    release = replay_fixture("release_find_by_id", "796099")
    download = replay_fixture("download_release_file", "wasde1026_txt")
    with pytest.raises(InvalidRequestError) as caught:
        tasks.download_release_file(796099, dest=tmp_path / "wasde1026.txt")
    assert str(caught.value) == (
        f"name the file of release 796099 to download: pass format, name or both. "
        f"{NOTHING_SENT} get_release answers the release's files, and "
        "Release.release_files() reads their names and formats."
    )
    assert sent_urls(release) == [], "refused before the release is looked up"
    assert sent_urls(download) == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("dest", "message"),
    [
        (".", f"dest is a directory; name the file to write. {NOTHING_SENT}"),
        (
            "missing/wasde1026.txt",
            f"dest's directory does not exist; create it first. {NOTHING_SENT}",
        ),
    ],
    ids=["a-directory", "a-missing-directory"],
)
def test_a_bad_dest_is_refused_before_any_request(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    tmp_path: Path,
    dest: str,
    message: str,
) -> None:
    replay_fixture("release_find_by_id", "796099")
    replay_fixture("download_release_file", "wasde1026_txt")
    with pytest.raises(InvalidRequestError) as caught:
        tasks.download_release_file(796099, dest=tmp_path / dest, format="txt")
    assert str(caught.value) == message
    assert caught.value.source == SOURCE
    assert respx_mock.calls.call_count == 0, "refused before the release is looked up"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.anyio
@pytest.mark.parametrize("dest", [".", "missing/wasde1026.txt"], ids=["a-directory", "a-missing"])
async def test_a_bad_dest_is_refused_as_core_refuses_it(
    respx_mock: respx.MockRouter, tmp_path: Path, dest: str
) -> None:
    """The task's refusal of a directory or a missing directory is core's ``download``'s.

    The task checks ``dest`` by core's ``check_dest`` before the release lookup, the check
    that core's ``download`` makes before it sends, so a bad ``dest`` costs no request and
    is refused in core's words, ``Nothing was sent.`` among them.
    """
    with pytest.raises(InvalidRequestError) as by_core:
        await client.download(WASDE_TXT, tmp_path / dest)
    with pytest.raises(InvalidRequestError) as by_check:
        check_dest(tmp_path / dest, source=SOURCE)
    with pytest.raises(InvalidRequestError) as by_task:
        await tasks.download_release_file_async(796099, dest=tmp_path / dest, format="txt")
    assert str(by_task.value) == str(by_core.value) == str(by_check.value)
    assert str(by_task.value).endswith(NOTHING_SENT)
    assert by_task.value.source == by_core.value.source == SOURCE
    assert respx_mock.calls.call_count == 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.anyio
async def test_the_bulk_task_is_no_tool_and_no_route() -> None:
    bulk = tasks.BULK_TASKS
    assert bulk == {"download_release_file"}
    assert bulk <= set(tasks.__all__)
    tools = {tool.name for tool in await server.list_tools()}
    routes = {route.path for route in router.routes if isinstance(route, APIRoute)}
    for name in tasks.__all__:
        fn = getattr(tasks, name)
        served = name not in bulk
        assert (tool_name(SOURCE, fn) in tools) is served, name
        assert (f"/{SOURCE}/{name}" in routes) is served, name
    assert len(tools) == len(routes) == 9


type McpCase = tuple[str, dict[str, Any], list[tuple[str, str]], list[str], Callable[..., bool]]
"""A tool's task name, its arguments, the fixtures it needs, the URLs it sends, a check."""


def recorded_params(endpoint: str, case: str) -> list[str]:
    """The query parameters a recording was made with, which its replay then requires, so
    that each recorded page answers its own page alone."""
    return list(recorded_query(load_fixture(FIXTURES / endpoint / f"{case}.json")))


MCP_CASES: list[McpCase] = [
    (
        "list_agencies",
        {},
        [("agency_find_all", "all")],
        [f"{API}/agency/findAll"],
        lambda payload: len(payload["data"]) == 9,
    ),
    (
        "get_agency",
        {"agency_acronym": "WAOB"},
        [("agency_find_by_acronym", "waob")],
        [f"{API}/agency/findByAcronym/WAOB"],
        lambda payload: payload["data"]["id"] == "3",
    ),
    (
        "list_publications",
        {"agency_acronym": "WAOB", "status": "Active", "frequency": "Weekly"},
        [],
        [],
        lambda payload: (
            [row["id"] for row in payload["data"]] == ["1699"]
            and payload["meta"]["retrieved_at"] == PACKAGED_FETCHED
            and payload["meta"]["endpoint"] == "esmis_api_publication_findAll"
        ),
    ),
    (
        "list_publication_details",
        {"agency_acronym": "WAOB"},
        [("publication_find_by_agency", "waob_page0")],
        [f"{WAOB_PUBLICATIONS}?page=0"],
        lambda payload: (
            [row["id"] for row in payload["data"]] == ["1659", "1699"]
            and all(len(row) == 15 and row["keywords"] for row in payload["data"])
            and payload["meta"]["endpoint"] == "esmis_api_publication_findByAgency"
            and payload["meta"]["total"] == 2
        ),
    ),
    (
        "search_publications",
        {"query": "wasde"},
        [("publication_search", "wasde_page0")],
        [f"{API}/publication/search?query=wasde&page=0"],
        lambda payload: payload["meta"]["total"] == 7 and len(payload["data"]) == 7,
    ),
    (
        "get_publication",
        {"publication_identifier": "wasde"},
        [("publication_find_by_identifier", "wasde")],
        [f"{API}/publication/findByIdentifier/wasde"],
        lambda payload: payload["data"]["id"] == "1659",
    ),
    (
        "list_releases",
        {"publication_identifier": "wasde", "since": "2025-01-01"},
        [
            ("release_find_by_identifier", "wasde_page0"),
            ("release_find_by_identifier", "wasde_page1"),
        ],
        [f"{WASDE_RELEASES}?page=0", f"{WASDE_RELEASES}?page=1"],
        lambda payload: (
            len(payload["data"]) == 21
            and payload["meta"]["request"]
            == {"publication_identifier": "wasde", "since": "2025-01-01"}
        ),
    ),
    (
        "list_recent_releases",
        {"since": "2026-10-20", "page": 0},
        [("release_find_all", "page0")],
        [f"{ALL_RELEASES}?page=0"],
        lambda payload: (
            len(payload["data"]) == 13
            and payload["meta"]["endpoint"] == "esmis_api_release_findAll"
            and payload["meta"]["request"] == {"since": "2026-10-20", "page": 0}
            and payload["meta"]["total"] == 1542025
        ),
    ),
    (
        "get_release",
        {"release_id": 796099},
        [("release_find_by_id", "796099")],
        [f"{API}/release/findById/796099"],
        lambda payload: (
            payload["meta"]["vintage"] == "796099"
            and payload["meta"]["published_at"] == "2026-10-09T12:00:00"
            and payload["meta"]["published_at_naive"] is True
            and payload["meta"]["names"] == {"agency_acronym": WAOB}
            and [url.rsplit(".", 1)[-1] for url in payload["data"]["files"]]
            == ["pdf", "txt", "xls", "xml"]
        ),
    ),
]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("task", "arguments", "fixtures", "urls", "check"),
    MCP_CASES,
    ids=[case[0] for case in MCP_CASES],
)
async def test_every_tool_end_to_end(
    replay_fixture: ReplayFixture,
    task: str,
    arguments: dict[str, Any],
    fixtures: list[tuple[str, str]],
    urls: list[str],
    check: Callable[[Any], bool],
) -> None:
    routes = [
        replay_fixture(endpoint, case, match_params=recorded_params(endpoint, case))
        for endpoint, case in fixtures
    ]
    payload = await mcp_call(server, f"usda_esmis_{task}", arguments)
    assert payload["meta"]["source"] == SOURCE
    assert check(payload), payload["meta"]
    assert [url for route in routes for url in sent_urls(route)] == urls


@pytest.mark.anyio
async def test_the_list_publications_tool_returns_200_rows_with_the_caps_note(
    respx_mock: respx.MockRouter,
) -> None:
    payload = await mcp_call(server, "usda_esmis_list_publications", {})
    whole = tasks.list_publications()
    assert len(whole.data) == PUBLICATIONS
    assert payload["data"] == [row.model_dump(mode="json") for row in whole.data[:200]]
    assert payload["note"] == CAP_NOTE
    assert payload["meta"]["retrieved_at"] == PACKAGED_FETCHED
    assert respx_mock.calls.call_count == 0


@pytest.mark.anyio
async def test_the_list_publications_tool_follows_its_note_to_every_row(
    respx_mock: respx.MockRouter,
) -> None:
    """``AMS`` lists 2,008 publications: the note's ``offset`` reads them all, each once."""
    whole = [row.id for row in tasks.list_publications(agency_acronym="AMS").data]
    assert len(whole) == 2008
    seen: list[str] = []
    offset = 0
    while True:
        arguments: dict[str, Any] = {"agency_acronym": "AMS", "offset": offset}
        payload = await mcp_call(server, "usda_esmis_list_publications", arguments)
        seen += [row["id"] for row in payload["data"]]
        found = re.search(r"continue with offset=(\d+)$", payload.get("note") or "")
        if found is None:
            break
        offset = int(found.group(1))
    assert seen == whole
    assert respx_mock.calls.call_count == 0, "every page from the packaged table"


@pytest.mark.anyio
async def test_the_list_publications_tool_refuses_an_unknown_acronym_as_text() -> None:
    text = await mcp_call_text(server, "usda_esmis_list_publications", {"agency_acronym": "ers"})
    assert text.startswith("error: UnknownCode: 'ers' is not an agency_acronym")
    assert "Did you mean ERS (Economic Research Service)?" in text


@pytest.mark.anyio
async def test_the_list_recent_releases_tool_walks_from_since(
    replay_fixture: ReplayFixture,
) -> None:
    first = replay_fixture("release_find_all", "page0", match_params=["page"])
    second = replay_fixture("release_find_all", "page1", match_params=["page"])
    payload = await mcp_call(server, "usda_esmis_list_recent_releases", {"since": "2026-10-24"})
    assert [release["id"] for release in payload["data"]] == ["796124"]
    assert payload["meta"]["request"] == {"since": "2026-10-24"}
    assert payload["meta"]["total"] == 1542028
    assert payload["meta"]["notes"][0].startswith("The walk ended at page 1, the first page")
    assert sent_urls(first) + sent_urls(second) == [
        f"{ALL_RELEASES}?page=0",
        f"{ALL_RELEASES}?page=1",
    ]


@pytest.mark.anyio
async def test_the_list_recent_releases_tool_refuses_past_the_bound_and_before_the_migration(
    replay_fixture: ReplayFixture,
) -> None:
    route = replay_fixture("release_find_all", "page0", match_params=["page"])
    old = await mcp_call_text(server, "usda_esmis_list_recent_releases", {"since": "2025-09-11"})
    assert old.startswith("error: InvalidRequestError: since (2025-09-11) is before 2025-09-12")
    assert "list_releases" in old
    assert sent_urls(route) == [], "the migration's bound is refused before any request"
    text = await mcp_call_text(server, "usda_esmis_list_recent_releases", {})
    assert text.startswith(
        "error: InvalidRequestError: the walk needs more than the 24 pages that one call fetches"
    )
    assert sent_urls(route) == [f"{ALL_RELEASES}?page=0"], "the bound after one request"


@pytest.mark.anyio
async def test_a_tool_reports_not_found_as_text(replay_fixture: ReplayFixture) -> None:
    replay_fixture("publication_find_by_identifier", "unknown")
    text = await mcp_call_text(
        server,
        "usda_esmis_get_publication",
        {"publication_identifier": "xippios-no-such-identifier"},
    )
    assert text.startswith("error: NotFoundError: ESMIS has no publication")


def test_every_task_is_tested_through_the_mcp_server_or_is_bulk() -> None:
    tools = {case[0] for case in MCP_CASES}
    assert tools | tasks.BULK_TASKS == set(tasks.__all__)


def test_every_operation_has_a_task_and_the_readme_scope_names_none_out_of_reach() -> None:
    """Every operation of the OpenAPI document is read by a task, so the README's ``## Scope``
    names no operation or parameter that no caller reaches (sdk-core ADR-0060, decision 8;
    https://github.com/xippios/sdk-faostat/issues/58, part 2).

    The operations a task reads are the operationIds that ``tasks`` names; ``page`` of
    ``esmis_api_publication_findAll``, whose table the package also ships whole, reaches a
    caller through ``list_publication_details``
    (https://github.com/xippios/sdk-usda-esmis/issues/23).
    """
    document = (ROOT / "docs" / "upstream" / "openapi" / "esmis_public_api.yaml").read_text(
        encoding="utf-8"
    )
    operations = set(re.findall(r"operationId:\s*(\S+)", document))
    read = {
        value
        for name, value in vars(tasks).items()
        if name.isupper() and isinstance(value, str) and value.startswith("esmis_api_")
    }
    assert len(operations) == 12
    assert read == operations
    assert "page" in inspect.signature(tasks.list_publication_details).parameters
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "\n## Scope\n" in readme
    scope = readme.split("\n## Scope\n", 1)[1].split("\n## ", 1)[0]
    bullets = ["- " + item for item in scope.split("\n- ")[1:]]
    assert [op for op in sorted(operations) if f"`{op}`" in "".join(bullets)] == []
    assert "https://github.com/xippios/sdk-usda-esmis/issues/23" not in scope
