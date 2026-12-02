"""Module đọc PDF BCTC tổng quát (Buổi 12 + 13).

Tính năng:
1. Tự phát hiện trang scan (chars < MIN_TEXT_CHARS) để đẩy sang nhánh OCR/Vision sau.
2. Tự phát hiện trang ghép đôi (width/height > 1.15 và không có chữ đè qua trục giữa w/2).
3. Giữ nguyên bố cục cột bằng extract_text(layout=True) và chuyển các khối bảng số liệu
   thành Markdown Table sạch (xử lý cả trường hợp số âm trong ngoặc chỉ cách nhau 1 khoảng trắng).
"""
import re
from pathlib import Path
import pdfplumber

MIN_TEXT_CHARS = 250
SCAN_IMAGE_COVERAGE = 0.75
SPREAD_ASPECT_RATIO = 1.15

# Nhận diện 1 giá trị số tài chính VN/quốc tế: 54.248.830 | ( 38.706.720 ) | -3,2% | 0,6% | -
NUM_TOKEN = r"(?:\(\s*[\d.,]+%?\s*\)|-?[\d.,]+%?|-)"
TRAILING_NUMS_RE = re.compile(rf"^(?P<label>.+?)\s{{2,}}(?P<nums>{NUM_TOKEN}(?:\s+{NUM_TOKEN})+)\s*$")
COL_TOKEN = r"(?:20\d{2}|\d{1,2}/\d{1,2}/20\d{2}|Quý\s+[IVX\d]+(?:/20\d{2})?|%\s*tăng/giảm|Số cuối kỳ|Số đầu năm)"
HEADER_YEARS_RE = re.compile(
    rf"^\s*(?P<label>.*?)\s*(?P<cols>{COL_TOKEN}(?:\s+{COL_TOKEN})+)\s*$",
    re.I,
)
# Nhận diện dòng tiêu đề nhóm/mục lớn để KHÔNG nối nhầm vào tên chỉ tiêu bên dưới
SECTION_HEADING_RE = re.compile(r"^(?:[IVX]+\.|[A-Z]\.|\d+\.)\s+")
# Nhận diện trang bị lỗi nhân đôi ký tự (fake-bold: "NNăămm", "ĐĐểể") để chỉ dedupe khi cần
FAKE_BOLD_RE = re.compile(r"(?:([A-Za-zÀ-ỹ])\1){2,}")


def is_scanned_page(page, plain_text: str) -> bool:
    """Phát hiện trang scan bằng 2 tín hiệu: diện tích ảnh phủ trang + số ký tự text.

    Bắt được cả trang scan có đóng chữ ký số (~100 ký tự) hoặc trang scan bị cắt thành
    nhiều dải ảnh ngang, đồng thời không nhận nhầm trang chuyển mục ít chữ (không có ảnh).
    """
    chars = len(plain_text)
    if chars >= MIN_TEXT_CHARS:
        return False
    page_area = page.width * page.height
    if page_area <= 0 or not page.images:
        return False
    total_img_area = sum(im["width"] * im["height"] for im in page.images)
    return (total_img_area / page_area) >= SCAN_IMAGE_COVERAGE


def is_two_page_spread(page) -> bool:
    """Trả về True nếu trang là 2 trang ghép ngang (có khoảng trống dọc ở giữa w/2)."""
    if page.width / page.height <= SPREAD_ASPECT_RATIO:
        return False
    mid_x = page.width / 2
    # Nếu có ký tự cắt ngang đường trục giữa -> 1 bảng rộng xoay ngang, KHÔNG cắt đôi
    crossing = [c for c in page.chars if c["x0"] < mid_x - 1 and c["x1"] > mid_x + 1]
    return len(crossing) == 0


def split_page_regions(page) -> list[tuple[str, object]]:
    """Tách trang ghép đôi thành [('left', ...), ('right', ...)], còn lại giữ [('full', page)]."""
    if is_two_page_spread(page):
        w, h = page.width, page.height
        return [
            ("left", page.crop((0, 0, w / 2, h))),
            ("right", page.crop((w / 2, 0, w, h))),
        ]
    return [("full", page)]


def _parse_table_row(line: str) -> list[str] | None:
    """Nếu dòng có dạng '<chỉ tiêu>   <số 1>  <số 2> ...', tách thành list các ô."""
    m = TRAILING_NUMS_RE.match(line.rstrip())
    if not m:
        return None
    label = re.sub(r"\s{2,}", " ", m.group("label").strip())
    nums = re.findall(NUM_TOKEN, m.group("nums"))
    if not label or len(nums) < 2:
        return None
    return [label] + nums


def _format_markdown_table(rows: list[list[str]], header: list[str] | None = None) -> list[str]:
    """Chuyển danh sách hàng thành Markdown Table chuẩn (giữ header kể cả khi lệch số cột)."""
    num_cols = max(len(r) for r in rows)
    if header:
        # Không vứt header khi lệch cột: cắt nếu thừa, đệm thêm "Cột i" nếu thiếu
        hdr = header[:num_cols] + [f"Cột {i}" for i in range(len(header), num_cols)]
    else:
        hdr = ["Chỉ tiêu"] + [f"Cột {i}" for i in range(1, num_cols)]
    body = rows

    def pad(r: list[str]) -> list[str]:
        return r + [""] * (num_cols - len(r))

    out = [
        "| " + " | ".join(pad(hdr)) + " |",
        "| " + " | ".join(["---"] * num_cols) + " |",
    ]
    for r in body:
        out.append("| " + " | ".join(pad(r)) + " |")
    return out


