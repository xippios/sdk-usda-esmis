- The nightly live run walks both release lists across a page to the page that ends them,
  meets an unknown release id, an unknown identifier and an identifier carrying `/`, finds
  one with a space, and downloads one older file from its hashed path, where each live call
  asked for page 0 or one good answer. It sends about 19 requests in place of 9.
  (https://github.com/xippios/sdk-usda-esmis/issues/31)
