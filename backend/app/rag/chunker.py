"""Adaptive Table Chunking tổng quát cho nhiều doanh nghiệp (Roadmap 16.3).

Nguyên tắc thiết kế (không hardcode cho riêng file nào):
1. Tách riêng khối văn xuôi và khối bảng Markdown (`| ... |`) để embedding không bị loãng.
2. Kế thừa tiêu đề/chuẩn mực báo cáo gần nhất (nếu có dòng "Lập theo ..." / "Chuẩn mực ...")
   cho các trang bảng tài chính kế tiếp trong cùng chương.
3. Bảng nhỏ (<= MAX_TABLE_ROWS) giữ nguyên một khối; bảng dài tự chia theo nhóm hoặc
   gối đầu dòng (OVERLAP) và luôn lặp lại đơn vị + tiêu đề cột ở đầu mỗi chunk con.
"""
import re
from pathlib import Path
from app.services.pdf_parser import parse_pdf

MAX_TABLE_ROWS = 35
TABLE_ROW_OVERLAP = 4
MAX_PROSE_LINES = 25
PROSE_OVERLAP = 3

UNIT_LINE_RE = re.compile(r"(?:đơn vị(?:\s*tính)?|unit)\s*:", re.I)



def _split_blocks(lines: list[str]) -> list[tuple[str, list[str], str]]:
    """Tách trang Markdown thành các khối ('table' | 'prose', lines, unit_note).

    Nếu ngay trước bảng là tiêu đề ngắn (<= 7 dòng, vd tên báo cáo + ngày kỳ),
    gắn luôn vào đầu khối bảng để bảng không bị tách rời khỏi tiêu đề của nó.
    """
    raw_blocks: list[tuple[str, list[str], str]] = []
    buf: list[str] = []
    mode: str | None = None
    last_unit = ""

    def flush():
        nonlocal buf, mode
        if buf and mode:
            raw_blocks.append((mode, buf, last_unit if mode == "table" else ""))
        buf = []
        mode = None

    for line in lines:
        s = line.strip()
        if not s:
            continue
        
        if len(s) < 80 and not s.startswith("|") and UNIT_LINE_RE.search(s):
            last_unit = s
            continue

        if s.startswith("### "):
            if mode == "table":
                flush()
            mode = mode or "prose"
            buf.append(s)
            continue

        target_mode = "table" if s.startswith("|") else "prose"
        if mode and target_mode != mode:
            flush()
        mode = target_mode
        buf.append(s)

    flush()

    # Gộp khối prose ngắn đứng ngay trước khối table vào làm tiêu đề của bảng
    merged: list[tuple[str, list[str], str]] = []
    for btype, blines, bunit in raw_blocks:
        if (
            btype == "table"
            and merged
            and merged[-1][0] == "prose"
            and len(merged[-1][1]) <= 7
            and max(len(x) for x in merged[-1][1]) < 120
        ):
            _, title_lines, _ = merged.pop()
            merged.append(("table", title_lines + blines, bunit))
        else:
            merged.append((btype, blines, bunit))

    # Bỏ các đoạn văn xuôi quá vụn (1 dòng footer kiểu "Các thuyết minh đính kèm...")
    return [(t, ls, u) for t, ls, u in merged if t == "table" or len("\n".join(ls)) >= 90]


def _chunk_table_lines(table_lines: list[str], prefix: str, unit_line: str) -> list[str]:
    """Giữ nguyên bảng nhỏ; bảng dài thì lặp lại header + đơn vị và gối đầu dòng."""
    # Tách phần heading ### (nếu có) và phần hàng bảng | ... |
    pre_lines = [l for l in table_lines if not l.startswith("|")]
    rows = [l for l in table_lines if l.startswith("|")]
    if len(rows) <= 2:
        return []

    sep_idx = next((idx for idx, r in enumerate(rows) if re.match(r"^\|[\s:\-|]+$", r)), 1)
    header = rows[: sep_idx + 1]
    body = rows[sep_idx + 1 :]
    head_block = "\n".join(x for x in [prefix, *pre_lines, unit_line, *header] if x)

    if len(body) <= MAX_TABLE_ROWS:
        return [f"{head_block}\n" + "\n".join(body)]

    chunks: list[str] = []
    step = MAX_TABLE_ROWS - TABLE_ROW_OVERLAP
    for i in range(0, len(body), step):
        part = "\n".join(body[i : i + MAX_TABLE_ROWS])
        chunks.append(f"{head_block}\n{part}")
        if i + MAX_TABLE_ROWS >= len(body):
            break
    return chunks


