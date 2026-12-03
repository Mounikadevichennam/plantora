# PLANTORA
**Project:** PLANTORA – Intelligent Crop Health Monitoring & Smart Farming System  
**Intern:** Mounika Devi Chennam  
**Domain:** AI & Automation  

# 🌿 PLANTORA — Multilingual Crop Health Screening & Agricultural Advisory Platform

**PLANTORA** is an AI-assisted crop health screening and smart farming guide designed for Indian farmers. Farmers can capture or upload a leaf photo (**Rice, Tomato, Potato, or Chilli**) and receive preliminary visual screening, visual symptoms, preventive measures, and **ICAR / ANGRAU / CIB&RC-grounded** generic input recommendations in **5 Indian languages**.

---

## ✨ Key Features

- **🌐 5-Language Farmer Interface:** Complete UI and advisory generation in **Telugu (తెలుగు), English, Hindi (हिन्दी), Tamil (தமிழ்), and Kannada (ಕನ್ನಡ)**.
- **🔄 Resilient Multi-AI Failover Architecture:** Automatically switches from Primary Vision AI (Gemini) to a Secondary Vision AI backup provider if rate limits or transient outages occur.
- **📚 Grounded Agricultural Knowledge Base (RAG):** All disease management steps and generic active-ingredient recommendations (e.g., *Tricyclazole 75% WP*, *Mancozeb 75% WP*, *Pseudomonas fluorescens*) are strictly grounded in **ICAR, ANGRAU, TNAU, CPRI, and CIB&RC** guidelines—without promoting commercial brands or inventing dosages.
- **🔒 Privacy-First Guest Mode & Optional Account:**
  - **Guest Mode:** Instant access with browser-isolated `X-Guest-Id` so each user's scan history remains private.
  - **Optional Farmer Account:** PBKDF2-HMAC-SHA256 salted password authentication with Bearer token sessions to sync scan history across devices.
- **📸 Smart Image Handling & Validation:** Automatic client-side image resizing/compression, server-side MIME & size (`5 MB`) validation, non-leaf image rejection, and safe `Inconclusive` handling for blurry photos.
- **📋 Interactive Scan History:** Track screened crops, mark issues as **Treated**, or delete old entries.

---

## 🏗️ Project Structure

```text
plantora/
├── backend/
│   ├── app.py            # FastAPI server, auth, private guest isolation, validation & endpoints
│   ├── ai_gateway.py     # Resilient primary + secondary Vision AI failover gateway
│   └── rag.py            # Verified ICAR / ANGRAU / CIB&RC crop & medicine knowledge base
├── frontend/
│   └── index.html        # Responsive single-page UI (Onboarding -> Language -> Scanner & History)
├── requirements.txt      # Python dependencies
├── .env.example          # Sample environment variable template
└── README.md             # Project documentation