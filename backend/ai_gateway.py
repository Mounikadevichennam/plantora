import os
import json
import time
import base64
import urllib.request
import urllib.error
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

# --- Provider 1: Primary AI (Gemini Vision) ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODELS = list(dict.fromkeys([
    "gemini-3.5-flash-lite",
    "gemini-3.7-flash",
    os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
]))
gemini_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

# --- Provider 2: Secondary Vision AI (Free Tier: Groq / OpenRouter / OpenAI-compatible) ---
SECONDARY_PROVIDER_NAME = os.getenv("SECONDARY_PROVIDER_NAME", "Backup Vision AI").strip()
SECONDARY_API_URL = os.getenv("SECONDARY_API_URL", "https://api.groq.com/openai/v1/chat/completions").strip()
SECONDARY_API_KEY = os.getenv("SECONDARY_API_KEY", "").strip()
SECONDARY_MODEL = os.getenv("SECONDARY_MODEL", "").strip()

# --- Provider 3: Future Local ML (MobileNetV2 - enable ONLY after training & validation) ---
ENABLE_LOCAL_MOBILENET = os.getenv("ENABLE_LOCAL_MOBILENET", "false").lower() == "true"

REQUEST_TIMEOUT_SECONDS = 12

# Localized AI Status labels for all 5 languages
STATUS_LABELS = {
    "primary_online": {
        "English": "AI Online (Primary Vision Active)",
        "Telugu": "AI అందుబాటులో ఉంది (ప్రధాన AI పనిచేస్తోంది)",
        "Hindi": "AI ऑनलाइन है (मुख्य AI सक्रिय है)",
        "Tamil": "AI ஆன்லைனில் உள்ளது (முதன்மை AI செயல்படுகிறது)",
        "Kannada": "AI ಆನ್‌ಲೈನ್‌ನಲ್ಲಿದೆ (ಮುಖ್ಯ AI ಸಕ್ರಿಯವಾಗಿದೆ)",
    },
    "backup_active": {
        "English": "Backup AI Active (Primary Busy)",
        "Telugu": "బ్యాకప్ AI పనిచేస్తోంది (ప్రధాన AI బిజీగా ఉంది)",
        "Hindi": "बैकअप AI सक्रिय है (मुख्य AI व्यस्त है)",
        "Tamil": "பேக்கப் AI செயல்படுகிறது (முதன்மை AI பிஸியாக உள்ளது)",
        "Kannada": "ಬ್ಯಾಕಪ್ AI ಸಕ್ರಿಯವಾಗಿದೆ (ಮುಖ್ಯ AI ಕಾರ್ಯನಿರತವಾಗಿದೆ)",
    },
    "offline_guide_only": {
        "English": "AI Temporarily Unavailable – Crop Guide & History Working",
        "Telugu": "AI ప్రస్తుతం అందుబాటులో లేదు – పంట గైడ్ & హిస్టరీ పనిచేస్తున్నాయి",
        "Hindi": "AI अस्थायी रूप से अनुपलब्ध है – फसल गाइड और इतिहास चालू हैं",
        "Tamil": "AI தற்காலிகமாக இல்லை – பயிர் வழிகாட்டி & வரலாறு செயல்படுகின்றன",
        "Kannada": "AI ತಾತ್ಕಾಲಿಕವಾಗಿ ಲಭ್ಯವಿಲ್ಲ – ಬೆಳೆ ಮಾರ್ಗದರ್ಶಿ ಮತ್ತು ಇತಿಹಾಸ ಕಾರ್ಯನಿರ್ವಹಿಸುತ್ತಿವೆ",
    },
}


class CircuitBreaker:
    """
    Safety switch: if an AI provider fails 3 times in a row, it pauses requests
    to that provider for 15 minutes so farmers do not experience long delays.
    """
    def __init__(self, failure_threshold: int = 3, cooldown_seconds: int = 900):
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self.failures = 0
        self.opened_at: float | None = None

    def is_available(self) -> bool:
        if self.opened_at is None:
            return True
        if (time.time() - self.opened_at) >= self.cooldown_seconds:
            # Cooldown finished: allow a fresh test call
            self.opened_at = None
            self.failures = 0
            return True
        return False

    def record_success(self):
        self.failures = 0
        self.opened_at = None

    def record_failure(self):
        self.failures += 1
        if self.failures >= self.failure_threshold and self.opened_at is None:
            self.opened_at = time.time()


gemini_breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=900)
secondary_breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=900)


