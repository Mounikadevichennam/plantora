import os
import chromadb

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_PATH = os.path.join(BASE_DIR, "chroma_db")

# Initialize persistent ChromaDB
client = chromadb.PersistentClient(path=CHROMA_PATH)
collection = client.get_or_create_collection(name="plantora_guidelines")

# Verified safe agricultural guidelines (No invented chemical brands or dosages)
VERIFIED_GUIDELINES = [
    {
        "id": "rice_leaf_blast",
        "crop": "rice",
        "disease": "Leaf Blast",
        "text": (
            "Crop: Rice. Disease: Leaf Blast (Magnaporthe oryzae). "
            "Symptoms: Diamond or spindle-shaped spots with gray centers and brown margins on leaves. "
            "Verified Precautions: Avoid excess nitrogen (urea) fertilizer; keep field bunds free of weeds; "
            "ensure proper spacing for airflow and avoid stagnant water buildup. "
            "Safe Cultural & Organic Actions: Apply balanced potash fertilizer as per soil health card; "
            "remove and destroy severely infected plant debris; use neem-based bio-sprays at early stages; "
            "consult a local Agriculture Extension Officer (AEO) or Krishi Vigyan Kendra (KVK) for approved treatments."
        )
    },
    {
        "id": "tomato_early_blight",
        "crop": "tomato",
        "disease": "Early Blight",
        "text": (
            "Crop: Tomato. Disease: Early Blight (Alternaria solani). "
            "Symptoms: Dark brown concentric rings (target-like spots) starting on older lower leaves, causing yellowing. "
            "Verified Precautions: Avoid overhead irrigation so leaves stay dry; practice crop rotation with non-solanaceous crops; "
            "mulch around the plant base to prevent soil splash onto lower leaves. "
            "Safe Cultural & Organic Actions: Prune and safely dispose of infected lower leaves; "
            "stake plants to improve air circulation; use neem oil or Trichoderma-based bio-agents as preventive care; "
            "consult a local Agriculture Officer before applying any fungicide."
        )
    },
    {
        "id": "potato_late_blight",
        "crop": "potato",
        "disease": "Late Blight",
        "text": (
            "Crop: Potato. Disease: Late Blight (Phytophthora infestans). "
            "Symptoms: Water-soaked dark green to brown patches on leaf tips and edges, with white fuzzy growth underneath in humid weather. "
            "Verified Precautions: Use certified disease-free seed tubers; ensure good field drainage; "
            "avoid evening watering during cool, cloudy, or humid weather. "
            "Safe Cultural & Organic Actions: Immediately remove and bury infected foliage away from the field; "
            "earth up soil around tubers to protect them from spores; monitor neighboring plants daily; "
            "contact a local KVK or Agriculture Officer immediately as late blight spreads rapidly."
        )
    },
    {
        "id": "chilli_leaf_curl",
        "crop": "chilli",
        "disease": "Leaf Curl Virus",
        "text": (
            "Crop: Chilli. Disease: Leaf Curl Virus (transmitted by whiteflies and thrips). "
            "Symptoms: Upward or downward curling, crinkling, and stunting of young leaves with reduced flowering. "
            "Verified Precautions: Control insect vectors (whiteflies and thrips) early; remove weeds around field borders "
            "that harbor pests; avoid planting near older infected chilli or tomato plots. "
            "Safe Cultural & Organic Actions: Install yellow and blue sticky traps in the field to monitor and trap pests; "
            "uproot and destroy severely infected plants to stop virus spread; spray neem-based botanical extracts for vector management; "
            "consult a local Agriculture Officer for region-specific integrated pest management."
        )
    }
]


def seed_knowledge_base():
    """Loads verified guidelines into ChromaDB if not already present."""
    if collection.count() == 0:
        collection.add(
            ids=[item["id"] for item in VERIFIED_GUIDELINES],
            documents=[item["text"] for item in VERIFIED_GUIDELINES],
            metadatas=[{"crop": item["crop"], "disease": item["disease"]} for item in VERIFIED_GUIDELINES]
        )


seed_knowledge_base()


def retrieve_guideline(crop: str, disease: str) -> str:
    """Retrieves the most relevant verified agricultural guideline from ChromaDB."""
    query = f"Crop: {crop}. Disease: {disease}. Verified precautions and safe actions."
    results = collection.query(
        query_texts=[query],
        n_results=1
    )
    documents = results.get("documents", [[]])[0]
    return documents[0] if documents else "No verified guideline found. Advise consulting a local agricultural officer."