"""
PLANTORA Backend API (v4.4)
---------------------------
Multilingual Crop Health Screening & Agricultural Advisory Service.
Features:
- Provider-independent Vision AI failover (Primary Gemini -> Secondary Vision AI)
- Strict native-script enforcement & instant result translation across 5 languages
- Grounded retrieval from verified ICAR, ANGRAU & CIB&RC agricultural advisories
- Strict Guest-ID & Authenticated Bearer-Token data isolation in SQLite
"""

import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from fastapi import FastAPI, File, Form, Header, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from PIL import Image
from pydantic import BaseModel, Field

from backend.ai_gateway import generate_resilient_json, get_ai_service_status
from backend.rag import VERIFIED_DOCUMENTS, retrieve_guideline

app = FastAPI(
    title="PLANTORA API",
    description="Multilingual Crop Health Screening & Verified Agricultural Advisory API",
    version="4.4.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Application Constants ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "plantora.db")
FRONTEND_PATH = os.path.join(BASE_DIR, "..", "frontend", "index.html")

MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/jpg"}
SUPPORTED_CROPS = {"rice", "tomato", "potato", "chilli"}
GUEST_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{8,64}\$")

LANGUAGE_SCRIPT_INSTRUCTIONS: dict[str, str] = {
    "English": "English (clear, simple farmer-friendly English)",
    "Telugu": "Telugu script ONLY (తెలుగు లిపిలో మాత్రమే రాయండి). Write all sentences and bullet points in Telugu script; keep only generic chemical names in English inside parentheses.",
    "Hindi": "Hindi Devanagari script ONLY (केवल देवनागरी लिपि में लिखें). Write all sentences and bullet points in Hindi script; keep only generic chemical names in English inside parentheses.",
    "Tamil": "Tamil script ONLY (தமிழ் எழுத்துக்களில் மட்டுமே எழுதவும்). Write all sentences and bullet points in Tamil script; keep only generic chemical names in English inside parentheses.",
    "Kannada": "Kannada script ONLY (ಕನ್ನಡ ಲಿಪಿಯಲ್ಲಿ ಮಾತ್ರ ಬರೆಯಿರಿ). Write all sentences and bullet points in Kannada script; keep only generic chemical names in English inside parentheses.",
}

# --- In-Memory Caches ---
GUIDANCE_CACHE: dict[tuple[str, str, str, str], dict[str, Any]] = {}
RECENT_REQUEST_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
REQUEST_DEDUP_TTL_SECONDS = 45

# --- Localized System Messages ---
ERROR_MESSAGES: dict[str, dict[str, str]] = {
    "invalid_leaf": {
        "English": "Invalid image! Please upload or capture a clear plant leaf photo.",
        "Telugu": "చెల్లుబాటు కాని ఫోటో! దయచేసి స్పష్టమైన పంట ఆకు ఫోటోను అప్‌లోడ్ చేయండి లేదా తీయండి.",
        "Hindi": "अमान्य फोटो! कृपया एक साफ पत्ते की फोटो अपलोड करें या खींचें।",
        "Tamil": "தவறான புகைப்படம்! தயவுசெய்து தெளிவான இலையின் புகைப்படத்தைப் பதிவேற்றவும் அல்லது எடுக்கவும்.",
        "Kannada": "ಅಮಾನ್ಯ ಫೋಟೋ! ದಯವಿಟ್ಟು ಸ್ಪಷ್ಟವಾದ ಎಲೆಯ ಫೋಟೋವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ ಅಥವಾ ತೆಗೆಯಿರಿ.",
    },
    "too_large": {
        "English": "Image too large! Please upload a photo under 5 MB.",
        "Telugu": "ఫోటో పరిమాణం చాలా పెద్దది! దయచేసి 5 MB లోపు ఉన్న ఫోటోను అప్‌లోడ్ చేయండి.",
        "Hindi": "फोटो बहुत बड़ी है! कृपया 5 MB से कम की फोटो अपलोड करें।",
        "Tamil": "புகைப்படம் மிகப் பெரியது! தயவுசெய்து 5 MB-க்குக் குறைவான புகைப்படத்தைப் பதிவேற்றவும்.",
        "Kannada": "ಫೋಟೋ ತುಂಬಾ ದೊಡ್ಡದಾಗಿದೆ! ದಯವಿಟ್ಟು 5 MB ಒಳಗಿನ ಫೋಟೋವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
    },
    "invalid_type": {
        "English": "Invalid file type. Please upload a JPG or PNG image.",
        "Telugu": "తప్పు ఫైల్ ఫార్మాట్! దయచేసి JPG లేదా PNG ఫోటోను మాత్రమే అప్‌లోడ్ చేయండి.",
        "Hindi": "अमान्य फ़ाइल प्रकार! कृपया केवल JPG या PNG फोटो अपलोड करें।",
        "Tamil": "தவறான கோப்பு வகை! தயவுசெய்து JPG அல்லது PNG புகைப்படத்தை மட்டும் பதிவேற்றவும்.",
        "Kannada": "ತಪ್ಪಾದ ಫೈಲ್ ಪ್ರಕಾರ! ದಯವಿಟ್ಟು JPG ಅಥವಾ PNG ಫೋಟೋವನ್ನು ಮಾತ್ರ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ.",
    },
    "all_ai_down": {
        "English": "New AI photo diagnosis is temporarily unavailable right now. Your photo is safe—please try again shortly, or check your Scan History below.",
        "Telugu": "కొత్త AI ఫోటో పరీక్ష ప్రస్తుతం తాత్కాలికంగా అందుబాటులో లేదు. మీ ఫోటో సురక్షితంగా ఉంది—కొద్దిసేపటి తర్వాత మళ్ళీ ప్రయత్నించండి, లేదా క్రింద ఉన్న స్కాన్ హిస్టరీ చూడండి.",
        "Hindi": "नई AI फोटो जांच अभी अस्थायी रूप से उपलब्ध नहीं है। आपकी फोटो सुरक्षित है—कृपया थोड़ी देर बाद फिर प्रयास करें, या नीचे स्कैन इतिहास देखें।",
        "Tamil": "புதிய AI புகைப்பட ஆய்வு இப்போது தற்காலிகமாக இல்லை. உங்கள் புகைப்படம் பாதுகாப்பாக உள்ளது—சிறிது நேரம் கழித்து மீண்டும் முயற்சிக்கவும்.",
        "Kannada": "ಹೊಸ AI ಫೋಟೋ ಪರೀಕ್ಷೆ ಇದೀಗ ತಾತ್ಕಾಲಿಕವಾಗಿ ಲಭ್ಯವಿಲ್ಲ. ನಿಮ್ಮ ಫೋಟೋ ಸುರಕ್ಷಿತವಾಗಿದೆ—ಸ್ವಲ್ಪ ಸಮಯದ ನಂತರ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    },
}

INCONCLUSIVE_FALLBACK: dict[str, dict[str, Any]] = {
    "English": {
        "status_label": "Inconclusive",
        "explanation": "The photo could not be clearly assessed. Please capture a sharp, close-up daylight photo of a Rice, Tomato, Potato, or Chilli leaf.",
        "precautions": [
            "Take a close-up photo of a single leaf in bright daylight.",
            "Ensure the leaf is sharp, clean, and not blurry.",
        ],
        "disclaimer": "Preliminary visual screening only. Please consult your local Agriculture Officer or KVK.",
    },
    "Telugu": {
        "status_label": "స్పష్టంగా నిర్ధారించలేకపోయాము",
        "explanation": "ఈ ఫోటో స్పష్టంగా లేకపోవడం వల్ల నిర్ధారించలేకపోయాము. దయచేసి పగటి వెలుతురులో వరి, టమోటా, బంగాళాదుంప లేదా మిరప ఆకును దగ్గరగా స్పష్టంగా ఫోటో తీసి పంపండి.",
        "precautions": [
            "పగటి వెలుతురులో ఒకే ఆకును దగ్గరగా ఫోటో తీయండి.",
            "ఫోటో మసకగా లేకుండా స్పష్టంగా ఉండేలా చూసుకోండి.",
        ],
        "disclaimer": "ఇది ప్రాథమిక దృశ్య పరిశీలన మాత్రమే. దయచేసి మీ స్థానిక వ్యవసాయ అధికారి లేదా KVK ని సంప్రదించండి.",
    },
    "Hindi": {
        "status_label": "अनिश्चित परिणाम",
        "explanation": "फोटो स्पष्ट न होने के कारण जांच पूरी नहीं हो सकी। कृपया दिन की रोशनी में धान, टमाटर, आलू या मिर्च के पत्ते की साफ और नजदीकी फोटो लें।",
        "precautions": [
            "दिन की रोशनी में एक पत्ते की नजदीकी और साफ फोटो लें।",
            "सुनिश्चित करें कि फोटो धुंधली न हो।",
        ],
        "disclaimer": "यह केवल प्रारंभिक दृश्य जांच है। कृपया अपने स्थानीय कृषि अधिकारी या KVK से सलाह लें।",
    },
    "Tamil": {
        "status_label": "தெளிவற்ற முடிவு",
        "explanation": "புகைப்படம் தெளிவாக இல்லாததால் ஆய்வு செய்ய முடியவில்லை. பகல் வெளிச்சத்தில் நெல், தக்காளி, உருளைக்கிழங்கு அல்லது மிளகாய் இலையை அருகில் தெளிவாக புகைப்படம் எடுக்கவும்.",
        "precautions": [
            "பகல் வெளிச்சத்தில் ஒரு இலையை அருகில் தெளிவாக புகைப்படம் எடுக்கவும்.",
            "புகைப்படம் மங்கலாக இல்லாமல் பார்த்துக்கொள்ளவும்.",
        ],
        "disclaimer": "இது ஆரம்பகட்ட பார்வை ஆய்வு மட்டுமே. உங்கள் உள்ளூர் வேளாண் அதிகாரி அல்லது KVK-ஐ அணுகவும்.",
    },
    "Kannada": {
        "status_label": "ಸ್ಪಷ್ಟವಾಗಿ ನಿರ್ಧರಿಸಲಾಗಲಿಲ್ಲ",
        "explanation": "ಫೋಟೋ ಸ್ಪಷ್ಟವಾಗಿಲ್ಲದ ಕಾರಣ ಪರೀಕ್ಷಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಹಗಲು ಬೆಳಕಿನಲ್ಲಿ ಭತ್ತ, ಟೊಮೆಟೊ, ಆಲೂಗಡ್ಡೆ ಅಥವಾ ಮೆಣಸಿನಕಾಯಿ ಎಲೆಯ ಹತ್ತಿರದ ಸ್ಪಷ್ಟ ಫೋಟೋ ತೆಗೆಯಿರಿ.",
        "precautions": [
            "ಹಗಲು ಬೆಳಕಿನಲ್ಲಿ ಒಂದೇ ಎಲೆಯ ಹತ್ತಿರದ ಫೋಟೋ ತೆಗೆಯಿರಿ.",
            "ಫೋಟೋ ಮಸುಕಾಗಿಲ್ಲದೆ ಸ್ಪಷ್ಟವಾಗಿರುವಂತೆ ನೋಡಿಕೊಳ್ಳಿ.",
        ],
        "disclaimer": "ಇದು ಪ್ರಾಥಮಿಕ ದೃಶ್ಯ ಪರಿಶೀಲನೆ ಮಾತ್ರ. ದಯವಿಟ್ಟು ನಿಮ್ಮ ಸ್ಥಳೀಯ ಕೃಷಿ ಅಧಿಕಾರಿ ಅಥವಾ KVK ಯನ್ನು ಸಂಪರ್ಕಿಸಿ.",
    },
}


# --- Request Schemas ---
class SignupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    identifier: str = Field(..., min_length=4, max_length=120)
    password: str = Field(..., min_length=4, max_length=128)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=4, max_length=120)
    password: str = Field(..., min_length=4, max_length=128)


class TranslateResultRequest(BaseModel):
    target_language: str
    result_data: dict[str, Any]


# --- Database Management ---
@contextmanager
def get_db_connection():
    """Provides a managed SQLite connection with row dictionary access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Initializes SQLite schema and applies safe backward-compatible column migrations."""
    with get_db_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                identifier TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER DEFAULT NULL,
                guest_id TEXT DEFAULT NULL,
                crop TEXT NOT NULL,
                disease TEXT NOT NULL,
                filename TEXT NOT NULL,
                status TEXT DEFAULT 'Pending',
                timestamp TEXT NOT NULL
            )
        """)
        existing_cols = {row["name"] for row in conn.execute("PRAGMA table_info(scans)").fetchall()}
        if "user_id" not in existing_cols:
            conn.execute("ALTER TABLE scans ADD COLUMN user_id INTEGER DEFAULT NULL")
        if "guest_id" not in existing_cols:
            conn.execute("ALTER TABLE scans ADD COLUMN guest_id TEXT DEFAULT NULL")


init_db()


# --- Security & Identity Helpers ---
def hash_password(password: str, salt: str | None = None) -> str:
    """Hashes a password using PBKDF2-HMAC-SHA256 with a cryptographic salt."""
    salt_val = salt or secrets.token_hex(16)
    derived_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 100_000)
    return f"{salt_val}\${derived_key.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifies a plaintext password against a salted PBKDF2 hash in constant time."""
    try:
        salt_val, _ = stored_hash.split("\$", 1)
        return secrets.compare_digest(hash_password(password, salt_val), stored_hash)
    except ValueError:
        return False


