- The docstring of `classify` and two tests on HTTP 403 say only what was recorded: what ESMIS's
  gateway answers at a file's address stays open, as `docs/upstream/OBSERVED.md` has it, and the
  test of a 403 that the gateway did not send serves a recorded answer changed in memory. No code
  of the package changes, so a caller sees no change.
  (https://github.com/xippios/sdk-usda-esmis/issues/122,
  https://github.com/xippios/sdk-usda-esmis/issues/123)
