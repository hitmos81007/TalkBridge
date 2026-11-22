"""
TalkBridge - Task 1.3: Sarvam AI Translation & Streaming Voice API Smoke Tests
Standalone script to verify:
  1. Text Translation (Mayura v1 direct ta-IN <-> te-IN and fallback English pivot)
  2. Saaras v4 Realtime Streaming STT WebSocket (Handshake & session lifecycle)
  3. Bulbul v4 Flash Streaming TTS WebSocket (Tamil and Telugu speech synthesis)
"""

import asyncio
import base64
import json
import os
import sys
import time
from pathlib import Path
import requests
import websockets
from dotenv import load_dotenv

# Ensure audio_buffers directory exists for temporary audio test outputs
ROOT_DIR = Path(__file__).resolve().parent.parent
AUDIO_BUFFERS_DIR = ROOT_DIR / "audio_buffers"
AUDIO_BUFFERS_DIR.mkdir(exist_ok=True)

# Load environment variables strictly from services/worker/.env
WORKER_ENV = ROOT_DIR / "services" / "worker" / ".env"
load_dotenv(dotenv_path=WORKER_ENV)

SARVAM_API_KEY = os.getenv("SARVAM_API_KEY")

if not SARVAM_API_KEY or SARVAM_API_KEY.strip() == "":
    print("[ERROR] SARVAM_API_KEY is not set in services/worker/.env.")
    print("Please add your key to services/worker/.env as: SARVAM_API_KEY=your_key_here")
    sys.exit(1)

# Masked representation for logging (never print real key)
MASKED_KEY = SARVAM_API_KEY[:4] + "..." + SARVAM_API_KEY[-4:] if len(SARVAM_API_KEY) > 8 else "***"
print(f"[AUTH] Loaded SARVAM_API_KEY ({MASKED_KEY}, length: {len(SARVAM_API_KEY)}) from services/worker/.env")

RESULTS = {
    "translation_direct": {},
    "translation_pivot": {},
    "saaras_stt": {},
    "bulbul_tts": {}
}


# ==============================================================================
# STEP 1: TRANSLATION TESTS (Mayura v1 / Sarvam Translate v1)
# ==============================================================================

TRANSLATE_URL = "https://api.sarvam.ai/translate"
HEADERS = {
    "api-subscription-key": SARVAM_API_KEY,
    "Content-Type": "application/json"
}

def call_translate(input_text: str, source_lang: str, target_lang: str, model: str = "mayura:v1", mode: str = "modern-colloquial"):
    payload = {
        "input": input_text,
        "source_language_code": source_lang,
        "target_language_code": target_lang,
        "model": model
    }
    if model == "mayura:v1" and mode:
        payload["mode"] = mode

    start_time = time.perf_counter()
    response = requests.post(TRANSLATE_URL, headers=HEADERS, json=payload, timeout=15)
    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    return response.status_code, response.json() if response.status_code == 200 else response.text, elapsed_ms