def resolve_caller_identity(authorization: str | None, x_guest_id: str | None) -> tuple[dict[str, Any] | None, str | None]:
    """Resolves caller identity for strict scan history isolation."""
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if token:
            with get_db_connection() as conn:
                row = conn.execute(
                    """
                    SELECT u.id, u.name, u.identifier
                    FROM sessions s
                    JOIN users u ON s.user_id = u.id
                    WHERE s.token = ?
                    """,
                    (token,),
                ).fetchone()
            if row:
                return {"id": row["id"], "name": row["name"], "identifier": row["identifier"]}, None

    if x_guest_id:
        cleaned_guest = x_guest_id.strip()
        if GUEST_ID_PATTERN.match(cleaned_guest):
            return None, cleaned_guest

    return None, None


def is_valid_image_file(image_bytes: bytes) -> bool:
    """Verifies that uploaded bytes represent a valid, non-corrupted image."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.verify()
        return True
    except Exception:
        return False


def has_native_script(text: str) -> bool:
    """Checks whether text contains non-ASCII native Indian script characters."""
    return any(ord(ch) > 127 for ch in (text or ""))


# --- AI Vision & Grounded Advisory Helpers ---
def analyze_leaf_with_vision(image_bytes: bytes, mime_type: str, selected_crop: str) -> tuple[dict[str, Any], str]:
    """Performs preliminary visual screening of a leaf photo via the resilient AI gateway."""
    vision_prompt = f"""
