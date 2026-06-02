"""
test_error_surfaces.py

Tests that confirm errors are surfaced explicitly to the model via isError=True,
rather than swallowed silently or returned as a successful (but wrong) response.

This matters because silent failures are the hardest category of MCP bugs to debug.
If the model gets a successful-looking response when something went wrong, it will
continue the task with bad data instead of stopping and reporting the problem.

Run with:
    pytest tests/test_error_surfaces.py -v
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from mcp_server import call_tool


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def is_error_result(result) -> bool:
    """Returns True if the result is explicitly flagged as an error."""
    return getattr(result, "isError", False) is True


def has_error_text(result) -> bool:
    """Returns True if the result contains at least one content block with text."""
    return (
        result.content is not None
        and len(result.content) > 0
        and len(result.content[0].text.strip()) > 0
    )


# ---------------------------------------------------------------------------
# get_order error surfaces
# ---------------------------------------------------------------------------

class TestGetOrderErrorSurfaces:

    @pytest.mark.asyncio
    async def test_missing_order_surfaces_error_not_empty_response(self):
        """
        Failure Scenario 6: a missing order should not return an empty or
        ambiguous response. It should set isError=True with explanatory text.
        """
        result = await call_tool("get_order", {"order_id": "ORD-999"})
        assert is_error_result(result), "Expected isError=True for missing order"
        assert has_error_text(result), "Expected error message text, got empty content"

    @pytest.mark.asyncio
    async def test_malformed_id_surfaces_error_not_none(self):
        result = await call_tool("get_order", {"order_id": "INVALID"})
        assert is_error_result(result)
        assert has_error_text(result)

    @pytest.mark.asyncio
    async def test_empty_arguments_surfaces_error(self):
        result = await call_tool("get_order", {})
        assert is_error_result(result)
        assert has_error_text(result)


# ---------------------------------------------------------------------------
# update_order_status error surfaces
# ---------------------------------------------------------------------------

class TestUpdateOrderStatusErrorSurfaces:

    @pytest.mark.asyncio
    async def test_invalid_enum_surfaces_error_with_valid_options(self):
        """
        The error message for an invalid status should tell the model
        what the valid options are, so it can self-correct.
        """
        result = await call_tool("update_order_status", {
            "order_id": "ORD-001",
            "new_status": "archived"
        })
        assert is_error_result(result)
        # The error text should list valid options so the model can retry correctly.
        error_text = result.content[0].text
        assert any(
            status in error_text
            for status in ["pending", "processing", "shipped", "delivered", "cancelled"]
        ), "Error message should include valid status options"

    @pytest.mark.asyncio
    async def test_missing_order_surfaces_error_not_silent_success(self):
        result = await call_tool("update_order_status", {
            "order_id": "ORD-000",
            "new_status": "shipped"
        })
        assert is_error_result(result)
        assert has_error_text(result)


# ---------------------------------------------------------------------------
# Unknown tool name
# ---------------------------------------------------------------------------

class TestUnknownToolSurfaces:

    @pytest.mark.asyncio
    async def test_unknown_tool_name_surfaces_error(self):
        """
        Failure Scenario 7: if an unknown tool name reaches the dispatcher,
        it should return isError=True rather than silently returning None
        or crashing the server.
        """
        result = await call_tool("nonexistent_tool", {"foo": "bar"})
        assert is_error_result(result)
        assert has_error_text(result)
        assert "not implemented" in result.content[0].text.lower()


# ---------------------------------------------------------------------------
# Confirm successful operations do NOT incorrectly set isError
# ---------------------------------------------------------------------------

class TestSuccessfulOperationsNotFlaggedAsErrors:

    @pytest.mark.asyncio
    async def test_valid_get_order_is_not_flagged_as_error(self):
        result = await call_tool("get_order", {"order_id": "ORD-001"})
        assert not is_error_result(result), (
            "Successful get_order should not have isError=True"
        )

    @pytest.mark.asyncio
    async def test_valid_list_recent_orders_is_not_flagged_as_error(self):
        result = await call_tool("list_recent_orders", {"days": 30})
        assert not is_error_result(result)

    @pytest.mark.asyncio
    async def test_valid_update_status_is_not_flagged_as_error(self):
        result = await call_tool("update_order_status", {
            "order_id": "ORD-001",
            "new_status": "delivered"
        })
        assert not is_error_result(result)
