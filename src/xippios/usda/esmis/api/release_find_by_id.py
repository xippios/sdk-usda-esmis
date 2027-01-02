"""``GET /api/v1/release/findById/{releaseId}``: one release by its id.

Operation ``esmis_api_release_findById`` of ``docs/upstream/openapi/esmis_public_api.yaml``,
"Search for a single release's metadata by its ID.": the path parameter ``releaseId``, an
``integer`` in the document (its example: ``795266``), although ``Release.id`` arrives as
a string of digits; the response ``ReleaseResults``, a pager and a result for each of the
release's agencies: one for the WASDE of 2026-10-09
(``tests/fixtures/release_find_by_id/796099.json``), two for release 794730
(``794730.json``; ``docs/upstream/OBSERVED.md``, "The lookup of a release answers a row for
each of its agencies"). An unknown id answers HTTP 404 ``{"message": ""}``
(``unknown.json``), which ``_client.classify`` raises as ``NotFoundError``.
"""

from xippios.core import Answer

from xippios.usda.esmis._client import client
from xippios.usda.esmis.models import ReleaseResults

__all__ = ["release_find_by_id"]

OPERATION = "esmis_api_release_findById"


async def release_find_by_id(release_id: int) -> Answer[ReleaseResults]:
    """Call ``esmis_api_release_findById``.

    Args:
        release_id: ``releaseId``, the number of a ``Release.id``, e.g. ``796099``.

    Returns:
        The ``Answer``, when it was retrieved and, as its payload, the ``pager`` and the release,
        one result for each of its agencies.

    Raises:
        NotFoundError: No release has this id (HTTP 404).
    """
    return await client.get_answer(
        f"/api/v1/release/findById/{release_id}", parse=ReleaseResults, endpoint=OPERATION
    )