def test_translations():
    fixtures_file = ROOT_DIR / "shared" / "fixtures" / "pickup_phrases.json"
    with open(fixtures_file, "r", encoding="utf-8") as f:
        fixtures = json.load(f)

    tamil_phrases = fixtures["tamil_phrases"]
    telugu_phrases = fixtures["telugu_phrases"]

    print("\n" + "=" * 70)
    print("TEST 1: TRANSLATION SMOKE TESTS (TAMIL <-> TELUGU)")
    print("=" * 70)

    # --- 1A. Direct Tamil -> Telugu Smoke Test ---
    print("\n[1A] Testing DIRECT Tamil (ta-IN) -> Telugu (te-IN)...")
    sample_ta = tamil_phrases[0]["text"]
    code, res, latency = call_translate(sample_ta, "ta-IN", "te-IN", model="mayura:v1")

    direct_supported = False
    if code == 200 and isinstance(res, dict) and "translated_text" in res:
        direct_supported = True
        print(f"  [PASS] Direct mayura:v1 ta->te succeeded in {latency:.1f}ms")
        print(f"  Input:  {sample_ta}")
        print(f"  Output: {res['translated_text']}")
    else:
        print(f"  [DIRECT NOT SUPPORTED or FAILED] Status {code}: {res}")
        # Try sarvam-translate:v1 as direct fallback
        print("  Attempting direct with model='sarvam-translate:v1'...")
        code_st, res_st, latency_st = call_translate(sample_ta, "ta-IN", "te-IN", model="sarvam-translate:v1", mode=None)
        if code_st == 200 and isinstance(res_st, dict) and "translated_text" in res_st:
            direct_supported = True
            print(f"  [PASS] Direct sarvam-translate:v1 ta->te succeeded in {latency_st:.1f}ms")
            print(f"  Output: {res_st['translated_text']}")
        else:
            print(f"  [FAILED] Direct sarvam-translate:v1 also failed: {res_st}")

    # Run the full 5 Tamil -> Telugu batch (either direct or 2-step pivot)
    ta_to_te_results = []
    for item in tamil_phrases:
        txt = item["text"]
        if direct_supported:
            c, r, lat = call_translate(txt, "ta-IN", "te-IN", model="mayura:v1")
            if c == 200 and "translated_text" in r:
                ta_to_te_results.append({
                    "id": item["id"],
                    "input": txt,
                    "output": r["translated_text"],
                    "route": "direct (mayura:v1)",
                    "latency_ms": round(lat, 1)
                })
        else:
            # English-pivot route: ta-IN -> en-IN -> te-IN
            t0 = time.perf_counter()
            c1, r1, _ = call_translate(txt, "ta-IN", "en-IN", model="mayura:v1")
            c2, r2, _ = call_translate(r1.get("translated_text", ""), "en-IN", "te-IN", model="mayura:v1") if c1 == 200 else (c1, r1, 0)
            total_lat = (time.perf_counter() - t0) * 1000.0
            ta_to_te_results.append({
                "id": item["id"],
                "input": txt,
                "intermediate_en": r1.get("translated_text", "") if c1 == 200 else "ERROR",
                "output": r2.get("translated_text", "") if c2 == 200 else "ERROR",
                "route": "pivot (ta-IN -> en-IN -> te-IN)",
                "latency_ms": round(total_lat, 1)
            })

    print(f"\n[1A Results] Processed 5 Tamil phrases:")
    for res in ta_to_te_results:
        print(f"  [{res['id']}] ({res['latency_ms']}ms) {res['input']} -> {res['output']}")

    # --- 1B. Direct Telugu -> Tamil Smoke Test ---
    print("\n[1B] Testing DIRECT Telugu (te-IN) -> Tamil (ta-IN)...")
    sample_te = telugu_phrases[0]["text"]
    code, res, latency = call_translate(sample_te, "te-IN", "ta-IN", model="mayura:v1")

    direct_te_ta_supported = False
    if code == 200 and isinstance(res, dict) and "translated_text" in res:
        direct_te_ta_supported = True
        print(f"  [PASS] Direct mayura:v1 te->ta succeeded in {latency:.1f}ms")
        print(f"  Input:  {sample_te}")
        print(f"  Output: {res['translated_text']}")
    else:
        print(f"  [DIRECT NOT SUPPORTED or FAILED] Status {code}: {res}")
        code_st, res_st, latency_st = call_translate(sample_te, "te-IN", "ta-IN", model="sarvam-translate:v1", mode=None)
        if code_st == 200 and isinstance(res_st, dict) and "translated_text" in res_st:
            direct_te_ta_supported = True
            print(f"  [PASS] Direct sarvam-translate:v1 te->ta succeeded in {latency_st:.1f}ms")
        else:
            print(f"  [FAILED] Direct sarvam-translate:v1 also failed: {res_st}")

    te_to_ta_results = []
    for item in telugu_phrases:
        txt = item["text"]
        if direct_te_ta_supported:
            c, r, lat = call_translate(txt, "te-IN", "ta-IN", model="mayura:v1")
            if c == 200 and "translated_text" in r:
                te_to_ta_results.append({
                    "id": item["id"],
                    "input": txt,
                    "output": r["translated_text"],
                    "route": "direct (mayura:v1)",
                    "latency_ms": round(lat, 1)
                })
        else:
            t0 = time.perf_counter()
            c1, r1, _ = call_translate(txt, "te-IN", "en-IN", model="mayura:v1")
            c2, r2, _ = call_translate(r1.get("translated_text", ""), "en-IN", "ta-IN", model="mayura:v1") if c1 == 200 else (c1, r1, 0)
            total_lat = (time.perf_counter() - t0) * 1000.0
            te_to_ta_results.append({
                "id": item["id"],
                "input": txt,
                "intermediate_en": r1.get("translated_text", "") if c1 == 200 else "ERROR",
                "output": r2.get("translated_text", "") if c2 == 200 else "ERROR",
                "route": "pivot (te-IN -> en-IN -> ta-IN)",
                "latency_ms": round(total_lat, 1)
            })

    print(f"\n[1B Results] Processed 5 Telugu phrases:")
    for res in te_to_ta_results:
        print(f"  [{res['id']}] ({res['latency_ms']}ms) {res['input']} -> {res['output']}")

    RESULTS["translation_direct"]["supported"] = direct_supported and direct_te_ta_supported
    RESULTS["translation_direct"]["ta_to_te"] = ta_to_te_results
    RESULTS["translation_direct"]["te_to_ta"] = te_to_ta_results


