"""Unit tests nhanh (không gọi API LLM/Embedding) cho các hàm lõi của Milestone M2."""
import json
from pathlib import Path
from types import SimpleNamespace

from app.rag.chunker import chunk_markdown_pages
from app.rag.qa import parse_vn_number
from app.rag.retriever import rrf_merge
from app.services.pdf_parser import is_scanned_page


def test_parse_vn_number_formats():
    assert parse_vn_number("**29.105.328.066.901**") == 29105328066901.0
    assert parse_vn_number("(52.372.482.637)") == -52372482637.0
    assert parse_vn_number("54.248.830,50") == 54248830.5
    assert parse_vn_number("-3,2%") == -3.2
    assert parse_vn_number("-") == 0.0
    assert parse_vn_number("  ") == 0.0


def test_is_scanned_page_two_signals():
    # Trang scan hoàn toàn (0 chữ, ảnh phủ 100%) -> True
    scan_page = SimpleNamespace(width=600, height=800, images=[{"width": 600, "height": 800}])
    assert is_scanned_page(scan_page, "") is True

    # Trang scan có chữ ký số ~100 ký tự + ảnh phủ 90% -> vẫn là True
    assert is_scanned_page(scan_page, "Digitally signed by CONG TY CO PHAN FPT " * 3) is True

    # Trang chuyển mục ít chữ nhưng KHÔNG có ảnh -> False
    divider_page = SimpleNamespace(width=600, height=800, images=[])
    assert is_scanned_page(divider_page, "05 Báo cáo tài chính") is False


def test_rrf_merge_prioritizes_overlap():
    # Chunk 7 đứng hạng trung bình ở cả 2 bên -> phải vượt chunk chỉ xuất hiện ở 1 bên
    merged = rrf_merge(vec_ids=[1, 7, 2], bm25_ids=[9, 7, 3], k=2)
    assert merged[0] == 7
    assert len(merged) == 2


def test_chunker_inherits_basis_and_repeats_table_header():
    long_rows = "\n".join(f"| Chỉ tiêu {i} | {i*10} | {i*5} |" for i in range(45))
    pages = [
        {
            "page": 108,
            "side": "left",
            "is_scanned": False,
            "text": "Lập theo Chuẩn mực Kế toán Quốc tế (IFRS)\nBáo cáo tình hình tài chính hợp nhất\n*(Đơn vị: Triệu VND)*\n| Chỉ tiêu | 2025 | 2024 |\n| --- | --- | --- |\n| Tài sản | 100 | 90 |",
        },
        {
            "page": 109,
            "side": "left",
            "is_scanned": False,
            "text": f"Báo cáo kết quả kinh doanh hợp nhất\n*(Đơn vị: Triệu VND)*\n| Chỉ tiêu | 2025 | 2024 |\n| --- | --- | --- |\n{long_rows}",
        },
        {
            "page": 1,
            "side": "full",
            "is_scanned": True,
            "text": "",
        },
    ]
    chunks = chunk_markdown_pages(pages, ticker="HOSE:VNM", period="2025")
    p109_chunks = [c for c in chunks if c["metadata"]["page"] == 109]
    assert len(p109_chunks) == 2  # 45 dòng (> 35) phải tách thành 2 chunk
    for c in p109_chunks:
        assert "IFRS" in c["text"]  # kế thừa từ trang 108
        assert "| Chỉ tiêu | 2025 | 2024 |" in c["text"]  # lặp lại header ở cả 2 chunk
    assert all(c["metadata"]["page"] != 1 for c in chunks)  # bỏ qua trang scan


def test_golden_set_schema_and_held_out():
    golden_path = Path(__file__).resolve().parent / "golden" / "golden_set.json"
    data = json.loads(golden_path.read_text(encoding="utf-8"))
    assert len(data["items"]) >= 12
    assert any(it["held_out"] for it in data["items"])
    assert any(it["must_refuse"] for it in data["items"])
