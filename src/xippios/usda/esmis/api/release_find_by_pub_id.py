"""``GET /api/v1/release/findByPubId/{publicationId}``: a publication's releases by its id.

Operation ``esmis_api_release_findByPubId`` of
``docs/upstream/openapi/esmis_public_api.yaml``, "Search a paginated list of releases by
their publication's ID.": the path parameter ``publicationId``, an ``integer`` in the
document (its example: ``2179``), and the query parameter ``page``, an integer, default
``0``; the response ``ReleaseResults``, 0-based pages of 25. Recorded:
``tests/fixtures/release_find_by_pub_id/1659_page0.json`` (703 WASDE releases, 29 pages,
the latest ``release_datetime`` first). Of two publications that share an identifier each
answers its own releases alone (``1443_page0.json`` and ``2064_page0.json``;
``docs/upstream/OBSERVED.md``, "An identifier that two publications share answers both"),
and publication 654, whose one identifier holds a ``/``, its three (``654_page0.json``). An
unknown publication id answers HTTP 404
``{"message": ""}`` (``unknown.json``), which ``_client.classify`` raises as
``NotFoundError``, not an empty page.
"""

from xippios.core import Answer

from xippios.usda.esmis._client import client
from xippios.usda.esmis.models import ReleaseResults

__all__ = ["release_find_by_pub_id"]

OPERATION = "esmis_api_release_findByPubId"


async def release_find_by_pub_id(publication_id: int, page: int = 0) -> Answer[ReleaseResults]:
    """Call ``esmis_api_release_findByPubId``.

    Args:
        publication_id: ``publicationId``, the number of a ``Publication.id``, e.g.
            ``1659`` (WASDE).
        page: ``page``, 0-based, upstream's default ``0``, e.g. ``0``.

    Returns:
        The ``Answer``, when it was retrieved and, as its payload, the page's ``pager`` and its
        releases.

    Raises:
        NotFoundError: No publication has this id (HTTP 404).
    """
    path = f"/api/v1/release/findByPubId/{publication_id}"
    return await client.get_answer(
        path, params={"page": page}, parse=ReleaseResults, endpoint=OPERATION
    )
