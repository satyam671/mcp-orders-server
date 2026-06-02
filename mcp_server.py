# mcp_server.py
# A production-annotated MCP server for a hypothetical "orders" system.
# This is intentionally more verbose than a minimal example.
# Read the inline notes — they're the point.
#
# Companion article:
# "MCP Is Not a Feature. It's an Architecture Decision."
# https://medium.com/@satyamsahu  <-- update with your actual article URL after publishing
#
# Author: Satyam Sahu
# GitHub: https://github.com/satyamsahu  <-- update with your actual GitHub handle

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Tool,
    TextContent,
    CallToolResult,
    ListToolsResult,
)

# ---------------------------------------------------------------------------
# LOGGING SETUP
# ---------------------------------------------------------------------------
# Configure structured logging early.
# FAILURE SCENARIO 1: Teams often skip this and end up with no visibility
# into which tools are being called, with what arguments, and how often.
# When the model starts picking wrong tools, you have no audit trail.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("orders-mcp-server")

# ---------------------------------------------------------------------------
# SIMULATED DATA STORE
# ---------------------------------------------------------------------------
# In production, replace this with your actual database connection,
# API client, or cache layer — whatever your tool actually wraps.
ORDERS_DB = {
    "ORD-001": {
        "customer": "Priya Sharma",
        "status": "shipped",
        "items": ["Widget A", "Widget B"],
        "created_at": "2025-04-20T10:00:00Z",
        "total": 149.99,
    },
    "ORD-002": {
        "customer": "Rohan Mehta",
        "status": "pending",
        "items": ["Gadget X"],
        "created_at": "2025-04-23T15:30:00Z",
        "total": 79.99,
    },
    "ORD-003": {
        "customer": "Anjali Verma",
        "status": "processing",
        "items": ["Component Z", "Widget A"],
        "created_at": "2025-04-24T08:15:00Z",
        "total": 220.00,
    },
}

app = Server("orders-service")


# ---------------------------------------------------------------------------
# TOOL REGISTRY
# ---------------------------------------------------------------------------
@app.list_tools()
async def list_tools() -> ListToolsResult:
    """
    This is what gets sent to the model on every connection (and in many
    implementations, on every turn). Every byte here costs you context tokens.

    FAILURE SCENARIO 2: Teams often expose too many granular tools.
    Instead of `get_order_status`, `get_order_items`, `get_order_total`
    as three separate tools, expose one `get_order` that returns the full
    record. The model can extract what it needs. You save token budget and
    reduce the chance of the model picking the wrong granular tool.

    FAILURE SCENARIO 3: Weak tool descriptions cause wrong tool selection.
    The description IS the signal the model uses to choose. Write it like
    documentation for a human who has 30 seconds to decide.
    """
    return ListToolsResult(
        tools=[
            Tool(
                name="get_order",
                # Good description: specific, states what data is returned,
                # and hints at when to use it vs. the other tools.
                description=(
                    "Retrieve full details for a single order by its order ID. "
                    "Returns customer name, current status, item list, creation "
                    "timestamp, and total value. Use this when you know the "
                    "specific order ID you're looking up."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "order_id": {
                            "type": "string",
                            "description": (
                                "The order identifier, e.g. 'ORD-001'. "
                                "Always prefix with 'ORD-'."
                            ),
                        }
                    },
                    "required": ["order_id"],
                    # FAILURE SCENARIO 4: Not setting additionalProperties: false
                    # means the model can hallucinate extra parameters that your
                    # handler doesn't expect. The OWASP MCP security guidance
                    # explicitly recommends this constraint.
                    "additionalProperties": False,
                },
            ),
            Tool(
                name="list_recent_orders",
                description=(
                    "List orders created in the last N days. Returns a summary "
                    "of each order (ID, customer, status, total). Use this for "
                    "broad queries like 'show me recent orders' or 'what orders "
                    "came in this week'. Do NOT use this to look up a specific order."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "days": {
                            "type": "integer",
                            "description": "Number of days to look back. Defaults to 7.",
                            "default": 7,
                            "minimum": 1,
                            "maximum": 90,
                        }
                    },
                    "required": [],
                    "additionalProperties": False,
                },
            ),
            Tool(
                name="update_order_status",
                description=(
                    "Update the status of an existing order. Valid statuses are: "
                    "'pending', 'processing', 'shipped', 'delivered', 'cancelled'. "
                    "Use this only when explicitly instructed to change an order's "
                    "status. Do NOT infer a status change from context."
                ),
                inputSchema={
                    "type": "object",
                    "properties": {
                        "order_id": {"type": "string"},
                        "new_status": {
                            "type": "string",
                            "enum": [
                                "pending",
                                "processing",
                                "shipped",
                                "delivered",
                                "cancelled",
                            ],
                        },
                    },
                    "required": ["order_id", "new_status"],
                    "additionalProperties": False,
                },
            ),
        ]
    )


