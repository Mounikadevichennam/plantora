import os
import io
import time
import hashlib
import secrets
import sqlite3
from datetime import datetime
from fastapi import FastAPI, File, Form, UploadFile, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from PIL import Image
from backend.rag import retrieve_guideline, VERIFIED_DOCUMENTS
from backend.ai_gateway import generate_resilient_json, get_ai_service_status

app = FastAPI(title="PLANTORA API", version="4.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "plantora.db")
FRONTEND_PATH = os.path.join(BASE_DIR, "..", "frontend", "index.html")
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB limit
SUPPORTED_CROPS = {"rice", "tomato", "potato", "chilli"}

# Caches to speed up repeat queries and prevent duplicate requests during retries
GUIDANCE_CACHE: dict[tuple, dict] = {}
RECENT_REQUEST_CACHE: dict[str, tuple[float, dict]] = {}
REQUEST_DEDUP_TTL_SECONDS = 45

# Localized messages in all 5 supported languages
ERROR_MESSAGES = {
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

INCONCLUSIVE_FALLBACK = {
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


class SignupRequest(BaseModel):
    name: str
    identifier: str  # Phone number or Email
    password: str


class LoginRequest(BaseModel):
    identifier: str
    password: str


def init_db():
    """Creates users, sessions, and scans tables and safely migrates existing DBs."""
    with sqlite3.connect(DB_PATH) as conn:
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
                crop TEXT NOT NULL,
                disease TEXT NOT NULL,
                filename TEXT NOT NULL,
                status TEXT DEFAULT 'Pending',
                timestamp TEXT NOT NULL
            )
        """)
        # Safe migration if scans table already existed before user_id was added
        cols = [row[1] for row in conn.execute("PRAGMA table_info(scans)").fetchall()]
        if "user_id" not in cols:
            conn.execute("ALTER TABLE scans ADD COLUMN user_id INTEGER DEFAULT NULL")


init_db()


def hash_password(password: str, salt: str | None = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 100_000)
    return f"{salt_val}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_val, _ = stored_hash.split("$", 1)
        return secrets.compare_digest(hash_password(password, salt_val), stored_hash)
    except Exception:
        return False


def get_current_user(authorization: str | None) -> dict | None:
    """Returns logged-in user dict from Bearer token, or None if Guest."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            """
            SELECT u.id, u.name, u.identifier
            FROM sessions s
            JOIN users u ON s.user_id = u.id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
    if not row:
        return None
    return {"id": row[0], "name": row[1], "identifier": row[2]}


def is_valid_image_file(image_bytes: bytes) -> bool:
    """Verifies that uploaded bytes open as a valid image."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.verify()
        return True
    except Exception:
        return False


def analyze_leaf_with_vision(image_bytes: bytes, mime_type: str, selected_crop: str) -> tuple[dict, str]:
    """Screens the leaf image using the resilient AI gateway."""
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


def generate_farmer_guidance(
    crop: str,
    health_status: str,
    disease_name: str,
    visual_observations: list,
    rag_context: str,
    language: str,
) -> dict:
    """Generates regional-language farmer guidance strictly grounded in retrieved ICAR/SAU documents."""
    cache_key = (crop.lower(), health_status, disease_name.lower(), language)
    if cache_key in GUIDANCE_CACHE:
        return GUIDANCE_CACHE[cache_key]

    prompt = f"""
You are PLANTORA, a responsible agricultural assistant for Indian farmers.
Identified Crop: {crop}
Assessment Status: {health_status}
Possible Disease Name: {disease_name}
Visual Observations from Photo: {", ".join(visual_observations) if visual_observations else "None"}
Target Language: {language}

VERIFIED AGRICULTURAL DOCUMENT (USE ONLY THIS INFORMATION):
{rag_context}

STRICT SAFETY RULES:
1. Base your response strictly on the VERIFIED AGRICULTURAL DOCUMENT above. Do NOT invent unverified advice.
2. Write ALL text values strictly in simple, farmer-friendly {language}.
3. NEVER invent specific chemical pesticide brand names or chemical dosages.
4. Clearly treat any disease mention as a preliminary visual possibility, NOT a confirmed lab diagnosis.
5. Return ONLY valid JSON with these exact keys:
{{
  "status_label": "Translated label for {health_status}",
  "disease_label": "Translated name of {disease_name} (or Healthy Leaf if Healthy)",
  "explanation": "2 simple sentences explaining the visual finding in {language}",
  "symptoms": ["symptom 1", "symptom 2"],
  "precautions": ["precaution 1", "precaution 2", "precaution 3"],
  "solutions": ["recommended practice 1", "recommended practice 2", "recommended practice 3"],
  "disclaimer": "Clear agricultural disclaimer advising consultation with a local Agriculture Officer or KVK before applying any treatment"
}}
"""
    parsed, _ = generate_resilient_json(prompt)
    GUIDANCE_CACHE[cache_key] = parsed
    return parsed


def build_inconclusive_response(crop_label: str, reason: str, language: str, provider_used: str) -> dict:
    """Builds a polite Inconclusive response without guessing any disease."""
    lang_key = language if language in INCONCLUSIVE_FALLBACK else "English"
    fallback_data = INCONCLUSIVE_FALLBACK[lang_key]

    prompt = f"""
You are PLANTORA, a helpful agricultural assistant for Indian farmers.
Crop / Image Note: {crop_label}
Reason analysis is inconclusive: {reason}
Target Language: {language}

Write a polite, clear response strictly in {language} explaining why a clear result could not be given and asking the farmer to upload or capture a clear, close-up daylight photo of a Rice, Tomato, Potato, or Chilli leaf.
Do NOT guess any disease. Do NOT invent treatments.
Return ONLY valid JSON:
{{
  "status_label": "Translated label for Inconclusive",
  "explanation": "2 clear sentences explaining why the photo could not be analyzed and how to take a better photo",
  "precautions": ["Tip 1 for taking a clear leaf photo in daylight", "Tip 2 to focus on a single leaf"],
  "disclaimer": "Preliminary visual screening only. Please consult your local Agriculture Officer or KVK for field inspection."
}}
"""
    try:
        data, _ = generate_resilient_json(prompt)
    except Exception:
        data = fallback_data

    return {
        "status": "success",
        "crop": crop_label,
        "crop_identified": crop_label,
        "language": language,
        "health_status": "Inconclusive",
        "status_label": data.get("status_label", fallback_data["status_label"]),
        "prediction": "Inconclusive",
        "explanation": data.get("explanation", fallback_data["explanation"]),
        "symptoms": [],
        "precautions": data.get("precautions", fallback_data["precautions"]),
        "solutions": [],
        "sources": [],
        "disclaimer": data.get("disclaimer", fallback_data["disclaimer"]),
        "provider_used": provider_used,
    }


@app.get("/")
def serve_frontend():
    return FileResponse(FRONTEND_PATH)


# --- Optional Authentication Endpoints (Guest mode works without these) ---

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
        with sqlite3.connect(DB_PATH) as conn:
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

    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT id, name, identifier, password_hash FROM users WHERE identifier = ?",
            (identifier,),
        ).fetchone()

        if not row or not verify_password(password, row[3]):
            return JSONResponse(
                status_code=401,
                content={"status": "error", "error": "Invalid phone/email or password."},
            )

        token = secrets.token_urlsafe(24)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, row[0], now_str),
        )

    return {
        "status": "success",
        "token": token,
        "user": {"id": row[0], "name": row[1], "identifier": row[2]},
    }


@app.post("/auth/logout")
def logout_user(authorization: str | None = Header(default=None)):
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    return {"status": "success"}


@app.get("/ai-status")
def ai_status_endpoint(language: str = "English"):
    return {"status": "success", **get_ai_service_status(language)}


@app.get("/crop-guide")
def offline_crop_guide(crop: str = ""):
    crop_filter = crop.strip().lower()
    guides = []
    for doc in VERIFIED_DOCUMENTS:
        if crop_filter and doc["crop"] != crop_filter:
            continue
        guides.append({
            "id": doc["id"],
            "crop": doc["crop"].capitalize(),
            "condition": doc["condition"],
            "source": doc["source"],
            "details": doc["text"],
        })
    return {"status": "success", "count": len(guides), "guides": guides}


@app.post("/predict")
async def predict_disease(
    crop: str = Form(...),
    language: str = Form("English"),
    request_id: str = Form(""),
    image: UploadFile = File(...),
    authorization: str | None = Header(default=None),
):
    if image.content_type not in ["image/jpeg", "image/png", "image/jpg"]:
        msg = ERROR_MESSAGES["invalid_type"].get(language, ERROR_MESSAGES["invalid_type"]["English"])
        return JSONResponse(status_code=400, content={"status": "error", "error": msg})

    image_bytes = await image.read()
    if len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
        msg = ERROR_MESSAGES["too_large"].get(language, ERROR_MESSAGES["too_large"]["English"])
        return JSONResponse(status_code=400, content={"status": "error", "error": msg})

    if not is_valid_image_file(image_bytes):
        msg = ERROR_MESSAGES["invalid_leaf"].get(language, ERROR_MESSAGES["invalid_leaf"]["English"])
        return JSONResponse(status_code=400, content={"status": "error", "error": msg})

    current_user = get_current_user(authorization)
    user_id = current_user["id"] if current_user else None

    img_hash = hashlib.sha256(image_bytes).hexdigest()[:16]
    dedup_key = request_id.strip() or f"{user_id}:{img_hash}:{crop.strip().lower()}:{language}"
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

            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute(
                    "INSERT INTO scans (user_id, crop, disease, filename, status, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                    (user_id, crop_display, "Inconclusive", image.filename or "leaf.jpg", "Pending", timestamp),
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
                "disclaimer": "Preliminary visual screening only. Please consult your local Agriculture Officer or KVK.",
            }

        display_prediction = (
            guidance.get("disease_label", "Healthy Leaf")
            if health_status == "Healthy"
            else guidance.get("disease_label", disease_name)
        )
        db_disease_entry = "Healthy" if health_status == "Healthy" else f"{disease_name} (Possible)"

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "INSERT INTO scans (user_id, crop, disease, filename, status, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, identified_crop, db_disease_entry, image.filename or "leaf.jpg", "Pending", timestamp),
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
def get_history(authorization: str | None = Header(default=None)):
    current_user = get_current_user(authorization)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        if current_user:
            rows = conn.execute(
                "SELECT id, crop, disease, status, timestamp FROM scans WHERE user_id = ? ORDER BY id DESC LIMIT 10",
                (current_user["id"],),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, crop, disease, status, timestamp FROM scans WHERE user_id IS NULL ORDER BY id DESC LIMIT 10"
            ).fetchall()
    return {"status": "success", "history": [dict(row) for row in rows]}


@app.put("/history/{scan_id}")
def mark_treated(scan_id: int, authorization: str | None = Header(default=None)):
    current_user = get_current_user(authorization)
    with sqlite3.connect(DB_PATH) as conn:
        if current_user:
            conn.execute("UPDATE scans SET status = 'Treated' WHERE id = ? AND user_id = ?", (scan_id, current_user["id"]))
        else:
            conn.execute("UPDATE scans SET status = 'Treated' WHERE id = ? AND user_id IS NULL", (scan_id,))
    return {"status": "success", "message": "Scan marked as Treated"}


@app.delete("/history/{scan_id}")
def delete_scan(scan_id: int, authorization: str | None = Header(default=None)):
    current_user = get_current_user(authorization)
    with sqlite3.connect(DB_PATH) as conn:
        if current_user:
            conn.execute("DELETE FROM scans WHERE id = ? AND user_id = ?", (scan_id, current_user["id"]))
        else:
            conn.execute("DELETE FROM scans WHERE id = ? AND user_id IS NULL", (scan_id,))
    return {"status": "success", "message": "Scan deleted"}