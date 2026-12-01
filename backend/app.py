import os
import io
import json
import sqlite3
from datetime import datetime
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image
from dotenv import load_dotenv
from google import genai
from google.genai import types
from backend.rag import retrieve_guideline

# Load API key securely from .env
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Prioritized fast models to prevent long 503 waiting queues
MODEL_FALLBACK_LIST = list(dict.fromkeys([
    "gemini-3.5-flash-lite",
    "gemini-3.7-flash",
    os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
]))

client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

app = FastAPI(title="PLANTORA API", version="3.1")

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

# In-memory cache for verified ICAR/SAU explanations (makes repeat scans instant)
GUIDANCE_CACHE: dict[tuple, dict] = {}

# Localized messages in 5 languages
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
    "server_busy": {
        "English": "AI server is temporarily busy right now. Please wait 20–30 seconds and try again.",
        "Telugu": "AI సర్వర్ ప్రస్తుతం కొంచెం బిజీగా ఉంది. దయచేసి 20–30 సెకన్లు ఆగి మళ్ళీ ప్రయత్నించండి.",
        "Hindi": "AI सर्वर अभी थोड़ा व्यस्त है। कृपया 20–30 सेकंड प्रतीक्षा करें और फिर से प्रयास करें।",
        "Tamil": "AI சர்வர் இப்போது சற்று பிஸியாக உள்ளது. தயவுசெய்து 20–30 வினாடிகள் கழித்து மீண்டும் முயற்சிக்கவும்.",
        "Kannada": "AI ಸರ್ವರ್ ಇದೀಗ ಸ್ವಲ್ಪ ಕಾರ್ಯನಿರತವಾಗಿದೆ. ದಯವಿಟ್ಟು 20–30 ಸೆಕೆಂಡುಗಳ ನಂತರ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    },
}


def init_db():
    """Creates the SQLite scans table if it does not already exist."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                crop TEXT NOT NULL,
                disease TEXT NOT NULL,
                filename TEXT NOT NULL,
                status TEXT DEFAULT 'Pending',
                timestamp TEXT NOT NULL
            )
        """)


init_db()


def _parse_json_response(raw_text: str) -> dict:
    """Safely extracts JSON from Gemini text output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    return json.loads(cleaned)


def call_gemini_fast(contents):
    """
    Calls fast Gemini models in order with immediate failover (no sleep delays)
    so responses return within seconds.
    """
    last_error = None
    config = types.GenerateContentConfig(temperature=0.2)

    for model_name in MODEL_FALLBACK_LIST:
        try:
            return client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            last_error = exc
            err_lower = str(exc).lower()
            if any(k in err_lower for k in ["503", "unavailable", "404", "not found", "429", "quota"]):
                continue  # Immediately try the next fast model
            raise exc
    raise last_error


def is_valid_image_file(image_bytes: bytes) -> bool:
    """Verifies that uploaded bytes open as a valid image."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.verify()
        return True
    except Exception:
        return False


def analyze_leaf_with_vision(image_bytes: bytes, mime_type: str, selected_crop: str) -> dict:
    """Uses Gemini Vision to inspect the leaf image honestly without forcing guesses."""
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
    response = call_gemini_fast([
        types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
        vision_prompt,
    ])
    return _parse_json_response(response.text)


def generate_farmer_guidance(
    crop: str,
    health_status: str,
    disease_name: str,
    visual_observations: list,
    rag_context: str,
    language: str,
) -> dict:
    """
    Uses Gemini to explain retrieved ICAR/SAU guidelines in simple regional language.
    Caches verified responses to speed up repeat queries.
    """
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
    response = call_gemini_fast(prompt)
    parsed = _parse_json_response(response.text)
    GUIDANCE_CACHE[cache_key] = parsed
    return parsed


def build_inconclusive_response(crop_label: str, reason: str, language: str) -> dict:
    """Generates a polite Inconclusive response in the farmer's selected language."""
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
        response = call_gemini_fast(prompt)
        data = _parse_json_response(response.text)
    except Exception:
        data = {
            "status_label": "Inconclusive",
            "explanation": f"{reason} Please capture a clear, close-up photo of a Rice, Tomato, Potato, or Chilli leaf in good daylight.",
            "precautions": [
                "Take a close-up photo of a single leaf in bright daylight.",
                "Ensure the image is sharp and not blurry.",
            ],
            "disclaimer": "Preliminary visual screening only. Please consult a local Agriculture Officer or KVK.",
        }

    return {
        "status": "success",
        "crop": crop_label,
        "crop_identified": crop_label,
        "language": language,
        "health_status": "Inconclusive",
        "status_label": data.get("status_label", "Inconclusive"),
        "prediction": "Inconclusive",
        "explanation": data.get("explanation", ""),
        "symptoms": [],
        "precautions": data.get("precautions", []),
        "solutions": [],
        "sources": [],
        "disclaimer": data.get("disclaimer", ""),
    }


