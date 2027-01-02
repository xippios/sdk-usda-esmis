"""The packaged reference lists, read from ``reference/`` without a call (conventions §3).

``/refresh-reference-data`` writes them; ``PackagedList.load(PACKAGE, name)`` reads one.

ESMIS packages two tables in core's ``PackagedList`` shape, ``reference/agency.json`` and
``reference/publication.json``, the records of ``esmis_api_agency_findAll`` and of every page
of ``esmis_api_publication_findAll``, which ``scripts/refresh_reference.py`` declares in its
one ``LISTS`` and writes, never by hand; ``reference/README.md`` carries their provenance.
Neither makes an enum: the document's enumerations are written by hand in ``models.py``, so
the package has no ``enums.py``. ``AGENCIES`` declares the agency table's codes once, the
acronyms with their titles (sdk-core ADR-0045): ``list_publications`` checks its
``agency_acronym`` by it, ``get_agency`` and ``list_publication_details`` look one that it lacks
up in ESMIS's own list (sdk-core ADR-0074), which ``tasks`` hands it, since every wrapper imports
``models`` and ``models`` this module, and every answer that holds a release or a publication
names its agencies by it in ``meta.names`` (sdk-core ADR-0067). ``publication_column`` declares
the values of a column of the publication table, which ``list_publications`` checks its
``status``, ``frequency`` and ``resource_type`` by.
"""

from functools import cache

from xippios.core import PackagedCodes, PackagedList

from xippios.usda.esmis._client import SOURCE

__all__ = ["AGENCIES", "PACKAGE", "PACKAGED_LISTS", "PUBLICATION_COLUMNS", "publication_column"]

PACKAGE = "xippios.usda.esmis"
"""The package whose ``reference/`` holds the packaged tables, for ``PackagedList.load``."""

PACKAGED_LISTS: tuple[str, ...] = ("agency", "publication")
"""The lists that ship inside the package, ``reference/<name>.json``; the refresh script
declares exactly these in its one ``LISTS``, and ``tests/test_live.py`` names each in
``LIVE_LISTS`` or ``NO_LIVE_LIST``."""

AGENCIES: PackagedCodes = PackagedList.load(PACKAGE, "agency").codes(
    "acronym", "title", source=SOURCE
)
"""The agency table's acronyms, each named by its title, compared exactly as ESMIS spells
them: ``"ERS"`` is the Economic Research Service, and ``"ers"`` is no acronym."""

PUBLICATION_COLUMNS: tuple[str, ...] = ("status", "frequency", "resource_type")
"""The columns of the publication table that ``list_publications`` filters by their value."""


@cache
def publication_column(column: str) -> PackagedCodes:
    """The values that one column of the publication table holds, declared once (sdk-core ADR-0045).

    Each value its own name, compared exactly, in the order of the first row that holds it, e.g.
    ``"Active"`` and ``"Inactive"`` for ``status``; ``frequency`` holds ``""`` beside the
    document's values, on publication 1172. Declared on its first use, since the table holds
    2523 rows.

    Args:
        column: One of ``PUBLICATION_COLUMNS``, e.g. ``"status"``.
    """
    return PackagedList.load(PACKAGE, "publication").codes(column, source=SOURCE)