# ---------------------------------------------------------------------------
# TOOL DISPATCHER
# ---------------------------------------------------------------------------
@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> CallToolResult:
    """
    FAILURE SCENARIO 5: No input validation before execution.
    Treat all tool inputs as untrusted. They come from an LLM, not directly
    from a user. The model can hallucinate arguments, misformat strings, or
    pass values that look syntactically valid but are semantically wrong.
    Always validate before executing any side-effecting operation.

    FAILURE SCENARIO 6: Swallowing exceptions silently.
    If your tool handler throws an exception and you don't surface it clearly
    back to the model, the model may retry with different arguments, try a
    different tool, or fabricate a response. All three outcomes are bad.
    Return structured error content so the model can reason about the failure.
    """
    logger.info(f"Tool called: {name} | Arguments: {arguments}")

    try:
        if name == "get_order":
            return await _get_order(arguments)
        elif name == "list_recent_orders":
            return await _list_recent_orders(arguments)
        elif name == "update_order_status":
            return await _update_order_status(arguments)
        else:
            # FAILURE SCENARIO 7: Unknown tool name reached the handler.
            # This shouldn't happen if your list_tools() and call_tool()
            # are in sync, but it can happen during development or after
            # a partial server update. Surface it explicitly.
            logger.error(f"Unknown tool requested: {name}")
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=f"Error: Tool '{name}' is not implemented on this server.",
                    )
                ],
                isError=True,
            )

    except Exception as e:
        logger.error(f"Unhandled exception in tool '{name}': {e}", exc_info=True)
        return CallToolResult(
            content=[
                TextContent(
                    type="text",
                    text=(
                        f"Internal error executing '{name}': {str(e)}. "
                        "This is a server-side failure. Do not retry automatically."
                    ),
                )
            ],
            isError=True,
        )


# ---------------------------------------------------------------------------
# TOOL HANDLERS
# ---------------------------------------------------------------------------
async def _get_order(arguments: dict) -> CallToolResult:
    order_id = arguments.get("order_id", "").strip()

    # Validate format before hitting the database.
    # FAILURE SCENARIO 8: The model sometimes passes lowercase 'ord-001'
    # instead of 'ORD-001'. Either normalise here or document clearly in
    # the schema. We normalise, because the model shouldn't have to care.
    order_id = order_id.upper()

    if not order_id.startswith("ORD-"):
        return CallToolResult(
            content=[
                TextContent(
                    type="text",
                    text=f"Invalid order ID format: '{order_id}'. Expected format: 'ORD-XXX'.",
                )
            ],
            isError=True,
        )

    order = ORDERS_DB.get(order_id)

    if not order:
        return CallToolResult(
            content=[
                TextContent(
                    type="text",
                    text=f"Order '{order_id}' not found.",
                )
            ],
            isError=True,
        )

    result = (
        f"Order: {order_id}\n"
        f"Customer: {order['customer']}\n"
        f"Status: {order['status']}\n"
        f"Items: {', '.join(order['items'])}\n"
        f"Total: ${order['total']:.2f}\n"
        f"Created: {order['created_at']}"
    )

    logger.info(f"Successfully retrieved order {order_id}")
    return CallToolResult(content=[TextContent(type="text", text=result)])


async def _list_recent_orders(arguments: dict) -> CallToolResult:
    days = arguments.get("days", 7)

    # FAILURE SCENARIO 9: No bounds checking on numeric inputs.
    # The schema says maximum: 90, but the model can still send 9999 if
    # it hallucinates. Clamp or reject at the handler level, not just the schema.
    if not isinstance(days, int) or days < 1 or days > 90:
        days = 7  # Safe fallback — log the correction.
        logger.warning("Invalid 'days' argument received, defaulting to 7.")

    cutoff = datetime.now() - timedelta(days=days)

    recent = []
    for order_id, order in ORDERS_DB.items():
        order_date = datetime.fromisoformat(
            order["created_at"].replace("Z", "+00:00")
        ).replace(tzinfo=None)
        if order_date >= cutoff:
            recent.append(
                f"- {order_id}: {order['customer']} | {order['status']} | ${order['total']:.2f}"
            )

    if not recent:
        return CallToolResult(
            content=[
                TextContent(
                    type="text",
                    text=f"No orders found in the last {days} days.",
                )
            ]
        )

    result = f"Orders from the last {days} days:\n" + "\n".join(recent)
    return CallToolResult(content=[TextContent(type="text", text=result)])


async def _update_order_status(arguments: dict) -> CallToolResult:
    order_id = arguments.get("order_id", "").strip().upper()
    new_status = arguments.get("new_status", "")

    valid_statuses = {"pending", "processing", "shipped", "delivered", "cancelled"}

    # Double-check enum validation even though it's in the schema.
    # FAILURE SCENARIO 10: Some host implementations don't enforce enum
    # constraints before calling your handler. Never assume the schema
    # does your validation for you.
    if new_status not in valid_statuses:
        return CallToolResult(
            content=[
                TextContent(
                    type="text",
                    text=(
                        f"Invalid status '{new_status}'. "
                        f"Must be one of: {', '.join(sorted(valid_statuses))}."
                    ),
                )
            ],
            isError=True,
        )

    if order_id not in ORDERS_DB:
        return CallToolResult(
            content=[
                TextContent(type="text", text=f"Order '{order_id}' not found.")
            ],
            isError=True,
        )

    old_status = ORDERS_DB[order_id]["status"]
    ORDERS_DB[order_id]["status"] = new_status

    # Always log state-changing operations with before/after values.
    logger.info(f"Order {order_id} status changed: {old_status} -> {new_status}")

    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=(
                    f"Updated order {order_id}: "
                    f"'{old_status}' -> '{new_status}'."
                ),
            )
        ]
    )


# ---------------------------------------------------------------------------
# ENTRYPOINT
# ---------------------------------------------------------------------------
async def main():
    """
    FAILURE SCENARIO 11: Running without any startup health check.
    Before the server starts accepting connections, verify that your
    dependencies (database, external APIs, config) are actually reachable.
    A server that starts successfully but can't reach its database will
    silently return errors on every tool call instead of failing at startup
    where it's easy to catch.
    """
    logger.info("Orders MCP server starting up...")

    # Simulate a startup dependency check.
    # In production: test your DB connection, validate env variables, etc.
    if not ORDERS_DB:
        raise RuntimeError("Order database is empty or unreachable at startup.")

    logger.info(f"Loaded {len(ORDERS_DB)} orders. Server ready.")

    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
