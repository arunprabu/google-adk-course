from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.ingestion_service import ingest_pdfs

router = APIRouter()


# What we send back to the client
class IngestionResponse(BaseModel):
    pages_loaded: int
    chunks_created: int
    total_chunks_in_db: int


@router.post("/ingestion", response_model=IngestionResponse)
def ingest():
    result = ingest_pdfs()

    if result["pages_loaded"] == 0:
        raise HTTPException(status_code=404, detail="No PDF files found in the data/pdf folder")

    return IngestionResponse(**result)
