import pydantic

# Data models for RAG operations
class RAGChunkAndSrc(pydantic.BaseModel):
    chunk: list[str]
    source_id: str = None

# Results for RAG operations
class RAGUpsertResult(pydantic.BaseModel):
    ingested: int

# Results for RAG search and query operations
class RAGSearchResult(pydantic.BaseModel):
    contexts: list[str]
    sources: list[str]

# Results for RAG query operations
class RAGQueryResult(pydantic.BaseModel):
    answer: str
    sources: list[str]
    num_contexts: int