- A call from a network that ESMIS's gateway does not admit raises an `AuthError` that says so:
  the gateway refused the request with HTTP 403 and the API takes no key, where the message
  quoted a page of HTML and read as a rejected key. The error's class and its `status` stay, so
  no `except` changes, and `docs/upstream/OBSERVED.md` notes what was seen of the refusal.
  (https://github.com/xippios/sdk-usda-esmis/issues/112)
