import os
import io
import json
import sqlite3
from datetime import datetime
from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image
from dotenv import load_dotenv
from google import genai
from backend.rag import retrieve_guideline

# Load API key securely from .env
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

app = FastAPI(title="PLANTORA API", version="2.1")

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
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB limit for performance

# Preliminary disease mapping (Will be replaced by Fine-tuned MobileNetV2 in Stage 3)
PRELIMINARY_DISEASES = {
    "rice": ("Leaf Blast (Preliminary Estimate)", "Medium (Stage 2 RAG Demo)"),
    "tomato": ("Early Blight (Preliminary Estimate)", "Medium (Stage 2 RAG Demo)"),
    "potato": ("Late Blight (Preliminary Estimate)", "Medium (Stage 2 RAG Demo)"),
    "chilli": ("Leaf Curl Virus (Preliminary Estimate)", "Medium (Stage 2 RAG Demo)"),
}

# Localized validation error messages in 5 languages
ERROR_MESSAGES = {
    "invalid_leaf": {
        "English": "Invalid image! Please upload or capture a clear green plant leaf photo.",
        "Telugu": "చెల్లుబాటు కాని ఫోటో! దయచేసి స్పష్టమైన ఆకుపచ్చ పంట ఆకు ఫోటోను అప్‌లోడ్ చేయండి లేదా తీయండి.",
        "Hindi": "अमान्य फोटो! कृपया एक साफ हरे पत्ते की फोटो अपलोड करें या खींचें।",
        "Tamil": "தவறான புகைப்படம்! தயவுசெய்து தெளிவான பச்சை இலையின் புகைப்படத்தைப் பதிவேற்றவும் அல்லது எடுக்கவும்.",
        "Kannada": "ಅಮಾನ್ಯ ಫೋಟೋ! ದಯವಿಟ್ಟು ಸ್ಪಷ್ಟವಾದ ಹಸಿರು ಎಲೆಯ ಫೋಟೋವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ ಅಥವಾ ತೆಗೆಯಿರಿ."
    },
    "too_large": {
        "English": "Image too large! Please upload a photo under 5 MB.",
        "Telugu": "ఫోటో పరిమాణం చాలా పెద్దది! దయచేసి 5 MB లోపు ఉన్న ఫోటోను అప్‌లోడ్ చేయండి.",
        "Hindi": "फोटो बहुत बड़ी है! कृपया 5 MB से कम की फोटो अपलोड करें।",
        "Tamil": "புகைப்படம் மிகப் பெரியது! தயவுசெய்து 5 MB-க்குக் குறைவான புகைப்படத்தைப் பதிவேற்றவும்.",
        "Kannada": "ಫೋಟೋ ತುಂಬಾ ದೊಡ್ಡದಾಗಿದೆ! ದಯವಿಟ್ಟು 5 MB ಒಳಗಿನ ಫೋಟೋವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ."
    },
    "invalid_type": {
        "English": "Invalid file type. Please upload a JPG or PNG image.",
        "Telugu": "తప్పు ఫైల్ ఫార్మాట్! దయచేసి JPG లేదా PNG ఫోటోను మాత్రమే అప్‌లోడ్ చేయండి.",
        "Hindi": "अमान्य फ़ाइल प्रकार! कृपया केवल JPG या PNG फोटो अपलोड करें।",
        "Tamil": "தவறான கோப்பு வகை! தயவுசெய்து JPG அல்லது PNG புகைப்படத்தை மட்டும் பதிவேற்றவும்.",
        "Kannada": "ತಪ್ಪಾದ ಫೈಲ್ ಪ್ರಕಾರ! ದಯವಿಟ್ಟು JPG ಅಥವಾ PNG ಫೋಟೋವನ್ನು ಮಾತ್ರ ಅಪ್‌ಲೋಡ್ ಮಾಡಿ."
    }
}


def init_db():
    """Initializes the SQLite scans table if it does not exist."""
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


