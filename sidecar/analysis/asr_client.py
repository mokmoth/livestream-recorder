"""Volcano Engine (Doubao) ASR WebSocket client.

Implements the binary framing protocol for the bigmodel_nostream endpoint.
Provides a synchronous ``transcribe_wav`` wrapper that can be called from
any thread — it spins up an asyncio event loop internally.
"""

import asyncio
import gzip
import json
import struct
import uuid
from typing import Any

import aiohttp
from loguru import logger

# ---------------------------------------------------------------------------
# Protocol constants
# ---------------------------------------------------------------------------

_PROTOCOL_VERSION = 0b0001

_MSG_FULL_CLIENT_REQUEST = 0b0001
_MSG_AUDIO_ONLY_REQUEST = 0b0010
_MSG_SERVER_FULL_RESPONSE = 0b1001
_MSG_SERVER_ERROR_RESPONSE = 0b1111

_FLAG_POS_SEQUENCE = 0b0001
_FLAG_NEG_WITH_SEQUENCE = 0b0011

_SER_JSON = 0b0001
_COMP_GZIP = 0b0001

_WSS_URL = "wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream"
_SEGMENT_DURATION_MS = 200

# ---------------------------------------------------------------------------
# Header / request helpers
# ---------------------------------------------------------------------------


def _build_header(msg_type: int, flags: int, ser: int = _SER_JSON, comp: int = _COMP_GZIP) -> bytes:
    header = bytearray(4)
    header[0] = (_PROTOCOL_VERSION << 4) | 1  # version | headerSize=1 (4 bytes)
    header[1] = (msg_type << 4) | flags
    header[2] = (ser << 4) | comp
    header[3] = 0x00  # reserved
    return bytes(header)


def _build_full_client_request(seq: int) -> bytes:
    header = _build_header(_MSG_FULL_CLIENT_REQUEST, _FLAG_POS_SEQUENCE)
    payload = {
        "user": {"uid": "livestream-recorder"},
        "audio": {"format": "wav", "codec": "raw", "rate": 16000, "bits": 16, "channel": 1},
        "request": {
            "model_name": "bigmodel",
            "enable_itn": True,
            "enable_punc": True,
            "enable_ddc": True,
            "show_utterances": True,
            "enable_nonstream": False,
        },
    }
    compressed = gzip.compress(json.dumps(payload).encode())
    buf = bytearray()
    buf.extend(header)
    buf.extend(struct.pack(">i", seq))
    buf.extend(struct.pack(">I", len(compressed)))
    buf.extend(compressed)
    return bytes(buf)


def _build_audio_request(seq: int, segment: bytes, is_last: bool = False) -> bytes:
    if is_last:
        flags = _FLAG_NEG_WITH_SEQUENCE
        seq_val = -seq
    else:
        flags = _FLAG_POS_SEQUENCE
        seq_val = seq
    header = _build_header(_MSG_AUDIO_ONLY_REQUEST, flags, ser=_SER_JSON, comp=_COMP_GZIP)
    compressed = gzip.compress(segment)
    buf = bytearray()
    buf.extend(header)
    buf.extend(struct.pack(">i", seq_val))
    buf.extend(struct.pack(">I", len(compressed)))
    buf.extend(compressed)
    return bytes(buf)


# ---------------------------------------------------------------------------
# Response parser
# ---------------------------------------------------------------------------


def _parse_response(data: bytes) -> dict[str, Any]:
    """Parse a binary ASR response frame and return a dict with keys:
    code, is_last, payload (parsed JSON or None).
    """
    header_size = data[0] & 0x0F
    msg_type = data[1] >> 4
    flags = data[1] & 0x0F
    _ser = data[2] >> 4
    compression = data[2] & 0x0F

    payload = data[header_size * 4:]

    result: dict[str, Any] = {"code": 0, "is_last": False, "payload": None}

    if flags & 0x01:
        # has sequence
        payload = payload[4:]
    if flags & 0x02:
        result["is_last"] = True

    if msg_type == _MSG_SERVER_FULL_RESPONSE:
        _payload_size = struct.unpack(">I", payload[:4])[0]
        payload = payload[4:]
    elif msg_type == _MSG_SERVER_ERROR_RESPONSE:
        result["code"] = struct.unpack(">i", payload[:4])[0]
        _payload_size = struct.unpack(">I", payload[4:8])[0]
        payload = payload[8:]

    if not payload:
        return result

    if compression == _COMP_GZIP:
        try:
            payload = gzip.decompress(payload)
        except Exception:
            return result

    if _ser == _SER_JSON:
        try:
            result["payload"] = json.loads(payload.decode())
        except Exception:
            pass

    return result


# ---------------------------------------------------------------------------
# Async core
# ---------------------------------------------------------------------------


