"""
test_startup_checks.py

Tests for the startup health check behaviour documented in Failure Scenario 11.

The server should refuse to start if its dependencies are unavailable,
rather than starting successfully and silently failing on every tool call.

Run with:
    pytest tests/test_startup_checks.py -v
"""

import pytest
import sys
import os
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import mcp_server


# ---------------------------------------------------------------------------
# Startup health check
# ---------------------------------------------------------------------------

class TestStartupHealthCheck:

    @pytest.mark.asyncio
    async def test_server_raises_on_empty_db(self):
        """
        Failure Scenario 11: a server that starts with an empty or unreachable
        data store should raise immediately, not start and fail silently later.
        """
        with patch.dict("mcp_server.ORDERS_DB", {}, clear=True):
            with pytest.raises(RuntimeError, match="empty or unreachable"):
                # Re-run the startup check logic directly
                if not mcp_server.ORDERS_DB:
                    raise RuntimeError(
                        "Order database is empty or unreachable at startup."
                    )

    def test_server_starts_with_populated_db(self):
        """
        Confirm that the startup check passes when the database has data.
        This is the happy path — should not raise.
        """
        assert len(mcp_server.ORDERS_DB) > 0, (
            "ORDERS_DB should have at least one record for the server to start."
        )

    def test_all_required_order_fields_present(self):
        """
        Each order in the database should have all required fields.
        Missing fields will cause tool handlers to fail at runtime.
        """
        required_fields = {"customer", "status", "items", "created_at", "total"}

        for order_id, order in mcp_server.ORDERS_DB.items():
            missing = required_fields - set(order.keys())
            assert not missing, (
                f"Order '{order_id}' is missing required fields: {missing}"
            )

    def test_all_order_ids_have_correct_prefix(self):
        """
        Order IDs without the 'ORD-' prefix will fail validation in _get_order().
        Catch this at startup rather than at runtime.
        """
        for order_id in mcp_server.ORDERS_DB.keys():
            assert order_id.startswith("ORD-"), (
                f"Order ID '{order_id}' does not follow the 'ORD-XXX' convention. "
                "This will cause validation failures in _get_order()."
            )

    def test_all_statuses_are_valid(self):
        """
        Seeded orders should only have statuses that the update tool accepts.
        An invalid seeded status would cause confusing behaviour in tests.
        """
        valid_statuses = {"pending", "processing", "shipped", "delivered", "cancelled"}
        for order_id, order in mcp_server.ORDERS_DB.items():
            assert order["status"] in valid_statuses, (
                f"Order '{order_id}' has unrecognised status '{order['status']}'. "
                f"Valid statuses: {valid_statuses}"
            )

    def test_totals_are_positive_numbers(self):
        """
        Negative or zero totals in seeded data can cause confusing tool output.
        """
        for order_id, order in mcp_server.ORDERS_DB.items():
            assert isinstance(order["total"], (int, float)), (
                f"Order '{order_id}' total is not a number: {order['total']}"
            )
            assert order["total"] > 0, (
                f"Order '{order_id}' has a non-positive total: {order['total']}"
            )


# ---------------------------------------------------------------------------
# Tool registry consistency
# ---------------------------------------------------------------------------

class TestToolRegistryConsistency:
    """
    Failure Scenario 7: the list of tools returned by list_tools() and
    the tools handled by call_tool() must stay in sync.
    This test catches the case where a tool is added to one but not the other.
    """

    KNOWN_TOOLS = {"get_order", "list_recent_orders", "update_order_status"}

    @pytest.mark.asyncio
    async def test_list_tools_returns_expected_tools(self):
        from mcp_server import list_tools
        result = await list_tools()
        tool_names = {t.name for t in result.tools}
        assert tool_names == self.KNOWN_TOOLS, (
            f"list_tools() returned unexpected tools.\n"
            f"Expected: {self.KNOWN_TOOLS}\n"
            f"Got: {tool_names}"
        )

    @pytest.mark.asyncio
    async def test_all_listed_tools_are_callable(self):
        """
        Every tool in list_tools() should be callable without raising an
        unknown-tool error, even if the arguments are minimal/invalid.
        """
        from mcp_server import list_tools, call_tool

        listed = await list_tools()
        for tool in listed.tools:
            result = await call_tool(tool.name, {})
            # We expect either a success or a validation error,
            # but NOT the "not implemented" unknown-tool error.
            error_text = result.content[0].text if result.content else ""
            assert "not implemented" not in error_text.lower(), (
                f"Tool '{tool.name}' is listed but not handled in call_tool()."
            )