You are a careful agricultural image screening assistant for Indian farmers.
The farmer selected crop: "{selected_crop}".
Supported crops in this app are ONLY: Rice, Tomato, Potato, Chilli.

Inspect the uploaded image carefully and answer in strict JSON:
1. "is_plant_leaf": true if the image shows a plant leaf or crop foliage; false if it is a person, wall, object, animal, text, or non-plant image.
2. "is_clear_image": true if the leaf is reasonably focused and well-lit for visual inspection; false if blurry, dark, too far away, or heavily obstructed.
3. "identified_crop": Identify the crop from ["Rice", "Tomato", "Potato", "Chilli", "Unsupported", "Unknown"].
4. "health_status": Choose strictly one of ["Healthy", "Possible Disease", "Inconclusive"].
5. "disease_name": If health_status is "Possible Disease", provide its common name (e.g., Leaf Blast, Brown Spot, Bacterial Leaf Blight, Early Blight, Late Blight, Leaf Curl Virus, Anthracnose). Otherwise set to "None".
6. "visual_observations": List 1 to 3 short, factual visual observations from the image.
7. "reason": One short plain sentence explaining your assessment.

Return ONLY valid JSON:
{{
  "is_plant_leaf": true,
  "is_clear_image": true,
  "identified_crop": "Rice",
  "health_status": "Possible Disease",
  "disease_name": "Leaf Blast",
  "visual_observations": ["Spindle-shaped grey-centered spots with brown borders"],
  "reason": "Visible lesions match typical blast symptoms."
}}
"""
    return generate_resilient_json(vision_prompt, image_bytes=image_bytes, mime_type=mime_type)


def translate_guidance_dict(guidance: dict[str, Any], target_language: str) -> dict[str, Any]:
    """Translates an existing guidance payload into the target native script."""
    script_rule = LANGUAGE_SCRIPT_INSTRUCTIONS.get(target_language, target_language)
    serialized_input = json.dumps(guidance, ensure_ascii=False, indent=2)
    prompt = f"""
