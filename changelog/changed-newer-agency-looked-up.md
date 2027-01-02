- `get_agency` and `list_publication_details` admit an agency that ESMIS added after this version
  was built, where 0.4.2 refused its acronym: one that the packaged agency table lacks is looked
  up in ESMIS's own list, which the process keeps a day, and `meta.names` names it. An acronym
  that ESMIS's list lacks too, a mistyped one among them, is refused with `UnknownCode`, which
  names the day that list was read and its closest acronyms, where it named the packaged table
  and sent nothing, as `list_publications` still does. An acronym that the packaged table lacks
  costs one request more for the list, so one call sends at most 2 requests in `get_agency`,
  where it sent 1, and 25 in `list_publication_details`, where it sent 24.
  (sdk-core ADR-0074, https://github.com/xippios/sdk-usda-esmis/issues/134)
