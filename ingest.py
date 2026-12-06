import json
import os
import sys
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
load_dotenv()

from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma


DATA_PATH = Path("data/fabric_products.json")
DB_DIR = "./db"
COLLECTION_NAME = "darzi_fabric_knowledge"


def load_garments(path: Path) -> list:
    if not path.exists():
        raise FileNotFoundError(f"Data file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list) or len(data) == 0:
        raise ValueError("fabric_products.json must be a non-empty JSON array.")
    return data


def build_page_content(garment: dict) -> str:
    return (
        f"Garment Name: {garment.get('garment_name', '')}\n"
        f"Fabric Type: {garment.get('fabric_type', '')}\n"
        f"Stretch Percentage: {garment.get('stretch_percentage', 0)}%\n"
        f"Fabric Physics: {garment.get('fabric_physics', '')}\n"
        f"Sizing Logic: {garment.get('sizing_logic', '')}"
    )


def build_metadata(garment: dict) -> dict:
    size_chart = garment.get("size_chart", {})
    return {
        "id": garment.get("id", ""),
        "garment_name": garment.get("garment_name", ""),
        "stretch_percentage": int(garment.get("stretch_percentage", 0)),
        "care_instructions": garment.get("care_instructions", ""),
        "size_chart_S_chest":   int(size_chart.get("S", {}).get("chest_inches",  0)),
        "size_chart_S_waist":   int(size_chart.get("S", {}).get("waist_inches",  0)),
        "size_chart_S_length":  int(size_chart.get("S", {}).get("length_inches", 0)),
        "size_chart_M_chest":   int(size_chart.get("M", {}).get("chest_inches",  0)),
        "size_chart_M_waist":   int(size_chart.get("M", {}).get("waist_inches",  0)),
        "size_chart_M_length":  int(size_chart.get("M", {}).get("length_inches", 0)),
        "size_chart_L_chest":   int(size_chart.get("L", {}).get("chest_inches",  0)),
        "size_chart_L_waist":   int(size_chart.get("L", {}).get("waist_inches",  0)),
        "size_chart_L_length":  int(size_chart.get("L", {}).get("length_inches", 0)),
        "size_chart_XL_chest":  int(size_chart.get("XL", {}).get("chest_inches",  0)),
        "size_chart_XL_waist":  int(size_chart.get("XL", {}).get("waist_inches",  0)),
        "size_chart_XL_length": int(size_chart.get("XL", {}).get("length_inches", 0)),
    }


def convert_to_documents(garments: list) -> list:
    docs = []
    for garment in garments:
        doc = Document(
            page_content=build_page_content(garment),
            metadata=build_metadata(garment),
        )
        docs.append(doc)
    return docs


def init_embeddings() -> HuggingFaceEmbeddings:
    print("       Downloading/loading model (first run may take ~1 min)...")
    return HuggingFaceEmbeddings(
        model_name="all-MiniLM-L6-v2",
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )


def ingest_to_chroma(docs: list, embeddings: HuggingFaceEmbeddings) -> int:
    vectorstore = Chroma.from_documents(
        documents=docs,
        embedding=embeddings,
        collection_name=COLLECTION_NAME,
        persist_directory=DB_DIR,
    )
    return vectorstore._collection.count()


def main():
    print("=" * 55)
    print("  Darzi-AI — Fabric Knowledge Base Ingestion")
    print("=" * 55)

    print(f"\n[1/4] Loading garment data from '{DATA_PATH}'...")
    try:
        garments = load_garments(DATA_PATH)
    except (FileNotFoundError, ValueError) as e:
        print(f"  ERROR: {e}")
        sys.exit(1)
    print(f"       Loaded {len(garments)} garment records.")

    print("\n[2/4] Converting garments to LangChain Documents...")
    try:
        docs = convert_to_documents(garments)
    except Exception as e:
        print(f"  ERROR during document conversion: {e}")
        sys.exit(1)
    print(f"       Built {len(docs)} documents.")

    print("\n[3/4] Initialising HuggingFace Embedding Model (local, no API key needed)...")
    try:
        embeddings = init_embeddings()
    except Exception as e:
        print(f"  ERROR initialising embeddings: {e}")
        sys.exit(1)
    print("       Embedding model ready: all-MiniLM-L6-v2")

    print(f"\n[4/4] Ingesting documents into ChromaDB at '{DB_DIR}'...")
    try:
        count = ingest_to_chroma(docs, embeddings)
    except Exception as e:
        print(f"  ERROR during ChromaDB ingestion: {e}")
        sys.exit(1)

    print("\n" + "=" * 55)
    print(f"  SUCCESS: {count} garment embeddings stored in ChromaDB.")
    print(f"  Collection : {COLLECTION_NAME}")
    print(f"  Persisted  : {DB_DIR}/")
    print("=" * 55)


if __name__ == "__main__":
    main()