- `get_publication` and `list_releases` take `publication_id`, a publication's number, in place
  of one of its identifiers: `get_publication(publication_id=1443)`. It opens the 95 of ESMIS's
  2,522 publications that no identifier names alone, 94 whose every identifier another
  publication shares and publication 654, whose one identifier holds a `/`, and lists a
  publication's own releases without the other's. A call with none or both of the two is
  refused before any request. (https://github.com/xippios/sdk-usda-esmis/issues/22,
  https://github.com/xippios/sdk-usda-esmis/issues/88)
