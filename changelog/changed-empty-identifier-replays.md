- The tests of `get_publication` and `list_releases` check that the empty identifier is sent as
  0.4.0 sent it, through Python, the MCP tool and the HTTP route, and assert that request alone.
  No answer is served for it, since its path holds no segment for the identifier and no
  recording shows what ESMIS answers there. A caller sees no change.
  (https://github.com/xippios/sdk-usda-esmis/issues/105)
