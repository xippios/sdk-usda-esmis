"""The package's one configured ``AsyncClient`` and its error mapping (conventions §6).

The catalog is keyless and sends no rate-limit or quota headers, so the client keeps a
self-imposed pace and installs no ``QuotaPolicy`` (sdk-core ADR-0033, sdk-core ADR-0037).
It keeps upstream's answers in core's response cache, ``MemoryCache`` at core's default
lifetime of 300 s for every path, since the package only reads public data (conventions §6;
sdk-core ADR-0061, decision 11): a second call of a task within that time sends no request,
and its ``meta.retrieved_at`` is the time the first answer was stored. A file that
``download_release_file`` streams is never kept. ``classify`` maps the catalog's answers to
an unknown id and to an identifier carrying ``/``, and the gateway's to a network it does not
admit, once (sdk-core ADR-0031); every other answer falls through to core's status mapping, so
the endpoint wrappers never inspect a status code.
"""

import httpx
from xippios.core import (
    AsyncClient,
    AuthError,
    ClientConfig,
    EnvVar,
    InvalidRequestError,
    MemoryCache,
    NotFoundError,
    RateLimit,
    XippiosError,
    request_description,
)

from xippios.usda.esmis._version import __version__

SOURCE = "usda-esmis"
BASE_URL = "https://esmis.nal.usda.gov"
"""The host root; every catalog path keeps its ``/api/v1/`` prefix, as the OpenAPI
document's ``paths`` name it (its one server is ``https://esmis.nal.usda.gov``)."""
ENV_VARS: tuple[EnvVar, ...] = ()
"""The variables the package reads, for a host (conventions §7; sdk-core ADR-0026, amendment
2026-11-18, point c): none, as the API is keyless. An ``EnvVar`` names a variable and reads
none; a variable the source reads joins the list."""
# A self-imposed pace: upstream documents no per-second or per-minute limit (sdk-core ADR-0033
# decision 1).
RATE_LIMIT = RateLimit(per_minute=30, burst=1)

API_PREFIX = "/api/v1/"
"""The prefix of every operation in ``docs/upstream/openapi/esmis_public_api.yaml``."""


def _upstream_message(response: httpx.Response) -> str:
    """The ``message`` of the catalog's ``{"message": ...}`` error body, or ``""``.

    The 404 recorded for an unknown publication id carries ``{"message": ""}``
    (``tests/fixtures/publication_find_by_id/unknown.json``); a body that is not that
    shape gives ``""``.
    """
    try:
        payload = response.json()
    except ValueError:
        return ""
    message = payload.get("message") if isinstance(payload, dict) else None
    return message.strip() if isinstance(message, str) else ""


APACHE_NOT_FOUND = "<title>404 Not Found</title>"
"""The title of the web server's own 404 page, which the catalog's answers never carry:
the catalog answers JSON, and Drupal's HTML 404 is titled "Page not found"."""


def _sent_path(request: httpx.Request) -> str:
    """The request's path as sent, percent-escapes kept, its query left aside."""
    return request.url.raw_path.split(b"?", 1)[0].decode("ascii")


def _slash_refused(response: httpx.Response) -> bool:
    """Whether this is the web server's refusal of an encoded slash in the path.

    Both sides of the recorded answer
    (``tests/fixtures/publication_find_by_identifier/with_slash.json``): a request whose
    path carries ``%2F``, and a 404 with a ``text/html`` body, the web server's own page,
    not the catalog's JSON.
    """
    if "%2f" not in _sent_path(response.request).lower():
        return False
    if not response.headers.get("content-type", "").startswith("text/html"):
        return False
    try:
        body = response.text
    except (httpx.ResponseNotRead, UnicodeDecodeError):
        return False
    return APACHE_NOT_FOUND in body


GATEWAY_SERVER = "Microsoft-Azure-Application-Gateway"
"""How the gateway in front of ESMIS names itself in the ``server`` header of an answer of its
own, the version after it left aside; the recorded answers of ESMIS's own name ``Apache``
there."""


def _network_refused(response: httpx.Response) -> bool:
    """Whether this is the gateway's refusal of the network that the request came from.

    The recorded answer (``tests/fixtures/release_find_by_id/refused_network.json``) is a 403
    whose ``server`` header names the gateway.
    """
    server = response.headers.get("server", "")
    return response.status_code == 403 and server.startswith(GATEWAY_SERVER)


