"""Business logic for ingesting PDFs into the vector database (naive RAG).

Step 1: Load the PDF files and read the content
Step 2: Break the content into chunks (by following the chunking strategy)
Step 3: Set up the embedding model (sentence transformers - needs NO api key)
Step 4: The embedding model turns each chunk into a vector embedding
Step 5: Set up ChromaDB and connect to it
Step 6: Create a collection in ChromaDB and save the chunks + embeddings
"""

from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]  # project root (rag_fastapi/)
PDF_FOLDER = ROOT / "data" / "pdf"

# Chunking Strategy
CHUNK_SIZE = 1000  # characters
CHUNK_OVERLAP = 200  # characters


# Step 1: Load the PDF files
def load_pdfs(folder: Path) -> list[dict]:
    pages = []
    for pdf in folder.glob("*.pdf"):
        for page_num, page in enumerate(PdfReader(pdf).pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                pages.append({"text": text, "source": pdf.name, "page": page_num})
    return pages


# Step 2: Break the content into chunks (by following the chunking strategy)
def chunk_pages(pages: list[dict]) -> list[dict]:
    chunks = []
    for p in pages:
        chunk_num = 1
        for i in range(0, len(p["text"]), CHUNK_SIZE - CHUNK_OVERLAP):
            chunk = p["text"][i : i + CHUNK_SIZE].strip()
            if chunk:
                chunks.append(
                    {
                        "id": f"{p['source']}_page{p['page']}_chunk{chunk_num}",  # file1.pdf_page1_chunk1
                        "text": chunk,
                        "metadata": {"source": p["source"], "page": p["page"]},
                    }
                )
                chunk_num += 1
    return chunks


# Step 3 & 4: Set up the embedding model (sentence transformers is our pick)
embedding_fn = SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")

# Step 5: Set up ChromaDB and connect to it (saved on disk)
vector_db_client = chromadb.PersistentClient(path=str(ROOT / "chroma_db_st"))

# Step 6: Create the collection in ChromaDB
collection = vector_db_client.get_or_create_collection(
    name="knowledge_base", embedding_function=embedding_fn
)


def ingest_pdfs() -> dict:
    """Run the full ingestion and return a summary."""
    pages = load_pdfs(PDF_FOLDER)
    chunks = chunk_pages(pages)

    # ChromaDB does not accept an empty list, so only save if we have chunks
    if chunks:
        collection.upsert(
            ids=[c["id"] for c in chunks],
            documents=[c["text"] for c in chunks],  # original text
            metadatas=[c["metadata"] for c in chunks],
        )

    return {
        "pages_loaded": len(pages),
        "chunks_created": len(chunks),
        "total_chunks_in_db": collection.count(),
    }
