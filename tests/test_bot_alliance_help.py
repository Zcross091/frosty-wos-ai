# tests/test_bot_alliance_help.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import sys
import os

# Ensure the project root is in path
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


@pytest.mark.asyncio
async def test_alliance_help_loop_starts_in_on_ready():
    import bot
    from unittest.mock import MagicMock, AsyncMock, PropertyMock

    mock_user = MagicMock()
    mock_user.id = 123456789

    with patch.object(bot, "alliance_help_loop") as mock_loop, \
         patch.object(bot, "rotate_presence") as mock_rotate, \
         patch.object(bot, "check_timers") as mock_timers, \
         patch.object(bot, "auto_sync_gift_codes") as mock_sync, \
         patch.object(type(bot.bot), "tree", new_callable=PropertyMock) as tree_prop, \
         patch.object(type(bot.bot), "user", new=mock_user), \
         patch.object(bot, "ai_engine") as mock_ai, \
         patch.object(bot, "knowledge_base") as mock_kb:

        mock_loop.is_running.return_value = False
        mock_rotate.is_running.return_value = False
        mock_timers.is_running.return_value = False
        mock_sync.is_running.return_value = False
        tree_prop.return_value.sync = AsyncMock(return_value=[])
        mock_kb.get_count.return_value = 0

        await bot.on_ready()
        mock_loop.start.assert_called_once()


@pytest.mark.asyncio
async def test_alliance_help_tap_slash_command():
    import bot
    from registered_players import get_all_active_accounts

    mock_interaction = AsyncMock()
    mock_interaction.user.id = 12345
    mock_interaction.response.defer = AsyncMock()
    mock_interaction.followup.send = AsyncMock()

    mock_user_data = {
        "auto_help": True,
        "auto_claim": True,
        "notify_dm": True,
        "accounts": [{"player_id": "111", "state": 555, "label": "Main", "claimed_codes": [], "registered_at": "2024-01-01T00:00:00Z"}]
    }

    with patch("bot.send_alliance_help_for_user", return_value={"claimed": 2, "skipped": 0, "failed": 0}) as mock_dispatch, \
         patch("bot.registered_players.load_registered_players", return_value={"users": {"12345": mock_user_data}}), \
         patch("bot.registered_players.get_all_active_accounts", return_value=[{"discord_uid": "12345", "player_id": "111", "state": 555, "label": "Main"}]), \
         patch("bot.registered_players.get_player_accounts", return_value=[{"player_id": "111", "state": 555, "label": "Main"}]):

        await bot.slash_alliance_help.callback(mock_interaction, "tap")

    mock_interaction.followup.send.assert_called_once()
    args, kwargs = mock_interaction.followup.send.call_args
    assert "embed" in kwargs
    embed = kwargs["embed"]
    assert "Alliance Help Tap" in embed.title
    assert "Sent" in embed.description or "sent" in embed.description.lower()
    # Authorization fix: only the requesting user's accounts are processed
    mock_dispatch.assert_called_once_with(bot.bot, 12345)


@pytest.mark.asyncio
async def test_alliance_help_status_slash_command():
    import bot
    from registered_players import load_registered_players

    mock_interaction = AsyncMock()
    mock_interaction.user.id = 12345
    mock_interaction.response.defer = AsyncMock()
    mock_interaction.followup.send = AsyncMock()

    mock_user_data = {
        "auto_help": True,
        "auto_claim": True,
        "notify_dm": True,
        "accounts": [{"player_id": "111", "state": 555, "label": "Main", "claimed_codes": [], "registered_at": "2024-01-01T00:00:00Z"}]
    }

    with patch("bot.registered_players.load_registered_players", return_value={"users": {"12345": mock_user_data}}), \
         patch("bot.registered_players.get_all_active_accounts", return_value=[{"discord_uid": "12345", "player_id": "111", "state": 555, "label": "Main"}]):

        await bot.slash_alliance_help.callback(mock_interaction, "status")

    mock_interaction.followup.send.assert_called_once()
    args, kwargs = mock_interaction.followup.send.call_args
    assert "embed" in kwargs
    embed = kwargs["embed"]
    assert "Alliance Help Status" in embed.title
    assert "Enabled" in embed.description


@pytest.mark.asyncio
async def test_alliance_help_toggle_slash_command():
    import bot

    mock_interaction = AsyncMock()
    mock_interaction.user.id = 12345
    mock_interaction.response.defer = AsyncMock()
    mock_interaction.followup.send = AsyncMock()

    with patch("bot.registered_players.toggle_auto_help", return_value=False) as mock_toggle:
        await bot.slash_alliance_help.callback(mock_interaction, "toggle")

    mock_interaction.followup.send.assert_called_once()
    args, kwargs = mock_interaction.followup.send.call_args
    assert "embed" in kwargs
    embed = kwargs["embed"]
    assert "Alliance Help Toggled" in embed.title
    assert "Disabled" in embed.description
    mock_toggle.assert_called_once_with(12345)