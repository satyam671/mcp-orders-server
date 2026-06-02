"""
agent_client_example.py

Shows how to connect to the orders MCP server programmatically using
the official Python MCP client library.

This is useful if you're building a custom agent or orchestration layer
rather than using Claude Desktop.

Prerequisites:
    pip install mcp anthropic

Usage:
    python examples/agent_client_example.py
"""

import asyncio
import json
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Update this to the absolute path of mcp_server.py on your machine.
SERVER_SCRIPT = str(Path(__file__).parent.parent / "mcp_server.py")

SERVER_PARAMS = StdioServerParameters(
    command="python",
    args=[SERVER_SCRIPT],
    env=None,
)


# ---------------------------------------------------------------------------
# Example client
# ---------------------------------------------------------------------------

async def run():
    print("Connecting to orders MCP server...\n")

    async with stdio_client(SERVER_PARAMS) as (read, write):
        async with ClientSession(read, write) as session:

            # Step 1: Initialise the session.
            await session.initialize()
            print("Session initialised.\n")

            # Step 2: Discover available tools.
            tools_response = await session.list_tools()
            print("Available tools:")
            for tool in tools_response.tools:
                print(f"  - {tool.name}: {tool.description[:60]}...")
            print()

            # Step 3: Call get_order.
            print("Calling get_order for ORD-001...")
            result = await session.call_tool("get_order", {"order_id": "ORD-001"})
            print("Result:")
            for block in result.content:
                print(block.text)
            print()

            # Step 4: Call list_recent_orders.
            print("Calling list_recent_orders for last 30 days...")
            result = await session.call_tool("list_recent_orders", {"days": 30})
            print("Result:")
            for block in result.content:
                print(block.text)
            print()

            # Step 5: Call update_order_status.
            print("Calling update_order_status on ORD-002...")
            result = await session.call_tool("update_order_status", {
                "order_id": "ORD-002",
                "new_status": "processing"
            })
            print("Result:")
            for block in result.content:
                print(block.text)
            print()

            # Step 6: Demonstrate error surfacing — invalid order ID.
            print("Calling get_order with invalid ID (expect error)...")
            result = await session.call_tool("get_order", {"order_id": "ORD-999"})
            print(f"isError: {result.isError}")
            for block in result.content:
                print(f"Error text: {block.text}")
            print()

    print("Done.")


if __name__ == "__main__":
    asyncio.run(run())
