# tests/test_alliance_help.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import asyncio
from wos_alliance_help import tap_alliance_help, DEFAULT_HELP_PAYLOAD
from wos_gateway_protocol import GatewayHealthResult


def make_mock_writer():
    """Create a mock writer with write() as MagicMock and drain/wait_closed as AsyncMock."""
    writer = MagicMock()
    writer.write = MagicMock()
    writer.drain = AsyncMock()
    writer.wait_closed = AsyncMock()
    writer.close = MagicMock()
    return writer


@pytest.mark.asyncio
async def test_tap_alliance_help_returns_standardized_dict():
    mock_reader = AsyncMock()
    mock_writer = make_mock_writer()

    # Mock probe_all_gateways to return empty online list (no fallback needed)
    mock_probe_result = []

    with patch("asyncio.open_connection", return_value=(mock_reader, mock_writer)), \
         patch("wos_alliance_help.probe_all_gateways", return_value=mock_probe_result):
        # Simulate successful response frame: length(2) + opcode(0x1d02) + payload
        # Frame format: 2-byte length BE (length of opcode+payload) + 2-byte opcode + payload
        # data len = 4 (opcode 2 bytes + 2 byte payload), opcode=0x1d02, payload=\x00\x00 (err_code=0)
        success_frame = b"\x00\x04\x1d\x02\x00\x00"  # len=4, opcode=0x1d02, payload=0x0000
        mock_reader.read.return_value = success_frame

        result = await tap_alliance_help("123456", 555, {"host": "test", "port": 30101, "id": "test"})

    assert "success" in result
    assert "err_code" in result
    assert "message" in result
    assert "raw" in result
    assert result["success"] is True
    assert result["err_code"] == 0


@pytest.mark.asyncio
async def test_tap_alliance_help_retries_on_rate_limit():
    mock_reader = AsyncMock()
    mock_writer = make_mock_writer()

    # First call returns rate limit (err_code=40004), second succeeds (err_code=0)
    # Frame format: len=4, opcode=0x1d02, payload=err_code (2 bytes LE)
    # 40004 = 0x9C44 -> LE payload bytes = 44 9C
    rate_limit_frame = b"\x00\x04\x1d\x02\x44\x9c"  # len=4, opcode=0x1d02, payload=0x9C44=40004 (LE)
    success_frame = b"\x00\x04\x1d\x02\x00\x00"  # len=4, opcode=0x1d02, payload=0x0000

    # First connection attempt returns rate limit, second succeeds
    mock_reader.read.side_effect = [rate_limit_frame, success_frame]

    # Mock probe_all_gateways to return empty online list (no fallback needed)
    mock_probe_result = []

    with patch("asyncio.open_connection", return_value=(mock_reader, mock_writer)), \
         patch("wos_alliance_help.probe_all_gateways", return_value=mock_probe_result), \
         patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        result = await tap_alliance_help("123456", 555, {"host": "test", "port": 30101, "id": "test"})

    assert result["success"] is True
    mock_sleep.assert_called_once()
    # Verify backoff ~5.5s was used
    args = mock_sleep.call_args
    assert args[0][0] == 5.5


@pytest.mark.asyncio
async def test_tap_alliance_help_tries_next_gateway_on_connection_error():
    mock_reader = AsyncMock()
    mock_writer = make_mock_writer()
    success_frame = b"\x00\x04\x1d\x02\x00\x00"
    mock_reader.read.return_value = success_frame

    # Mock probe_all_gateways to return one online fallback gateway
    mock_fallback = GatewayHealthResult(
        id="fallback_gw",
        name="Fallback Gateway",
        host="fallback.host",
        port=30101,
        provider="Test",
        region="Test",
        online=True,
        latency_ms=50.0
    )
    mock_probe_result = [mock_fallback]

    with patch("asyncio.open_connection", side_effect=[ConnectionRefusedError, (mock_reader, mock_writer)]), \
         patch("wos_alliance_help.probe_all_gateways", return_value=mock_probe_result):
        result = await tap_alliance_help("123456", 555, {"host": "fail", "port": 1234, "id": "test"})
        # Second gateway in list should be tried

    assert result["success"] is True