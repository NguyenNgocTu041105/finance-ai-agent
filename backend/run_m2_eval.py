"""Script nghiệm thu Milestone M2:
- Mặc định đọc thẳng index bền vững tại storage/rag_index/ (< 1s).
- Truyền `--rebuild` nếu muốn nạp lại từ đầu (112 trang VNM + 3 trang scan FPT).
"""
import json
import sys
import time
from pathlib import Path

from app.rag.chunker import build_chunks_from_pdf, chunk_markdown_pages
from app.rag.ingest import extract_pages_with_ocr_cache
from app.rag.qa import answer_financial_question
from app.rag.retriever import DEFAULT_INDEX_DIR, HybridRetriever, ingest_chunks


def rebuild_index() -> int:
    vnm_chunks = build_chunks_from_pdf(
        "data/vnm_bctn_2025.pdf",
        ticker="HOSE:VNM",
        period="2025",
        pages=None,
    )
    fpt_pages = extract_pages_with_ocr_cache("data/fpt_bctc_hn_q3_2025.pdf", pages=[4, 5, 6], max_new_ocr=3)
    fpt_chunks = chunk_markdown_pages(
        fpt_pages,
        ticker="HOSE:FPT",
        period="Q3/2025",
        doc_label="BCTC hợp nhất Q3/2025",
    )
    return ingest_chunks(vnm_chunks + fpt_chunks, reset=True)


if __name__ == "__main__":
    if "--rebuild" in sys.argv or not (DEFAULT_INDEX_DIR / "chunks.json").exists():
        total = rebuild_index()
        print(f"Đã nạp {total} chunks (VNM + FPT) vào storage/rag_index/\n")

    ret = HybridRetriever()
    print(f"Đã load {len(ret.chunks)} chunks từ ổ cứng.\n")
    golden = json.loads(Path("tests/golden/golden_set.json").read_text(encoding="utf-8"))
    held_out_items = [it for it in golden["items"] if it["held_out"]]

    print("=== ĐÁNH GIÁ TẬP GIỮ KÍN (HELD-OUT) — HOSE:VNM ===")
    for item in held_out_items:
        res = answer_financial_question(item["question"], retriever=ret, ticker="HOSE:VNM", k=4)
        print(f"\n[{item['id']}] ({item['type']}) — model={res['model']} | pages={res['retrieved_pages']}")
        print("  Chuẩn:", item["gold_answer"])
        print("  AI:   ", res["answer"][:350].replace("\n", " "))
        time.sleep(5)

    print("\n=== KIỂM TRA LỌC ĐA CÔNG TY — HOSE:FPT (PDF SCAN) ===")
    fpt_res = answer_financial_question(
        "Tổng tài sản dài hạn (Mã 200) tại 30/9/2025 của FPT là bao nhiêu?",
        retriever=ret,
        ticker="HOSE:FPT",
        k=2,
    )
    print(f"[FPT-SCAN] model={fpt_res['model']} | pages={fpt_res['retrieved_pages']}")
    print("  AI:", fpt_res["answer"][:350].replace("\n", " "))
