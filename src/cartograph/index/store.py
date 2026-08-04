# src/cartograph/index/store.py
# Embeds each code chunk with Voyage's code-specialized embeddings and
# stores it in Chroma, persisted so embedding happens once and gets reused.

from __future__ import annotations

import chromadb
import voyageai

from src.cartograph.config import settings
from src.cartograph.models import Chunk


class VoyageCodeEmbedder:
    # Voyage rejects any single request over 120k tokens / 1000 documents,
    # so batching lives here and every caller gets it for free.
    max_batch_tokens = 100_000
    max_batch_docs = 1000

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.model = model or settings.embed_model
        self._client = voyageai.Client(api_key=api_key or settings.voyage_api_key)

    def embed(self, texts: list[str], input_type: str = "document") -> list[list[float]]:
        embeddings: list[list[float]] = []
        for batch in self._batches(texts):
            embeddings.extend(
                self._client.embed(batch, model=self.model, input_type=input_type).embeddings
            )
        return embeddings

    def _batches(self, texts: list[str]):
        batch: list[str] = []
        batch_tokens = 0
        for text in texts:
            tokens = self._token_count(text)
            over_tokens = batch_tokens + tokens > self.max_batch_tokens
            over_docs = len(batch) >= self.max_batch_docs
            if batch and (over_tokens or over_docs):
                yield batch
                batch, batch_tokens = [], 0
            batch.append(text)
            batch_tokens += tokens
        if batch:
            yield batch

    def _token_count(self, text: str) -> int:
        try:
            return self._client.count_tokens([text], model=self.model)
        except Exception:
            # Without the tokenizer, assume the worst realistic density
            # (~3 chars/token) so the estimate over- rather than under-counts.
            return len(text) // 3 + 1


class CodeVectorStore:
    def __init__(self, embedder: VoyageCodeEmbedder, path: str | None = None,
                 collection: str | None = None):
        self.embedder = embedder
        client = chromadb.PersistentClient(path=path or settings.chroma_path)
        self._col = client.get_or_create_collection(collection or settings.collection)

    def add(self, chunks: list[Chunk]) -> None:
        # Chroma metadata can't store None, so it's coerced to "" below.
        if not chunks:
            return
        self._col.add(
            ids=[c.id for c in chunks],
            embeddings=self.embedder.embed([c.code for c in chunks]),
            documents=[c.code for c in chunks],
            metadatas=[{
                "file_path": c.file_path,
                "start_line": c.start_line,
                "end_line": c.end_line,
                "kind": c.kind.value,
                "symbol_name": c.symbol_name or "",
                "parent": c.parent or "",
                "language": c.language or "",
                "content_hash": c.content_hash
            } for c in chunks],
        )

    def delete(self, chunk_ids: list[str]) -> None:
        self._col.delete(ids=chunk_ids)

    def search(self, query: str, k: int | None = None,
               where: dict | None = None) -> list[dict]:
        qv = self.embedder.embed([query], input_type="query")[0]
        n_results = settings.top_k if k is None else k
        results = self._col.query(query_embeddings=[qv], n_results=n_results, where=where)
        return [
            {"id": id_, "code": doc, "metadata": meta, "distance": dist}
            for id_, doc, meta, dist in zip(
                results["ids"][0], results["documents"][0],
                results["metadatas"][0], results["distances"][0],
            )
        ]
