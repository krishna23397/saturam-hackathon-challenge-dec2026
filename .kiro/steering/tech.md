# Tech and commands

- Python 3.12 in `./.venv` (run from the project root, inside WSL). Tests use `unittest`, not pytest.
- Run all tests: `./.venv/bin/python -m unittest discover -s tests -q` (baseline: 173 passing at CH07).
- Run one file: `./.venv/bin/python -m unittest tests.test_ch08_mcp -v`.
- Models: Azure OpenAI (Responses API) through `desk/llm.py`. Secrets come from `.env`; never print them.
- MCP SDK: `mcp==2.3.0` (class `MCPServer`, not `FastMCP`). Pin dependencies exactly.
- Data: `data/orders.db`, `data/catalog.csv`, `data/policies/`, `data/emails/` are seed data. Do not edit by hand.
- Tool rule: every tool call goes through `desk/tool_gateway.execute_tool` (validation, limits, audit).
- Challenges 1 to 7 use raw SDKs. From CH08 a framework is allowed only if we can explain what it does.

## Environment quirks
- The terminal tool can lag. For long runs write a script to /tmp, run it in the background, and read its log file.
- Tests that start MCP servers use subprocesses. Redirect audit and outbox with `DESK_AUDIT_FILE` and `DESK_OUTBOX`.
