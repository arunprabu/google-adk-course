1. Prompt Engineering (till 2024)
2. Context Engineering (till 2025-early 2026)
3. Harness Engineering (later 2025-till today)
4. Loop Engineering (mid 2026-till today)

# Ingestion

    0. Why chunking? embedding models are having minimal context window
    1. Chunking Strategy
    1.1. How many tokens or words per chunk? 200 words per chunk
    1.2. How much is the chunk overlap? 40 words (should be in the range of 10 to 20 %)

    2. Send the chunks to the embedding model, one by one.
    3. Get the vector embeddings and store in vector db

====

# RAG System

    1. Naive RAG (vector search)
    2. Hybrid RAG (keyword search with BM25 / FTS + vector search) - coming in retrievals
    3. Multimodal RAG (files with OCR, images, tables, graphs, charts, multiple columns) - coming in ingestion side - use docling
    4. Multimodal RAG + Hybrid RAG + Reranking RAG (different versions of complex documents) - both sides


    5. Graph RAG (needs graph db)

=====

1.  # Simplex

        Transmitter => Receiver
        Ex: Radio, AM, FM

2.  Half-Duplex
    Transeiver => Transeiver
    Transeiver <= Transeiver

    Ex: Walkie-talkie, Pager, SMS, Http

3.  Full-Duplex
    Transeiver <=> Transeiver
    Ex: Video Chat, Audio chat, Phone call

    Http + SSE (or) Http + Websocket
