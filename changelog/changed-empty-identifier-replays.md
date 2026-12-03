- The tests of `get_publication` and `list_releases` assert only the request that the empty
  identifier sends, where they served ESMIS's recorded answer to an unknown identifier: that
  request's path holds no segment for the identifier, and no recording shows what ESMIS answers
  there. A caller sees no change, as the package sends the empty identifier as 0.4.0 did.
  (https://github.com/xippios/sdk-usda-esmis/issues/105)
