# tests/test_registered_players.py
import pytest
from registered_players import get_all_active_accounts, toggle_auto_help, load_registered_players, save_registered_players

def test_auto_help_flag_defaults_true(tmp_path):
    # Setup isolated DB
    import registered_players
    original_db = registered_players.DB_PATH
    registered_players.DB_PATH = str(tmp_path / "test_players.json")
    try:
        save_registered_players({"users": {"123": {"accounts": [{"player_id": "111", "state": 555, "label": "Main", "claimed_codes": [], "registered_at": "2024-01-01T00:00:00Z"}], "auto_claim": True, "notify_dm": True}}})
        accounts = get_all_active_accounts()
        assert len(accounts) == 1
        assert accounts[0]["player_id"] == "111"
    finally:
        registered_players.DB_PATH = original_db

def test_auto_help_false_excludes_account(tmp_path):
    import registered_players
    original_db = registered_players.DB_PATH
    registered_players.DB_PATH = str(tmp_path / "test_players.json")
    try:
        save_registered_players({"users": {"123": {"accounts": [{"player_id": "111", "state": 555, "label": "Main", "claimed_codes": [], "registered_at": "2024-01-01T00:00:00Z"}], "auto_claim": True, "notify_dm": True, "auto_help": False}}})
        accounts = get_all_active_accounts()
        assert len(accounts) == 0
    finally:
        registered_players.DB_PATH = original_db

def test_toggle_auto_help(tmp_path):
    import registered_players
    original_db = registered_players.DB_PATH
    registered_players.DB_PATH = str(tmp_path / "test_players.json")
    try:
        save_registered_players({"users": {"123": {"accounts": [], "auto_claim": True, "notify_dm": True}}})
        assert toggle_auto_help(123, False) is False
        assert toggle_auto_help(123, True) is True
        assert toggle_auto_help(123) is False  # flip
    finally:
        registered_players.DB_PATH = original_db
