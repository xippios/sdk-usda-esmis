- A walk of `list_releases` or `list_recent_releases` answers a release once for each agency
  that ESMIS prints it for, as a call with `page` does: `list_releases(publication_id=1443)`
  returns release 794730 for `AMS-DA` and for `AMS`. In 0.4.1 a walk kept the first of these
  rows alone, and the release's other agency was lost. The rows of a release share its `id`, by
  which a caller counts releases. (https://github.com/xippios/sdk-usda-esmis/issues/93)