def is_green_leaf(image_bytes: bytes) -> bool:
    """Fast Pillow-based check to reject obvious non-leaf photos."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            rgb_img = img.convert("RGB").resize((100, 100))
            pixels = list(rgb_img.getdata())
            green_pixels = sum(1 for r, g, b in pixels if g > r and g > b and g > 40)
            return (green_pixels / len(pixels)) >= 0.15
    except Exception:
        return False


def get_gemini_advice(crop: str, disease: str, language: str) -> dict:
    """Retrieves verified context from ChromaDB RAG and generates 5-language advice."""
    verified_context = retrieve_guideline(crop, disease)

    if not client:
        return {
            "explanation": "Gemini API key is missing in .env file.",
            "precautions": ["Verify your .env configuration."],
            "solutions": ["Consult a local agricultural extension officer."],
            "disclaimer": "AI service unavailable. Please consult a local agricultural expert."
        }

    prompt = f"""
You are PLANTORA, a responsible agricultural assistant for Indian farmers.
Crop: {crop}
Estimated Disease Possibility: {disease}
Target Language: {language}

VERIFIED AGRICULTURAL GUIDELINE (USE ONLY THIS CONTEXT):
{verified_context}

STRICT SAFETY RULES:
1. Base your ENTIRE response strictly on the VERIFIED AGRICULTURAL GUIDELINE above.
2. Write the ENTIRE response strictly in simple, farmer-friendly {language}.
3. NEVER invent specific chemical pesticide brand names or chemical dosages.
4. Clearly state that this is an estimated possibility, not a guaranteed diagnosis.
5. Return ONLY valid JSON with these exact keys:
{{
  "explanation": "2 simple sentences explaining what this disease possibility means",
  "precautions": ["precaution 1", "precaution 2", "precaution 3"],
  "solutions": ["safe action 1", "safe action 2", "safe action 3"],
  "disclaimer": "Clear safety disclaimer advising consultation with a local agriculture officer"
}}
"""
    try:
        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents=prompt,
        )
        raw_text = response.text.strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        return json.loads(raw_text)
    except Exception as e:
        return {
            "explanation": f"Could not generate AI explanation right now ({str(e)}).",
            "precautions": ["Isolate affected leaves if possible.", "Avoid overhead watering."],
            "solutions": ["Take a clear photo in daylight and consult a local agriculture officer."],
            "disclaimer": "This is a preliminary estimate. Please consult a local agricultural expert before applying any treatment."
        }


@app.get("/")
def serve_frontend():
    return FileResponse(FRONTEND_PATH)


@app.post("/predict")
async def predict_disease(
    crop: str = Form(...),
    language: str = Form("English"),
    image: UploadFile = File(...)
):
    crop_key = crop.lower().strip()
    if crop_key not in PRELIMINARY_DISEASES:
        raise HTTPException(status_code=400, detail="Unsupported crop selected.")

    if image.content_type not in ["image/jpeg", "image/png", "image/jpg"]:
        msg = ERROR_MESSAGES["invalid_type"].get(language, ERROR_MESSAGES["invalid_type"]["English"])
        return JSONResponse(status_code=400, content={"status": "error", "error": msg})

    image_bytes = await image.read()
    if len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
        msg = ERROR_MESSAGES["too_large"].get(language, ERROR_MESSAGES["too_large"]["English"])
        return JSONResponse(status_code=400, content={"status": "error", "error": msg})

    if not is_green_leaf(image_bytes):
        msg = ERROR_MESSAGES["invalid_leaf"].get(language, ERROR_MESSAGES["invalid_leaf"]["English"])
        return JSONResponse(status_code=400, content={"status": "error", "error": msg})

    disease_name, confidence_label = PRELIMINARY_DISEASES[crop_key]
    ai_advice = get_gemini_advice(crop_key.capitalize(), disease_name, language)

    safe_filename = image.filename or "camera_leaf.jpg"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO scans (crop, disease, filename, status, timestamp) VALUES (?, ?, ?, ?, ?)",
            (crop_key.capitalize(), disease_name, safe_filename, "Pending", timestamp)
        )

    return {
        "status": "success",
        "crop": crop_key.capitalize(),
        "language": language,
        "prediction": disease_name,
        "confidence": confidence_label,
        "explanation": ai_advice.get("explanation", ""),
        "precautions": ai_advice.get("precautions", []),
        "solutions": ai_advice.get("solutions", []),
        "disclaimer": ai_advice.get("disclaimer", "")
    }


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