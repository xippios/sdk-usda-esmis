- `get_agency`, over MCP `usda_esmis_get_agency`, returns one agency by its acronym,
  `get_agency("WAOB")`, or by its number, `get_agency(agency_id=3)`. An acronym that the
  packaged agency table lacks raises `UnknownCode` before any request, and a number that ESMIS
  does not know `NotFoundError`. (https://github.com/xippios/sdk-usda-esmis/issues/24,
  https://github.com/xippios/sdk-usda-esmis/issues/88)
