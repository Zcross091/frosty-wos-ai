"""
❄️ Whiteout Survival Alliance Help Tap — TCP Gateway Client
Uses existing WosPacketCodec framing and OPCODE_QUICK_HELP (0x1d02).
"""

import asyncio
import logging
import struct
from typing import Dict, Any
import discord
from wos_gateway_protocol import WosPacketCodec, OPCODE_QUICK_HELP, probe_all_gateways

logger = logging.getLogger("WosAllianceHelp")

# Default payload for OPCODE_QUICK_HELP — spike determines exact bytes.
# Start with empty payload; can be overridden per-account or via env.
DEFAULT_HELP_PAYLOAD = b""

# Error codes from wos_giftcode_api.ERROR_CODE_MESSAGES that trigger backoff
RATE_LIMIT_CODES = {40004, 40002, 429}


async def tap_alliance_help(
    player_id: str,
    state: int,
    gateway: Dict[str, Any],
    payload: bytes = DEFAULT_HELP_PAYLOAD,
    timeout: float = 15.0
) -> Dict[str, Any]:
    """
    Connect to a WOS gateway, send OPCODE_QUICK_HELP frame, parse response.
    On connection error, falls back to other online gateways from DEFAULT_GATEWAYS.
    Returns standardized dict: {success, err_code, message, raw}.
    """
    # Build frame: [2-byte len BE][2-byte opcode][seq byte][payload]
    # For help tap, we may not need a seq byte; follow WosPacketCodec.encode_frame
    frame = WosPacketCodec.encode_frame(OPCODE_QUICK_HELP, payload)

    # Try the provided gateway first, then fallback to online gateways from DEFAULT_GATEWAYS
    gateways_to_try = [gateway]

    # Add fallback gateways from DEFAULT_GATEWAYS (excluding the one already tried)
    probed = await probe_all_gateways(timeout=3.0)
    online_gateways = [g for g in probed if g.online]
    for g in online_gateways:
        fallback = {"id": g.id, "host": g.host, "port": g.port}
        if fallback["host"] != gateway["host"] or fallback["port"] != gateway["port"]:
            gateways_to_try.append(fallback)

    last_error = None
    for gw in gateways_to_try:
        host = gw["host"]
        port = gw["port"]
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port),
                timeout=timeout
            )
        except asyncio.TimeoutError:
            last_error = {"success": False, "err_code": -1, "message": f"Connection timeout to {host}:{port}", "raw": {}}
            continue
        except (ConnectionRefusedError, OSError) as e:
            last_error = {"success": False, "err_code": -2, "message": f"Connection error: {e}", "raw": {}}
            continue
        except Exception as e:
            last_error = {"success": False, "err_code": -2, "message": f"Connection error: {e}", "raw": {}}
            continue

        try:
            writer.write(frame)
            await writer.drain()

            # Read response — use WosPacketCodec.decode_frame
            buffer = bytearray()
            while True:
                chunk = await asyncio.wait_for(reader.read(4096), timeout=timeout)
                if not chunk:
                    break
                buffer.extend(chunk)
                decoded = WosPacketCodec.decode_frame(bytes(buffer))
                if decoded:
                    frame_len, opcode, resp_payload, total = decoded
                    # Parse response payload for err_code / success
                    # Alliance help response format TBD from spike; assume err_code at offset 0 (2 bytes LE or BE)
                    err_code = 0
                    success = True
                    if len(resp_payload) >= 2:
                        err_code = struct.unpack("<H", resp_payload[:2])[0]  # guess LE; adjust after spike
                        success = (err_code == 20000 or err_code == 0)

                    # Retry on rate limit codes (5.5s backoff, one retry on SAME connection)
                    if err_code in RATE_LIMIT_CODES:
                        logger.warning(f"[AllianceHelp] Rate limited on {player_id} via {gw.get('id', 'unknown')}. Backing off 5.5s...")
                        await asyncio.sleep(5.5)
                        # Re-send frame on same connection and read response
                        try:
                            writer.write(frame)
                            await writer.drain()
                            buffer2 = bytearray()
                            while True:
                                chunk2 = await asyncio.wait_for(reader.read(4096), timeout=timeout)
                                if not chunk2:
                                    break
                                buffer2.extend(chunk2)
                                decoded2 = WosPacketCodec.decode_frame(bytes(buffer2))
                                if decoded2:
                                    frame_len2, opcode2, resp_payload2, total2 = decoded2
                                    err_code2 = 0
                                    success2 = True
                                    if len(resp_payload2) >= 2:
                                        err_code2 = struct.unpack("<H", resp_payload2[:2])[0]
                                        success2 = (err_code2 == 20000 or err_code2 == 0)
                                    writer.close()
                                    await writer.wait_closed()
                                    return {
                                        "success": success2,
                                        "err_code": err_code2,
                                        "message": "Alliance help sent" if success2 else f"Gateway err_code: {err_code2}",
                                        "raw": {"opcode": opcode2.hex(), "payload": resp_payload2.hex()}
                                    }
                            writer.close()
                            await writer.wait_closed()
                        except Exception as e:
                            logger.warning(f"[AllianceHelp] Rate-limit retry failed for {player_id}: {e}")
                            writer.close()
                            await writer.wait_closed()
                        # Rate limit retry failed, fall through to try next gateway

                    writer.close()
                    await writer.wait_closed()

                    return {
                        "success": success,
                        "err_code": err_code,
                        "message": "Alliance help sent" if success else f"Gateway err_code: {err_code}",
                        "raw": {"opcode": opcode.hex(), "payload": resp_payload.hex()}
                    }
            # No complete frame received
            writer.close()
            await writer.wait_closed()
            last_error = {"success": False, "err_code": -3, "message": "Incomplete response from gateway", "raw": {}}
            continue

        except asyncio.TimeoutError:
            writer.close()
            await writer.wait_closed()
            last_error = {"success": False, "err_code": -1, "message": "Response timeout", "raw": {}}
            continue
        except Exception as e:
            writer.close()
            await writer.wait_closed()
            last_error = {"success": False, "err_code": -2, "message": f"Error during help tap: {e}", "raw": {}}
            continue

    # All gateways failed
    return last_error or {"success": False, "err_code": -4, "message": "All gateways failed", "raw": {}}