def layout_text_to_markdown(raw_text: str) -> str:
    """Chuyển text layout=True thành văn bản sạch + Markdown Table cho các khối bảng số liệu."""
    # Lọc bỏ dòng trống trước để dễ nhìn dòng kế tiếp (xử lý chỉ tiêu xuống 2 dòng)
    non_empty = [l.rstrip() for l in raw_text.splitlines() if l.strip()]
    output: list[str] = []
    table_buf: list[list[str]] = []
    pending_header: list[str] | None = None
    wrapped_label: str | None = None

    def flush_table():
        nonlocal table_buf, pending_header
        if table_buf:
            output.extend(_format_markdown_table(table_buf, pending_header))
            table_buf = []
            pending_header = None

    for idx, line in enumerate(non_empty):
        stripped = line.strip()

        # Bắt dòng tiêu đề năm (vd: "Tình hình tài chính   2025   2024   % tăng/giảm" hoặc "   2025   2024")
        hm = HEADER_YEARS_RE.match(line)
        if hm and not table_buf:
            label = re.sub(r"\s{2,}", " ", hm.group("label").strip()) or "Chỉ tiêu"
            cols = re.split(r"\s{2,}", hm.group("cols").strip())
            pending_header = [label] + cols
            continue

        row = _parse_table_row(line)
        if row:
            if wrapped_label:
                row[0] = f"{wrapped_label} {row[0]}"
                wrapped_label = None
            table_buf.append(row)
        else:
            # Không nối tiểu mục (I. TÀI SẢN NGẮN HẠN, A. ..., hoặc dòng IN HOA) vào dòng số bên dưới
            is_heading = bool(SECTION_HEADING_RE.match(stripped)) or (stripped.isupper() and len(stripped) > 4)
            next_is_row = idx + 1 < len(non_empty) and bool(_parse_table_row(non_empty[idx + 1]))
            if table_buf and next_is_row:
                clean_part = re.sub(r"\s{2,}", " ", stripped)
                if is_heading:
                    # Chèn thành hàng phân nhóm in đậm để bảng liền mạch, không mất header năm
                    table_buf.append([f"**{clean_part}**"])
                else:
                    # Phần đầu của tên chỉ tiêu bị xuống dòng -> ghép vào dòng số kế tiếp
                    wrapped_label = f"{wrapped_label} {clean_part}" if wrapped_label else clean_part
                continue

            # Giữ pending_header qua dòng đơn vị (Triệu VND) hoặc tiểu mục ngắn (I. Báo cáo lãi lỗ)
            if pending_header and not table_buf:
                if re.search(r"(triệu|tỷ|vnd|đồng)", stripped, re.I):
                    unit_clean = re.sub(r"\s{2,}", " | ", stripped)
                    output.append(f"*(Đơn vị: {unit_clean})*")
                    continue
                if len(stripped) < 60:
                    clean_heading = re.sub(r"\s{2,}", " ", stripped)
                    output.append(f"### {clean_heading}")
                    continue

            flush_table()
            wrapped_label = None
            pending_header = None
            output.append(re.sub(r"\s{2,}", " ", stripped))

    flush_table()
    return "\n".join(output)


def parse_pdf(pdf_path: str | Path, pages: list[int] | None = None) -> list[dict]:
    """Đọc PDF và trả về danh sách dict cho từng vùng trang (hỗ trợ citation số trang).

    Args:
        pdf_path: Đường dẫn tới file PDF.
        pages: Danh sách số trang (tính từ 1) muốn đọc; None = đọc toàn bộ.

    Returns:
        List[{"page": int, "side": str, "is_scanned": bool, "text": str}]
    """
    results: list[dict] = []
    with pdfplumber.open(pdf_path) as pdf:
        total_pages = len(pdf.pages)
        target_pages = pages or list(range(1, total_pages + 1))
        for page_num in target_pages:
            if not (1 <= page_num <= total_pages):
                continue
            raw_page = pdf.pages[page_num - 1]
            plain = (raw_page.extract_text() or "").strip()
            # dedupe_chars() của pdfplumber rất chậm O(N^2) -> chỉ chạy khi phát hiện fake-bold
            if FAKE_BOLD_RE.search(plain):
                clean_page = raw_page.dedupe_chars()
                plain = (clean_page.extract_text() or "").strip()
            else:
                clean_page = raw_page
            if is_scanned_page(clean_page, plain):
                results.append({
                    "page": page_num,
                    "side": "full",
                    "is_scanned": True,
                    "text": "",
                })
                continue

            for side, region in split_page_regions(clean_page):
                layout_txt = region.extract_text(layout=True) or ""
                md_txt = layout_text_to_markdown(layout_txt)
                results.append({
                    "page": page_num,
                    "side": side,
                    "is_scanned": False,
                    "text": md_txt,
                })
    return results


if __name__ == "__main__":
    print("=== Test 1: PDF có text + ghép đôi (VNM trang 48 & 109) ===")
    for item in parse_pdf("data/vnm_bctn_2025.pdf", pages=[48, 109]):
        if (item["page"], item["side"]) in [(48, "right"), (109, "left")]:
            print(f"\n--- Page {item['page']} ({item['side']}, scanned={item['is_scanned']}) ---")
            print("\n".join(item["text"].splitlines()[:22]))

    print("\n=== Test 2: PDF scan (FPT trang 1-2) ===")
    for item in parse_pdf("data/fpt_bctc_hn_q3_2025.pdf", pages=[1, 2]):
        print(f"Page {item['page']} ({item['side']}): is_scanned={item['is_scanned']}, chars={len(item['text'])}")