Translate ALL text values in the JSON below into {script_rule}.
CRITICAL RULES:
- Every single value ("status_label", "disease_label", "explanation", "symptoms", "precautions", "solutions", "medicines", "disclaimer") MUST be written in {target_language} native script.
- In "medicines", keep only the generic chemical active ingredient name in English inside parentheses (e.g., "(Mancozeb 75% WP)") and write the rest of the sentence in {target_language}.
- Do NOT leave sentences in English unless target language is English.

INPUT JSON:
{serialized_input}

Return ONLY valid JSON with the exact same keys.
"""
    translated, _ = generate_resilient_json(prompt)
    return translated


def generate_farmer_guidance(
    crop: str,
    health_status: str,
    disease_name: str,
    visual_observations: list[str],
    rag_context: str,
    language: str,
) -> dict[str, Any]:
    """Generates localized guidance and ICAR-approved generic inputs grounded in verified docs."""
    cache_key = (crop.lower(), health_status, disease_name.lower(), language)
    if cache_key in GUIDANCE_CACHE:
        return GUIDANCE_CACHE[cache_key]

    script_rule = LANGUAGE_SCRIPT_INSTRUCTIONS.get(language, language)
    prompt = f"""
You are PLANTORA, a responsible agricultural assistant for Indian farmers.
Identified Crop: {crop}
Assessment Status: {health_status}
Possible Disease Name: {disease_name}
Visual Observations from Photo: {", ".join(visual_observations) if visual_observations else "None"}
Target Output Language: {script_rule}

