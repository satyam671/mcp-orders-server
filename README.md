# mcp-orders-server

A production-annotated MCP server built with the [official Python SDK](https://github.com/modelcontextprotocol/python-sdk).

This repo is the companion code for the article **"MCP Is Not a Feature. It's an Architecture Decision."** published on Medium.

> The code is intentionally more verbose than a minimal example. The inline comments are the point — they document eleven specific failure scenarios that don't show up in tutorials but will show up in production.

---

## What this server does

It wraps a simple in-memory orders database and exposes three MCP tools:

- `get_order` — retrieve full details for a single order by ID
- `list_recent_orders` — list orders created in the last N days
- `update_order_status` — update the status of an existing order

In a real system, the in-memory `ORDERS_DB` dict would be replaced with a database connection, API client, or cache layer. The tool structure, validation logic, error handling, and failure scenario annotations all stay the same.

---

## The eleven failure scenarios documented inline

| # | Where | What breaks |
|---|---|---|
| 1 | Logging setup | No audit trail when models pick wrong tools |
| 2 | `list_tools()` | Too many granular tools bloating context |
| 3 | `list_tools()` | Weak tool descriptions causing wrong selection |
| 4 | Input schema | Missing `additionalProperties: false` |
| 5 | `call_tool()` | No input validation before execution |
| 6 | `call_tool()` | Swallowing exceptions silently |
| 7 | `call_tool()` | Unknown tool name reaching the handler |
| 8 | `_get_order()` | Model passing lowercase order IDs |
| 9 | `_list_recent_orders()` | No bounds checking on numeric inputs |
| 10 | `_update_order_status()` | Assuming schema enforces enum constraints |
| 11 | `main()` | No startup health check before accepting connections |

---

## Setup

### Prerequisites

- Python 3.11 or higher
- pip

### 1. Clone the repo

```bash
git clone https://github.com/satyam671/mcp-orders-server.git
cd mcp-orders-server
```

### 2. Create a virtual environment

```bash
python -m venv venv
source venv/bin/activate        # macOS / Linux
venv\Scripts\activate           # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the server

```bash
python mcp_server.py
```

You should see:

```
2025-04-24 10:00:00 | INFO | orders-mcp-server | Orders MCP server starting up...
2025-04-24 10:00:00 | INFO | orders-mcp-server | Loaded 3 orders. Server ready.
```

The server is now listening on stdio and ready to accept connections from an MCP client.

### 5. Connect to Claude Desktop

Copy the config block from `examples/claude_desktop_config.json` and paste it into your Claude Desktop config file.

- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`

Update the `command` path to point to your Python executable inside the virtual environment and the absolute path to `mcp_server.py`.

Restart Claude Desktop. The orders tools should appear in the tool list.

---

## Running the tests

```bash
pytest tests/ -v
```

---

## Project structure

```
mcp-orders-server/
├── README.md
├── requirements.txt
├── mcp_server.py                  # Annotated server with 11 failure scenarios
├── tests/
│   ├── test_tool_validation.py    # Edge cases: missing args, wrong types, enum violations
│   ├── test_error_surfaces.py     # Confirm errors return isError=True, not silent fallback
│   └── test_startup_checks.py     # Startup dependency validation
├── examples/
│   ├── claude_desktop_config.json # Ready-to-paste MCP config block
│   └── agent_client_example.py    # How to connect programmatically
└── docs/
    └── failure-scenarios.md       # All 11 failure scenarios documented in prose
```

---

## Adapting this for production

1. Replace `ORDERS_DB` with a real database connection (PostgreSQL, SQLite, etc.)
2. Add authentication — the server currently trusts all callers
3. Add rate limiting per tool if your underlying data source has API limits
4. Move logging config to a separate `logging.yaml` or `logging.ini` for production
5. Run behind a process supervisor (systemd, supervisord, Docker) so it restarts on failure

---

## Author

Satyam Sahu — Data Engineer, Tech Content Writer  
[Medium](https://medium.com/@satyamsahu671) | [LinkedIn](https://linkedin.com/in/satyamsahu671)

---

## License

MIT
