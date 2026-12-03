"""
Verified Agricultural Knowledge Base (ICAR, ANGRAU, TNAU & CIB&RC Guidelines).
Includes symptom verification, preventive practices, bio-control, and approved generic
pesticide/fungicide active ingredients (without commercial brand promotion).
"""

VERIFIED_DOCUMENTS = [
    # --- RICE ---
    {
        "id": "rice_blast",
        "crop": "rice",
        "condition": "Leaf Blast",
        "source": "ICAR-NRRI (National Rice Research Institute) & ANGRAU Crop Protection Guide",
        "medicines": [
            "Bio-control: Seed treatment and foliar spray with Pseudomonas fluorescens.",
            "Approved Fungicides (ICAR / CIB&RC): Tricyclazole 75% WP, Isoprothiolane 40% EC, or Carbendazim 50% WP (confirm exact dosage with your local Agriculture Officer / KVK)."
        ],
        "text": (
            "Rice Leaf Blast (Magnaporthe oryzae): Spindle-shaped spots with grey centers and dark brown margins on leaves. "
            "Precautions: Use resistant varieties, avoid excessive nitrogen fertilizer, and keep bunds weed-free. "
            "Management: Drain excess water temporarily, use Pseudomonas fluorescens bio-agent, or apply ICAR-recommended generic fungicides like Tricyclazole 75% WP or Isoprothiolane 40% EC after consulting local KVK."
        ),
    },
    {
        "id": "rice_brown_spot",
        "crop": "rice",
        "condition": "Brown Spot",
        "source": "ICAR-NRRI & TNAU Agritech Portal",
        "medicines": [
            "Bio-control: Seed treatment with Pseudomonas fluorescens or Trichoderma viride.",
            "Approved Fungicides (ICAR / CIB&RC): Mancozeb 75% WP or Propiconazole 25% EC (confirm exact dosage with your local Agriculture Officer / KVK)."
        ],
        "text": (
            "Rice Brown Spot (Bipolaris oryzae): Oval dark-brown spots with yellow halos on leaves, often linked to potassium or nutrient deficiency. "
            "Precautions: Use certified disease-free seeds and ensure balanced NPK and potash nutrition. "
            "Management: Correct soil nutrient deficiency and apply ICAR-recommended Mancozeb 75% WP or Propiconazole 25% EC as advised by your local Agriculture Officer."
        ),
    },
    {
        "id": "rice_blb",
        "crop": "rice",
        "condition": "Bacterial Leaf Blight",
        "source": "ICAR-IIRR (Indian Institute of Rice Research) & ANGRAU Advisory",
        "medicines": [
            "Approved Bactericides (ICAR / CIB&RC): Copper Hydroxide 77% WP or Copper Oxychloride 50% WP (avoid banned antibiotics; confirm dosage with local KVK)."
        ],
        "text": (
            "Rice Bacterial Leaf Blight (Xanthomonas oryzae): Water-soaked yellow-to-straw stripes starting from leaf tips and margins with wavy edges. "
            "Precautions: Avoid clipping seedling tips during transplanting, prevent field-to-field water flow, and stop nitrogen top-dressing immediately. "
            "Management: Drain standing water for 3 to 4 days and apply ICAR-approved Copper Hydroxide 77% WP or Copper Oxychloride 50% WP after consulting local KVK."
        ),
    },
    {
        "id": "rice_healthy",
        "crop": "rice",
        "condition": "Healthy",
        "source": "ICAR-NRRI Good Agricultural Practices",
        "medicines": [
            "No chemical pesticide required. Optional preventive bio-spray: Pseudomonas fluorescens or Neem-based formulation if needed."
        ],
        "text": (
            "Healthy Rice Leaf: Uniform green foliage without lesions, yellowing stripes, or fungal spots. "
            "Precautions: Maintain proper plant spacing, balanced fertilizer application, and regular weekly field scouting. "
            "Management: No chemical spray is needed; continue clean irrigation and weed management."
        ),
    },

    # --- TOMATO ---
    {
        "id": "tomato_early_blight",
        "crop": "tomato",
        "condition": "Early Blight",
        "source": "ICAR-IIHR (Indian Institute of Horticultural Research) & ANGRAU",
        "medicines": [
            "Bio-control: Trichoderma viride soil application and Neem oil (Azadirachtin) preventive spray.",
            "Approved Fungicides (ICAR / CIB&RC): Mancozeb 75% WP, Chlorothalonil 75% WP, or Azoxystrobin 23% SC (confirm dosage with local Agriculture Officer / KVK)."
        ],
        "text": (
            "Tomato Early Blight (Alternaria solani): Dark brown concentric ring spots ('target board' pattern) starting on older lower leaves with surrounding yellowing. "
            "Precautions: Practice 2-year crop rotation, stake plants for airflow, and water at the base instead of overhead. "
            "Management: Prune affected lower leaves and spray ICAR-recommended Mancozeb 75% WP, Chlorothalonil 75% WP, or Azoxystrobin 23% SC under local KVK guidance."
        ),
    },
    {
        "id": "tomato_late_blight",
        "crop": "tomato",
        "condition": "Late Blight",
        "source": "ICAR-IIHR & TNAU Horticultural Crop Protection Guide",
        "medicines": [
            "Approved Fungicides (ICAR / CIB&RC): Metalaxyl 8% + Mancozeb 64% WP, Cymoxanil 8% + Mancozeb 64% WP, or Copper Oxychloride 50% WP (confirm dosage with local KVK)."
        ],
        "text": (
            "Tomato Late Blight (Phytophthora infestans): Irregular water-soaked dark green to brown blotches on leaves, often with white downy growth underneath in cool humid weather. "
            "Precautions: Ensure good field drainage, avoid late-evening irrigation, and remove infected debris promptly. "
            "Management: Apply ICAR-approved Metalaxyl 8% + Mancozeb 64% WP or Cymoxanil 8% + Mancozeb 64% WP immediately after consulting your local Agriculture Officer."
        ),
    },
    {
        "id": "tomato_leaf_curl",
        "crop": "tomato",
        "condition": "Leaf Curl Virus",
        "source": "ICAR-IIHR & ANGRAU Integrated Pest Management Guide",
        "medicines": [
            "Note: Viral infections have no direct chemical cure; medicines target the Whitefly carrier.",
            "Vector Control (ICAR / CIB&RC): Neem oil (Azadirachtin 1500 ppm), Imidacloprid 17.8% SL, or Thiamethoxam 25% WG (confirm dosage with local KVK)."
        ],
        "text": (
            "Tomato Leaf Curl Virus (ToLCV): Upward curling, puckering, and yellowing of young leaves with stunted plant growth, spread by whiteflies. "
            "Precautions: Use virus-resistant hybrids, install yellow sticky traps, and keep nurseries covered with insect-proof net. "
            "Management: Uproot and destroy early infected plants; control whitefly vectors using Neem oil (Azadirachtin), Imidacloprid 17.8% SL, or Thiamethoxam 25% WG as guided by KVK."
        ),
    },
    {
        "id": "tomato_healthy",
        "crop": "tomato",
        "condition": "Healthy",
        "source": "ICAR-IIHR Vegetable Production Guidelines",
        "medicines": [
            "No chemical pesticide needed. Install yellow sticky traps and use preventive Neem oil spray only if whiteflies/aphids appear."
        ],
        "text": (
            "Healthy Tomato Leaf: Deep green, well-expanded leaflets free from curling, concentric spots, or water-soaked lesions. "
            "Precautions: Maintain staking, mulching, drip/base watering, and weekly inspection under leaves for whiteflies or aphids. "
            "Management: No chemical treatment required; continue balanced nutrition."
        ),
    },

    # --- POTATO ---
    {
        "id": "potato_late_blight",
        "crop": "potato",
        "condition": "Late Blight",
        "source": "ICAR-CPRI (Central Potato Research Institute) Advisory",
        "medicines": [
            "Approved Fungicides (ICAR-CPRI / CIB&RC): Mancozeb 75% WP (preventive), Metalaxyl 8% + Mancozeb 64% WP, or Cymoxanil 8% + Mancozeb 64% WP (confirm dosage with local KVK)."
        ],
        "text": (
            "Potato Late Blight (Phytophthora infestans): Water-soaked pale-to-dark brown patches on leaf tips and margins that spread rapidly during humid or cloudy weather. "
            "Precautions: Plant certified disease-free seed tubers, do proper earthing-up, and avoid excess irrigation during cloudy days. "
            "Management: Apply ICAR-CPRI recommended Mancozeb 75% WP or Metalaxyl 8% + Mancozeb 64% WP after consulting your local Agriculture Officer."
        ),
    },
    {
        "id": "potato_early_blight",
        "crop": "potato",
        "condition": "Early Blight",
        "source": "ICAR-CPRI & TNAU Crop Protection Manual",
        "medicines": [
            "Approved Fungicides (ICAR-CPRI / CIB&RC): Mancozeb 75% WP, Chlorothalonil 75% WP, or Propineb 70% WP (confirm dosage with local Agriculture Officer / KVK)."
        ],
        "text": (
            "Potato Early Blight (Alternaria solani): Small dark brown spots with concentric rings on older lower leaves, causing premature leaf yellowing. "
            "Precautions: Follow crop rotation, remove volunteer potato plants, and maintain adequate nitrogen and potassium levels. "
            "Management: Spray ICAR-recommended Mancozeb 75% WP or Chlorothalonil 75% WP under local KVK guidance."
        ),
    },
    {
        "id": "potato_healthy",
        "crop": "potato",
        "condition": "Healthy",
        "source": "ICAR-CPRI Good Agricultural Practices",
        "medicines": [
            "No chemical pesticide required. Continue clean weeding, proper earthing-up, and regular monitoring."
        ],
        "text": (
            "Healthy Potato Leaf: Lush green compound leaves without dark concentric rings or water-soaked lesions. "
            "Precautions: Maintain proper ridge earthing-up, weed control, and moisture monitoring. "
            "Management: No chemical spray required."
        ),
    },

    # --- CHILLI ---
    {
        "id": "chilli_leaf_curl",
        "crop": "chilli",
        "condition": "Leaf Curl Virus",
        "source": "ICAR-IIHR & ANGRAU Chilli Pest & Disease Guide",
        "medicines": [
            "Note: Viral leaf curl has no direct cure; medicines control Thrips, Mites, and Whiteflies that spread the virus.",
            "Vector Control (ICAR / ANGRAU / CIB&RC): Neem oil (Azadirachtin), Fipronil 5% SC (for thrips), Wettable Sulphur 80% WP or Spiromesifen 22.9% SC (for mites), or Imidacloprid 17.8% SL (for whiteflies)."
        ],
        "text": (
            "Chilli Leaf Curl (Murda Complex – Thrips, Mites & Leaf Curl Virus): Upward or downward curling, crinkling, and narrowing of leaves with stunted growth. "
            "Precautions: Use healthy seedlings, install blue and yellow sticky traps, and avoid continuous monocropping of chilli. "
            "Management: Remove severely virus-affected plants; manage sucking pest vectors using Neem oil, Fipronil 5% SC (thrips), or Wettable Sulphur 80% WP (mites) as advised by local KVK."
        ),
    },
    {
        "id": "chilli_anthracnose",
        "crop": "chilli",
        "condition": "Anthracnose / Leaf Spot",
        "source": "ICAR-IIHR & ANGRAU Chilli Crop Protection Guide",
        "medicines": [
            "Bio-control: Seed treatment with Trichoderma viride or Pseudomonas fluorescens.",
            "Approved Fungicides (ICAR / ANGRAU / CIB&RC): Mancozeb 75% WP, Copper Oxychloride 50% WP, Carbendazim 12% + Mancozeb 63% WP, or Azoxystrobin 23% SC (confirm dosage with local KVK)."
        ],
        "text": (
            "Chilli Anthracnose & Cercospora Leaf Spot: Circular or irregular spots with dark brown borders and light grey centers on leaves and pods, causing premature leaf drop. "
            "Precautions: Use disease-free seeds, ensure proper drainage, and avoid overhead sprinkler irrigation. "
            "Management: Remove infected plant parts and spray ICAR/ANGRAU recommended Mancozeb 75% WP, Copper Oxychloride 50% WP, or Carbendazim 12% + Mancozeb 63% WP after consulting local KVK."
        ),
    },
    {
        "id": "chilli_healthy",
        "crop": "chilli",
        "condition": "Healthy",
        "source": "ICAR-IIHR & ANGRAU Good Agricultural Practices",
        "medicines": [
            "No chemical pesticide needed. Use blue/yellow sticky traps and preventive Neem oil spray only if sucking pests appear."
        ],
        "text": (
            "Healthy Chilli Leaf: Smooth, glossy green leaves without curling, crinkling, or necrotic spots. "
            "Precautions: Maintain good field drainage, balanced nutrition, and sticky traps for early pest detection. "
            "Management: No chemical treatment needed."
        ),
    },
]