@app.get("/")
def serve_frontend():
    return FileResponse(FRONTEND_PATH)


@app.post("/predict")
async def predict_disease(
    crop: str = Form(...),
    language: str = Form("English"),
    image: UploadFile = File(...),
):
    if not client:
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": "GEMINI_API_KEY is missing in .env file."},
        )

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

    mime_type = "image/png" if image.content_type == "image/png" else "image/jpeg"
    selected_crop_clean = crop.strip().capitalize()

    try:
        # 1. Gemini Vision leaf inspection
        vision_result = analyze_leaf_with_vision(image_bytes, mime_type, selected_crop_clean)

        if not vision_result.get("is_plant_leaf", False):
            msg = ERROR_MESSAGES["invalid_leaf"].get(language, ERROR_MESSAGES["invalid_leaf"]["English"])
            return JSONResponse(status_code=400, content={"status": "error", "error": msg})

        identified_crop = str(vision_result.get("identified_crop", "Unknown")).strip()
        health_status = str(vision_result.get("health_status", "Inconclusive")).strip()
        disease_name = str(vision_result.get("disease_name", "None")).strip()
        visual_observations = vision_result.get("visual_observations", [])
        reason = str(vision_result.get("reason", "Image could not be clearly assessed.")).strip()

        # 2. Handle Unsupported Crop, Unclear Image, or Inconclusive result safely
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
            inconclusive_payload = build_inconclusive_response(crop_display, reason, language)

            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute(
                    "INSERT INTO scans (crop, disease, filename, status, timestamp) VALUES (?, ?, ?, ?, ?)",
                    (crop_display, "Inconclusive", image.filename or "leaf.jpg", "Pending", timestamp),
                )
            return inconclusive_payload

        # 3. Retrieve verified ICAR / Agricultural University guidelines
        crop_key = identified_crop.lower()
        rag_query = "Healthy" if health_status == "Healthy" else disease_name
        rag_data = retrieve_guideline(crop_key, rag_query)

        # 4. Generate farmer-friendly multilingual guidance strictly from retrieved docs
        guidance = generate_farmer_guidance(
            crop=identified_crop,
            health_status=health_status,
            disease_name="Healthy Leaf" if health_status == "Healthy" else disease_name,
            visual_observations=visual_observations,
            rag_context=rag_data["context"],
            language=language,
        )

        display_prediction = (
            guidance.get("disease_label", "Healthy Leaf")
            if health_status == "Healthy"
            else guidance.get("disease_label", disease_name)
        )
        db_disease_entry = "Healthy" if health_status == "Healthy" else f"{disease_name} (Possible)"

        # 5. Save scan record in SQLite
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "INSERT INTO scans (crop, disease, filename, status, timestamp) VALUES (?, ?, ?, ?, ?)",
                (identified_crop, db_disease_entry, image.filename or "leaf.jpg", "Pending", timestamp),
            )

        return {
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
        }

    except Exception as exc:
        err_str = str(exc).lower()
        if any(code in err_str for code in ["503", "unavailable", "429", "quota", "resource_exhausted"]):
            msg = ERROR_MESSAGES["server_busy"].get(language, ERROR_MESSAGES["server_busy"]["English"])
            return JSONResponse(status_code=503, content={"status": "error", "error": msg})
        return JSONResponse(
            status_code=500,
            content={"status": "error", "error": f"Analysis failed: {str(exc)}"},
        )


@app.get("/history")
def get_history():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, crop, disease, status, timestamp FROM scans ORDER BY id DESC LIMIT 10"
        ).fetchall()
    return {"status": "success", "history": [dict(row) for row in rows]}


@app.put("/history/{scan_id}")
def mark_treated(scan_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("UPDATE scans SET status = 'Treated' WHERE id = ?", (scan_id,))
    return {"status": "success", "message": "Scan marked as Treated"}


@app.delete("/history/{scan_id}")
def delete_scan(scan_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM scans WHERE id = ?", (scan_id,))
    return {"status": "success", "message": "Scan deleted"}