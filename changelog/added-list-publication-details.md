- `list_publication_details`, over MCP `usda_esmis_list_publication_details`, reads the
  publications live with every field of `Publication`, the keywords, the description and the
  coming release times among them: an agency's list whole,
  `list_publication_details(agency_acronym="WAOB")`, or one page of any list,
  `list_publication_details(page=0)`. A walk of more than 24 pages, as every publication's
  is, is refused after its first request, naming `page`, and an acronym that the packaged
  agency table lacks before any request. (https://github.com/xippios/sdk-usda-esmis/issues/23,
  https://github.com/xippios/sdk-usda-esmis/issues/88)