async def _tap_with_retry(player_id: str, state: int, gateway: Dict[str, Any], payload: bytes) -> Dict[str, Any]:
    """Single gateway attempt with retry on rate limit (delegates to tap_alliance_help which handles retries)."""
    return await tap_alliance_help(player_id, state, gateway, payload)


async def send_alliance_help_to_all_accounts(bot) -> Dict[str, int]:
    """
    Dispatcher: iterate all active accounts (auto_help=True), send help tap,
    pace 2.5s between accounts, DM results if notify_dm=True.
    Returns {"claimed": int, "skipped": int, "failed": int}
    """
    from registered_players import get_all_active_accounts

    active_accounts = get_all_active_accounts()
    if not active_accounts:
        logger.info("[AllianceHelp] No active accounts with auto_help enabled.")
        return {"claimed": 0, "skipped": 0, "failed": 0}

    logger.info(f"🚀 [AllianceHelp] Starting help-tap queue across {len(active_accounts)} accounts...")
    claimed = 0
    skipped = 0
    failed = 0

    # Use first online gateway from DEFAULT_GATEWAYS (probe_all_gateways returns sorted)
    gateways = await probe_all_gateways(timeout=3.0)
    online_gateways = [g for g in gateways if g.online]
    if not online_gateways:
        logger.error("[AllianceHelp] No online gateways available.")
        return {"claimed": 0, "skipped": 0, "failed": len(active_accounts)}

    primary_gateway = {
        "id": online_gateways[0].id,
        "host": online_gateways[0].host,
        "port": online_gateways[0].port,
    }

    # Colors for DM embed
    SUCCESS_COLOR = 0x2ECC71
    ERROR_COLOR = 0xE74C3C

    for acc in active_accounts:
        uid_str = acc.get("discord_uid")
        pid = acc.get("player_id")
        state = acc.get("state")
        label = acc.get("label", "Main")
        notify_dm = acc.get("notify_dm", True)

        if not pid or not state or not uid_str:
            skipped += 1
            continue

        # Note: no per-code deduplication like gift codes — alliance help is recurring
        try:
            res = await _tap_with_retry(pid, state, primary_gateway, DEFAULT_HELP_PAYLOAD)

            is_success = res["success"]
            if is_success:
                claimed += 1
                msg = "✅ Alliance help sent successfully"
            else:
                failed += 1
                msg = res.get("message", "Failed")

            logger.info(f"[AllianceHelp] {pid} [{label}] (State {state}): {msg}")

            if notify_dm:
                try:
                    user = bot.get_user(int(uid_str)) or await bot.fetch_user(int(uid_str))
                    if user:
                        color = SUCCESS_COLOR if is_success else ERROR_COLOR
                        dm_embed = discord.Embed(
                            title="🤝 Frosty Alliance Help Update",
                            description=(
                                f"Alliance help tap completed for your character.\n\n"
                                f"🏷️ **Account:** **{label}**\n"
                                f"👤 **Player ID:** `{pid}`\n"
                                f"🏰 **State:** `{state}`\n\n"
                                f"{msg}"
                            ),
                            color=color
                        )
                        dm_embed.set_footer(text="Frosty Bot • Automated Alliance Help")
                        await user.send(embed=dm_embed)
                except Exception as dm_err:
                    logger.debug(f"[AllianceHelp] Could not send DM to {uid_str}: {dm_err}")

        except Exception as e:
            failed += 1
            logger.error(f"[AllianceHelp] Error for account {pid} (user {uid_str}): {e}")

        # Rate-limit pacing between accounts
        await asyncio.sleep(2.5)

    logger.info(f"✨ [AllianceHelp] Finished queue: {claimed} sent, {skipped} skipped, {failed} failed.")
    return {"claimed": claimed, "skipped": skipped, "failed": failed}


