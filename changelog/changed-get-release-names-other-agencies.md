- `get_release`, over MCP `usda_esmis_get_release`, names in `meta.notes` the other agencies of
  a release that ESMIS prints for more than one: `get_release(794730)` answers the row of `AMS`
  as before, and its note says that the release is listed for `AMS-DA` too. In 0.4.2 nothing in
  the answer named the second agency. A release of one agency has no note, and
  `download_release_file` answers as before.
  (https://github.com/xippios/sdk-usda-esmis/issues/118,
  https://github.com/xippios/sdk-usda-esmis/issues/130)