async def _transcribe_async(
    wav_path: str,
    app_key: str,
    access_key: str,
    resource_id: str,
) -> list[dict]:
    """Async implementation: connect, stream audio, collect utterances."""

    with open(wav_path, "rb") as f:
        audio_data = f.read()

    # Calculate segment size from WAV header
    if len(audio_data) < 44 or audio_data[:4] != b"RIFF":
        logger.error("ASR: invalid WAV file {}", wav_path)
        return []

    sample_rate = struct.unpack("<I", audio_data[24:28])[0]
    num_channels = struct.unpack("<H", audio_data[22:24])[0]
    bits_per_sample = struct.unpack("<H", audio_data[34:36])[0]
    bytes_per_sec = num_channels * (bits_per_sample // 8) * sample_rate
    segment_size = bytes_per_sec * _SEGMENT_DURATION_MS // 1000

    # Split audio data (skip header) into segments
    # Find data chunk
    pos = 36
    audio_start = 44  # default
    while pos < len(audio_data) - 8:
        chunk_id = audio_data[pos : pos + 4]
        chunk_size = struct.unpack("<I", audio_data[pos + 4 : pos + 8])[0]
        if chunk_id == b"data":
            audio_start = pos + 8
            break
        pos += 8 + chunk_size

    raw_audio = audio_data[audio_start:]
    segments: list[bytes] = []
    for i in range(0, len(raw_audio), segment_size):
        segments.append(raw_audio[i : i + segment_size])
    if not segments:
        return []

    reqid = str(uuid.uuid4())
    headers = {
        "X-Api-Resource-Id": resource_id,
        "X-Api-Request-Id": reqid,
        "X-Api-Access-Key": access_key,
        "X-Api-App-Key": app_key,
    }

    utterances: list[dict] = []

    async with aiohttp.ClientSession() as session:
        try:
            ws = await session.ws_connect(_WSS_URL, headers=headers)
        except Exception as exc:
            logger.error("ASR WebSocket connect failed: {}", exc)
            return []

        try:
            # 1. Send full client request (seq=1)
            seq = 1
            await ws.send_bytes(_build_full_client_request(seq))
            seq += 1

            # Wait for ack
            msg = await ws.receive(timeout=30.0)
            if msg.type == aiohttp.WSMsgType.BINARY:
                resp = _parse_response(msg.data)
                if resp["code"] != 0:
                    logger.error("ASR full-request rejected: {}", resp)
                    return []
            elif msg.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                logger.error("ASR WebSocket closed after full-request")
                return []

            # 2. Send audio segments
            total = len(segments)
            for i, segment in enumerate(segments):
                is_last = i == total - 1
                await ws.send_bytes(_build_audio_request(seq, segment, is_last=is_last))
                if not is_last:
                    seq += 1
                    await asyncio.sleep(_SEGMENT_DURATION_MS / 1000)

            # 3. Receive responses until last package
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.BINARY:
                    resp = _parse_response(msg.data)
                    if resp["code"] != 0:
                        logger.error("ASR error response: {}", resp)
                        break
                    if resp["payload"]:
                        _extract_utterances(resp["payload"], utterances)
                    if resp["is_last"]:
                        break
                elif msg.type in (aiohttp.WSMsgType.ERROR, aiohttp.WSMsgType.CLOSED):
                    break

        except Exception as exc:
            logger.error("ASR streaming error: {}", exc)
        finally:
            await ws.close()

    return utterances


def _extract_utterances(payload: dict, out: list[dict]) -> None:
    """Extract utterance text and timestamps from the ASR response payload."""
    result = payload.get("result", payload)

    utts = result.get("utterances", [])
    if utts:
        out.clear()  # Final result replaces intermediate ones
        for u in utts:
            text = u.get("text", "").strip()
            if not text:
                continue
            start_ms = u.get("start_time", 0)
            end_ms = u.get("end_time", 0)
            out.append({
                "text": text,
                "start_time": start_ms / 1000.0,
                "end_time": end_ms / 1000.0,
            })
        return

    # Fallback: single text field
    text = result.get("text", "").strip()
    if text:
        out.clear()
        out.append({"text": text, "start_time": 0.0, "end_time": 0.0})


# ---------------------------------------------------------------------------
# Public synchronous API
# ---------------------------------------------------------------------------


def transcribe_wav(
    wav_path: str,
    app_key: str,
    access_key: str,
    resource_id: str = "volc.bigasr.sauc.duration",
) -> list[dict]:
    """Transcribe a WAV file using Volcano Engine ASR.

    Returns a list of ``{"text": str, "start_time": float, "end_time": float}``
    where times are in seconds. Returns an empty list on failure.
    """
    try:
        return asyncio.run(
            _transcribe_async(wav_path, app_key, access_key, resource_id)
        )
    except Exception as exc:
        logger.error("ASR transcribe_wav failed: {}", exc)
        return []