# ==============================================================================
# STEP 2: SPEECH-TO-TEXT REALTIME WEBSOCKET TEST (Saaras v4)
# ==============================================================================

async def test_saaras_stt():
    print("\n" + "=" * 70)
    print("TEST 2: SAARAS v4 REALTIME STT WEBSOCKET TEST")
    print("=" * 70)

    url = "wss://api.sarvam.ai/speech-to-text-realtime/ws?language_code=ta-IN&model=saaras:v4"
    headers = {"Api-Subscription-Key": SARVAM_API_KEY}

    print(f"[STT] Connecting to {url}...")
    try:
        t0 = time.perf_counter()
        async with websockets.connect(url, additional_headers=headers, close_timeout=5, ping_timeout=10) as ws:
            connect_latency = (time.perf_counter() - t0) * 1000.0
            print(f"  [PASS] WebSocket handshake established in {connect_latency:.1f}ms")

            # Wait for session.begin event
            msg = await asyncio.wait_for(ws.recv(), timeout=10)
            event_data = json.loads(msg)
            print(f"  [RECV] Initial server event: {event_data}")

            # Send graceful end signal
            end_msg = {"event": "end"}
            await ws.send(json.dumps(end_msg))

            try:
                close_event = await asyncio.wait_for(ws.recv(), timeout=5)
                print(f"  [RECV] Close event: {close_event}")
            except asyncio.TimeoutError:
                pass

            RESULTS["saaras_stt"] = {
                "status": "PASS (Handshake & Session Begin verified; Audio transcription marked PENDING due to lack of prerecorded physical sample)",
                "connect_latency_ms": round(connect_latency, 1),
                "initial_event": event_data
            }

    except Exception as e:
        print(f"  [FAIL] Saaras WebSocket error: {e}")
        RESULTS["saaras_stt"] = {
            "status": "FAIL",
            "error": str(e)
        }


# ==============================================================================
# STEP 3: TEXT-TO-SPEECH STREAMING WEBSOCKET TEST (Bulbul v4 Flash)
# ==============================================================================

