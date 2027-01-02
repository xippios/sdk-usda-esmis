"""Task functions, the public API: the adapters serve ``__all__`` (conventions §2).

``/add-endpoint`` adds them.

The tasks are the contract of the parser packages that depend on this one: such a
package imports these tasks and ``models``, never ``api/`` or ``_client`` (sdk-core ADR-0021).

What every task follows:

- ``meta.endpoint`` is the operationId of ``docs/upstream/openapi/esmis_public_api.yaml``
  (``esmis_api_release_findById``), the one that answered where a task takes either of two
  keys; for the download, the file's name as upstream prints it (``wasde1026.txt``; sdk-core
  ADR-0020, amendment 2026-11-18, point c).
  ``meta.request`` holds the parameters the caller gave, none left ``None``
  (sdk-core ADR-0041), and a number given as its text as the number; for the download, the
  ``release_id``, ``format`` and ``name`` given, never ``dest``, and the chosen file's ``url``.
  ``meta.total`` is ``pager.total_results`` of the last page fetched for the four paged
  list tasks (sdk-core ADR-0034), ``None`` elsewhere.
  ``meta.retrieved_at`` is the client's time of the answer, the oldest where a task reads
  several, a walk's pages or a release and its file, never that of the agency list that a
  look-up reads (sdk-core ADR-0037; conventions §4):
  the client keeps upstream's answers in core's response cache for 300 s, so a cached
  answer's time is when it was stored. ``list_publications`` carries the packaged table's
  ``fetched``. ``meta.names`` names the agency of every release and publication an answer
  holds, and the acronym a call asks for, by the packaged agency list (sdk-core ADR-0067),
  and an acronym that the call looked up by ESMIS's own (sdk-core ADR-0074, decision 4).
- Keys: ``get_publication`` and ``list_releases`` take a publication's identifier or its number,
  ``publication_id``, and ``get_agency`` an agency's acronym or its number, ``agency_id``
  (https://github.com/xippios/sdk-usda-esmis/issues/88). Each takes exactly one of its two and
  refuses none or both before any request (``_key``). A number goes in as the integer or as the
  text that a record's ``id`` prints, and a text that is no number is refused before any
  request (``_number``). ``publication_identifier`` keeps 0.4.0's type, ``str`` alone, so the
  MCP layer hands every text on as the identifier, ``"null"`` and ``"[1]"`` among them
  (``_NOT_GIVEN``), and a tool reads a ``null`` there as the key left out (``_TextKey``).
- An agency's acronym: ``get_agency`` and ``list_publication_details`` take one that the
  packaged agency table holds as it is, and look one that it lacks up in ESMIS's own list,
  ``esmis_api_agency_findAll``: one request for the list, which core keeps a day for the process
  (``_look_up_agency``; conventions §5; sdk-core ADR-0074). An acronym that ESMIS added since the
  table was fetched is admitted, and one that the list lacks too is refused with core's
  ``UnknownCode``, naming the day the list was read and its closest acronyms, since ESMIS answers
  an unknown acronym with an empty list. The look-up comes after every check that sends nothing
  and before every other request of the call. ``list_publications`` looks nothing up.
- The packaged answer: ``list_publications`` answers from ``reference/publication.json``,
  the table ``scripts/refresh_reference.py`` wrote from every page of
  ``esmis_api_publication_findAll``, and checks its ``agency_acronym`` against
  ``reference/agency.json``, and its ``status``, ``frequency`` and ``resource_type`` against the
  values that those columns of the table hold (``params.publication_column``), both read with
  core's ``PackagedList``, without a request. ``list_publications``'s ``meta`` is
  ``PackagedList.meta``'s (sdk-core ADR-0041, decision 1): ``retrieved_at`` the table's
  ``fetched``, ``endpoint`` the operationId it came from, ``vintage``, ``published_at`` and
  ``total`` empty. It refuses an acronym that the agency table lacks with core's
  ``UnknownCode``, an ``InvalidRequestError``, naming the closest, and a value that a column
  never holds with the values it holds. ``list_publication_details`` reads the same
  publications live, page by page, with all fifteen fields of ``Publication``, its ``meta`` that
  of a paged list task.
- Absence, as recorded per lookup: an unknown number, a release's, a publication's or an
  agency's, answers HTTP 404, raised by ``_client.classify`` as ``NotFoundError``, from
  ``list_releases`` too, since ESMIS refuses the publication; an unknown publication
  identifier answers HTTP 200 with nothing, which the single-record task ``get_publication``
  raises as ``NotFoundError`` (conventions §5) and the list task ``list_releases`` returns as
  the empty list with ``meta.total`` 0, as the pager says, and a note that says so: a list
  under a record that upstream lacks answers as upstream does (sdk-core ADR-0061, decision 6,
  amendment 2026-12-28, point a). An identifier carrying ``/`` is refused by ESMIS's web
  server, raised as ``InvalidRequestError`` naming ``publication_id``, which reaches every
  publication.
- Paging: pages are 0-based and hold 25 items. ``page`` given returns that page; omitted,
  core's ``fetch_pages`` walks them from page 0 under one bound, ``WALK_PAGES``, for
  Python and MCP alike, and refuses a walk that needs more pages, after its first request
  where upstream's count shows it (sdk-core ADR-0034, amendment 2026-11-24). The two release
  lists stop after the first page whose newest release is dated before ``since``
  (``_newest_before``), ``list_recent_releases`` more than ``ORDER_TOLERANCE`` before it;
  ``list_recent_releases`` walks only from a ``since`` on or after ``CATALOG_ORDER_SINCE``
  and refuses an older ``since`` before any request. A walk keeps a row that two pages list
  once: a publication is told by its ``id``, a release by its ``id`` and its
  ``agency_acronym`` (``_release_row``), since ESMIS prints it once for each agency.
- A release's agencies: of the rows that ESMIS's lookup of a release answers, one for each of
  its agencies, ``get_release`` returns the first, and ``meta.notes`` names the other agencies
  (``_listed_for``); ``download_release_file`` reads the same row and adds no note.
- A refusal before the first request says that nothing was sent, and one after a request
  says what was sent (conventions §5; sdk-core ADR-0045, amendment 2026-11-24). Where the call
  looked an acronym up, the two refusals that ``get_agency`` and ``list_publication_details``
  make after their own requests name ESMIS's own list of agencies too (``_look_up_agency``).
- Release times: ``meta.vintage`` is the release id as printed (``"796099"``). The two
  tasks about one release (``get_release`` and ``download_release_file``) set
  ``meta.published_at`` to its ``release_datetime`` as
  printed with its ``+0000`` dropped, flagged ``published_at_naive`` (sdk-core ADR-0041): ESMIS
  prints ``+0000`` where its own calendar and the files' ``Last-Modified`` put the release
  at noon Eastern, so the time is upstream's text; no zone is attached and no time
  converted. ``Release`` keeps the value as printed; the list tasks leave
  ``meta.published_at`` empty.
- A catalog, never a parser (sdk-core ADR-0020): no task reads a released file's contents,
  and a downloaded file is never cached; ``download_release_file`` writes where the
  caller says. Core's ``load_json`` caches the text of the packaged tables per process.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta
from os import PathLike
from typing import Annotated, cast
from urllib.parse import quote

from pydantic import TypeAdapter, ValidationError, ValidatorFunctionWrapHandler, WrapValidator
from xippios.core import (
    Answer,
    Downloaded,
    InvalidRequestError,
    NotFoundError,
    PackagedList,
    Result,
    ResultCap,
    ResultMeta,
    check_dest,
    fetch_pages,
    matches,
    names_codes,
    sync,
)

from xippios.usda.esmis import api
from xippios.usda.esmis._client import SOURCE, client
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
from xippios.usda.esmis.params import AGENCIES, PACKAGE, PUBLICATION_COLUMNS, publication_column

__all__ = [
    "download_release_file",
    "get_agency",
    "get_publication",
    "get_release",
    "list_agencies",
    "list_publication_details",
    "list_publications",
    "list_recent_releases",
    "list_releases",
    "search_publications",
]

MCP_INSTRUCTIONS = (
    "USDA ESMIS via xippios. "
    "Tools are read-only. "
    "Where list tools (usda_esmis_list_*) exist, call them first to find valid values, "
    "then query."
)
"""The read server's instructions for agents, which core's tool set reads from this module
(conventions §8; sdk-core ADR-0063, decision 7)."""

BULK_TASKS = frozenset({"download_release_file"})
"""Tasks the adapters skip (sdk-core ADR-0040, decision 4): they write a file, which no tool
or route hands out. Written by hand, as the template renders it from v0.3.0; core's
``tool_functions``, which ``mcp.py`` and ``http.py`` serve, reads it from this module and
leaves its names out."""

# Five tools have an entry, each the family default cap, 200 rows or 64 KB, with a note
# of its own that names the tool's parameters for seeing the rest, since the default note
# names none (conventions §8, sdk-core ADR-0038). The notes carry the cap's advice, so the task
# docstrings, which are the tool descriptions, leave it out (sdk-core's handover,
# "Adopting core 0.3.0", https://github.com/xippios/sdk-core/blob/v0.4.1/docs/handover.md).
# - list_publications (decided in https://github.com/xippios/sdk-usda-esmis/pull/6) is
#   paged (sdk-core ADR-0061, decision 9): it answers from the packaged table, 2523 rows
#   fetched on 2027-01-02, so a second run costs upstream nothing, and the adapter's offset
#   reads the rest of a cut answer in further calls, the 2,008 rows of AMS among them;
#   its note names the five filters beside the offset.
# - list_releases, called without page, answers a publication's releases from since on,
#   up to 24 pages of 25: its note names since, until and page.
# - search_publications, called without page, answers every match of a keyword, about
#   1.8 KB a publication as the WASDE matches average (0.6 KB on publication_find_all's
#   page 0), so 64 KB can cut a broad keyword's list after some 36; a page of 25 fits at
#   those sizes (about 45 KB): its note names page, the one parameter beside query.
# - list_recent_releases, called with since, answers every release of every publication
#   from since on, lately a page of 25 every two or three weeks; a release on
#   /release/findAll is about 0.46 KB (335 to 575 bytes on its pages 0 and 1), so 64 KB
#   cuts after some 140 rows, before the 200-row cap: its note names since, until and page.
# - list_publication_details, called with agency_acronym and without page, answers an agency's
#   publications whole, up to 24 pages of 25; the packaged table counts 372 for NASS. A
#   publication is about 0.56 KB on publication_find_all's page 0 (14,079 bytes for 25), so
#   64 KB cuts 372 such rows at 108, before the 200-row cap, and a page of 25 fits: its note
#   names page, the one way past the cut.
# The four walking tools keep no paged cap: a continuation would walk upstream again once
# the cache's 300 s have passed. Every other tool keeps the default and its note:
# list_agencies answers 9 rows, and get_agency, get_publication and get_release one record.
MCP_CAPS: Mapping[str, ResultCap] = {
    "list_publications": ResultCap(
        note="filter with search (text of an id, an identifier or a title), agency_acronym "
        "(as list_agencies spells it), status, frequency or resource_type to narrow the list",
        paged=True,
    ),
    "list_releases": ResultCap(
        note="bound the release dates with since and until (e.g. 2026-01-01), or pass page "
        "(0 for the newest 25 releases, then 1, 2, ...) to see the rest",
    ),
    "search_publications": ResultCap(
        note="pass page (0, 1, 2, ...; 25 publications a page) to see the rest",
    ),
    "list_recent_releases": ResultCap(
        note="narrow the window with since and until (e.g. 2026-10-20), or pass page (0 for "
        "the 25 newest catalogued releases, then 1, 2, ...) to see the rest",
    ),
    "list_publication_details": ResultCap(
        note="pass page (0, 1, 2, ...; 25 publications a page) to see the rest",
    ),
}

PAGE_SIZE = 25
"""Items on a page of every paged operation, a size no documented parameter changes."""

WALK_PAGES = 24
"""The most pages that one walk reads, one request each.

