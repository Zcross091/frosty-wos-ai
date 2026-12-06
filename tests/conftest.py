"""
pytest fixtures for Frosty Bot WOS tests.
Provides isolated, reusable mocks for Discord client, Century Games API, ChromaDB, AI providers, and registered players storage.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, PropertyMock
from datetime import datetime, timezone
import tempfile
import os
import json


@pytest.fixture
def mock_discord_client():
    """Mock discord.Client/Bot with common properties and methods."""
    client = MagicMock()
    client.user = MagicMock()
    client.user.id = 123456789
    client.user.name = "FrostyBot"
    client.user.discriminator = "0001"
    client.get_user = MagicMock(return_value=None)
    client.fetch_user = AsyncMock(return_value=MagicMock())
    client.tree = MagicMock()
    client.tree.sync = AsyncMock(return_value=[])
    client.tree.add_command = MagicMock()
    client.tree.remove_command = MagicMock()
    client.add_view = MagicMock()
    client.is_ready = MagicMock(return_value=True)
    client.latency = 0.05
    return client


@pytest.fixture
def mock_century_games_api():
    """Mock Century Games API responses for gift codes, alliance help, etc."""
    api = MagicMock()

    # Gift code redemption responses
    api.redeem_gift_code = AsyncMock(return_value={
        "success": True,
        "code": "TESTCODE123",
        "message": "Gift code redeemed successfully",
        "rewards": [{"item_id": 1001, "count": 100}]
    })

    # Alliance help responses
    api.alliance_help_query = AsyncMock(return_value={
        "success": True,
        "help_list": [
            {"player_id": "111", "state": 555, "help_count": 5},
            {"player_id": "222", "state": 555, "help_count": 3}
        ]
    })

    api.quick_help = AsyncMock(return_value={
        "success": True,
        "err_code": 20000,
        "message": "Help sent"
    })

    return api


@pytest.fixture
def mock_chromadb():
    """Mock ChromaDB client and collection."""
    chroma_mock = MagicMock()
    collection_mock = MagicMock()

    # Collection methods
    collection_mock.add = MagicMock()
    collection_mock.get = MagicMock(return_value={
        "ids": [],
        "documents": [],
        "metadatas": [],
        "embeddings": []
    })
    collection_mock.query = MagicMock(return_value={
        "ids": [[]],
        "documents": [[]],
        "metadatas": [[]],
        "distances": [[]]
    })
    collection_mock.count = MagicMock(return_value=0)
    collection_mock.delete = MagicMock()
    collection_mock.update = MagicMock()
    collection_mock.upsert = MagicMock()

    chroma_mock.get_collection = MagicMock(return_value=collection_mock)
    chroma_mock.create_collection = MagicMock(return_value=collection_mock)
    chroma_mock.delete_collection = MagicMock()
    chroma_mock.list_collections = MagicMock(return_value=[])

    return chroma_mock


@pytest.fixture
def mock_ai_providers():
    """Mock AI provider clients (Google GenAI, Groq, OpenAI)."""
    providers = MagicMock()

    # Google GenAI
    providers.genai = MagicMock()
    providers.genai.GenerativeModel = MagicMock()
    model_instance = MagicMock()
    model_instance.generate_content = AsyncMock(return_value=MagicMock(text="AI response"))
    model_instance.generate_content_async = AsyncMock(return_value=MagicMock(text="AI response"))
    providers.genai.GenerativeModel.return_value = model_instance

    # Groq
    providers.groq = MagicMock()
    providers.groq.AsyncGroq = MagicMock()
    groq_client = MagicMock()
    groq_client.chat.completions.create = AsyncMock(return_value=MagicMock(
        choices=[MagicMock(message=MagicMock(content="Groq response"))]
    ))
    providers.groq.AsyncGroq.return_value = groq_client

    # OpenAI
    providers.openai = MagicMock()
    providers.openai.AsyncOpenAI = MagicMock()
    openai_client = MagicMock()
    openai_client.chat.completions.create = AsyncMock(return_value=MagicMock(
        choices=[MagicMock(message=MagicMock(content="OpenAI response"))]
    ))
    providers.openai.AsyncOpenAI.return_value = openai_client

    return providers


@pytest.fixture
def isolated_registered_players_db():
    """Create an isolated registered_players.json file for testing."""
    # Create a temp file
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        temp_path = f.name
        initial_data = {
            "users": {}
        }
        json.dump(initial_data, f)

    # Save original env var if exists
    original_env = os.environ.get("REGISTERED_PLAYERS_FILE")

    # Set env var to point to temp file
    os.environ["REGISTERED_PLAYERS_FILE"] = temp_path

    yield temp_path

    # Cleanup
    if original_env is not None:
        os.environ["REGISTERED_PLAYERS_FILE"] = original_env
    else:
        os.environ.pop("REGISTERED_PLAYERS_FILE", None)

    if os.path.exists(temp_path):
        os.unlink(temp_path)


@pytest.fixture
def populated_registered_players_db(isolated_registered_players_db):
    """Create a registered_players.json with test data."""
    test_data = {
        "users": {
            "12345": {
                "discord_uid": "12345",
                "auto_claim": True,
                "auto_help": True,
                "notify_dm": True,
                "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "accounts": [
                    {
                        "player_id": "111",
                        "state": 555,
                        "label": "Main",
                        "claimed_codes": [],
                        "registered_at": "2024-01-01T00:00:00Z"
                    },
                    {
                        "player_id": "222",
                        "state": 555,
                        "label": "Alt",
                        "claimed_codes": ["CODE1", "CODE2"],
                        "registered_at": "2024-02-01T00:00:00Z"
                    }
                ]
            },
            "67890": {
                "discord_uid": "67890",
                "auto_claim": True,
                "auto_help": False,  # Disabled for this user
                "notify_dm": False,
                "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "accounts": [
                    {
                        "player_id": "333",
                        "state": 444,
                        "label": "Main",
                        "claimed_codes": [],
                        "registered_at": "2024-03-01T00:00:00Z"
                    }
                ]
            }
        }
    }

    with open(isolated_registered_players_db, 'w') as f:
        json.dump(test_data, f)

    return isolated_registered_players_db


@pytest.fixture
def mock_gateway_results():
    """Mock gateway probe results."""
    from wos_gateway_protocol import GatewayHealthResult

    return [
        GatewayHealthResult(id=1, host="gateway1.wos.com", port=443, online=True, latency_ms=45),
        GatewayHealthResult(id=2, host="gateway2.wos.com", port=443, online=True, latency_ms=52),
        GatewayHealthResult(id=3, host="gateway3.wos.com", port=443, online=False, latency_ms=0),
    ]


@pytest.fixture
def event_loop():
    """Create a fresh event loop for each test."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# Fixtures for bot module patching
@pytest.fixture(autouse=True)
def patch_bot_dependencies(monkeypatch):
    """Auto-patch bot module external dependencies for all tests."""
    # This fixture runs automatically for all tests
    # We don't patch everything globally - individual tests should patch what they need
    # But we ensure the module can import without side effects
    pass


# Helper functions for test assertions
def assert_embed_has_field(embed, field_name, expected_substring=None):
    """Assert an embed has a field with given name and optionally contains substring."""
    found = False
    for field in embed.fields:
        if field.name == field_name:
            found = True
            if expected_substring:
                assert expected_substring in field.value
            break
    assert found, f"Embed missing field: {field_name}"


def assert_embed_title(embed, expected_substring):
    """Assert embed title contains expected substring."""
    assert expected_substring in embed.title, f"Expected '{expected_substring}' in title '{embed.title}'"


def assert_embed_description(embed, expected_substring):
    """Assert embed description contains expected substring."""
    assert embed.description is not None, "Embed has no description"
    assert expected_substring in embed.description, f"Expected '{expected_substring}' in description '{embed.description}'"