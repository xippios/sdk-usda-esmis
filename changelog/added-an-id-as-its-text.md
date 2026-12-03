- `get_release` and `download_release_file` take a release's `id` as it came out,
  `get_release(release.id)`, beside the number, and `publication_id` and `agency_id` take both
  forms too. `meta.request` holds the number whichever went in, and a text that is no number is
  refused before any request. (https://github.com/xippios/sdk-usda-esmis/issues/30)
