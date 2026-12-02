"""Hybrid Retriever lưu trữ bền vững trên đĩa (ChromaDB + BM25 + RRF).

Tách riêng 2 bước theo chuẩn production:
- ingest_chunks(): chạy 1 lần khi nạp tài liệu, lưu vector vào storage/rag_index/chroma
  và metadata/text vào storage/rag_index/chunks.json (hỗ trợ chạy lại không bị trùng).
- HybridRetriever.search(): load từ đĩa và tìm theo (Vector + BM25) + lọc ticker.
"""
import json
import shutil
import time
from pathlib import Path
from dotenv import load_dotenv
from pyvi import ViTokenizer
from rank_bm25 import BM25Okapi
from langchain_core.documents import Document
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(dotenv_path=BASE_DIR / ".env")

DEFAULT_INDEX_DIR = BASE_DIR / "storage" / "rag_index"
COLLECTION_NAME = "finance_bctc"
EMBEDDING_MODEL = "models/gemini-embedding-001"
EMBED_BATCH_SIZE = 50


def tokenize_vi(text: str) -> list[str]:
    """Chuẩn hóa chữ thường và tách từ ghép tiếng Việt cho BM25."""
    return ViTokenizer.tokenize(text.lower()).split()


def rrf_merge(vec_ids: list[int], bm25_ids: list[int], k: int = 4, c: int = 60) -> list[int]:
    """Hợp nhất 2 danh sách xếp hạng bằng Reciprocal Rank Fusion: score += 1 / (c + rank)."""
    scores: dict[int, float] = {}
    for rank, cid in enumerate(vec_ids):
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (c + rank)
    for rank, cid in enumerate(bm25_ids):
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (c + rank)
    return sorted(scores, key=scores.get, reverse=True)[:k]


def _get_embeddings() -> GoogleGenerativeAIEmbeddings:
    return GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)


def ingest_chunks(
    chunks: list[dict],
    index_dir: Path = DEFAULT_INDEX_DIR,
    reset: bool = False,
) -> int:
    """Nạp chunks vào ChromaDB bền vững và lưu chunks.json cho BM25.

    Nếu reset=False và đã có dữ liệu cũ, sẽ giữ chunks của ticker khác và
    thay thế chunks của cùng (ticker, period) để tránh trùng lặp.
    """
    index_dir = Path(index_dir)
    chroma_dir = index_dir / "chroma"
    chunks_file = index_dir / "chunks.json"

    if reset and index_dir.exists():
        shutil.rmtree(index_dir)
    index_dir.mkdir(parents=True, exist_ok=True)

    existing: list[dict] = []
    if chunks_file.exists() and not reset:
        existing = json.loads(chunks_file.read_text(encoding="utf-8"))

    # Lọc bỏ bản cũ của cùng cặp (ticker, period) trước khi ghép bản mới
    incoming_keys = {(c["metadata"].get("ticker", ""), c["metadata"].get("period", "")) for c in chunks}
    kept = [
        c for c in existing
        if (c["metadata"].get("ticker", ""), c["metadata"].get("period", "")) not in incoming_keys
    ]
    all_chunks = kept + chunks

    # Gán cid liên tục 0..N-1 khớp chính xác giữa chunks.json và Chroma metadata
    for idx, ch in enumerate(all_chunks):
        ch["metadata"] = {**ch["metadata"], "cid": idx}

    chunks_file.write_text(json.dumps(all_chunks, ensure_ascii=False, indent=2), encoding="utf-8")

    # Dựng lại Chroma theo all_chunks để đảm bảo cid luôn đồng bộ 1-1 với chunks.json
    if chroma_dir.exists():
        shutil.rmtree(chroma_dir)

    docs = [Document(page_content=c["text"], metadata=c["metadata"]) for c in all_chunks]
    store = Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=_get_embeddings(),
        persist_directory=str(chroma_dir),
    )
    # Nạp theo từng lô nhỏ + retry khi chạm giới hạn 100 req/phút của Gemini Free Tier
    total_batches = (len(docs) + EMBED_BATCH_SIZE - 1) // EMBED_BATCH_SIZE
    for b_idx, start in enumerate(range(0, len(docs), EMBED_BATCH_SIZE), 1):
        batch = docs[start : start + EMBED_BATCH_SIZE]
        for attempt in range(1, 5):
            try:
                store.add_documents(batch)
                print(f"  Embed batch {b_idx}/{total_batches} ({len(batch)} chunks) OK", flush=True)
                break
            except Exception as exc:
                if "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc):
                    wait_s = 35 if attempt == 1 else 65
                    print(f"  Batch {b_idx} chạm limit 429, đợi {wait_s}s rồi thử lại...", flush=True)
                    time.sleep(wait_s)
                else:
                    raise
        else:
            raise RuntimeError(f"Batch {b_idx} thất bại sau 4 lần thử vì 429.")
    return len(all_chunks)


class HybridRetriever:
    """Tìm kiếm kết hợp Vector (Chroma) + Keyword (BM25 pyvi) đọc từ index trên đĩa."""

    def __init__(self, index_dir: Path = DEFAULT_INDEX_DIR):
        self.index_dir = Path(index_dir)
        chunks_file = self.index_dir / "chunks.json"
        if not chunks_file.exists():
            raise FileNotFoundError(f"Chưa có index tại {chunks_file}. Hãy chạy ingest_chunks trước.")

        self.chunks: list[dict] = json.loads(chunks_file.read_text(encoding="utf-8"))
        self.store = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=_get_embeddings(),
            persist_directory=str(self.index_dir / "chroma"),
        )
        self.bm25 = BM25Okapi([tokenize_vi(c["text"]) for c in self.chunks])

    def search(
        self,
        question: str,
        k: int = 4,
        ticker: str | None = None,
        pool_k: int = 12,
    ) -> list[dict]:
        """Trả về top k chunk liên quan nhất; hỗ trợ lọc theo ticker."""
        chroma_filter = {"ticker": ticker} if ticker else None
        vec_docs = self.store.similarity_search(question, k=pool_k, filter=chroma_filter)
        vec_ids = [d.metadata["cid"] for d in vec_docs]

        bm25_scores = self.bm25.get_scores(tokenize_vi(question))
        valid_indices = [
            i for i, c in enumerate(self.chunks)
            if not ticker or c["metadata"].get("ticker") == ticker
        ]
        bm25_ids = sorted(valid_indices, key=lambda i: bm25_scores[i], reverse=True)[:pool_k]

        top_ids = rrf_merge(vec_ids, bm25_ids, k=k)
        return [self.chunks[i] for i in top_ids]