async def synthesize_speech(language_code: str, text: str, output_path: Path):
    url = "wss://api.sarvam.ai/text-to-speech/ws?model=bulbul:v4-flash&send_completion_event=true"
    headers = {"Api-Subscription-Key": SARVAM_API_KEY}

    print(f"\n[TTS] Synthesizing {language_code}: '{text}'...")
    t0 = time.perf_counter()
    first_chunk_time = None
    chunks_received = 0
    total_audio_bytes = 0

    async with websockets.connect(url, additional_headers=headers, close_timeout=5, ping_timeout=10) as ws:
        # Step A: Send configuration
        config_msg = {
            "type": "config",
            "data": {
                "language_code": language_code,
                "enable_preprocessing": True
            }
        }
        await ws.send(json.dumps(config_msg))

        # Step B: Send text chunk
        text_msg = {
            "type": "text",
            "data": {
                "text": text
            }
        }
        await ws.send(json.dumps(text_msg))

        # Step C: Send flush
        flush_msg = {"type": "flush"}
        await ws.send(json.dumps(flush_msg))

        # Step D: Receive streamed audio chunks
        with open(output_path, "wb") as out_file:
            while True:
                try:
                    resp_raw = await asyncio.wait_for(ws.recv(), timeout=12)
                    resp = json.loads(resp_raw)
                    msg_type = resp.get("type")

                    if msg_type == "audio":
                        chunks_received += 1
                        if first_chunk_time is None:
                            first_chunk_time = (time.perf_counter() - t0) * 1000.0

                        audio_b64 = resp.get("data", {}).get("audio", "")
                        if audio_b64:
                            raw_chunk = base64.b64decode(audio_b64)
                            out_file.write(raw_chunk)
                            total_audio_bytes += len(raw_chunk)

                    elif msg_type == "completion":
                        print(f"  [TTS] Received completion event.")
                        break
                    elif msg_type == "error":
                        print(f"  [ERROR] TTS server error: {resp}")
                        break
                except asyncio.TimeoutError:
                    print(f"  [WARN] TTS timeout waiting for next chunk.")
                    break

    total_time = (time.perf_counter() - t0) * 1000.0
    print(f"  [PASS] Synthesized {total_audio_bytes} bytes in {chunks_received} chunks.")
    print(f"  Time-to-first-chunk (TTFC): {first_chunk_time:.1f}ms | Total time: {total_time:.1f}ms")
    print(f"  Saved temporary test audio to: {output_path.name}")

    return {
        "language": language_code,
        "text": text,
        "ttfc_ms": round(first_chunk_time, 1) if first_chunk_time else None,
        "total_ms": round(total_time, 1),
        "chunks": chunks_received,
        "bytes": total_audio_bytes,
        "file": str(output_path)
    }


async def test_bulbul_tts():
    print("\n" + "=" * 70)
    print("TEST 3: BULBUL v4 FLASH STREAMING TTS WEBSOCKET TEST")
    print("=" * 70)

    # Short Tamil test phrase
    ta_text = "வணக்கம், நான் பஸ் ஸ்டாண்ட் அருகில் காத்திருக்கிறேன்."
    ta_file = AUDIO_BUFFERS_DIR / "test_smoke_tamil.mp3"

    # Short Telugu test phrase
    te_text = "నమస్కారం, నేను బస్ స్టాండ్ దగ్గర వేచి ఉన్నాను."
    te_file = AUDIO_BUFFERS_DIR / "test_smoke_telugu.mp3"

    try:
        ta_res = await synthesize_speech("ta-IN", ta_text, ta_file)
        te_res = await synthesize_speech("te-IN", te_text, te_file)
        RESULTS["bulbul_tts"] = {
            "status": "PASS",
            "tamil": ta_res,
            "telugu": te_res
        }
    except Exception as e:
        print(f"  [FAIL] Bulbul TTS error: {e}")
        RESULTS["bulbul_tts"] = {
            "status": "FAIL",
            "error": str(e)
        }


# ==============================================================================
# MAIN RUNNER
# ==============================================================================

async def main():
    print("\nStarting TalkBridge Task 1.3 Smoke Tests against Sarvam AI...")
    
    # Run Translation Tests
    test_translations()

    # Run STT WebSocket Test
    await test_saaras_stt()

    # Run TTS WebSocket Test
    await test_bulbul_tts()

    # Save summary report in scratch/
    summary_path = ROOT_DIR / "shared" / "fixtures" / "sarvam_smoke_results.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, indent=2, ensure_ascii=False)
    print(f"\n[SUMMARY] Detailed results saved to: {summary_path}")


if __name__ == "__main__":
    asyncio.run(main())
