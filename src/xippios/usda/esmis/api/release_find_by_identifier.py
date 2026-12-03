"""``GET /api/v1/release/findByIdentifier/{publicationIdentifier}``: a publication's releases.

Operation ``esmis_api_release_findByIdentifier`` of
``docs/upstream/openapi/esmis_public_api.yaml``, "Search a paginated list of releases by
their publication's identifier.": the path parameter ``publicationIdentifier``, a string
(the document's example: ``CropProg``), and the query parameter ``page``, an integer,
default ``0``; the response ``ReleaseResults``, 0-based pages of 25. Recorded:
``tests/fixtures/release_find_by_identifier/wasde_page0.json`` (703 WASDE releases, 29
pages, the latest ``release_datetime`` first), the same answer as
``esmis_api_release_findByPubId`` for its publication id. An unknown identifier answers
HTTP 200 with empty ``results`` and every pager count ``0`` (``unknown.json``), returned
as such, where ``esmis_api_release_findByPubId`` answers an unknown id with a 404.

The identifier is URL-quoted with ``safe=""``, so one with a space is looked up as any other
(``with_space.json``, ``"Market and Trade Economics Division"``). ESMIS's web server refuses
one carrying ``/`` with the HTML 404 it answers the publication lookup with
(``with_slash.json``, ``"Market and Trade Economics Division/FDS"``), which
``_client.classify`` raises as ``InvalidRequestError`` (``docs/upstream/OBSERVED.md``, "An
identifier carrying ``/`` cannot be looked up").
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.usda.esmis._client import client
from xippios.usda.esmis.models import ReleaseResults

__all__ = ["release_find_by_identifier"]

OPERATION = "esmis_api_release_findByIdentifier"


async def release_find_by_identifier(
    publication_identifier: str, page: int = 0
) -> Answer[ReleaseResults]:
    """Call ``esmis_api_release_findByIdentifier``.

    Args:
        publication_identifier: ``publicationIdentifier``, one of a
            ``Publication.identifier``, e.g. ``"wasde"``, ``"CropProg"``.
        page: ``page``, 0-based, upstream's default ``0``, e.g. ``0``.

    Returns:
        The ``Answer``, when it was retrieved and, as its payload, the page's ``pager`` and its
        releases.

    Raises:
        InvalidRequestError: The identifier carries ``/``, which ESMIS refuses.
    """
    path = f"/api/v1/release/findByIdentifier/{quote(publication_identifier, safe='')}"
    return await client.get_answer(
        path, params={"page": page}, parse=ReleaseResults, endpoint=OPERATION
    )