def classify(response: httpx.Response) -> XippiosError | None:
    """ESMIS's error answers as recorded, mapped once (sdk-core ADR-0031).

    The OpenAPI document defines one error response, ``ServerError`` ("Internal server
    error."), which no operation references, so the answers seen are the reference:

    - 404 for a path with an encoded slash (``%2F``), answered with the web server's own
      HTML page (``text/html``, titled ``404 Not Found``), is ``InvalidRequestError``,
      upstream's refusal of the request as given (conventions §5): ESMIS's web server
      answers it before the catalog sees it
      (``with_slash.json`` under ``tests/fixtures/publication_find_by_identifier/`` and
      ``tests/fixtures/release_find_by_identifier/``, one page for both). A raw slash
      is no route either, and Drupal's HTML "Page not found" for it falls under the next
      rule; the wrappers never send one. So an identifier carrying ``/`` (``"Market and
      Trade Economics Division/FDS"``) cannot be looked up (``docs/upstream/OBSERVED.md``,
      "An identifier carrying ``/`` cannot be looked up"). Of the 71 publications of the
      packaged table with such an identifier, 70 carry another without ``/`` (``"FDS"``),
      and publication 654 has none; the refusal names ``publication_id``, by which the tasks
      open any of them, and ``list_publications``, which lists their numbers and identifiers.
    - Any other 404 under ``/api/v1/`` is ``NotFoundError``: every lookup by id answers an
      unknown id with HTTP 404 ``{"message": ""}``, as recorded for
      ``esmis_api_agency_findById``, ``esmis_api_publication_findById``,
      ``esmis_api_release_findById`` and ``esmis_api_release_findByPubId``
      (``tests/fixtures/<wrapper>/unknown.json``). Upstream's ``message`` is quoted when
      it is not empty.
    - 403 from the gateway in front of ESMIS is ``AuthError``, the class that core gives the
      status, under a message of the package's own: the gateway answers a network that it does
      not admit with a page of HTML
      (``tests/fixtures/release_find_by_id/refused_network.json``;
      ``docs/upstream/OBSERVED.md``, "The gateway answers a network it does not admit with
      HTTP 403"), and core's message, which quotes the page's first words, reads as a rejected
      key, though the API takes none. The rule keys on the ``server`` header, which names the
      gateway, since ESMIS's own recorded answers name ``Apache`` there: any other 403 is
      core's, which quotes upstream's words. It reads neither the body nor the path, so a
      403 under that header has this message at any address. What the gateway answers at a
      file's address is not known, since no recording shows it (the same note).

    Everything else falls through to core's status mapping, and ``None`` is returned: the
    lookups by name answer an unknown acronym or identifier with HTTP 200 and nothing
    (``esmis_api_agency_findByAcronym`` an empty array;
    ``esmis_api_publication_findByAgency``, ``esmis_api_publication_findByIdentifier``
    and ``esmis_api_release_findByIdentifier`` empty ``results``), which is not an error
    at this layer. Messages name the method and the path, never the host or the query
    (conventions §5).
    """
    if _network_refused(response):
        return AuthError(
            f"ESMIS's gateway refused {request_description(response)} with HTTP 403. The API "
            "takes no key, so no credential was rejected: the gateway does not admit every "
            "network, and the same request may be answered from another one.",
            status=403,
            source=SOURCE,
        )
    request = response.request
    path = request.url.path
    if response.status_code != 404 or not path.startswith(API_PREFIX):
        return None
    if _slash_refused(response):
        return InvalidRequestError(
            f"ESMIS's web server refused {request_description(response)} with HTTP "
            "404: it does not accept an encoded slash (%2F) in a path, so a value carrying "
            "'/' cannot be looked up. Pass the publication's number as publication_id, or "
            "another of its identifiers; list_publications (over MCP, the tool "
            "usda_esmis_list_publications) lists both.",
            source=SOURCE,
        )
    message = _upstream_message(response)
    detail = f": {message}" if message else ""
    return NotFoundError(
        f"ESMIS has no record at {request_description(response)} (HTTP 404{detail})",
        source=SOURCE,
    )


config = ClientConfig(
    source=SOURCE,
    version=__version__,
    base_url=BASE_URL,
    rate_limit=RATE_LIMIT,
    cache=MemoryCache(),
    classify=classify,
)

client = AsyncClient(config)

__all__ = [
    "API_PREFIX",
    "BASE_URL",
    "ENV_VARS",
    "RATE_LIMIT",
    "SOURCE",
    "classify",
    "client",
    "config",
]