async def send_alliance_help_for_user(bot, discord_user_id: int) -> Dict[str, int]:
    """
    Dispatcher: iterate active accounts for a SPECIFIC USER (auto_help=True), send help tap,
    pace 2.5s between accounts, DM results if notify_dm=True.
    Returns {"claimed": int, "skipped": int, "failed": int}
    """
    from registered_players import get_all_active_accounts

    all_active_accounts = get_all_active_accounts()
    user_accounts = [acc for acc in all_active_accounts if str(acc.get("discord_uid")) == str(discord_user_id)]

    if not user_accounts:
        logger.info(f"[AllianceHelp] No active accounts with auto_help enabled for user {discord_user_id}.")
        return {"claimed": 0, "skipped": 0, "failed": 0}

    logger.info(f"🚀 [AllianceHelp] Starting help-tap queue for user {discord_user_id} across {len(user_accounts)} accounts...")
    claimed = 0
    skipped = 0
    failed = 0

    # Use first online gateway from DEFAULT_GATEWAYS (probe_all_gateways returns sorted)
    gateways = await probe_all_gateways(timeout=3.0)
    online_gateways = [g for g in gateways if g.online]
    if not online_gateways:
        logger.error("[AllianceHelp] No online gateways available.")
        return {"claimed": 0, "skipped": 0, "failed": len(user_accounts)}

    primary_gateway = {
        "id": online_gateways[0].id,
        "host": online_gateways[0].host,
        "port": online_gateways[0].port,
    }

    # Colors for DM embed
    SUCCESS_COLOR = 0x2ECC71
    ERROR_COLOR = 0xE74C3C

    for acc in user_accounts:
        uid_str = acc.get("discord_uid")
        pid = acc.get("player_id")
        state = acc.get("state")
        label = acc.get("label", "Main")
        notify_dm = acc.get("notify_dm", True)

        if not pid or not state or not uid_str:
            skipped += 1
            continue

        # Note: no per-code deduplication like gift codes — alliance help is recurring
        try:
            res = await _tap_with_retry(pid, state, primary_gateway, DEFAULT_HELP_PAYLOAD)

            is_success = res["success"]
            if is_success:
                claimed += 1
                msg = "✅ Alliance help sent successfully"
            else:
                failed += 1
                msg = res.get("message", "Failed")

            logger.info(f"[AllianceHelp] {pid} [{label}] (State {state}): {msg}")

            if notify_dm:
                try:
                    user = bot.get_user(int(uid_str)) or await bot.fetch_user(int(uid_str))
                    if user:
                        color = SUCCESS_COLOR if is_success else ERROR_COLOR
                        dm_embed = discord.Embed(
                            title="🤝 Frosty Alliance Help Update",
                            description=(
                                f"Alliance help tap completed for your character.\n\n"
                                f"🏷️ **Account:** **{label}**\n"
                                f"👤 **Player ID:** `{pid}`\n"
                                f"🏰 **State:** `{state}`\n\n"
                                f"{msg}"
                            ),
                            color=color
                        )
                        dm_embed.set_footer(text="Frosty Bot • Automated Alliance Help")
                        await user.send(embed=dm_embed)
                except Exception as dm_err:
                    logger.debug(f"[AllianceHelp] Could not send DM to {uid_str}: {dm_err}")

        except Exception as e:
            failed += 1
            logger.error(f"[AllianceHelp] Error for account {pid} (user {uid_str}): {e}")

        # Rate-limit pacing between accounts
        await asyncio.sleep(2.5)

    logger.info(f"✨ [AllianceHelp] Finished queue for user {discord_user_id}: {claimed} sent, {skipped} skipped, {failed} failed.")
    return {"claimed": claimed, "skipped": skipped, "failed": failed}