"""``GET /api/v1/release/findAll``: one page of every release.

Operation ``esmis_api_release_findAll`` of ``docs/upstream/openapi/esmis_public_api.yaml``,
"Returns a paginated list of all releases.": the query parameter ``page``, an integer,
default ``0``; the response ``ReleaseResults``, 0-based pages of 25. Recorded:
``tests/fixtures/release_find_all/page0.json`` (1542025 releases, 61681 pages, the
highest ids first), and ten pages of one later walk, ``2026_12_03_page0.json`` to
``2026_12_03_page7.json``, ``2026_12_03_page22.json`` and ``2026_12_03_page23.json``, whose
order ``docs/upstream/OBSERVED.md`` states ("``/release/findAll`` lists the highest id first").
"""

from xippios.core import Answer

from xippios.usda.esmis._client import client
from xippios.usda.esmis.models import ReleaseResults

__all__ = ["release_find_all"]

OPERATION = "esmis_api_release_findAll"


async def release_find_all(page: int = 0) -> Answer[ReleaseResults]:
    """Call ``esmis_api_release_findAll``.

    Args:
        page: ``page``, 0-based, upstream's default ``0``, e.g. ``0``.

    Returns:
        The ``Answer``, when it was retrieved and, as its payload, the page's ``pager`` and its
        releases.
    """
    return await client.get_answer(
        "/api/v1/release/findAll", params={"page": page}, parse=ReleaseResults, endpoint=OPERATION
    )