def parse_json_safely(raw_text: str) -> dict:
    """Extracts valid JSON from AI text output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    return json.loads(cleaned)


def _call_gemini(prompt: str, image_bytes: bytes | None = None, mime_type: str = "image/jpeg") -> str:
    if not gemini_client or not gemini_breaker.is_available():
        raise RuntimeError("Gemini provider unavailable or circuit open")

    contents = [prompt]
    if image_bytes:
        contents = [types.Part.from_bytes(data=image_bytes, mime_type=mime_type), prompt]

    last_err = None
    config = types.GenerateContentConfig(temperature=0.2)

    # Controlled retry across configured fast Gemini models (no long sleep loops)
    for model_name in GEMINI_MODELS:
        try:
            response = gemini_client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            gemini_breaker.record_success()
            return response.text
        except Exception as exc:
            last_err = exc
            err_str = str(exc).lower()
            if any(code in err_str for code in ["503", "unavailable", "404", "not found", "429", "quota"]):
                continue
            gemini_breaker.record_failure()
            raise exc

    gemini_breaker.record_failure()
    raise last_err or RuntimeError("Gemini models failed")


def _call_secondary_provider(prompt: str, image_bytes: bytes | None = None, mime_type: str = "image/jpeg") -> str:
    """
    Calls the separately configurable Secondary Vision AI (OpenAI-compatible endpoint
    such as Groq or OpenRouter free tier) with strict timeout handling.
    """
    if not SECONDARY_API_KEY or not SECONDARY_MODEL or not secondary_breaker.is_available():
        raise RuntimeError("Secondary provider not configured or circuit open")

    if image_bytes:
        b64_img = base64.b64encode(image_bytes).decode("utf-8")
        user_content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64_img}"}},
        ]
    else:
        user_content = prompt

    payload = json.dumps({
        "model": SECONDARY_MODEL,
        "messages": [{"role": "user", "content": user_content}],
        "temperature": 0.2,
    }).encode("utf-8")

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {SECONDARY_API_KEY}",
        "User-Agent": "PLANTORA-AgriApp/1.0",
    }

    last_err = None
    # Max 2 controlled attempts with 12-second timeout
    for _ in range(2):
        try:
            req = urllib.request.Request(SECONDARY_API_URL, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                text = body["choices"][0]["message"]["content"]
                secondary_breaker.record_success()
                return text
        except Exception as exc:
            last_err = exc

    secondary_breaker.record_failure()
    raise last_err or RuntimeError("Secondary AI provider failed")


def _call_local_mobilenet_stub(image_bytes: bytes) -> dict:
    """
    Placeholder slot for future local MobileNetV2 model.
    Remains disabled until trained and validated on Rice, Tomato, Potato, and Chilli datasets.
    """
    raise RuntimeError("Local MobileNetV2 model is not yet trained and validated.")


def generate_resilient_json(
    prompt: str,
    image_bytes: bytes | None = None,
    mime_type: str = "image/jpeg",
) -> tuple[dict, str]:
    """
    Executes provider-independent failover:
    1. Primary AI: Gemini Vision
    2. Future Local ML (if explicitly enabled after validation)
    3. Secondary AI: Configurable external Vision AI (Groq / OpenRouter)
    Returns (parsed_json, provider_used).
    """
    # 1. Try Primary AI (Gemini)
    try:
        raw = _call_gemini(prompt, image_bytes=image_bytes, mime_type=mime_type)
        return parse_json_safely(raw), "Gemini Vision"
    except Exception:
        pass

    # 2. Optional Future Local MobileNetV2 (only when enabled after validation)
    if image_bytes and ENABLE_LOCAL_MOBILENET:
        try:
            return _call_local_mobilenet_stub(image_bytes), "Local MobileNetV2"
        except Exception:
            pass

    # 3. Try Secondary Vision AI Provider
    try:
        raw = _call_secondary_provider(prompt, image_bytes=image_bytes, mime_type=mime_type)
        return parse_json_safely(raw), SECONDARY_PROVIDER_NAME
    except Exception:
        pass

    raise RuntimeError("ALL_AI_PROVIDERS_UNAVAILABLE")


def get_ai_service_status(language: str = "English") -> dict:
    """
    Returns live health status of AI providers in the farmer's selected language
    for the frontend status indicator.
    """
    lang = language if language in STATUS_LABELS["primary_online"] else "English"
    primary_ok = bool(gemini_client) and gemini_breaker.is_available()
    secondary_configured = bool(SECONDARY_API_KEY and SECONDARY_MODEL)
    secondary_ok = secondary_configured and secondary_breaker.is_available()

    if primary_ok:
        state = "online"
        label = STATUS_LABELS["primary_online"][lang]
    elif secondary_ok:
        state = "backup"
        label = STATUS_LABELS["backup_active"][lang]
    else:
        state = "offline"
        label = STATUS_LABELS["offline_guide_only"][lang]

    return {
        "state": state,
        "label": label,
        "primary_available": primary_ok,
        "secondary_configured": secondary_configured,
        "secondary_available": secondary_ok,
        "local_ml_enabled": ENABLE_LOCAL_MOBILENET,
    }