VERIFIED AGRICULTURAL DOCUMENT (USE ONLY THIS INFORMATION):
{rag_context}

STRICT SAFETY & LANGUAGE RULES:
1. Base your response strictly on the VERIFIED AGRICULTURAL DOCUMENT above. Do NOT invent unverified chemicals.
2. CRITICAL LANGUAGE RULE: Write ALL values in {script_rule}. Do NOT write English sentences when {language} is selected.
3. For "medicines": Write the explanation in {language} script, keeping the exact generic chemical name in English inside parentheses (e.g., "(Tricyclazole 75% WP)") so the farmer can show it at an agricultural store.
4. NEVER promote commercial company brand names and NEVER invent specific numerical dosages (remind the farmer to confirm exact dosage with their local Agriculture Officer or KVK).
5. Return ONLY valid JSON with these exact keys:
{{
  "status_label": "Translated {health_status} in {language}",
  "disease_label": "Translated {disease_name} in {language}",
  "explanation": "2 simple sentences in {language} explaining the visual finding",
  "symptoms": ["symptom 1 in {language}", "symptom 2 in {language}"],
  "precautions": ["precaution 1 in {language}", "precaution 2 in {language}"],
  "solutions": ["recommended field practice 1 in {language}", "recommended field practice 2 in {language}"],
  "medicines": ["Bio-control option in {language}", "Approved generic medicine in {language} with (English Chemical Name)"],
  "disclaimer": "Disclaimer in {language} advising consultation with local Agriculture Officer or KVK before applying any pesticide"
}}
"""
    parsed, _ = generate_resilient_json(prompt)

    if language != "English" and not has_native_script(str(parsed.get("explanation", ""))):
        try:
            parsed = translate_guidance_dict(parsed, language)
        except Exception:
            pass

    GUIDANCE_CACHE[cache_key] = parsed
    return parsed


def build_inconclusive_response(crop_label: str, reason: str, language: str, provider_used: str) -> dict[str, Any]:
    """Builds a safe Inconclusive response without guessing any disease or chemical."""
    lang_key = language if language in INCONCLUSIVE_FALLBACK else "English"
    fallback_data = INCONCLUSIVE_FALLBACK[lang_key]
    script_rule = LANGUAGE_SCRIPT_INSTRUCTIONS.get(lang_key, lang_key)

    prompt = f"""
You are PLANTORA, a helpful agricultural assistant for Indian farmers.
Crop / Image Note: {crop_label}
Reason analysis is inconclusive: {reason}
Target Language: {script_rule}

Write a polite, clear response strictly in {lang_key} native script explaining why a clear result could not be given and asking the farmer to upload or capture a clear, close-up daylight photo of a Rice, Tomato, Potato, or Chilli leaf.
Do NOT guess any disease. Do NOT suggest any pesticides or treatments.
Return ONLY valid JSON:
{{
  "status_label": "Translated Inconclusive in {lang_key}",
  "explanation": "2 clear sentences in {lang_key}",
  "precautions": ["Tip 1 in {lang_key}", "Tip 2 in {lang_key}"],
  "disclaimer": "Preliminary visual screening disclaimer in {lang_key}"
}}
"""
    try:
        data, _ = generate_resilient_json(prompt)
        if lang_key != "English" and not has_native_script(str(data.get("explanation", ""))):
            data = fallback_data
    except Exception:
        data = fallback_data

    return {
        "status": "success",
        "crop": crop_label,
        "crop_identified": crop_label,
        "language": lang_key,
        "health_status": "Inconclusive",
        "status_label": data.get("status_label", fallback_data["status_label"]),
        "prediction": "Inconclusive",
        "explanation": data.get("explanation", fallback_data["explanation"]),
        "symptoms": [],
        "precautions": data.get("precautions", fallback_data["precautions"]),
        "solutions": [],
        "medicines": [],
        "sources": [],
        "disclaimer": data.get("disclaimer", fallback_data["disclaimer"]),
        "provider_used": provider_used,
    }


# --- Custom 404 Handler ---
@app.exception_handler(404)
async def custom_404_handler(request: Request, exc: Exception):
    """Returns clean JSON for unknown API paths and a branded HTML page for browser navigation."""
    if request.headers.get("accept", "").startswith("application/json"):
        return JSONResponse(status_code=404, content={"status": "error", "error": "Requested resource not found."})

    html_404 = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8" />
      <meta name="viewport" content="width=device-width, initial-scale=1.0" />
      <title>404 – Page Not Found | PLANTORA</title>
      <style>
        body { font-family: system-ui, sans-serif; background: #f4f7f5; color: #1f2933; display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; padding: 16px; }
        .box { background: #fff; padding: 32px 24px; border-radius: 14px; max-width: 420px; text-align: center; box-shadow: 0 4px 16px rgba(0,0,0,0.08); }
        h1 { color: #1b6b3a; margin-bottom: 8px; }
        p { color: #52606d; margin-bottom: 20px; }
        a { display: inline-block; background: #1b6b3a; color: #fff; text-decoration: none; padding: 11px 20px; border-radius: 8px; font-weight: 600; }
      </style>
    </head>
    <body>
      <div class="box">
        <h1>🌿 404 – Page Not Found</h1>
        <p>The page you are looking for does not exist on PLANTORA.</p>
        <a href="/">Go Back to Leaf Scanner</a>
      </div>
    </body>
    </html>
    """
    return HTMLResponse(status_code=404, content=html_404)


