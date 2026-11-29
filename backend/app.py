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

app = FastAPI(title="PLANTORA API", version="2.0")

# Allow frontend communication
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

# Preliminary disease mapping (Will be replaced by Fine-tuned MobileNetV2 in Stage 3)
PRELIMINARY_DISEASES = {
    "rice": ("Leaf Blast (Preliminary Estimate)", "Medium (Stage 2 RAG Demo)"),
    "tomato": ("Early Blight (Preliminary Estimate)", "Medium (Stage 2 RAG Demo)"),
    "potato": ("Late Blight (Preliminary Estimate)", "Medium (Stage 2 RAG Demo)"),
    "chilli": ("Leaf Curl Virus (Preliminary Estimate)", "Medium (Stage 2 RAG Demo)"),
}


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            crop TEXT NOT NULL,
            disease TEXT NOT NULL,
            filename TEXT NOT NULL,
            status TEXT DEFAULT 'Pending',
            timestamp TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


init_db()


def is_green_leaf(image_bytes: bytes) -> bool:
    """Basic check using Pillow to reject obvious non-leaf photos."""
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        img = img.resize((100, 100))
        pixels = list(img.getdata())
        green_pixels = sum(1 for r, g, b in pixels if g > r and g > b and g > 40)
        return (green_pixels / len(pixels)) >= 0.15
    except Exception:
        return False


def get_gemini_advice(crop: str, disease: str, language: str) -> dict:
    """Retrieves verified context from ChromaDB RAG and uses Gemini to explain in 5 languages."""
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
1. Base your ENTIRE response strictly on the VERIFIED AGRICULTURAL GUIDELINE above. Do not add outside or invented advice.
2. Write the ENTIRE response strictly in simple, farmer-friendly {language}.
3. NEVER invent specific chemical pesticide brand names or chemical dosages.
4. Clearly state that this is an estimated possibility, not a guaranteed diagnosis.
5. Return ONLY valid JSON with these exact keys:
{{
  "explanation": "2 simple sentences explaining what this disease possibility means based on the guideline",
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
        raise HTTPException(status_code=400, detail="Invalid file type. Please upload a JPG or PNG image.")

    image_bytes = await image.read()
    if not is_green_leaf(image_bytes):
        return JSONResponse(
            status_code=400,
            content={"status": "error", "error": "Invalid image! Please upload or capture a clear green plant leaf photo."}
        )

    disease_name, confidence_label = PRELIMINARY_DISEASES[crop_key]
    ai_advice = get_gemini_advice(crop_key.capitalize(), disease_name, language)

    # Save scan to SQLite
    safe_filename = image.filename or "camera_leaf.jpg"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO scans (crop, disease, filename, status, timestamp) VALUES (?, ?, ?, ?, ?)",
        (crop_key.capitalize(), disease_name, safe_filename, "Pending", timestamp)
    )
    conn.commit()
    conn.close()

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
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT id, crop, disease, status, timestamp FROM scans ORDER BY id DESC LIMIT 10")
    rows = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"status": "success", "history": rows}


@app.put("/history/{scan_id}")
def mark_treated(scan_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("UPDATE scans SET status = 'Treated' WHERE id = ?", (scan_id,))
    conn.commit()
    conn.close()
    return {"status": "success", "message": "Scan marked as Treated"}


@app.delete("/history/{scan_id}")
def delete_scan(scan_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM scans WHERE id = ?", (scan_id,))
    conn.commit()
    conn.close()
    return {"status": "success", "message": "Scan deleted"}