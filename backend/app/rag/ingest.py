"""Pipeline nạp PDF tổng hợp 2 nhánh (Text + Scan OCR có Cache Checkpoint).

Chạy thử sau khi điền đủ 3 TODO:
    PYTHONIOENCODING=utf-8 ./venv/Scripts/python.exe -m app.rag.ingest
"""
import hashlib
import os
import time
from pathlib import Path
from dotenv import load_dotenv
from google import genai
import pypdfium2 as pdfium

from app.rag.chunker import chunk_markdown_pages
from app.rag.retriever import BASE_DIR, ingest_chunks
from app.services.pdf_parser import parse_pdf

load_dotenv(dotenv_path=BASE_DIR / ".env")

OCR_CACHE_DIR = BASE_DIR / "storage" / "ocr_cache"
VISION_MODELS = ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash"]
OCR_PROMPT = (
    "Chuyển toàn bộ nội dung và bảng trong ảnh trang BCTC này thành Markdown sạch. "
    "Giữ nguyên chính xác từng con số, dấu chấm/phẩy, dấu ngoặc âm và đơn vị; không tự tính hay sửa số."
)


def file_sha256_prefix(path: Path, length: int = 12) -> str:
    """Tính 12 ký tự đầu mã băm SHA-256 của file để làm khóa cache duy nhất."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:length]


def ocr_pdf_page(pdf_doc: pdfium.PdfDocument, page_num: int, client: genai.Client) -> str:
    """Render 1 trang PDF ra ảnh PIL và gọi Gemini Vision (có fallback) chuyển thành Markdown."""
    img = pdf_doc[page_num - 1].render(scale=2).to_pil()
    last_err = None
    for model_name in VISION_MODELS:
        try:
            resp = client.models.generate_content(model=model_name, contents=[OCR_PROMPT, img])
            return (resp.text or "").strip()
        except Exception as exc:
            last_err = exc
            time.sleep(1)
    raise RuntimeError(f"OCR trang {page_num} thất bại trên mọi model: {last_err}")


def extract_pages_with_ocr_cache(
    pdf_path: str | Path,
    pages: list[int] | None = None,
    max_new_ocr: int | None = None,
) -> list[dict]:
    """Đọc PDF: trang text giữ nguyên pdfplumber; trang scan dùng Vision OCR + cache từng trang."""
    path = Path(pdf_path)
    OCR_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    file_hash = file_sha256_prefix(path)

    parsed = parse_pdf(path, pages=pages)
    if not any(item["is_scanned"] for item in parsed):
        return parsed  # File toàn text -> trả về luôn, không mở pdfium hay gọi Vision

    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    pdf_doc = pdfium.PdfDocument(str(path))
    new_ocr_count = 0

    for item in parsed:
        if not item["is_scanned"]:
            continue

        page_num = item["page"]
        cache_file = OCR_CACHE_DIR / f"{file_hash}_p{page_num}.md"

        # TODO 1 (Cache Hit): Nếu cache_file đã tồn tại (.exists()):
        #   đọc nội dung vào item["text"] bằng cache_file.read_text(encoding="utf-8"),
        #   đặt item["is_scanned"] = False (vì đã có chữ Markdown sạch rồi),
        #   in thông báo dùng cache rồi continue sang trang kế.
        if cache_file.exists():
            item["text"]=cache_file.read_text(encoding="utf-8")
            item["is_scanned"]=False
            print("Dùng cache trang", page_num)
            continue


        # TODO 2 (Giới hạn quota): Nếu max_new_ocr is not None và new_ocr_count >= max_new_ocr:
        #   in cảnh báo đã chạm giới hạn OCR lượt này và break khỏi vòng lặp.
        if max_new_ocr is not None and new_ocr_count>=max_new_ocr:
            print("Đã chạm đến giới hạn OCR")
            break
        # TODO 3 (OCR & Lưu Cache ngay):
        #   - Gọi ocr_pdf_page(pdf_doc, page_num, client) -> gán vào md_text
        #   - Ghi md_text xuống cache_file bằng write_text(..., encoding="utf-8")
        #   - Gán item["text"] = md_text và item["is_scanned"] = False
        #   - Tăng new_ocr_count += 1 và time.sleep(2) để tránh 429

        md_text=ocr_pdf_page(pdf_doc, page_num, client)
        cache_file.write_text(md_text,encoding="utf-8")
        item["text"]=md_text
        item["is_scanned"]=False
        new_ocr_count+=1
        time.sleep(2)

    return parsed


def ingest_pdf(
    pdf_path: str | Path,
    ticker: str,
    period: str = "",
    doc_label: str = "",
    pages: list[int] | None = None,
    max_new_ocr: int | None = None,
) -> int:
    """Pipeline trọn gói: PDF (Text hoặc Scan) -> Chunks -> Lưu bền vững ChromaDB + BM25."""
    parsed_pages = extract_pages_with_ocr_cache(pdf_path, pages=pages, max_new_ocr=max_new_ocr)
    chunks = chunk_markdown_pages(parsed_pages, ticker=ticker, period=period, doc_label=doc_label)
    if not chunks:
        raise ValueError("Không trích xuất được chunk nào từ tài liệu.")
    return ingest_chunks(chunks, reset=False)


if __name__ == "__main__":
    # Thử nghiệm với file FPT scan: trang 4-6 (Bảng CĐKT + KQKD hợp nhất Q3/2025)
    total = ingest_pdf(
        "data/fpt_bctc_hn_q3_2025.pdf",
        ticker="HOSE:FPT",
        period="Q3/2025",
        doc_label="BCTC hợp nhất Q3/2025",
        pages=[4, 5, 6],
        max_new_ocr=3,
    )
    print(f"Tổng chunks hiện có trong DB (VNM + FPT): {total}")