def retrieve_guideline(crop: str, disease_or_status: str) -> dict:
    """
    Retrieves verified ICAR / Agricultural University guidelines + approved generic medicines
    matching the identified crop and condition.
    """
    crop_clean = crop.strip().lower()
    query_clean = disease_or_status.strip().lower()

    crop_docs = [doc for doc in VERIFIED_DOCUMENTS if doc["crop"] == crop_clean]
    if not crop_docs:
        return {
            "context": "No local document found for this crop. Advise farmer to consult local Agriculture Officer or KVK.",
            "medicines": [],
            "sources": [],
        }

    # Exact or partial condition match
    matched = []
    for doc in crop_docs:
        cond = doc["condition"].lower()
        if query_clean in cond or cond in query_clean or any(
            word in cond for word in query_clean.split() if len(word) > 3
        ):
            matched.append(doc)

    # Fallback to all verified docs for that crop if specific disease name is not in local KB
    selected_docs = matched if matched else crop_docs
    context_text = "\n\n".join(
        f"[{doc['condition']} | Source: {doc['source']}]\n{doc['text']}\nApproved Medicines/Inputs: {'; '.join(doc.get('medicines', []))}"
        for doc in selected_docs
    )
    medicines_list = []
    for doc in selected_docs:
        for med in doc.get("medicines", []):
            if med not in medicines_list:
                medicines_list.append(med)

    sources = list(dict.fromkeys(doc["source"] for doc in selected_docs))

    return {
        "context": context_text,
        "medicines": medicines_list,
        "sources": sources,
    }