# --- Frontend & Health Endpoints ---
@app.get("/")
def serve_frontend():
    return FileResponse(FRONTEND_PATH)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "PLANTORA", "version": "4.4.0"}


@app.get("/ai-status")
def ai_status_endpoint(language: str = "English"):
    return {"status": "success", **get_ai_service_status(language)}


@app.get("/crop-guide")
def offline_crop_guide(crop: str = ""):
    crop_filter = crop.strip().lower()
    guides = [
        {
            "id": doc["id"],
            "crop": doc["crop"].capitalize(),
            "condition": doc["condition"],
            "source": doc["source"],
            "medicines": doc.get("medicines", []),
            "details": doc["text"],
        }
        for doc in VERIFIED_DOCUMENTS
        if not crop_filter or doc["crop"] == crop_filter
    ]
    return {"status": "success", "count": len(guides), "guides": guides}


# --- Authentication Endpoints ---
@app.post("/auth/signup")
def signup_user(payload: SignupRequest):
    name = payload.name.strip()
    identifier = payload.identifier.strip().lower()
    password = payload.password.strip()

    if len(name) < 2 or len(identifier) < 4 or len(password) < 4:
        return JSONResponse(
            status_code=400,
            content={"status": "error", "error": "Please enter valid name, phone/email, and password (min 4 chars)."},
        )

    pwd_hash = hash_password(password)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    token = secrets.token_urlsafe(24)

    try:
        with get_db_connection() as conn:
            cursor = conn.execute(
                "INSERT INTO users (name, identifier, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (name, identifier, pwd_hash, now_str),
            )
            user_id = cursor.lastrowid
            conn.execute(
                "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (token, user_id, now_str),
            )
        return {
            "status": "success",
            "token": token,
            "user": {"id": user_id, "name": name, "identifier": identifier},
        }
    except sqlite3.IntegrityError:
        return JSONResponse(
            status_code=400,
            content={"status": "error", "error": "This phone/email is already registered. Please Login."},
        )


@app.post("/auth/login")
def login_user(payload: LoginRequest):
    identifier = payload.identifier.strip().lower()
    password = payload.password.strip()

    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT id, name, identifier, password_hash FROM users WHERE identifier = ?",
            (identifier,),
        ).fetchone()

        if not row or not verify_password(password, row["password_hash"]):
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "Invalid phone/email or password."},
            )

        token = secrets.token_urlsafe(24)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, row["id"], now_str),
        )

    return {
        "status": "success",
        "token": token,
        "user": {"id": row["id"], "name": row["name"], "identifier": row["identifier"]},
    }


