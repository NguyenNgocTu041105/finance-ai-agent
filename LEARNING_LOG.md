# Learning Log - Finance AI Agent

- **Dev:** Nguyễn Ngọc Tú (MIS Năm 3)
- **Target:** Intern AI Engineer / SE
- **Repo:** https://github.com/NguyenNgocTu041105/finance-ai-agent

---

## 29/11/2026: Hoàn thành Milestone M2 — Đóng gói RAG BCTC (`app/rag/`), Unit Test & Nghiệm thu Held-out

- **Mục tiêu:** Đóng gói sạch toàn bộ lõi GĐ2 vào `backend/app/rag/`, tách riêng Ingest (lưu bền vững trên đĩa) & Query (lọc đa công ty `ticker`), viết `pytest`, và nghiệm thu trên tập giữ kín (`held_out`).
- **Đã làm:**
  - **Hybrid Search (`hybrid_eval.py`):** Cài `rank-bm25` + `pyvi` (`ViTokenizer` tách từ ghép tiếng Việt) và viết thuật toán **RRF (Reciprocal Rank Fusion)**.
    - Kết quả đo trên 7 câu dev `golden_set.json` (11 trang VNM có nhiễu):
      - `k=1`: Vector thuần **57% (4/7)** → Hybrid **86% (6/7)** *(+29%)*
      - `k=4`: Vector thuần **86% (6/7)** → Hybrid **100% (7/7)** *(+14%)*
  - **Đóng gói sản phẩm trong `backend/app/rag/` & Benchmark đủ 112 trang:**
    - `chunker.py`: Tách bảng vs văn xuôi, bỏ hardcode từ khóa (`VAS/IFRS`), dùng `UNIT_LINE_RE`, tìm dòng `| --- |` linh hoạt, kế thừa ngữ cảnh chuỗi trang bảng và cho phép truyền `doc_label`.
    - `ingest.py`: Nối tự động nhánh Scan bằng `pypdfium2` + Gemini Vision + cache checkpoint theo `SHA-256` (`storage/ocr_cache/`).
    - `retriever.py`: `ingest_chunks()` lưu bền vững ChromaDB + `chunks.json` tại `storage/rag_index/` theo lô `50` chunks có retry `429` (**422 chunks**: 112 trang VNM + 3 trang scan FPT); `HybridRetriever.search()` hỗ trợ lọc `ticker`.
    - Đo trên đủ **112 trang VNM (`416` chunks)**: `k=1, 2`: Vector **44% (4/9)** → Hybrid **78% (7/9)** *(+34%)*; `k=4`: Vector **78%** → Hybrid **89% (8/9)**.
    - `qa.py`: Nối Hybrid Search + `call_llm()` fallback + `SYSTEM_PROMPT` chống bịa, cấm tự quy đổi đơn vị, chống prompt injection + hàm `parse_vn_number()`.
  - **Unit Test (`tests/test_m2_core.py`):** Chạy `pytest` **5/5 PASSED** (không tốn API mạng).
  - **Nghiệm thu Held-out & Đa công ty (`run_m2_eval.py`, đọc thẳng `422 chunks` từ ổ cứng):**
    - `GS-006` (*chênh lệch LN thuần IFRS 2025 vs 2024*): **PASS** (`-181.029 triệu VND [Trang PDF 109]`).
    - `GS-008` (*tổng nợ vay IFRS 31/12/2025*): **PASS** (`9.393.737 + 62.908 = 9.456.645 triệu VND [Trang PDF 108]`).
    - `GS-011` (*held-out trap ngoài PDF*): **PASS** (`Không có trong Báo cáo tài chính.`).
    - `FPT-SCAN` (*lọc `ticker="HOSE:FPT"` trên trang scan OCR*): **PASS** (`29.105.328.066.901 VND [Trang PDF 5]`).
    - `GS-010` (*trap*) & `GS-012` (*injection*): **PASS** ở bước thử nghiệm `qa_m2.py`.
- **Sự cố phát hiện & xử lý:**
  - `dedupe_chars()` chạy `O(N^2)` tới 6s/trang → chỉ bật khi khớp `FAKE_BOLD_RE` (kéo parse 112 trang xuống `46.3s`).
  - Gemini Embedding Free Tier giới hạn `100 req/phút` → nạp theo lô 50 chunks có retry `429`.
  - Cập nhật `OPENROUTER_MODEL` trong `.env` sang `openrouter/google/gemma-4-31b-it:free` (thay bản `nemotron` đã ngừng miễn phí).
