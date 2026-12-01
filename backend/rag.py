import os
import re
import math
import hashlib

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Render-compatible storage: uses CHROMA_DB_PATH env var on Render (e.g., /tmp/chroma_db)
# and defaults to backend/chroma_db for local development.
CHROMA_PATH = os.getenv("CHROMA_DB_PATH", os.path.join(BASE_DIR, "chroma_db"))


class SimpleTextEmbedding:
    """
    Lightweight pure-Python embedding helper (256-dim normalized vector).
    Works without heavy native DLLs and keeps RAM usage minimal on Render.
    """
    def __init__(self, dim: int = 256):
        self.dim = dim

    def embed_text(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        ngrams = tokens + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
        for gram in ngrams:
            idx = int(hashlib.md5(gram.encode("utf-8")).hexdigest(), 16) % self.dim
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [self.embed_text(doc) for doc in input]


class LocalFallbackCollection:
    """
    Pure-Python vector store fallback if Windows Application Control blocks
    compiled DLLs inside chromadb/numpy on a local machine.
    """
    def __init__(self, embedder: SimpleTextEmbedding):
        self.embedder = embedder
        self.records: dict[str, dict] = {}

    def upsert(self, ids: list[str], documents: list[str], metadatas: list[dict]):
        for doc_id, doc, meta in zip(ids, documents, metadatas):
            self.records[doc_id] = {
                "document": doc,
                "metadata": meta,
                "embedding": self.embedder.embed_text(doc),
            }

    def count(self) -> int:
        return len(self.records)

    def query(self, query_texts: list[str], n_results: int = 2, where: dict | None = None) -> dict:
        q_vec = self.embedder.embed_text(query_texts[0])
        scored = []
        for rec in self.records.values():
            if where and not all(rec["metadata"].get(k) == v for k, v in where.items()):
                continue
            score = sum(a * b for a, b in zip(q_vec, rec["embedding"]))
            scored.append((score, rec))
        scored.sort(key=lambda item: item[0], reverse=True)
        top = [item[1] for item in scored[:n_results]]
        return {
            "documents": [[item["document"] for item in top]],
            "metadatas": [[item["metadata"] for item in top]],
        }


_embedder = SimpleTextEmbedding()

try:
    import chromadb
    _client = chromadb.PersistentClient(path=CHROMA_PATH)
    collection = _client.get_or_create_collection(
        name="plantora_verified_guidelines",
        embedding_function=_embedder,
    )
    BACKEND_ENGINE = "ChromaDB"
except Exception:
    # Graceful fallback when Windows blocks numpy/chromadb DLLs locally
    collection = LocalFallbackCollection(_embedder)
    BACKEND_ENGINE = "PurePythonFallback"


# Verified agricultural guidelines grounded in ICAR & Indian State Agricultural University advisories.
VERIFIED_DOCUMENTS = [
    # --- RICE ---
    {
        "id": "rice_leaf_blast",
        "crop": "rice",
        "condition": "Leaf Blast",
        "source": "ICAR-National Rice Research Institute (NRRI), Cuttack – Rice Production & IPM Advisory",
        "text": (
            "Crop: Rice. Condition: Leaf Blast. "
            "Symptoms: Spindle-shaped or diamond-shaped spots on leaves with grey or whitish centres and dark brown margins. "
            "Precautions: Avoid excess nitrogenous (urea) fertilizer application, keep bunds free of collateral weed hosts, "
            "and maintain proper plant spacing for air circulation. "
            "Recommended Management: Follow balanced fertilization based on Soil Health Card recommendations, "
            "remove and destroy severely infected plant debris, and consult the local Agriculture Officer or KVK before any treatment."
        ),
    },
    {
        "id": "rice_brown_spot",
        "crop": "rice",
        "condition": "Brown Spot",
        "source": "ICAR-National Rice Research Institute (NRRI), Cuttack & TNAU Agritech Portal",
        "text": (
            "Crop: Rice. Condition: Brown Spot. "
            "Symptoms: Small circular to oval dark brown spots scattered across the leaf blade, often surrounded by a yellow halo. "
            "Precautions: Avoid water stress and nutrient deficiency (especially potassium and zinc), and use certified disease-free seeds. "
            "Recommended Management: Improve soil fertility with organic manure and balanced nutrients as per Soil Health Card, "
            "remove infected crop residues after harvest, and consult a local agricultural extension officer."
        ),
    },
    {
        "id": "rice_bacterial_leaf_blight",
        "crop": "rice",
        "condition": "Bacterial Leaf Blight",
        "source": "ICAR-NRRI, Cuttack & ANGRAU (Acharya N. G. Ranga Agricultural University) Crop Advisory",
        "text": (
            "Crop: Rice. Condition: Bacterial Leaf Blight. "
            "Symptoms: Water-soaked yellowish stripes starting from leaf tips or margins that gradually turn straw-yellow and dry out. "
            "Precautions: Drain excess standing water from the field, avoid top-dressing nitrogen during disease appearance, "
            "and prevent movement of irrigation water from infected to healthy plots. "
            "Recommended Management: Keep field bunds clean, use tolerant varieties in future seasons, and seek guidance from a local KVK."
        ),
    },
    {
        "id": "rice_healthy",
        "crop": "rice",
        "condition": "Healthy",
        "source": "ICAR-National Rice Research Institute (NRRI), Cuttack",
        "text": (
            "Crop: Rice. Condition: Healthy Leaf. "
            "Symptoms: Uniform green leaf blade without spots, lesions, yellowing stripes, or wilting. "
            "Precautions: Continue regular field scouting, maintain proper water levels, and avoid over-application of nitrogen. "
            "Recommended Management: Follow Soil Health Card nutrient schedules and keep bunds weed-free to prevent pest buildup."
        ),
    },

    # --- TOMATO ---
    {
        "id": "tomato_early_blight",
        "crop": "tomato",
        "condition": "Early Blight",
        "source": "ICAR-Indian Institute of Horticultural Research (IIHR), Bengaluru",
        "text": (
            "Crop: Tomato. Condition: Early Blight. "
            "Symptoms: Dark brown to black circular spots with concentric rings (target-board pattern) appearing first on older lower leaves, often with yellowing around spots. "
            "Precautions: Avoid overhead watering to keep foliage dry, practice crop rotation with non-solanaceous crops, and stake plants for airflow. "
            "Recommended Management: Prune and safely destroy infected lower leaves, use mulch to prevent soil splash, and consult a local horticulture officer."
        ),
    },
    {
        "id": "tomato_late_blight",
        "crop": "tomato",
        "condition": "Late Blight",
        "source": "ICAR-IIHR, Bengaluru & TNAU Agritech Portal",
        "text": (
            "Crop: Tomato. Condition: Late Blight. "
            "Symptoms: Irregular pale green to dark brown water-soaked patches on leaves that rapidly enlarge in cool, humid weather, sometimes with white fuzzy growth underneath. "
            "Precautions: Ensure good field drainage, avoid dense planting, and inspect plants closely after rain or heavy dew. "
            "Recommended Management: Remove and destroy severely affected plants away from the field to slow spread, and contact a local agriculture officer immediately."
        ),
    },
    {
        "id": "tomato_leaf_curl",
        "crop": "tomato",
        "condition": "Leaf Curl Virus",
        "source": "ICAR-IIHR, Bengaluru – Integrated Pest Management Advisory",
        "text": (
            "Crop: Tomato. Condition: Tomato Leaf Curl Virus. "
            "Symptoms: Upward curling and puckering of leaves, yellowing of leaf margins, and stunted plant growth; spread by whiteflies. "
            "Precautions: Raise seedlings under insect-proof nylon nets and remove weed hosts around field borders. "
            "Recommended Management: Uproot and destroy infected plants early, install yellow sticky traps to monitor whiteflies, and consult a local KVK."
        ),
    },
    {
        "id": "tomato_healthy",
        "crop": "tomato",
        "condition": "Healthy",
        "source": "ICAR-Indian Institute of Horticultural Research (IIHR), Bengaluru",
        "text": (
            "Crop: Tomato. Condition: Healthy Leaf. "
            "Symptoms: Vibrant green leaflets with no concentric spots, curling, or water-soaked lesions. "
            "Precautions: Water at the base of plants, maintain staking and spacing, and inspect undersides of leaves weekly for whiteflies or aphids. "
            "Recommended Management: Continue balanced nutrition and mulching to keep plants vigorous."
        ),
    },

    # --- POTATO ---
    {
        "id": "potato_late_blight",
        "crop": "potato",
        "condition": "Late Blight",
        "source": "ICAR-Central Potato Research Institute (CPRI), Shimla",
        "text": (
            "Crop: Potato. Condition: Late Blight. "
            "Symptoms: Water-soaked dark brown to black lesions on leaf tips and margins, often with whitish fungal growth on the underside during humid weather. "
            "Precautions: Use certified disease-free seed tubers, ensure proper earthing-up to protect tubers, and avoid excess irrigation during cloudy, humid days. "
            "Recommended Management: Destroy volunteer potato plants and infected haulms, monitor weather advisories, and consult a local agriculture officer."
        ),
    },
    {
        "id": "potato_early_blight",
        "crop": "potato",
        "condition": "Early Blight",
        "source": "ICAR-Central Potato Research Institute (CPRI), Shimla",
        "text": (
            "Crop: Potato. Condition: Early Blight. "
            "Symptoms: Small dark brown spots with concentric rings on older lower leaves that may cause premature leaf drop. "
            "Precautions: Maintain adequate plant nutrition and irrigation to avoid crop stress, and rotate potato with cereal or legume crops. "
            "Recommended Management: Remove infected crop debris after harvest and consult a local agricultural expert for stage-appropriate management."
        ),
    },
    {
        "id": "potato_healthy",
        "crop": "potato",
        "condition": "Healthy",
        "source": "ICAR-Central Potato Research Institute (CPRI), Shimla",
        "text": (
            "Crop: Potato. Condition: Healthy Leaf. "
            "Symptoms: Firm, uniform green foliage free from dark lesions, yellowing rings, or wilting. "
            "Precautions: Maintain proper ridge earthing-up, avoid waterlogging, and scout regularly during cool, humid spells. "
            "Recommended Management: Follow recommended balanced fertilization and clean field sanitation."
        ),
    },

    # --- CHILLI ---
    {
        "id": "chilli_leaf_curl",
        "crop": "chilli",
        "condition": "Leaf Curl Virus",
        "source": "ICAR-IIHR, Bengaluru & ANGRAU Chilli IPM Advisory",
        "text": (
            "Crop: Chilli. Condition: Leaf Curl Virus. "
            "Symptoms: Upward or downward curling of leaves, crinkling, puckering, reduced leaf size, and stunted growth; transmitted by thrips, mites, and whiteflies. "
            "Precautions: Use healthy nursery seedlings raised under insect-proof nets and keep field borders free of weeds. "
            "Recommended Management: Uproot and destroy severely affected plants, install yellow and blue sticky traps for vector monitoring, "
            "and consult a local agriculture officer for safe vector management."
        ),
    },
    {
        "id": "chilli_anthracnose",
        "crop": "chilli",
        "condition": "Anthracnose / Leaf Spot",
        "source": "ICAR-IIHR, Bengaluru & TNAU Agritech Portal",
        "text": (
            "Crop: Chilli. Condition: Anthracnose / Cercospora Leaf Spot. "
            "Symptoms: Circular to irregular brown or greyish spots with dark margins on leaves, sometimes leading to leaf drop or die-back of twigs. "
            "Precautions: Use disease-free seeds, ensure proper drainage, and avoid overhead irrigation that splashes spores. "
            "Recommended Management: Remove and destroy infected plant parts, practice crop rotation, and consult a local KVK or horticulture officer."
        ),
    },
    {
        "id": "chilli_healthy",
        "crop": "chilli",
        "condition": "Healthy",
        "source": "ICAR-IIHR, Bengaluru & ANGRAU",
        "text": (
            "Crop: Chilli. Condition: Healthy Leaf. "
            "Symptoms: Smooth, green leaves with no curling, puckering, or necrotic spots. "
            "Precautions: Monitor regularly for sucking pests (thrips, mites, whiteflies) using sticky traps and avoid waterlogging. "
            "Recommended Management: Maintain balanced soil nutrition and clean field borders."
        ),
    },
]


def seed_knowledge_base() -> int:
    """
    Idempotently seeds the vector store with verified agricultural documents.
    Uses upsert() with fixed IDs so restarts never create duplicate entries.
    """
    collection.upsert(
        ids=[doc["id"] for doc in VERIFIED_DOCUMENTS],
        documents=[doc["text"] for doc in VERIFIED_DOCUMENTS],
        metadatas=[
            {
                "crop": doc["crop"],
                "condition": doc["condition"],
                "source": doc["source"],
            }
            for doc in VERIFIED_DOCUMENTS
        ],
    )
    return collection.count()


# Auto-seed on startup
seed_knowledge_base()


def retrieve_guideline(crop: str, condition_query: str, n_results: int = 2) -> dict:
    """
    Retrieves verified agricultural guidelines filtered by crop.
    Returns a dict with combined 'context' text and deduplicated 'sources' list.
    """
    crop_key = crop.lower().strip()
    query_text = f"{crop_key} {condition_query}"

    try:
        results = collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where={"crop": crop_key},
        )
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]

        if not documents:
            return {
                "context": "No verified agricultural document found for this specific condition.",
                "sources": [],
            }

        combined_context = "\n\n".join(documents)
        sources = list(dict.fromkeys(m.get("source", "Verified Agricultural Advisory") for m in metadatas))
        return {"context": combined_context, "sources": sources}
    except Exception:
        return {
            "context": "Unable to retrieve verified guidelines at this moment.",
            "sources": [],
        }


if __name__ == "__main__":
    count_first = seed_knowledge_base()
    count_second = seed_knowledge_base()
    print(f"Engine: {BACKEND_ENGINE}")
    print(f"Document count after 1st seed: {count_first}")
    print(f"Document count after 2nd seed (idempotency check): {count_second}")
    assert count_first == count_second == len(VERIFIED_DOCUMENTS)