@app.post("/auth/logout")
def logout_user(authorization: str | None = Header(default=None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        with get_db_connection() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    return {"status": "success"}


# --- Instant Result Translation Endpoint ---
@app.post("/translate-result")
def translate_existing_result(payload: TranslateResultRequest):
    """Translates an already-screened result card into the newly chosen header language."""
    target_lang = payload.target_language if payload.target_language in LANGUAGE_SCRIPT_INSTRUCTIONS else "English"
    res_data = dict(payload.result_data)

    translatable_subset = {
        "status_label": res_data.get("status_label", ""),
        "disease_label": res_data.get("prediction", ""),
        "explanation": res_data.get("explanation", ""),
        "symptoms": res_data.get("symptoms", []),
        "precautions": res_data.get("precautions", []),
        "solutions": res_data.get("solutions", []),
        "medicines": res_data.get("medicines", []),
        "disclaimer": res_data.get("disclaimer", ""),
    }

    try:
        translated = translate_guidance_dict(translatable_subset, target_lang)
        res_data["language"] = target_lang
        res_data["status_label"] = translated.get("status_label", res_data.get("status_label", ""))
        res_data["prediction"] = translated.get("disease_label", res_data.get("prediction", ""))
        res_data["explanation"] = translated.get("explanation", res_data.get("explanation", ""))
        res_data["symptoms"] = translated.get("symptoms", res_data.get("symptoms", []))
        res_data["precautions"] = translated.get("precautions", res_data.get("precautions", []))
        res_data["solutions"] = translated.get("solutions", res_data.get("solutions", []))
        res_data["medicines"] = translated.get("medicines", res_data.get("medicines", []))
        res_data["disclaimer"] = translated.get("disclaimer", res_data.get("disclaimer", ""))
    except Exception:
        pass

    return res_data


# --- Leaf Screening & Private History Endpoints ---
@app.post("/predict")
async def predict_disease(
    crop: str = Form(...),
    language: str = Form("English"),
    request_id: str = Form(""),
    image: UploadFile = File(...),
    authorization: str | None = Header(default=None),
    x_guest_id: str | None = Header(default=None, alias="X-Guest-Id"),
):
    if image.content_type not in ALLOWED_MIME_TYPES:
        msg = ERROR_MESSAGES["invalid_type"].get(language, ERROR_MESSAGES["invalid_type"]["English"])
        return JSONResponse(status_code=400, content={"status": "error", "error": msg})

    image_bytes = await image.read()
    if len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
        msg = ERROR_MESSAGES["too_large"].get(language, ERROR_MESSAGES["too_large"]["English"])
        return JSONResponse(status_code=400, content={"status": "error", "error": msg})

    if not is_valid_image_file(image_bytes):
        msg = ERROR_MESSAGES["invalid_leaf"].get(language, ERROR_MESSAGES["invalid_leaf"]["English"])
        return JSONResponse(status_code=400, content={"status": "error", "error": msg})

    current_user, guest_id = resolve_caller_identity(authorization, x_guest_id)
    user_id = current_user["id"] if current_user else None

    img_hash = hashlib.sha256(image_bytes).hexdigest()[:16]
    owner_scope = f"u:{user_id}" if user_id else f"g:{guest_id or 'anon'}"
    dedup_key = request_id.strip() or f"{owner_scope}:{img_hash}:{crop.strip().lower()}:{language}"

    now = time.time()
    if dedup_key in RECENT_REQUEST_CACHE:
        cached_time, cached_payload = RECENT_REQUEST_CACHE[dedup_key]
        if (now - cached_time) < REQUEST_DEDUP_TTL_SECONDS:
            return cached_payload

    mime_type = "image/png" if image.content_type == "image/png" else "image/jpeg"
    selected_crop_clean = crop.strip().capitalize()

    try:
        vision_result, provider_used = analyze_leaf_with_vision(image_bytes, mime_type, selected_crop_clean)

        if not vision_result.get("is_plant_leaf", False):
            msg = ERROR_MESSAGES["invalid_leaf"].get(language, ERROR_MESSAGES["invalid_leaf"]["English"])
            return JSONResponse(status_code=400, content={"status": "error", "error": msg})

        identified_crop = str(vision_result.get("identified_crop", "Unknown")).strip()
        health_status = str(vision_result.get("health_status", "Inconclusive")).strip()
        disease_name = str(vision_result.get("disease_name", "None")).strip()
        visual_observations = vision_result.get("visual_observations", [])
        reason = str(vision_result.get("reason", "Image could not be clearly assessed.")).strip()

        if (
            not vision_result.get("is_clear_image", False)
            or identified_crop.lower() not in SUPPORTED_CROPS
            or health_status == "Inconclusive"
        ):
            crop_display = (
                "Unsupported Crop"
                if identified_crop.lower() == "unsupported"
                else (identified_crop if identified_crop != "Unknown" else selected_crop_clean)
            )
            inconclusive_payload = build_inconclusive_response(crop_display, reason, language, provider_used)

            if user_id or guest_id:
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                with get_db_connection() as conn:
                    conn.execute(
                        "INSERT INTO scans (user_id, guest_id, crop, disease, filename, status, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (user_id, guest_id, crop_display, "Inconclusive", image.filename or "leaf.jpg", "Pending", timestamp),
                    )
            RECENT_REQUEST_CACHE[dedup_key] = (time.time(), inconclusive_payload)
            return inconclusive_payload

        crop_key = identified_crop.lower()
        rag_query = "Healthy" if health_status == "Healthy" else disease_name
        rag_data = retrieve_guideline(crop_key, rag_query)

        try:
            guidance = generate_farmer_guidance(
                crop=identified_crop,
                health_status=health_status,
                disease_name="Healthy Leaf" if health_status == "Healthy" else disease_name,
                visual_observations=visual_observations,
                rag_context=rag_data["context"],
                language=language,
            )
        except Exception:
            guidance = {
                "status_label": health_status,
                "disease_label": "Healthy Leaf" if health_status == "Healthy" else disease_name,
                "explanation": rag_data["context"],
                "symptoms": visual_observations,
                "precautions": [],
                "solutions": [],
                "medicines": rag_data.get("medicines", []),
                "disclaimer": "Preliminary visual screening only. Please consult your local Agriculture Officer or KVK.",
            }

        display_prediction = (
            guidance.get("disease_label", "Healthy Leaf")
            if health_status == "Healthy"
            else guidance.get("disease_label", disease_name)
        )
        db_disease_entry = "Healthy" if health_status == "Healthy" else f"{disease_name} (Possible)"

        if user_id or guest_id:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with get_db_connection() as conn:
                conn.execute(
                    "INSERT INTO scans (user_id, guest_id, crop, disease, filename, status, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (user_id, guest_id, identified_crop, db_disease_entry, image.filename or "leaf.jpg", "Pending", timestamp),
                )

        response_payload = {
            "status": "success",
            "crop": identified_crop,
            "crop_identified": identified_crop,
            "language": language,
            "health_status": health_status,
            "status_label": guidance.get("status_label", health_status),
            "prediction": display_prediction,
            "explanation": guidance.get("explanation", ""),
            "symptoms": guidance.get("symptoms", visual_observations),
            "precautions": guidance.get("precautions", []),
            "solutions": guidance.get("solutions", []),
            "medicines": guidance.get("medicines", rag_data.get("medicines", [])),
            "sources": rag_data["sources"],
            "disclaimer": guidance.get("disclaimer", ""),
            "provider_used": provider_used,
        }
        RECENT_REQUEST_CACHE[dedup_key] = (time.time(), response_payload)
        return response_payload

    except Exception:
        msg = ERROR_MESSAGES["all_ai_down"].get(language, ERROR_MESSAGES["all_ai_down"]["English"])
        return JSONResponse(status_code=503, content={"status": "error", "error": msg})


@app.get("/history")
def get_history(
    authorization: str | None = Header(default=None),
    x_guest_id: str | None = Header(default=None, alias="X-Guest-Id"),
):
    current_user, guest_id = resolve_caller_identity(authorization, x_guest_id)
    with get_db_connection() as conn:
        if current_user:
            rows = conn.execute(
                "SELECT id, crop, disease, status, timestamp FROM scans WHERE user_id = ? ORDER BY id DESC LIMIT 10",
                (current_user["id"],),
            ).fetchall()
        elif guest_id:
            rows = conn.execute(
                "SELECT id, crop, disease, status, timestamp FROM scans WHERE user_id IS NULL AND guest_id = ? ORDER BY id DESC LIMIT 10",
                (guest_id,),
            ).fetchall()
        else:
            rows = []
    return {"status": "success", "history": [dict(row) for row in rows]}


@app.put("/history/{scan_id}")
def mark_treated(
    scan_id: int,
    authorization: str | None = Header(default=None),
    x_guest_id: str | None = Header(default=None, alias="X-Guest-Id"),
):
    current_user, guest_id = resolve_caller_identity(authorization, x_guest_id)
    with get_db_connection() as conn:
        if current_user:
            conn.execute("UPDATE scans SET status = 'Treated' WHERE id = ? AND user_id = ?", (scan_id, current_user["id"]))
        elif guest_id:
            conn.execute("UPDATE scans SET status = 'Treated' WHERE id = ? AND user_id IS NULL AND guest_id = ?", (scan_id, guest_id))
    return {"status": "success", "message": "Scan marked as Treated"}


@app.delete("/history/{scan_id}")
def delete_scan(
    scan_id: int,
    authorization: str | None = Header(default=None),
    x_guest_id: str | None = Header(default=None, alias="X-Guest-Id"),
):
    current_user, guest_id = resolve_caller_identity(authorization, x_guest_id)
    with get_db_connection() as conn:
        if current_user:
            conn.execute("DELETE FROM scans WHERE id = ? AND user_id = ?", (scan_id, current_user["id"]))
        elif guest_id:
            conn.execute("DELETE FROM scans WHERE id = ? AND user_id IS NULL AND guest_id = ?", (scan_id, guest_id))
    return {"status": "success", "message": "Scan deleted"}