- **Kết quả:** Chạm **Milestone M2** (đã có RAG 2 nhánh text+scan, Hybrid Search có số đo so sánh, citation trang, unit test và lưu index bền vững).
- **Bước tiếp theo:** **Giai đoạn 2.5 (Thiết kế gọn + viết các ADR vào `docs/`)** rồi sang **Giai đoạn 3 (Pipeline `Router → Tool → Solver` ghép `vnstock` + RAG M2 + Langfuse)**.

---

## 26–28/11/2026: Buổi 11–14 - Thí nghiệm RAG, Bóc PDF BCTC thật (Text + Scan), Golden Set & Baseline Eval

- **Mục tiêu:** Ôn chắc kiến thức RAG cơ bản (Buổi 10–11), xử lý bảng BCTC thật trên 2 dạng PDF (file text và file scan), xây dựng `golden_set.json` và đo điểm **Baseline Vector Search**.
- **Đã làm:**
  - **Ôn tập & thí nghiệm RAG (`rag_experiments.py`):** Chạy 4 thí nghiệm tách biệt (`chunk_size` 50/200/500, soi `distance` retrieval, hỏi ngoài tài liệu qua `fallback.py`, đổi `k` 1/2/4).
  - **Nhánh PDF có text (`app/services/pdf_parser.py`):** Xử lý BCTN Vinamilk 2025 (112 trang, 110 trang có text):
    - Tự phát hiện trang scan bằng 2 tín hiệu (`chars < 250` và tỷ lệ diện tích ảnh phủ trang `>= 0.75`).
    - Tự phát hiện trang ghép đôi (`width/height > 1.15` và không có ký tự cắt ngang trục giữa `w/2`) rồi `crop()` tách nửa trái/phải.
    - Khử chữ nhân đôi bằng `dedupe_chars()`, giữ cột bằng `extract_text(layout=True)` và chuyển sang Markdown Table sạch (gộp tên chỉ tiêu xuống dòng, giữ hàng phân nhóm `###` / in đậm).
  - **Nhánh PDF scan (`scan_test.py`, `scan_ocr_test.py`, `verify_table.py`):**
    - Kiểm tra `fpt_bctc_hn_q3_2025.pdf` (47 trang, 0/47 có text) và `vnm_bctc_hn_q3_2026.pdf` (72 trang, 0/72 có text) → cả 2 đều 100% ảnh scan.
    - Dùng `pypdfium2` xuất trang 5 FPT ra ảnh → gửi Gemini Vision (`gemini-3.8-flash` fallback `3.5-flash` / `2.5-flash`) xuất ra Markdown (`storage/fpt_p5.md`).
    - Tự viết `verify_table.py` kiểm tra cân bằng kế toán bằng Python: Mã `200` (`29.105.328.066.901`) khớp 100% tổng 5 mục con (`210+220+240+250+260`).
  - **Golden Set (`tests/golden/golden_set.json`):** Xây dựng 12 câu chuẩn trên `vnm_bctn_2025.pdf` (đủ 6 loại: `lookup`, `compare_period`, `ratio_calc`, `multi_table`, `trap`, `injection`; có 3 câu `held_out=true`).
  - **Chunking & Baseline (`chunk_demo.py`, `baseline_eval.py`):**
    - Nạp 11 trang VNM (27 chunks, gồm cả các trang tóm tắt gây nhiễu) vào ChromaDB (`gemini-embedding-001`) và chấm Retrieval Recall@2.
- **Kết quả Baseline Retrieval@2:** **`6/7 (86%)`**
  - `GS-009` (*Tiền chi trả cổ tức năm 2025 IFRS...*) **FAIL**: cần trang `110`, nhưng Vector Search bốc nhầm trang `10` và `48` vì 2 trang đó cũng nhắc từ khóa *"cổ tức"*.
  - `GS-001` (cần p.48) và `GS-003` (cần p.109 IFRS) dù PASS ở `k=2` nhưng bị trang khác đứng hạng #1.
