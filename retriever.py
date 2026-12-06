import os
import sys
from typing import Optional

from dotenv import load_dotenv
load_dotenv()

from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma


DB_DIR = "./db"
COLLECTION_NAME = "darzi_fabric_knowledge"

_vectorstore: Optional[Chroma] = None


def _get_vectorstore() -> Chroma:
    """Lazy-initialise and cache the ChromaDB vectorstore."""
    global _vectorstore
    if _vectorstore is None:
        embeddings = HuggingFaceEmbeddings(
            model_name="all-MiniLM-L6-v2",
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
        _vectorstore = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=embeddings,
            persist_directory=DB_DIR,
        )
    return _vectorstore


def _format_size_chart(metadata: dict) -> str:
    """Reconstruct a readable size chart from flat metadata keys."""
    sizes = ["S", "M", "L", "XL"]
    lines = [f"  {'Size':<6} {'Chest':>8} {'Waist':>8} {'Length':>8}"]
    lines.append(f"  {'-'*6} {'-'*8} {'-'*8} {'-'*8}")
    for size in sizes:
        chest  = metadata.get(f"size_chart_{size}_chest",  "—")
        waist  = metadata.get(f"size_chart_{size}_waist",  "—")
        length = metadata.get(f"size_chart_{size}_length", "—")
        lines.append(
            f"  {size:<6} {str(chest)+' in':>8} {str(waist)+' in':>8} {str(length)+' in':>8}"
        )
    return "\n".join(lines)


def _distance_to_confidence(distance: float) -> float:
    """
    Convert ChromaDB L2 distance to a 0-100 confidence percentage.
    Lower distance = more similar. Uses exponential decay.
    """
    import math
    return round(100 * math.exp(-distance * 0.5), 1)


def lookup_fabric_tool(query: str) -> str:
    """
    Accepts a garment query string, runs a similarity search against the
    ChromaDB fabric knowledge base, and returns a formatted string with
    fabric properties, size chart, and tailoring logic for the top match.

    Args:
        query: Natural language garment query, e.g. "Jamdani Kurti sizing"

    Returns:
        A formatted string with all relevant fabric and sizing information.
    """
    if not query or not query.strip():
        return "ERROR: Query string cannot be empty."

    try:
        store = _get_vectorstore()
    except Exception as e:
        return f"ERROR initialising vector store: {e}"

    try:
        results = store.similarity_search_with_score(query.strip(), k=1)
    except Exception as e:
        return f"ERROR: ChromaDB similarity search failed — {e}"

    if not results:
        return "No matching garment found in the knowledge base."

    doc, distance = results[0]
    meta = doc.metadata
    content = doc.page_content

    # Parse fields back out of page_content
    parsed = {}
    for line in content.splitlines():
        if ":" in line:
            key, _, value = line.partition(":")
            parsed[key.strip()] = value.strip()

    garment_name      = meta.get("garment_name", parsed.get("Garment Name", "Unknown"))
    fabric_type       = parsed.get("Fabric Type", "—")
    stretch_pct       = meta.get("stretch_percentage", parsed.get("Stretch Percentage", "—"))
    fabric_physics    = parsed.get("Fabric Physics", "—")
    sizing_logic      = parsed.get("Sizing Logic", "—")
    care_instructions = meta.get("care_instructions", "—")
    confidence        = _distance_to_confidence(distance)

    size_chart_str = _format_size_chart(meta)

    result = (
        f"╔══════════════════════════════════════════════════════╗\n"
        f"  FABRIC LOOKUP RESULT — {garment_name}\n"
        f"  Match confidence: {confidence}%\n"
        f"╚══════════════════════════════════════════════════════╝\n"
        f"\n"
        f"FABRIC PROPERTIES\n"
        f"─────────────────\n"
        f"  Fabric Type   : {fabric_type}\n"
        f"  Stretch       : {stretch_pct}%\n"
        f"  Fabric Physics: {fabric_physics}\n"
        f"\n"
        f"SIZE CHART (in inches)\n"
        f"──────────────────────\n"
        f"{size_chart_str}\n"
        f"\n"
        f"TAILORING & SIZING LOGIC\n"
        f"─────────────────────────\n"
        f"  {sizing_logic}\n"
        f"\n"
        f"CARE INSTRUCTIONS\n"
        f"─────────────────\n"
        f"  {care_instructions}"
    )

    return result


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]).strip() if len(sys.argv) > 1 else ""

    if not query:
        print("Usage  : python retriever.py <garment query>")
        print("Example: python retriever.py Jamdani Kurti")
        sys.exit(1)

    print(f'\nSearching knowledge base for: "{query}"\n')
    output = lookup_fabric_tool(query)
    print(output)