It bounds the walk and not the whole call: ``list_publication_details`` sends one request more
where it looks an acronym up (``_look_up_agency``), at most 25, and the other walking tasks send
none beside their walk. One bound for Python and MCP alike, core's form of it (sdk-core
ADR-0034, amendment 2026-11-24; ADR-0061, decision 8): 600 items for at most 24 requests, 96
attempts with the client's four each, as sdk-cashctrl's walks have it
(https://github.com/xippios/sdk-cashctrl/issues/135, part 4)."""

AGENCY_LIST = "esmis_api_agency_findAll"
AGENCY = "esmis_api_agency_findByAcronym"
AGENCY_BY_ID = "esmis_api_agency_findById"
SEARCH = "esmis_api_publication_search"
PUBLICATION_LIST = "esmis_api_publication_findAll"
PUBLICATIONS_BY_AGENCY = "esmis_api_publication_findByAgency"
PUBLICATION = "esmis_api_publication_findByIdentifier"
PUBLICATION_BY_ID = "esmis_api_publication_findById"
RELEASE = "esmis_api_release_findById"
RELEASES = "esmis_api_release_findByIdentifier"
RELEASES_BY_ID = "esmis_api_release_findByPubId"
ALL_RELEASES = "esmis_api_release_findAll"

ORDER_TOLERANCE = timedelta(days=14)
"""How far release dates may stray from the order ``list_recent_releases``'s walk follows.

The walk stops after a page whose newest release is dated more than this before ``since``
(``_newest_before``), so it misses a release from ``since`` on only where a later page of
``esmis_api_release_findAll`` lists one dated more than this after the newest of an earlier
page. The 24 pages read on one day, as many as one walk reads, held none dated even a day after
it, which says nothing of another day, so the 14 days stay as a margin: the most that one
release on those pages is dated before another listed below it, those catalogued long after
their date aside (``docs/upstream/OBSERVED.md``, "``/release/findAll`` lists the highest id
first")."""

CATALOG_ORDER_SINCE = date(2025, 9, 12)
"""The oldest ``since`` that ``list_recent_releases`` walks from: ESMIS's migration.

``esmis_api_release_findAll``'s id order follows the release dates only for the releases
catalogued since ESMIS's migration, whose first WASDE release, 791996, is dated 2025-09-12;
below it the ids do not follow the dates (``docs/upstream/OBSERVED.md``,
"``/release/findAll`` lists the highest id first"). Every release catalogued in the import
is taken to be dated on or before the bound, as WASDE's are. The 24 pages read on one day ended
above the bound, the last listing later releases alone ("The catalog's count and the span of a
page"), and each release added moves them further from it, so a walk from a ``since`` near the
bound is refused after its 24th request. A walk from an older ``since`` would head for the
imported ids, where a page of older-dated releases can sit above a newer one and end the walk
early without a sign; so such a ``since`` is refused before any request, and ``list_releases``
(one publication's list, whose walk ends by that list's own order) or ``page`` serves the older
dates (decided in https://github.com/xippios/sdk-usda-esmis/pull/11)."""

NOTHING_SENT = "Nothing was sent."
"""The sentence after the first of each refusal before a request (conventions §5)."""

SEARCH_BY_KEYWORD = (
    "search_publications (over MCP, the tool usda_esmis_search_publications) finds "
    "identifiers by keyword"
)
"""How a refusal or a note on an unknown identifier names the task to call (conventions §8)."""

_INTEGER = TypeAdapter(int)
"""How a text is read as a number: by pydantic, as the tools and the routes of 0.4.0 did, whose
``release_id`` was an ``int``, so that every text they took is taken still."""

_NOT_GIVEN = cast(str, None)
"""The default of ``publication_identifier``: ``None``, which ``_key`` reads as not given, under
the type ``str``.

The MCP layer reads a text argument as JSON first unless its type is ``str`` alone, so under
``str | None`` the text ``"null"`` would reach the task as no identifier and ``"[1]"`` as no text,
where 0.4.0, whose argument was a ``str``, sent each as the identifier
(https://github.com/xippios/sdk-usda-esmis/issues/103). The empty text stays an identifier, as it
was in 0.4.0, so no text can stand for a key left out."""


def _null_left_out(value: object, handler: ValidatorFunctionWrapHandler) -> object:
    """A ``null`` for ``publication_identifier`` read as the key left out, ``_NOT_GIVEN``.

    Every other value goes on to the check of a text.
    """
    return _NOT_GIVEN if value is None else handler(value)


_TextKey = Annotated[str, WrapValidator(_null_left_out)]
"""The type of ``publication_identifier``: ``str`` alone where the MCP layer reads it, so every
text stays a text (``_NOT_GIVEN``), and a ``null`` the key left out, as a client writes a key it
does not use beside ``publication_id`` (https://github.com/xippios/sdk-usda-esmis/pull/104,
finding 1). The validator rides in the metadata, which the MCP layer's check of the annotation
passes over; an alias by assignment, never a ``type`` statement, whose alias it would read in place
of ``str``."""

type _Page[T] = tuple[Sequence[T], int | None]
"""One page for ``fetch_pages``: its items and upstream's count of the whole list."""


def _number(param: str, value: int | str) -> int:
    """The number that ``param`` gives, as an integer or as the text a record's ``id`` prints.

    Raises:
        InvalidRequestError: The text is no whole number, before any request.
    """
    try:
        return _INTEGER.validate_python(value)
    except ValidationError:
        pass  # the refusal is raised outside, so that pydantic's own text stays out of it
    raise InvalidRequestError(
        f"{param} ({value!r}) is not a number. {NOTHING_SENT} Pass the id that the record "
        "prints, as a number or as its text.",
        source=SOURCE,
    )


def _key(
    text_param: str, text: str | None, number_param: str, number: int | str | None
) -> str | int:
    """What names a record that two arguments can name: the text as given, or the number.

    The text stands first and is the one argument a caller passes by position, as 0.4.0 took
    it there, so a number in its place is refused, never read as the number: a number goes by
    its keyword alone (https://github.com/xippios/sdk-usda-esmis/issues/88).

    Raises:
        InvalidRequestError: The text is no text, neither of the two is given, both are, or
            the number is none, each before any request.
    """
    if text is not None and not isinstance(cast(object, text), str):  # a caller mypy refuses
        raise InvalidRequestError(
            f"{text_param} ({text!r}) is not a text. {NOTHING_SENT} A number goes by its name, "
            f"{number_param}.",
            source=SOURCE,
        )
    if number is None and text is not None:
        return text
    if text is None and number is not None:
        return _number(number_param, number)
    given = "neither was given" if text is None else "both were given"
    raise InvalidRequestError(
        f"pass exactly one of {text_param} and {number_param}: {given}. {NOTHING_SENT}",
        source=SOURCE,
    )


def _one[T](records: Sequence[T], record: str, path: str, looked_up: str = "") -> T:
    """The record of a lookup that names one; an empty answer is ``NotFoundError``.

    Args:
        records: What ESMIS answered.
        record: What was asked for, for the message, e.g. ``"release 796099"``.
        path: The path that was sent, for the message.
        looked_up: What ``_look_up_agency`` returned, where the task looked an acronym up.
    """
    if not records:
        message = f"ESMIS has no {record}: GET {path} answered no result"
        raise NotFoundError(f"{message}. {looked_up}" if looked_up else message, source=SOURCE)
    return records[0]


def _meta(
    endpoint: str,
    retrieved: Sequence[datetime],
    request: Mapping[str, object],
    *,
    total: int | None = None,
    release: Release | None = None,
    notes: Sequence[str] = (),
) -> ResultMeta:
    """The ``meta`` of a task that asks upstream, its time the client's (sdk-core ADR-0037).

    ``retrieved_at`` is the oldest of the answers' times, each the wrapper's or the
    download's. For a task about one release, ``published_at`` is its ``release_datetime``
    as printed, ``+0000`` dropped and never converted, flagged ``published_at_naive``, and
    ``vintage`` its id as printed (sdk-core ADR-0041). ``ResultMeta`` drops a parameter of
    ``request`` left ``None``.
    """
    if release is None:
        return ResultMeta(
            source=SOURCE,
            endpoint=endpoint,
            retrieved_at=min(retrieved),
            request=dict(request),
            total=total,
            notes=list(notes),
        )
    return ResultMeta(
        source=SOURCE,
        endpoint=endpoint,
        retrieved_at=min(retrieved),
        published_at=release.release_datetime.replace(tzinfo=None),
        published_at_naive=True,
        vintage=release.id,
        request=dict(request),
        total=total,
        notes=list(notes),
    )


def _total(pager: Pager | tuple[()]) -> int | None:
    """Upstream's ``total_results``, or ``None`` where it sent ``"pager": []``."""
    return pager.total_results if isinstance(pager, Pager) else None


def _page[T](
    pager: Pager | tuple[()], items: list[T], number: int, sent: str, looked_up: str = ""
) -> _Page[T]:
    """Page ``number`` as ``fetch_pages`` takes it, once its size is the walk's.

    The walk counts its offsets in pages of ``PAGE_SIZE``, so a pager that states another
    size would skip or repeat items without a sign
    (https://github.com/xippios/sdk-usda-esmis/issues/27).

    Raises:
        InvalidRequestError: The pager states another page size, a refusal from an answer
            that parses (conventions §5); it names the request that was sent, returns
            nothing and names ``page``, and ends with ``looked_up``, what
            ``_look_up_agency`` returned, where the task looked an acronym up.
    """
    if isinstance(pager, Pager) and pager.items_per_page != PAGE_SIZE:
        message = (
            f"ESMIS answered page {number} of {sent} in pages of {pager.items_per_page} "
            f"items, where the walk counts {PAGE_SIZE}: the walk would skip or repeat items, "
            "so it returns nothing; pass page to read one page as upstream pages it."
        )
        raise InvalidRequestError(f"{message} {looked_up}" if looked_up else message, source=SOURCE)
    return items, _total(pager)


def _check_window(since: date | None, until: date | None) -> None:
    """Refuse a ``since`` after ``until`` before any request: no release lies between them.

    Raises:
        InvalidRequestError: ``since`` is after ``until``.
    """
    if since is not None and until is not None and since > until:
        raise InvalidRequestError(
            f"since ({since}) is after until ({until}): no release can lie between them. "
            f"{NOTHING_SENT}",
            source=SOURCE,
        )


def _between(releases: Sequence[Release], since: date | None, until: date | None) -> list[Release]:
    """The releases whose printed date lies from ``since`` to ``until``, both included.

    The date is ``release_datetime``'s as printed, never converted, since upstream's
    ``+0000`` is its label and not the release's zone. Core holds no filter of dates that
    keeps its bounds' own days (``newer_than`` keeps what is strictly later), so the package
    keeps its own (https://github.com/xippios/sdk-usda-esmis/issues/35).
    """
    return [
        release
        for release in releases
        if (since is None or release.release_datetime.date() >= since)
        and (until is None or release.release_datetime.date() <= until)
    ]


def _newest_before(bound: date) -> Callable[[Sequence[Release]], bool]:
    """The stop rule of both release walks: a page whose newest release is dated before ``bound``.

    On the printed date of ``release_datetime``, never converted. ``list_releases`` passes
    ``since``, ``list_recent_releases`` ``since - ORDER_TOLERANCE``. A page's oldest date
    says little in either list: ``esmis_api_release_findAll`` lists the latest catalogued
    first with dates only mostly in that order (``docs/upstream/OBSERVED.md``,
    "``/release/findAll`` lists the highest id first"), and a publication's list holds
    older releases out of place on early pages, as WASDE's pages 3 and 4 do. Its newest
    says where the walk is: on WASDE's whole list no page holds a release dated after the
    newest of a page before it, so past the page that ends a walk of ``list_releases`` no
    page holds a release from ``since`` on ("A publication's releases come newest first
    page by page"), and a release filed on a later page with a later date would break that;
    ``ORDER_TOLERANCE`` says what findAll's recorded pages hold. An empty page is no stop:
    the walk ends there anyway.
    """

    def last(items: Sequence[Release]) -> bool:
        return bool(items) and max(item.release_datetime.date() for item in items) < bound

    return last


def _release_row(release: Release) -> tuple[str, str]:
    """What tells two rows of a release list apart in a walk: the release's id and its agency.

    ESMIS prints a release once for each agency acronym of its publication, the rows alike but
    for ``agency_acronym`` (``docs/upstream/OBSERVED.md``, "An identifier that two publications
    share answers both"). So a walk keeps every row of a release, as its page does, and a row
    that two pages list once (https://github.com/xippios/sdk-usda-esmis/issues/110).
    """
    return release.id, release.agency_acronym


def _publication_id(publication: Publication) -> str:
    """What tells two publications apart in a walk: one that two pages list is kept once."""
    return publication.id


def _no_release(publication_identifier: str) -> str:
    """The note of ``list_releases`` where ESMIS counts no release for the identifier.

    ESMIS answers an identifier it does not know with empty ``results`` and every pager
    count 0 (``release_find_by_identifier/unknown.json``), so the empty list says why it is
    empty: a date filter that keeps no release leaves upstream's count above 0. An unknown number
    is a 404, so the empty list by ``publication_id`` needs no note.
    """
    return (
        f"ESMIS counts no release for the identifier {publication_identifier!r}, as it answers "
        f"an identifier it does not know; {SEARCH_BY_KEYWORD}."
    )


def _listed_for(release: Release, others: Sequence[str]) -> str:
    """The note of ``get_release`` on a release that ESMIS prints for ``others`` too.

    The record answered states its own agency alone, so the note names the others by their
    acronyms as ESMIS prints them (conventions §4; sdk-core ADR-0067, decision 1).
    """
    return (
        f"ESMIS prints release {release.id} once for each of its agencies: this answer is its "
        f"row for {release.agency_acronym}, and it is listed for {' and '.join(others)} too."
    )


def _path(prefix: str, value: str) -> str:
    """A catalog path with ``value`` quoted whole, as the wrappers send it, for a message."""
    return f"/api/v1/{prefix}/{quote(value, safe='')}"


def _listing(files: list[ReleaseFile]) -> str:
    """A release's files for a message, each name with its format, or ``none``."""
    return ", ".join(f"{file.name} ({file.format or 'no format'})" for file in files) or "none"


def _select(release: Release, format: str | None, name: str | None) -> ReleaseFile:
    """The file of ``release`` to download, chosen by ``name``, ``format`` or both.

    ``name`` alone is the file with that name, as ``ReleaseFile.name`` prints it;
    ``format`` alone the first file of that format in upstream order; both the named
    file, which must be of that format. A pure choice on ``Release.release_files()``,
    without a request, made once the release was read: each refusal says that the release
    was read and that no file was requested. The task refuses neither before the lookup.

    Raises:
        InvalidRequestError: ``name`` names no file of the release, naming the release's
            files; the named file is of another format; or no file is of ``format``,
            naming the release's formats.
    """
    files = release.release_files()
    read = (
        f"The release was read by GET /api/v1/release/findById/{release.id}, and no file "
        "was requested."
    )
    if name is not None:
        chosen = next((file for file in files if file.name == name), None)
        if chosen is None:
            raise InvalidRequestError(
                f"release {release.id} has no file named {name!r}; its files: "
                f"{_listing(files)}. {read}",
                source=SOURCE,
            )
        if format is not None and chosen.format != format:
            raise InvalidRequestError(
                f"release {release.id}'s file {name!r} has the format {chosen.format!r}, not "
                f"{format!r}. {read} Pass format={chosen.format!r} or leave format out.",
                source=SOURCE,
            )
        return chosen
    chosen = next((file for file in files if file.format == format), None)
    if chosen is None:
        formats = ", ".join(dict.fromkeys(file.format for file in files)) or "none"
        raise InvalidRequestError(
            f"release {release.id} has no {format!r} file; its formats: {formats}. {read}",
            source=SOURCE,
        )
    return chosen


async def _release(release_id: int) -> tuple[Answer[Release], list[str]]:
    """The release ``release_id`` with its time, and the other agencies that ESMIS prints it for.

    ESMIS answers a row for each of a release's agencies, the rows seen alike but for
    ``agency_acronym`` (``docs/upstream/OBSERVED.md``, "The lookup of a release answers a row
    for each of its agencies"): the first is the release, and of the others the acronym alone is
    read. An unknown id is raised by ``classify``.
    """
    answer = await api.release_find_by_id(release_id)
    rows = answer.payload.results
    path = f"/api/v1/release/findById/{release_id}"
    release = _one(rows, f"release {release_id}", path)
    others = [r.agency_acronym for r in rows if r.agency_acronym != release.agency_acronym]
    return Answer(release, answer.retrieved_at), others


async def _releases(publication: str | int, page: int) -> Answer[ReleaseResults]:
    """Page ``page`` of a publication's releases, by its number or by one of its identifiers."""
    if isinstance(publication, int):
        return await api.release_find_by_pub_id(publication, page)
    return await api.release_find_by_identifier(publication, page)


async def list_agencies_async() -> Result[list[Agency]]:
    """Every agency ESMIS publishes reports for, with its acronym, contacts and homepage.

    Upstream's list, in upstream order, from one request (``esmis_api_agency_findAll``):
    the packaged agency table holds nine, from ``"FAS"`` and ``"WAOB"`` to ``"AMS-LPS"``.
    ``meta.total`` stays empty: upstream counts nothing for this list. ``get_agency`` takes an
    agency's ``acronym`` or its ``id``.
    """
    answer = await api.agency_find_all()
    return Result(data=answer.payload, meta=_meta(AGENCY_LIST, [answer.retrieved_at], {}))


async def _look_up_agency(agency_acronym: str) -> str:
    """Refuse an acronym that neither the packaged agency table nor ESMIS's own list holds.

    Core's ``look_up`` (conventions §5; sdk-core ADR-0074). An acronym of the table sends nothing.
    For another ``esmis_api_agency_findAll`` is read, one request, and kept a day for the
    process, and an acronym of that list goes on, named in ``meta.names`` by the task's
    ``names_codes``. A task awaits it after every check that sends nothing and before its own
    requests. A refusal that the task makes after those (``_one``, ``_page``) ends with the
    sentence returned. Core does not tell the task whether this call read the list or an earlier
    one did, so the sentence says that the acronym was looked up and claims no request. Core's
    refusal of a walk over ``WALK_PAGES`` counts the walk's own requests and has no such sentence.

    Returns:
        The sentence that names ESMIS's own list of agencies, or an empty text for an acronym of
        the packaged table, so that the refusal keeps its words.

    Raises:
        InvalidRequestError: The acronym is no text, without a request.
        UnknownCode: ESMIS's list lacks the acronym too; it names the day on which that list was
            read and its closest acronyms.
    """
    await AGENCIES.look_up(
        "agency_acronym",
        agency_acronym,
        api.agency_find_all,
        reason="ESMIS answers an acronym that it does not know with an empty list.",
    )
    # The table's own records: AGENCIES.name_of would name an acronym that was looked up too.
    if any(record[AGENCIES.code] == agency_acronym for record in AGENCIES.packaged.records):
        return ""
    return (
        f"The call looked up agency {agency_acronym!r} in ESMIS's own list of agencies "
        f"({AGENCY_LIST}), which holds it."
    )


@names_codes(agency_acronym=AGENCIES)
async def get_agency_async(
    agency_acronym: str | None = None, *, agency_id: int | str | None = None
) -> Result[Agency]:
    """One agency by its acronym or by its number, with its contacts and homepage.

    Pass exactly one of the two. One request: ``esmis_api_agency_findByAcronym``, or
    ``esmis_api_agency_findById`` for ``agency_id``; ``list_agencies`` answers all of them, with
    the same fields, in one request too. An acronym that the packaged agency table lacks costs
    one request more, for ESMIS's own list (``esmis_api_agency_findAll``), kept a day, so one
    call sends at most 2 requests, 8 attempts with the client's retries. One that ESMIS's list
    lacks too raises ``InvalidRequestError`` naming the closest, and a number ESMIS does not know
    ``NotFoundError`` (HTTP 404).

    Args:
        agency_acronym: An agency's ``acronym``, spelled exactly as ``list_agencies`` spells
            it: one of ``"FAS"``, ``"ERS"``, ``"WAOB"``, ``"NASS"``, ``"AMS"``, ``"AMS-CT"``,
            ``"AMS-DA"``, ``"AMS-SC"``, ``"AMS-LPS"`` as packaged, or one that ESMIS added
            since, looked up in ``esmis_api_agency_findAll``.
        agency_id: An agency's ``id``, as a number or as its text, e.g. ``3`` or ``"3"``
            (WAOB), in place of ``agency_acronym``.
    """
    key = _key("agency_acronym", agency_acronym, "agency_id", agency_id)
    if isinstance(key, int):
        answer = await api.agency_find_by_id(key)
        agency = _one(answer.payload, f"agency {key}", f"/api/v1/agency/findById/{key}")
        meta = _meta(AGENCY_BY_ID, [answer.retrieved_at], {"agency_id": key})
        return Result(data=agency, meta=meta)
    looked_up = await _look_up_agency(key)
    answer = await api.agency_find_by_acronym(key)
    path = _path("agency/findByAcronym", key)
    agency = _one(answer.payload, f"agency {key!r}", path, looked_up)
    meta = _meta(AGENCY, [answer.retrieved_at], {"agency_acronym": key})
    return Result(data=agency, meta=meta)


def _no_close(value: object, codes: Mapping[object, str]) -> Sequence[tuple[object, str]]:
    """No value of a column is offered as the closest: the refusal names every one it holds."""
    return ()


def _check_column(column: str, value: str) -> None:
    """Refuse a value that a column of the packaged publication table never holds.

    By core's one check on ``params.publication_column`` (conventions §5; sdk-core ADR-0045),
    compared exactly, as the filter compares; the refusal names every value the column holds,
    ``""`` among them for ``frequency``, in the order of their first rows.

    Raises:
        UnknownCode: The column never holds ``value``, before the table is filtered.
    """
    codes = publication_column(column)
    held = ", ".join(
        repr(code) for code in dict.fromkeys(r[column] for r in codes.packaged.records)
    )
    codes.check(
        column,
        value,
        closest=_no_close,
        otherwise=f"The packaged table's {column} is one of {held}.",
        reason=f"list_publications keeps the rows whose {column} equals the value exactly, so a "
        "value that the table never holds would keep none.",
    )


@names_codes(agency_acronym=AGENCIES)
async def list_publications_async(
    *,
    search: str | None = None,
    agency_acronym: str | None = None,
    status: str | None = None,
    frequency: str | None = None,
    resource_type: str | None = None,
) -> Result[list[PublicationRow]]:
    """Every ESMIS publication (report series) from the packaged table, filtered by text or column.

    Answered from the table of 2523 publications the package fetched from
    ``esmis_api_publication_findAll`` on 2027-01-02, without a request;
    ``list_publication_details`` reads them live with all fields, ``search_publications`` by
    keyword. A publication ESMIS added since is missing until the package's next refresh.
    Each row keeps a publication's ``id``, ``identifier``, ``title``,
    ``agency_acronym``, ``publication_agency_export_1``, ``frequency``, ``status`` and
    ``resource_type``, in upstream order; ``get_publication`` and ``list_releases`` take one of
    its ``identifier`` values, or its ``id`` as ``publication_id``. ``meta.retrieved_at`` is
    when the table was fetched, and ``meta.names`` names each agency by its title. An
    ``agency_acronym`` the agency table lacks, or a value a column never holds, raises
    ``InvalidRequestError`` naming the closest acronyms or the values held.

    Args:
        search: Keep the publications where this text occurs, ignoring case, in the id,
            one of the identifiers or the title, each on its own, e.g. ``"wheat"`` (30
            publications), ``"wasde"`` (World Agricultural Supply and Demand Estimates),
            ``"1659"`` (its id). ``None`` (the default) keeps every publication.
        agency_acronym: Keep the publications whose ``agency_acronym`` lists this
            acronym, spelled exactly as ``list_agencies`` spells it, e.g. ``"ERS"`` (121
            publications), ``"WAOB"`` (2), ``"AMS-LPS"``; one of ``"FAS"``, ``"ERS"``,
            ``"WAOB"``, ``"NASS"``, ``"AMS"``, ``"AMS-CT"``, ``"AMS-DA"``, ``"AMS-SC"``,
            ``"AMS-LPS"`` as packaged. ``None`` (the default) keeps every agency.
        status: Keep the publications whose ``status`` is exactly this: ``"Active"`` (2034)
            or ``"Inactive"`` (489). ``None`` (the default) keeps both.
        frequency: Keep the publications whose ``frequency`` is exactly this: ``"Weekly"``
            (842), ``"Daily"`` (693), ``"Not specified"`` (329), ``"Other"`` (213),
            ``"Annually"`` (180), ``"Monthly"`` (178), ``"Seasonal"`` (84), ``"Bi-weekly"``
            (3) or ``""`` (1). ``None`` (the default) keeps every one.
        resource_type: Keep the publications whose ``resource_type`` is exactly this:
            ``"Report"`` (2405), ``"Statistical bulletin"`` (78) or ``"Dataset"`` (40).
            ``None`` (the default) keeps every one.
    """
    if agency_acronym is not None:
        AGENCIES.check(
            "agency_acronym",
            agency_acronym,
            reason="list_publications keeps the publications that list the acronym exactly, "
            "so one no agency has would select nothing.",
        )
    columns = dict(zip(PUBLICATION_COLUMNS, (status, frequency, resource_type), strict=True))
    for column, value in columns.items():
        if value is not None:
            _check_column(column, value)
    table = PackagedList.load(PACKAGE, "publication")
    rows = [
        row
        for row in table.parse(PublicationRow, source=SOURCE)
        if matches(search, row.id, *row.identifier, row.title)
        and (agency_acronym is None or agency_acronym in (row.agency_acronym or ()))
        and all(value is None or getattr(row, c) == value for c, value in columns.items())
    ]
    request = {"search": search, "agency_acronym": agency_acronym} | columns
    return Result(data=rows, meta=table.meta(SOURCE, request=request))


async def _publications(agency_acronym: str | None, page: int) -> Answer[PublicationResults]:
    """Page ``page`` of every publication, or of one agency's."""
    if agency_acronym is None:
        return await api.publication_find_all(page)
    return await api.publication_find_by_agency(agency_acronym, page)


@names_codes(agency_acronym=AGENCIES)
async def list_publication_details_async(
    *, agency_acronym: str | None = None, page: int | None = None
) -> Result[list[Publication]]:
    """ESMIS publications (report series) read live with every field, keywords and coming releases.

    One request per page of 25, in upstream order: ``esmis_api_publication_findAll``, or
    ``esmis_api_publication_findByAgency`` for ``agency_acronym``. ``page`` given returns that
    page; omitted, the pages are walked from page 0, and a list over 24 pages (600
    publications), as the whole list's 101, is refused after the first, naming ``page``. An
    ``agency_acronym`` the packaged agency table lacks costs one request more, for ESMIS's own
    list (``esmis_api_agency_findAll``), kept a day, and raises ``InvalidRequestError`` naming
    the closest where that lacks it too. One call sends at most 25 requests, 100 attempts with
    retries, and with ``page`` 2 requests, 8 attempts. ``list_publications`` answers eight fields
    from the packaged table without a request. Agencies stand in ``agency_acronym`` on the whole
    list and in ``publication_agency_export_1`` on an agency's. ``meta.total`` is upstream's
    count.

    Args:
        agency_acronym: An agency's ``acronym``, spelled exactly as ``list_agencies`` spells
            it, e.g. ``"WAOB"`` (2 publications), ``"ERS"``; one of ``"FAS"``, ``"ERS"``,
            ``"WAOB"``, ``"NASS"``, ``"AMS"``, ``"AMS-CT"``, ``"AMS-DA"``, ``"AMS-SC"``,
            ``"AMS-LPS"`` as packaged, or one that ESMIS added since, looked up in
            ``esmis_api_agency_findAll``. ``None`` (the default) lists every publication.
        page: A 0-based page of 25, e.g. ``0``; ``None`` (the default) walks the pages.
    """
    looked_up = ""
    if agency_acronym is None:
        endpoint, path = PUBLICATION_LIST, "/api/v1/publication/findAll"
    else:
        looked_up = await _look_up_agency(agency_acronym)
        endpoint, path = PUBLICATIONS_BY_AGENCY, _path("publication/findByAgency", agency_acronym)
    request = {"agency_acronym": agency_acronym, "page": page}
    if page is not None:
        answer = await _publications(agency_acronym, page)
        meta = _meta(endpoint, [answer.retrieved_at], request, total=_total(answer.payload.pager))
        return Result(data=answer.payload.results, meta=meta)
    retrieved: list[datetime] = []

    async def fetch(offset: int) -> _Page[Publication]:
        number = offset // PAGE_SIZE
        answer = await _publications(agency_acronym, number)
        retrieved.append(answer.retrieved_at)
        payload = answer.payload
        return _page(payload.pager, payload.results, number, f"GET {path}", looked_up)

    publications, total = await fetch_pages(
        fetch,
        page_size=PAGE_SIZE,
        most=WALK_PAGES,
        paging="page",
        key=_publication_id,
        source=SOURCE,
    )
    return Result(data=publications, meta=_meta(endpoint, retrieved, request, total=total))


async def search_publications_async(
    query: str, *, page: int | None = None
) -> Result[list[Publication]]:
    """Publications (report series) matching a keyword: find the identifier other tools take.

    One request per page of 25 (``esmis_api_publication_search``): ``page`` given returns
    that page; omitted, the pages are walked from page 0, at most 24 requests, 96 attempts
    with the client's retries, and a keyword whose matches fill more than 24 pages is
    refused after its first request, naming ``page``. ``"wasde"`` matches WASDE itself
    (identifier ``"wasde"``) among others. ``get_publication`` and ``list_releases`` take one
    of a publication's ``identifier`` values, or its ``id`` as ``publication_id``.
    ``meta.total`` is upstream's count of matches. An empty or blank ``query`` raises
    ``InvalidRequestError`` before anything is sent: ESMIS requires one and answers an empty
    one with nothing.

    Args:
        query: The keyword, e.g. ``"wasde"``, ``"crops"``.
        page: A 0-based page of 25, e.g. ``0``; ``None`` (the default) walks the pages.
    """
    if not query.strip():
        raise InvalidRequestError(
            f"query must not be empty or blank. {NOTHING_SENT} ESMIS requires a keyword and "
            "answers an empty one with nothing; pass one, e.g. 'wasde'.",
            source=SOURCE,
        )
    request = {"query": query, "page": page}
    if page is not None:
        answer = await api.publication_search(query, page)
        meta = _meta(SEARCH, [answer.retrieved_at], request, total=_total(answer.payload.pager))
        return Result(data=answer.payload.results, meta=meta)
    retrieved: list[datetime] = []

    async def fetch(offset: int) -> _Page[Publication]:
        number = offset // PAGE_SIZE
        answer = await api.publication_search(query, number)
        retrieved.append(answer.retrieved_at)
        sent = "GET /api/v1/publication/search"
        return _page(answer.payload.pager, answer.payload.results, number, sent)

    publications, total = await fetch_pages(
        fetch,
        page_size=PAGE_SIZE,
        most=WALK_PAGES,
        paging="page",
        key=_publication_id,
        source=SOURCE,
    )
    return Result(data=publications, meta=_meta(SEARCH, retrieved, request, total=total))


async def get_publication_async(
    publication_identifier: _TextKey = _NOT_GIVEN, *, publication_id: int | str | None = None
) -> Result[Publication]:
    """One publication (report series) by an identifier or its number, with its coming releases.

    Pass exactly one of the two. One request: ``esmis_api_publication_findByIdentifier``, or
    ``esmis_api_publication_findById`` for ``publication_id``. One that ESMIS does not know
    raises ``NotFoundError``: it answers an unknown identifier with an empty result, an unknown
    number with HTTP 404. An identifier with ``/``, which ESMIS's web server refuses, and one
    that two publications share, as ``"AMS_1045"`` is, raise ``InvalidRequestError``, the second
    naming both numbers: pass ``publication_id``, which names one publication, 654 among them,
    whose one identifier holds a ``/``. ``upcoming_releases`` print Eastern offsets as upstream
    gives them.

    Args:
        publication_identifier: One of a publication's ``identifier`` values without ``/``, as
            ``search_publications`` lists them, e.g. ``"wasde"``, ``"CropProg"``, ``"FDS"``,
            which stands beside ``"Market and Trade Economics Division/FDS"``; for a
            publication without one, ``publication_id``.
        publication_id: A publication's ``id``, as a number or as its text, e.g. ``1659`` or
            ``"1659"`` (WASDE), ``654``, in place of ``publication_identifier``.
    """
    key = _key("publication_identifier", publication_identifier, "publication_id", publication_id)
    if isinstance(key, int):
        answer = await api.publication_find_by_id(key)
        path = f"/api/v1/publication/findById/{key}"
        publication = _one(answer.payload.results, f"publication {key}", path)
        meta = _meta(PUBLICATION_BY_ID, [answer.retrieved_at], {"publication_id": key})
        return Result(data=publication, meta=meta)
    answer = await api.publication_find_by_identifier(key)
    publications = answer.payload.results
    path = _path("publication/findByIdentifier", key)
    if not publications:
        raise NotFoundError(
            f"ESMIS has no publication with the identifier {key!r}: GET {path} answered no "
            f"result; {SEARCH_BY_KEYWORD}",
            source=SOURCE,
        )
    if len(publications) > 1:
        ids = [publication.id for publication in publications]
        raise InvalidRequestError(
            f"ESMIS answered GET {path} with {len(ids)} publications, {' and '.join(ids)}, so "
            "the identifier names no one publication and none is returned; pass "
            f"{' or '.join(f'publication_id={id_}' for id_ in ids)} in its place.",
            source=SOURCE,
        )
    meta = _meta(PUBLICATION, [answer.retrieved_at], {"publication_identifier": key})
    return Result(data=publications[0], meta=meta)


async def list_releases_async(
    publication_identifier: _TextKey = _NOT_GIVEN,
    *,
    publication_id: int | str | None = None,
    since: date | None = None,
    until: date | None = None,
    page: int | None = None,
) -> Result[list[Release]]:
    """A publication's releases in ESMIS's order, each with its release time and file links.

    By an identifier or by ``publication_id``, one request per page of 25. ESMIS lists them
    newest first page by page, observed, not documented: row 0 of ``page=0`` is the latest
    release, and no page lists one dated after the newest of an earlier page, though older
    ones can sit out of place. ``page`` given returns that page; omitted, the pages are
    walked from page 0, at most 24 requests, 96 attempts with the client's retries. With
    ``since`` the walk stops after the first page whose newest release is dated before it;
    without it a publication of more than 24 pages, WASDE's 29 among them, is refused after
    its first request, naming ``page``. ``since`` and ``until`` keep the releases whose
    printed date lies between them, both included. A release that ESMIS prints for several
    agencies is a row for each, alike but for ``agency_acronym``. ``meta.total`` is
    upstream's count of rows before the date filter.

    Args:
        publication_identifier: One of a publication's ``identifier`` values without ``/``,
            e.g. ``"wasde"``, ``"CropProg"`` (``esmis_api_release_findByIdentifier``); for a
            publication without one, ``publication_id``. Of one that two publications share, as
            ``"AMS_1045"`` is, ESMIS lists the releases of both together. An identifier ESMIS
            does not know gives the empty list with ``meta.total`` 0 and a note that says so.
        publication_id: A publication's ``id``, as a number or as its text, e.g. ``1659`` or
            ``"1659"`` (WASDE), ``654``, in place of ``publication_identifier`` and never
            beside it: the publication's own releases alone (``esmis_api_release_findByPubId``).
            One ESMIS does not know raises ``NotFoundError`` (HTTP 404), where an unknown
            identifier gives the empty list, each as ESMIS answers it (sdk-core ADR-0061,
            decision 6).
        since: The earliest release date to keep, e.g. ``2026-01-01`` (a date); without
            ``page`` the walk reads one page past the last release it keeps, and a walk
            that 24 pages do not end is refused after them, naming ``page``, as WASDE's is
            for a ``since`` before 1982-02-12. ``None`` (the default) keeps every one.
        until: The latest release date to keep, e.g. ``2026-06-30`` (a date); ``None``
            (the default) keeps every one.
        page: A 0-based page of 25, e.g. ``0`` for the newest releases; ``None`` (the
            default) walks the pages.
    """
    _check_window(since, until)
    key = _key("publication_identifier", publication_identifier, "publication_id", publication_id)
    if isinstance(key, int):
        endpoint, path = RELEASES_BY_ID, f"/api/v1/release/findByPubId/{key}"
        request: dict[str, object] = {"publication_id": key}
    else:
        endpoint, path = RELEASES, _path("release/findByIdentifier", key)
        request = {"publication_identifier": key}
    request |= {"since": since, "until": until, "page": page}
    if page is not None:
        answer = await _releases(key, page)
        releases = answer.payload.results
        retrieved, total = [answer.retrieved_at], _total(answer.payload.pager)
    else:
        retrieved = []

        async def fetch(offset: int) -> _Page[Release]:
            number = offset // PAGE_SIZE
            answer = await _releases(key, number)
            retrieved.append(answer.retrieved_at)
            return _page(answer.payload.pager, answer.payload.results, number, f"GET {path}")

        releases, total = await fetch_pages(
            fetch,
            page_size=PAGE_SIZE,
            most=WALK_PAGES,
            paging="page",
            stop=None if since is None else _newest_before(since),
            key=_release_row,
            source=SOURCE,
        )
    notes = [_no_release(key)] if total == 0 and isinstance(key, str) else []
    meta = _meta(endpoint, retrieved, request, total=total, notes=notes)
    return Result(data=_between(releases, since, until), meta=meta)


async def list_recent_releases_async(
    *,
    since: date | None = None,
    until: date | None = None,
    page: int | None = None,
) -> Result[list[Release]]:
    """What USDA released across every ESMIS publication since a date, each with its files.

    ``esmis_api_release_findAll``, one request per page of 25, latest catalogued first, an
    order observed, not documented. ``page`` given returns that page. ``since`` without
    ``page`` walks from page 0 to the first page whose newest release is dated more than 14
    days before ``since``, and ``meta.notes`` names the rule that ended the walk: at most 24
    requests, 96 attempts with the client's retries, about a year back.
    A walk that needs more, and one without ``since``, is refused, naming ``page``; one
    from a ``since`` before 2025-09-12, ESMIS's migration, before any request. ``since`` and
    ``until`` keep the releases whose printed date lies between them, both included, ESMIS's
    test releases among them (identifier ``"test"``, title ``"Test DDO"``). A release that
    ESMIS prints for several agencies is a row for each, alike but for ``agency_acronym``.
    ``meta.total`` is upstream's count of every row.

    Args:
        since: The earliest release date to keep, e.g. ``2026-10-20`` (a date); without
            ``page`` the walk stops by it, and it must be on or after ``2025-09-12``:
            ``list_releases`` serves one publication's older releases. ``None`` (the
            default) walks without a stop, which the bound refuses.
        until: The latest release date to keep, e.g. ``2026-10-23`` (a date); ``None``
            (the default) keeps every one up to the newest. It bounds nothing of the walk.
        page: A 0-based page of 25, e.g. ``0`` for the 25 newest catalogued releases;
            ``None`` (the default) walks the pages from page 0 down to ``since``.
    """
    _check_window(since, until)
    if page is None and since is not None and since < CATALOG_ORDER_SINCE:
        raise InvalidRequestError(
            f"since ({since}) is before {CATALOG_ORDER_SINCE}: ESMIS's catalog lists releases "
            f"in an order that follows their release dates only since {CATALOG_ORDER_SINCE}, "
            f"so a walk from an older since could stop early. {NOTHING_SENT} Use list_releases "
            "(over MCP, the tool usda_esmis_list_releases) for one publication's older "
            "releases, pass page to read older pages of the catalog, or pass a since on or "
            f"after {CATALOG_ORDER_SINCE}.",
            source=SOURCE,
        )
    request = {"since": since, "until": until, "page": page}
    if page is not None:
        answer = await api.release_find_all(page)
        meta = _meta(
            ALL_RELEASES, [answer.retrieved_at], request, total=_total(answer.payload.pager)
        )
        return Result(data=_between(answer.payload.results, since, until), meta=meta)
    retrieved: list[datetime] = []
    ended: list[int] = []
    rule = None if since is None else _newest_before(since - ORDER_TOLERANCE)

    async def fetch(offset: int) -> _Page[Release]:
        number = offset // PAGE_SIZE
        answer = await api.release_find_all(number)
        retrieved.append(answer.retrieved_at)
        return _page(
            answer.payload.pager, answer.payload.results, number, "GET /api/v1/release/findAll"
        )

    def stop(items: Sequence[Release]) -> bool:
        if rule is not None and rule(items):
            ended.append(len(retrieved) - 1)
            return True
        return False

    releases, total = await fetch_pages(
        fetch,
        page_size=PAGE_SIZE,
        most=WALK_PAGES,
        paging="page",
        stop=None if rule is None else stop,
        key=_release_row,
        source=SOURCE,
    )
    if ended:
        note = (
            f"The walk ended at page {ended[0]}, the first page whose newest release is dated "
            f"more than 14 days before since ({since}); a release catalogued on a later page "
            "is not listed, and page reads it."
        )
    else:
        note = "The walk ended at the last page of esmis_api_release_findAll."
    meta = _meta(ALL_RELEASES, retrieved, request, total=total, notes=[note])
    return Result(data=_between(releases, since, until), meta=meta)


async def get_release_async(release_id: int | str) -> Result[Release]:
    """One release by its id: its publication's title, release time and each file's URL.

    One request (``esmis_api_release_findById``); an id ESMIS does not know raises
    ``NotFoundError`` (HTTP 404). ``files`` holds each file's URL in upstream order, its name
    the URL's last segment (``"wasde1026.txt"``), its format the extension, e.g. ``"pdf"``,
    ``"txt"``, ``"xls"``, ``"xml"``, ``"zip"``, ``"doc"`` or ``"asc"``, which
    ``Release.release_files()`` reads in Python; a release can keep an original and a revised
    file of one format, either first (releases 95621 and 95622).
    The catalog states no size, and ``download_release_file`` fetches a file in Python alone.
    Of a release that ESMIS prints for several agencies the first row is answered, and
    ``meta.notes`` names the others. ``meta.vintage`` is the release id. ``meta.published_at``
    is ``release_datetime`` as printed, its ``+0000`` dropped, never converted and flagged
    ``published_at_naive``: ESMIS's own calendar puts the release at noon Eastern.

    Args:
        release_id: A release's ``id``, as a number or as its text, as ``list_releases`` and
            ``list_recent_releases`` give it, e.g. ``796099`` or ``"796099"`` (the WASDE of
            2026-10-09), ``95621`` (the WASDE of 2013-08-12).
    """
    number = _number("release_id", release_id)
    found, others = await _release(number)
    release, request = found.payload, {"release_id": number}
    notes = [_listed_for(release, others)] if others else []
    meta = _meta(RELEASE, [found.retrieved_at], request, release=release, notes=notes)
    return Result(data=release, meta=meta)


async def download_release_file_async(
    release_id: int | str,
    *,
    dest: str | PathLike[str],
    format: str | None = None,
    name: str | None = None,
) -> Result[Downloaded]:
    """Download one file of a release to the path you name, e.g. the TXT of a WASDE.

    A bulk task, Python only: neither the MCP server nor the HTTP router serves it
    (``BULK_TASKS``). ``dest`` is checked first by core's ``check_dest``: a directory, or a
    path in a directory that does not exist, raises ``InvalidRequestError`` before any
    request, and so do a ``release_id`` that is no number and a call with neither ``format`` nor
    ``name``. Then two requests, at
    most 8 attempts with the client's retries: the release (``esmis_api_release_findById``),
    and the file chosen from its files as ``Release.release_files()`` reads them, streamed
    to ``dest`` by core's ``download``, never
    held in memory and never cached; nothing in it is read. ``name`` alone chooses the file
    with that name, ``format`` alone the first file of that format in upstream order, and
    both the named file, which must be of that format. A ``name`` the release lacks raises
    ``InvalidRequestError`` naming the release's files, a named file of another format one
    naming its format, and a ``format`` the release lacks one naming its formats, each
    after the release was read and before the file is requested; an unknown id raises
    ``NotFoundError``.
    ``meta.endpoint`` is the file's name as upstream prints it (``"wasde1026.txt"``),
    ``meta.vintage`` the release id, ``meta.request`` the release id, ``format`` and
    ``name`` as given, those left ``None`` omitted, and the file's URL, and
    ``meta.retrieved_at`` the older of the release lookup's time and the time the file was
    complete. ``meta.published_at`` is the
    release's ``release_datetime`` as printed with its ``+0000`` dropped, flagged
    ``published_at_naive``: ESMIS's own calendar puts the release at noon Eastern while
    the API prints ``+0000``, so the time is upstream's text, never converted.

    Args:
        release_id: A release's ``id``, as a number or as its text, e.g. ``796099`` or
            ``"796099"`` (the WASDE of 2026-10-09), ``95621`` (the WASDE of 2013-08-12).
        dest: The file to write, in a directory that exists, e.g. ``"wasde1026.txt"`` or
            ``Path("reports") / "wasde1026.txt"``; a file there is replaced.
        format: The file's format as ``Release.release_files()`` gives it, the extension in
            lower case, e.g. ``"txt"``, ``"xls"``, ``"xml"``, ``"pdf"``, ``"zip"``: the
            first file of that format as ESMIS lists them, an original or a revision, and
            ``name`` reaches the others. For release 95621, ``"xml"`` takes the original
            ``ORIGwasde-08-12-2013.xml``, listed before the revised ``wasde-08-12-2013.xml``;
            for release 95622, ``"pdf"`` takes the revision ``R1wasde-07-11-2013.pdf``,
            listed before ``wasde-07-11-2013.pdf`` and ``ORIGwasde-07-11-2013.pdf``.
            ``None`` (the default) leaves the choice to ``name``.
        name: A file's name as ``Release.release_files()`` gives it, e.g.
            ``name="wasde-08-12-2013.xml"`` for release 95621, the revised XML, which
            ``format="xml"`` alone does not reach, or ``name="wasde1026.txt"`` for
            release 796099. ``None`` (the default) chooses by ``format``.
    """
    target = check_dest(dest, source=SOURCE)
    number = _number("release_id", release_id)
    if format is None and name is None:
        raise InvalidRequestError(
            f"name the file of release {number} to download: pass format, name or both. "
            f"{NOTHING_SENT} get_release answers the release's files, and "
            "Release.release_files() reads their names and formats.",
            source=SOURCE,
        )
    found, _ = await _release(number)
    release = found.payload
    chosen = _select(release, format, name)
    downloaded = await client.download(chosen.url, target)
    request = {"release_id": number, "format": format, "name": name, "url": chosen.url}
    retrieved = [found.retrieved_at, downloaded.retrieved_at]
    meta = _meta(chosen.name, retrieved, request, release=release)
    return Result(data=downloaded, meta=meta)


download_release_file = sync(download_release_file_async)
get_agency = sync(get_agency_async)
get_publication = sync(get_publication_async)
get_release = sync(get_release_async)
list_agencies = sync(list_agencies_async)
list_publication_details = sync(list_publication_details_async)
list_publications = sync(list_publications_async)
list_recent_releases = sync(list_recent_releases_async)
list_releases = sync(list_releases_async)
search_publications = sync(search_publications_async)