def _chunk_prose_lines(prose_lines: list[str], prefix: str) -> list[str]:
    """Chia khối văn xuôi theo số dòng có gối đầu."""
    if len(prose_lines) <= MAX_PROSE_LINES:
        return [f"{prefix}\n" + "\n".join(prose_lines)]

    chunks: list[str] = []
    step = MAX_PROSE_LINES - PROSE_OVERLAP
    for i in range(0, len(prose_lines), step):
        part = "\n".join(prose_lines[i : i + MAX_PROSE_LINES])
        chunks.append(f"{prefix}\n{part}")
        if i + MAX_PROSE_LINES >= len(prose_lines):
            break
    return chunks


def chunk_markdown_pages(
    parsed_pages: list[dict],
    ticker: str,
    period: str = "",
    doc_label: str = "",
) -> list[dict]:
    """Nhận đầu ra của parse_pdf (hoặc markdown từ nhánh scan) và tạo chunks có ngữ cảnh."""
    chunks: list[dict] = []
    active_table_ctx = ""

    for item in parsed_pages:
        if item.get("is_scanned") or not item.get("text", "").strip():
            continue

        lines = item["text"].splitlines()
        blocks = _split_blocks(lines)
        has_table = any(btype == "table" for btype, _, _ in blocks)
        if not has_table:
            active_table_ctx = ""
        elif not active_table_ctx:
            top_lines = [l.strip() for l in lines[:4] if l.strip() and not l.strip().startswith("|")][:2]
            active_table_ctx = " — ".join(top_lines)

        meta = {
            "ticker": ticker,
            "period": period,
            "page": item["page"],
            "side": item.get("side", "full"),
        }
        parts = [f"Ticker: {ticker}"]
        if period:
            parts.append(f"Kỳ: {period}")
        if doc_label:
            parts.append(doc_label)
        if has_table and active_table_ctx:
            parts.append(active_table_ctx)
        parts.append(f"Trang PDF: {meta['page']} ({meta['side']})")
        prefix = "[" + " | ".join(parts) + "]"

        for block_type, block_lines, unit_line in blocks:
            if block_type == "table":
                texts = _chunk_table_lines(block_lines, prefix, unit_line)
            else:
                texts = _chunk_prose_lines(block_lines, prefix)

            for txt in texts:
                chunks.append({"text": txt, "metadata": {**meta, "block_type": block_type}})

    return chunks


def build_chunks_from_pdf(
    pdf_path: str | Path,
    ticker: str,
    period: str = "",
    pages: list[int] | None = None,
    doc_label: str = "",
) -> list[dict]:
    """Đọc PDF có text và tạo Adaptive Chunks."""
    parsed = parse_pdf(pdf_path, pages=pages)
    return chunk_markdown_pages(parsed, ticker=ticker, period=period, doc_label=doc_label)

if __name__ == "__main__":
    res = build_chunks_from_pdf(
        "data/vnm_bctn_2025.pdf",
        ticker="HOSE:VNM",
        period="2025",
        pages=None
    )
    print("Tổng chunks:", len(res))
    for i, c in enumerate(res):
        if c["metadata"]["page"] in (48, 109, 110):
            print(f"\n--- Chunk {i} ({c['metadata']}) ---")
            print("\n".join(c["text"].splitlines()[:6]))