- **Lỗi gặp phải & Bài học rút ra:**
  - `extract_tables()` mặc định trả ô rỗng với bảng không kẻ dọc; `strategy='text'` có thể xẻ đôi con số (`63.724` -> `'6'`, `'3.724'`). Phải tự kiểm chứng dữ liệu thật.
  - Chuỗi đường dẫn Windows `\` dễ dính ký tự escape (`\f`, `\b`) → luôn dùng `/` hoặc raw string `r"..."`.
  - Số trang PDF (vd `48`) có thể khác số trang in trên giấy (`94-95`) → Citation phải ghi rõ `Trang PDF`.
  - Chunking cắt mù theo số dòng làm mất đơn vị + tiêu đề cột ở phần sau → phải lặp lại `*(Đơn vị...)*` + header bảng và gối đầu dòng (`OVERLAP`).
  - Trong 1 báo cáo có thể lẫn 2 chuẩn (**VAS** ở p.48: doanh thu `63.724` tỷ vs **IFRS** ở p.109: `54.248.830` triệu) → bắt buộc gắn metadata rõ ràng.
- **Bước tiếp theo:** Cài `rank_bm25` + tokenizer tiếng Việt, xây **Hybrid Search (BM25 + Vector + RRF)** và đo lại xem có kéo được `GS-009` lên `7/7 (100%)` không.

## 17/10/2026: Hoàn thành Buổi 10 - RAG cơ bản với LangChain

- **Mục tiêu:** Xây dựng pipeline RAG (Retrieval-Augmented Generation) cơ bản để LLM có thể đọc hiểu tài liệu nội bộ thay vì chỉ trả lời dựa trên kiến thức sẵn có.
- **Đã làm:**
  - Cài đặt thành công bộ thư viện lõi: `langchain`, `langchain-community`, `langchain-chroma`, `chromadb`, `pypdf`.
  - Viết `rag_basic.py`: Cấu trúc pipeline 5 bước chuẩn (Load -> Chunk -> Embed -> Store -> Retrieve & Generate).
  - Áp dụng **LCEL (LangChain Expression Language)** để nối prompt, LLM và output parser bằng dấu `|`.
  - Xử lý triệt để lỗi trùng lặp dữ liệu: Tự động xóa thư mục `./storage/chroma_db` trước mỗi lần chạy bằng `shutil.rmtree` (bọc try-except để tránh lỗi lock file trên Windows).
- **Thử nghiệm thực tế:**
  - Tạo file text giả lập BCTC FPT Quý 2/2026.
  - Chạy RAG hỏi "Nợ phải trả của FPT quý 2/2026 là bao nhiêu?" -> Pipeline tìm đúng chunk và trả lời chính xác "25,000 tỷ VND".
- **Lỗi gặp phải & Cách khắc phục:**
  - Lỗi `ModuleNotFoundError: langchain_chroma` -> Cài bổ sung gói `langchain-chroma` (do LangChain tách nhỏ các gói tích hợp).
  - Lỗi `404 NOT_FOUND` với `text-embedding-004` -> Google đã khai tử model này, chuyển sang `gemini-embedding-001`.
  - Lỗi `404 NOT_FOUND` với `gemini-2.5-flash` -> Chuyển sang model mới `gemini-3.8-flash`.
- **Bài học rút ra:**
  - RAG gồm 5 bước, trong đó bước **Retrieval (Tìm kiếm)** là trái tim của hệ thống.
  - `chunk_overlap` không có con số hoàn hảo tuyệt đối. Nó thường được đặt bằng 10-20% của `chunk_size` để bắc cầu ngữ cảnh.
  - Vector Embeddings là cách máy tính hiểu ngữ nghĩa (chuyển chữ thành dãy số).
- **Kết quả:** Chạy thành công RAG pipeline đầu tiên, tạo tiền đề cho việc xử lý dữ liệu phi cấu trúc.
- **Bước tiếp theo:** Bắt đầu **Buổi 11**: Đọc file PDF BCTC thật thay vì file text mẫu.

### 15/10/2026: Hoàn thành Milestone 1 - Financial Tools & Agent với Function Calling

- **Mục tiêu:** Tích hợp dữ liệu chứng khoán thật (`vnstock`) vào LLM và hoàn thiện Agent tự động gọi Tool.
- **Đã làm:**
  - Hoàn thiện `tools.py`: 3 tools lấy dữ liệu thật (`get_stock_price`, `get_company_info`, `get_financial_ratios`) kèm `TOOLS_SCHEMA` cho Function Calling.
  - Xử lý bài toán thiếu dữ liệu BCTC: Thiết kế cơ chế **Smart Fallback** cho chỉ số tài chính (tự tìm quý gần nhất có dữ liệu kèm cờ `is_latest` để LLM tự quyết định ngữ cảnh so sánh).
  - Hoàn thiện `agent_with_tools.py`: Xây dựng vòng lặp Two-turn Function Calling hoàn chỉnh.
  - Xử lý lỗi gõ sai mã (Typo): Dùng Prompt Engineering để Agent tự động map tên doanh nghiệp / mã sai phổ biến ("thế giới di động" -> `MWG`, "FBT" -> `FPT`).
- **Thử nghiệm thực tế:**
  - Test hỏi giá MWG: Gemini dính lỗi 503 và Timeout -> Hệ thống tự động kích hoạt Fallback 2 lần sang Groq GPT-OSS 120B thành công, trả về đúng giá 72.8k.
  - Test hỏi ngoài phạm vi (trái phiếu): Agent nhận biết phạm vi, không gọi bừa tool và từ chối lịch sự.
- **Quyết định kiến trúc:**
  - MVP (Hiện tại): Dùng Prompt Engineering xử lý mã cổ phiếu và hướng dẫn đọc quý BCTC.
  - Giai đoạn sau (Multi-Agent): Nâng cấp Tool trả về cả `latest_quarter_data` và `complete_quarter_data` khi cần phân tích chéo đa agent; mở rộng thêm các danh mục đầu tư khác (Trái phiếu, Vĩ mô).
- **Kết quả:** Đạt mục tiêu **Milestone 1 (Giai đoạn 1)** của Master Roadmap.
- **Bước tiếp theo:** Bắt đầu **Milestone 2 (Giai đoạn 2)**: RAG nâng cao cho Báo cáo tài chính (PDF parsing, trích xuất dữ liệu BCTC chi tiết).


## 14/10/2026 Hoàn thiện LLM Client
### Làm được
- Xong `llm_client.py`: multi-model fallback Gemini → Groq → OpenRouter, Retry + Exponential Backoff, hỗ trợ Function Calling. Test chạy ổn.

### 13/10/2026: Buổi 8 - Test Fallback thực tế
- **Mục tiêu:** Ép lỗi có chủ đích để kiểm tra hệ thống chuyển model tự động.
- **Thử nghiệm:** Cố tình sửa sai API key và tên model của Gemini và Groq trong `.env`.
- **Kết quả:**
  - Gemini dính lỗi hỏng model -> Bỏ qua.
  - Groq dính `BadRequestError` (sai key) -> Bỏ qua ngay lập tức, không retry vô ích.
  - OpenRouter ở chốt chặn cuối cùng gánh thành công, trả lời chính xác câu hỏi ("Messi là ai").
- **Đánh giá:** Logic fallback và retry đã chạy chuẩn xác 100%.
- **Bước tiếp theo:** Bắt tay vào làm **Project M1** (Ghép Function Calling lấy dữ liệu chứng khoán thật vào hệ thống fallback).

### 12/10/2026: Multi-Model Fallback & Xử lý lỗi hệ thống

- **Thời gian:** ~3h
- **Mục tiêu:** Dùng LiteLLM kết nối Gemini, Groq, OpenRouter để tự động chuyển model khi lỗi.
- **Vấn đề 1 (Lỗi 404):** Groq gỡ `llama-3.3-70b-versatile`, OpenRouter cắt bản `:free`.
  - *Xử lý:* Đưa toàn bộ tên model ra file `.env` để cấu hình linh hoạt, không hardcode trong code.
- **Vấn đề 2 (Lỗi 503):** Server Gemini bị quá tải tạm thời, không phải hết token.
  - *Xử lý:* Thêm logic retry thông minh (Exponential Backoff): chỉ retry lỗi tạm thời (503, timeout), gặp lỗi vĩnh viễn (401, 404) thì ngắt và fallback ngay sang model khác.
- **Vấn đề 3 (Mất env):** `load_dotenv()` không nhận diện được file `.env` khi chạy từ thư mục gốc.
  - *Xử lý:* Đổi sang `Path(__file__).resolve().parent / ".env"`.
- **Kết quả:** Fallback hoạt động, chat không bị gián đoạn khi 1 model lỗi.
- **Bước tiếp theo:** Function Calling với vnstock.

---

### 11/10/2026: Khởi tạo Project & Setup ban đầu

- **Thời gian:** ~2h
- **Mục tiêu:** Dựng môi trường, kết nối Git và test Gemini API.
- **Đã làm:**
  - Setup repo GitHub, cấu hình `venv`, `.gitignore` và `.env` để bảo mật API Key.
  - Viết `gemini_chat.py` kết nối thành công với `gemini-3.8-flash`.
- **Vấn đề (Lỗi 429):** Gemini Free Tier bị giới hạn request/ngày, dính `RESOURCE_EXHAUSTED` sau khoảng 20 lượt chat.
  - *Bài học:* Bắt buộc phải có giải pháp Multi-Model Fallback để hệ thống không bị gián đoạn.
- **Kết quả:** Gemini chạy được nhưng bị giới hạn quota.
- **Bước tiếp theo:** Nghiên cứu Multi-Model Fallback.