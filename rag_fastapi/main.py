from fastapi import FastAPI

from routes import agent_routes, ingestion_routes

app = FastAPI(title="RAG FastAPI")

# Every route in these files gets the "/api/v1" prefix
app.include_router(ingestion_routes.router, prefix="/api/v1", tags=["Ingestion"])
app.include_router(agent_routes.router, prefix="/api/v1", tags=["Agent"])


@app.get("/")
def home():
    return {"message": "RAG FastAPI is running"}
