"""
test_tool_validation.py

Tests for input validation in each tool handler.
Covers: missing required arguments, wrong types, malformed IDs, enum violations,
and out-of-bounds numeric values.

Run with:
    pytest tests/test_tool_validation.py -v
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from mcp_server import _get_order, _list_recent_orders, _update_order_status


# ---------------------------------------------------------------------------
# get_order
# ---------------------------------------------------------------------------

class TestGetOrder:

    @pytest.mark.asyncio
    async def test_valid_order_id(self):
        result = await _get_order({"order_id": "ORD-001"})
        assert result.isError is not True
        assert "Priya Sharma" in result.content[0].text

    @pytest.mark.asyncio
    async def test_lowercase_order_id_is_normalised(self):
        """The handler should normalise 'ord-001' to 'ORD-001' silently."""
        result = await _get_order({"order_id": "ord-001"})
        assert result.isError is not True
        assert "ORD-001" in result.content[0].text

    @pytest.mark.asyncio
    async def test_missing_prefix_returns_error(self):
        """An ID without the 'ORD-' prefix should return a clear error."""
        result = await _get_order({"order_id": "001"})
        assert result.isError is True
        assert "Invalid order ID format" in result.content[0].text

    @pytest.mark.asyncio
    async def test_empty_order_id_returns_error(self):
        result = await _get_order({"order_id": ""})
        assert result.isError is True

    @pytest.mark.asyncio
    async def test_nonexistent_order_returns_error(self):
        result = await _get_order({"order_id": "ORD-999"})
        assert result.isError is True
        assert "not found" in result.content[0].text

    @pytest.mark.asyncio
    async def test_missing_order_id_key(self):
        """Handler should not crash if the model omits the argument entirely."""
        result = await _get_order({})
        assert result.isError is True

    @pytest.mark.asyncio
    async def test_whitespace_in_order_id_is_stripped(self):
        result = await _get_order({"order_id": "  ORD-001  "})
        assert result.isError is not True


# ---------------------------------------------------------------------------
# list_recent_orders
# ---------------------------------------------------------------------------

class TestListRecentOrders:

    @pytest.mark.asyncio
    async def test_default_days(self):
        """Calling with no arguments should default to 7 days without error."""
        result = await _list_recent_orders({})
        assert result.isError is not True

    @pytest.mark.asyncio
    async def test_valid_days(self):
        result = await _list_recent_orders({"days": 30})
        assert result.isError is not True

    @pytest.mark.asyncio
    async def test_days_above_maximum_is_clamped(self):
        """
        Failure Scenario 9: the model can send values above the schema maximum.
        Handler should clamp to the default rather than crash.
        """
        result = await _list_recent_orders({"days": 9999})
        # Should not error — should silently default to 7
        assert result.isError is not True

    @pytest.mark.asyncio
    async def test_days_below_minimum_is_clamped(self):
        result = await _list_recent_orders({"days": 0})
        assert result.isError is not True

    @pytest.mark.asyncio
    async def test_days_as_string_is_clamped(self):
        """The model occasionally sends integers as strings."""
        result = await _list_recent_orders({"days": "seven"})
        assert result.isError is not True

    @pytest.mark.asyncio
    async def test_days_as_float_is_handled(self):
        result = await _list_recent_orders({"days": 7.5})
        # Should not crash regardless of whether it clamps or accepts
        assert result.content is not None


# ---------------------------------------------------------------------------
# update_order_status
# ---------------------------------------------------------------------------

class TestUpdateOrderStatus:

    @pytest.mark.asyncio
    async def test_valid_status_update(self):
        result = await _update_order_status({
            "order_id": "ORD-002",
            "new_status": "processing"
        })
        assert result.isError is not True
        assert "processing" in result.content[0].text

    @pytest.mark.asyncio
    async def test_invalid_status_returns_error(self):
        """
        Failure Scenario 10: some hosts don't enforce enum constraints.
        The handler must reject invalid values explicitly.
        """
        result = await _update_order_status({
            "order_id": "ORD-001",
            "new_status": "refunded"  # Not a valid enum value
        })
        assert result.isError is True
        assert "Invalid status" in result.content[0].text

    @pytest.mark.asyncio
    async def test_empty_status_returns_error(self):
        result = await _update_order_status({
            "order_id": "ORD-001",
            "new_status": ""
        })
        assert result.isError is True

    @pytest.mark.asyncio
    async def test_nonexistent_order_returns_error(self):
        result = await _update_order_status({
            "order_id": "ORD-999",
            "new_status": "shipped"
        })
        assert result.isError is True
        assert "not found" in result.content[0].text

    @pytest.mark.asyncio
    async def test_all_valid_statuses_are_accepted(self):
        valid_statuses = ["pending", "processing", "shipped", "delivered", "cancelled"]
        for status in valid_statuses:
            result = await _update_order_status({
                "order_id": "ORD-001",
                "new_status": status
            })
            assert result.isError is not True, f"Expected valid status '{status}' to be accepted"
