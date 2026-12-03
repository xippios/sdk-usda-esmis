- `list_publications` takes `status`, `frequency` and `resource_type`, which keep the rows
  whose column equals the value, `list_publications(status="Active")`, still without a
  request. A value that the column never holds raises `UnknownCode` naming every value it
  holds, and the note of the MCP tool's cap names the three.
  (https://github.com/xippios/sdk-usda-esmis/issues/41)
