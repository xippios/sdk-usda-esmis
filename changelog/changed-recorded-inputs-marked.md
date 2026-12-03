- The tests that hand a recorded body straight to a parser, `tests/test_api.py` through its
  helper `recorded_body` and `tests/test_refresh_reference.py` through `recorded_page`, say
  that the body is an input of the test and no answer from ESMIS, as sdk-core's conventions
  §10 have it. A caller sees no change. (https://github.com/xippios/sdk-usda-esmis/issues/96)
