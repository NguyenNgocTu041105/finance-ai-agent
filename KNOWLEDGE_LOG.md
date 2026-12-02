# 🧠 KNOWLEDGE LOG - Finance AI Agent

## Buổi 9: Function Calling với vnstock

### Câu 1: Kiến trúc 3 file

**Trả lời:**
- `llm_client.py` — Gọi LLM + Multi-Model Fallback
- `tools.py` — Lấy dữ liệu chứng khoán (price, company, ratios)
- `agent_with_tools.py` — Orchestration (ghép 2 file trên)

**Nguyên tắc:** Separation of Concerns (SOLID - chữ S).
- Mỗi file chỉ làm 1 việc.
- Thêm tool → sửa `tools.py`.
- Thêm model → sửa `llm_client.py`.

### Câu 2: Function Calling

**Định nghĩa:** Kỹ thuật cho phép LLM quyết định gọi hàm Python (do bạn định nghĩa) khi cần dữ liệu thật.

**Luồng:**
1. Định nghĩa `TOOLS_SCHEMA`.
2. LLM đọc schema → quyết định gọi hàm.
3. LLM trả về `tool_call`.
4. Bạn chạy hàm → trả kết quả.
5. LLM viết câu trả lời.

**Tại sao cần:** Nếu không có → LLM bịa số liệu (hallucination).

### Câu 3: Luồng Agent

**Lần gọi 1:** LLM phân tích câu hỏi → quyết định gọi tool nào → trả về `tool_calls`.

**Giữa 2 lần:** Code chạy tool → lấy dữ liệu thật.

**Lần gọi 2:** LLM nhận kết quả tool → **viết câu trả lời** (không gọi tool).

### Câu 4: Multi-Model Fallback

**Chain:** Gemini → Groq → OpenRouter.

**Retry khi:** Lỗi tạm thời (503, 502, 504, timeout, overloaded).

**Chuyển model khi:** Lỗi vĩnh viễn (401, 404, 429).

**Tại sao phân biệt:** Retry lỗi 401 vô ích (sai key thì retry vẫn sai).

**Thuật ngữ:** Exponential Backoff (chờ 2s → 4s → 8s).

### Câu 5: Smart Fallback

**`is_latest = true`:** Chỉ số lấy từ quý mới nhất.
**`is_latest = false`:** Chỉ số lấy từ quý cũ (quý mới chưa cập nhật).

**LLM dùng:**
- Nếu `true` → "P/E quý mới nhất là X".
- Nếu `false` → "P/E theo Q4/2025 là X, Q2/2026 chưa có".

### Câu 6: Defensive Programming (2 lớp)

**Lớp 1:** Kiểm tra tool tồn tại — `AVAILABLE_TOOLS.get(function_name)`.
→ Nếu không tồn tại → trả error (LLM ảo giác tên tool).

**Lớp 2:** Try-except quanh tool call.
→ Nếu tool chạy lỗi → trả error.

**Nếu bỏ cả 2:** LLM ảo giác → crash. Tool lỗi → crash.

### Câu 7: Over-constraint

**Định nghĩa:** Prompt quá chặt → LLM không dám trả lời ngoài phạm vi.

**Nguyên nhân:** LLM có Safety Alignment (thà từ chối còn hơn sai).

**Cách khắc phục:** Thêm quy tắc "TRẢ LỜI TRỰC TIẾP" cho kiến thức chung.

**Ví dụ:**
- Trước: "Trái phiếu là gì?" → "Xin lỗi, tôi chỉ hỗ trợ cổ phiếu."
- Sau: "Trái phiếu là gì?" → "Trái phiếu là một loại chứng khoán nợ..."

---

## Buổi 11–14: Xử lý PDF BCTC thật, Chunking & Đánh giá Baseline RAG

### Câu 1: Vì sao RAG cơ bản (`PyPDFLoader` / `extract_tables()`) thất bại trên BCTC Việt Nam?
- **PDF scan 100%:** Nhiều BCTC đóng dấu scan là ảnh hoàn toàn (`chars = 0`), thư viện đọc text sẽ trả về rỗng.
- **Bảng không kẻ viền & trang ghép đôi:** `extract_tables()` mặc định bỏ sót hoặc cắt nát số (`63.724` thành `6` và `3.724`); báo cáo thường niên hay ghép 2 trang vào 1 tờ PDF ngang.
- **Giải pháp 2 nhánh:** Tự phát hiện trang scan bằng 2 tín hiệu (`chars < 250` **và** diện tích ảnh phủ `>= 75%`). Có text thì dùng `pdfplumber` (`crop` + `extract_text(layout=True)` → Markdown); scan thì dùng `pypdfium2` + Vision LLM kèm bước Python kiểm tra lại tổng kế toán.

### Câu 2: Tại sao không để AI tự tính và tại sao phải kiểm chứng số OCR?
- LLM tính nhẩm dễ sai số lẻ hoặc bịa số khi bảng mờ.
- **Nguyên tắc:** Tách số từ bảng bằng Python (chuẩn hóa dấu `.` hàng nghìn và dấu `(...)` số âm), tính toán bằng Python, rồi kiểm tra đẳng thức kế toán (vd `Mã 200 == 210+220+240+250+260`) để phát hiện lỗi đọc nhầm chữ số.

### Câu 3: Phân biệt Golden Set (`golden_set.json`) và Kho dữ liệu RAG (ChromaDB)
- **ChromaDB:** Chứa **toàn bộ tài liệu** (tất cả các trang) để trả lời mọi câu hỏi thực tế của người dùng.
- **Golden Set:** Chỉ là **bộ đề thi mẫu** (12–30 câu tiêu biểu tự điền đáp án chuẩn, chia riêng tập `held_out`) dùng để **đo điểm trước/sau** mỗi lần sửa chunking, prompt hay thuật toán tìm kiếm — giống unit test cho AI.

### Câu 4: Tại sao cắt chunk theo `chunk_size` cố định lại làm hỏng RAG tài chính?
- Cắt nhỏ mất tên công ty, kỳ báo cáo, đơn vị (`triệu` vs `tỷ`) và tiêu đề cột (`2025` vs `2024`).
- Dữ kiện nằm ở mép cắt (vd dòng 29–32) dễ bị xẻ đôi.
- **Cách xử lý:** Luôn gắn nhãn ngữ cảnh `[Ticker | Trang PDF]` ở đầu chunk, dùng gối đầu dòng (`OVERLAP`), lặp lại dòng đơn vị + header Markdown khi tách bảng, và giữ `k` hợp lý để không kéo chunk nhiễu.

### Câu 5: Nhược điểm của Vector Search thuần (từ kết quả Baseline 6/7 = 86%)
- Vector Search tìm theo *ngữ nghĩa gần đúng*, nên dễ bị trang tóm tắt có cùng từ khóa (vd cùng nhắc *"cổ tức"*) kéo mất top-k, làm trượt bảng số liệu chi tiết ở trang 110 (`GS-009`).
- **Hướng khắc phục (Buổi 15):** Kết hợp thêm **BM25 (tìm từ khóa chính xác)** với Vector Search qua **RRF (Reciprocal Rank Fusion)**.

---

## Hệ Thống Hóa Toàn Bộ Kiến Thức (Giai đoạn 1 → Hết Milestone M2)

> Tài liệu ôn tập theo dự án thực tế: mỗi phần gồm **Khái niệm → File trong dự án → Lỗi đã gặp & cách xử lý → Câu tự kiểm tra trước khi phỏng vấn**.

### Phần 1: Nền tảng Python, Môi trường & Kiểm thử (`backend/`, `tests/`)
1. **Đường dẫn file trên Windows (`pathlib.Path`):**
   - Chuỗi thường `"D:\finance\data"` bị hiểu nhầm `\f`, `\b` là ký tự điều khiển → luôn dùng `/` (`"data/..."`), raw string `r"..."`, hoặc `Path(__file__).resolve().parent`.
   - Lưu file: `Path(...).write_text(..., encoding="utf-8")`; đọc file: `.read_text(encoding="utf-8")`. (Luôn gọi `mkdir(parents=True, exist_ok=True)` trước khi ghi vào thư mục mới.)
2. **Biến môi trường & Bảo mật (`.env`, `.gitignore`):**
   - API key đặt trong `.env` (không hardcode, không commit lên Git nhờ `.gitignore`), đọc qua `load_dotenv(dotenv_path=...)` và `os.getenv(...)`.
   - Cấu hình tên model trong `.env` để provider đổi/gỡ model thì sửa config không cần sửa code.
3. **Unit Test với `pytest` (`tests/test_m2_core.py`):**
   - Tách các hàm xử lý thuần (`parse_vn_number`, `is_scanned_page`, `rrf_merge`, `chunk_markdown_pages`) ra để test **không tốn API mạng** (dùng `SimpleNamespace` giả lập đối tượng trang PDF).
   - Chạy bằng `venv/Scripts/python.exe -m pytest -v tests/test_m2_core.py` (5/5 PASSED).

---

### Phần 2: LLM API, Multi-Model Fallback & Retry (`app/llm/fallback.py`)
1. **Vấn đề thực tế:** Free tier của Gemini hay dính `429 RESOURCE_EXHAUSTED` (hết quota) hoặc `503 UNAVAILABLE` / `Timeout` (quá tải); model miễn phí của Groq/OpenRouter có thể bị gỡ (`404`).
2. **Cách giải quyết bằng LiteLLM + Fallback Chain:**
   - Gọi thống nhất qua `litellm.completion(...)` theo chuỗi `Gemini → Groq → OpenRouter`.
   - **Phân loại lỗi để không retry vô ích:**
     - *Lỗi tạm thời* (`503`, `502`, `504`, `timeout`, `overloaded`): thử lại theo **Exponential Backoff** (`2s → 4s...`).
     - *Lỗi vĩnh viễn / hết quota* (`401`, `404`, `429`): ngắt vòng retry ngay và nhảy sang provider kế tiếp.

---

### Phần 3: Function Calling & Tool chứng khoán (`app/services/stock_service.py`, `app/agents/single_agent.py`)
1. **Nguyên tắc cốt lõi:** LLM không tự biết giá cổ phiếu hôm nay và không được tự bịa số → dùng **Function Calling** để gọi code Python lấy dữ liệu thật từ `vnstock`.
2. **Luồng 2 lượt (Two-turn Function Calling):**
   - Lượt 1: Gửi câu hỏi + `TOOLS_SCHEMA` → LLM trả về tên hàm cần gọi và tham số (`ticker`).
   - Giữa 2 lượt: Code Python chạy tool (`get_stock_price`, `get_company_info`, `get_financial_ratios`).
   - Lượt 2: Trả kết quả JSON của tool cho LLM → LLM diễn đạt câu trả lời cuối.
3. **3 kỹ thuật thực chiến đi kèm:**
   - **Smart Fallback (`is_latest`):** quý mới chưa có BCTC thì lấy quý gần nhất kèm cờ `is_latest` để LLM nói rõ kỳ số liệu.
   - **Defensive Programming (2 lớp):** `AVAILABLE_TOOLS.get(name)` (chống LLM bịa tên hàm) + `try/except` quanh lệnh chạy tool.
   - **Chống Over-constraint:** Cho phép LLM trả lời trực tiếp câu hỏi lý thuyết chung (trái phiếu, P/E là gì) thay vì từ chối máy móc.

---

### Phần 4: Đọc PDF BCTC 2 nhánh (`app/services/pdf_parser.py`, `app/rag/ingest.py`)
1. **Tại sao thư viện mặc định thất bại trên BCTC Việt Nam:**
   - Nhiều doanh nghiệp (FPT 47 trang, VNM Q3/2026 72 trang) công bố bản **PDF scan 100%** → thư viện đọc text trả về `0` ký tự.
   - BCTC có text lại hay **ghép 2 trang ngang** (`94-95`, `216-217`), bảng **không kẻ viền dọc** (`extract_tables()` trả ô rỗng hoặc xẻ đôi số `63.724` → `'6'`, `'3.724'`), và **chữ in đậm giả (`NNăămm ĐĐểể`)**.
2. **Nhánh Text (`pdf_parser.py`):**
   - **Phát hiện trang scan bằng 2 tín hiệu:** `chars < 250` **và** tỷ lệ diện tích ảnh phủ trang `>= 75%` (bắt được cả trang scan có đóng chữ ký số ~100 ký tự, không nhầm trang chuyển mục ít chữ).
   - **Phát hiện trang ghép đôi:** `width / height > 1.15` **và** không có ký tự nào cắt ngang trục giữa `w/2` → `crop()` trái/phải.
   - **Tối ưu hiệu năng `dedupe_chars()`:** Hàm của `pdfplumber` chạy chậm `O(N^2)` (tới ~6s/trang 9.000 ký tự). Chỉ bật `dedupe_chars()` khi trang khớp `FAKE_BOLD_RE` → giảm parse trọn **112 trang từ >200s xuống `46.3s`**.
   - **Chuyển cột thành Markdown Table:** Dùng `extract_text(layout=True)` giữ tọa độ cột + regex nhận diện hàng số (kể cả số âm `(38.706.720)`, phần trăm `-3,2%`) + nối lại tên chỉ tiêu xuống dòng.
3. **Nhánh Scan & Cache Checkpoint (`ingest.py`):**
   - Tính mã băm **`SHA-256`** của file PDF (12 ký tự đầu) làm khóa duy nhất.
   - Kiểm tra `storage/ocr_cache/{hash}_p{page}.md`: có rồi thì đọc 0s/0 token; chưa có mới render ảnh bằng `pypdfium2` → gọi Gemini Vision fallback → lưu cache ngay từng trang (kèm `max_new_ocr` tránh cháy quota).

---

### Phần 5: Adaptive Table Chunking & Chuẩn hóa số (`app/rag/chunker.py`, `app/rag/qa.py`)
1. **Tại sao không cắt bằng `chunk_size=200`:** Cắt mù làm mất tên công ty, kỳ báo cáo, đơn vị (`tỷ` vs `triệu`), tiêu đề cột (`2025` vs `2024`), và trộn lẫn các mã với nhau.
2. **Cách chia chunk tổng quát (trên Markdown chuẩn, không hardcode mã):**
   - **Tách riêng bảng (`| ... |`) và văn xuôi;** giữ khối tiêu đề ngắn (`<= 7` dòng, mỗi dòng `< 120` ký tự) đứng ngay trên bảng đi cùng bảng.
   - **Kế thừa ngữ cảnh chuỗi trang bảng (`active_table_ctx`):** các trang bảng liên tiếp kế thừa tiêu đề mở đầu chương bảng, gặp trang không có bảng thì reset.
   - **Bắt đơn vị (`UNIT_LINE_RE`)** và tìm dòng kẻ `| --- |` linh hoạt (hỗ trợ cả bảng 1 hoặc 2 dòng tiêu đề cột).
   - **Bảng dài > `35` dòng:** chia có gối đầu `4` dòng (`TABLE_ROW_OVERLAP = 4`) và **lặp lại `[Ticker | Trang PDF]`, đơn vị, tiêu đề cột** ở đầu mọi chunk con.
3. **Chuẩn hóa số tài chính (`parse_vn_number`):**
   - Xử lý dấu `**`, `"-"` → `0.0`, số âm `(...)` hoặc `-`, dấu `.` hàng nghìn và dấu `,` thập phân (`54.248.830,50` → `54248830.5`, tuyệt đối không xóa bừa cả `.` lẫn `,` kẻo sai gấp 100 lần).

---

### Phần 6: Vector DB, BM25 (`pyvi`) & Hybrid Search RRF (`app/rag/retriever.py`)
1. **Tách Ingestion (Offline) khỏi Query (Online):**
   - `ingest_chunks()` chạy 1 lần, lưu vĩnh viễn ChromaDB + `chunks.json` tại `storage/rag_index/`.
   - Gemini Embedding Free Tier giới hạn `100 req/phút` → nạp theo lô `EMBED_BATCH_SIZE = 50` và tự đợi retry khi chạm `429`.
   - `HybridRetriever()` đọc từ ổ cứng (`< 1s`), hỗ trợ lọc cứng theo `ticker` cho bài toán nhiều công ty.
2. **Tại sao cần cả Vector Search lẫn BM25 (`pyvi`):**
   - **Vector Search (`gemini-embedding-001`):** hiểu *ngữ nghĩa*, cứu được tiếng lóng (*"50 tỏi"* ↔ *"50 tỷ"*), câu không dấu, từ đồng nghĩa — nhưng dễ bị trang tóm tắt giống nghĩa đánh lạc hướng và luôn trả về "chunk gần nhất" dù câu hỏi ngoài phạm vi.
   - **BM25 (`BM25Okapi` + `ViTokenizer` từ `pyvi`):** `ViTokenizer` nối từ ghép tiếng Việt (`chi_trả`, `cổ_tức`, `tăng_trưởng`) giúp bắt *đúng từ khóa chuyên ngành / tên chuẩn mực*.
3. **Hợp nhất kết quả bằng RRF (`rrf_merge`):**
   - Gắn chung 1 mã **`cid` (`0..N-1`)** cho mỗi chunk ở cả ChromaDB lẫn `chunks.json`.
   - Lấy `pool_k = 12` từ mỗi bên, cộng điểm `score[cid] += 1 / (60 + rank)` → chọn top `k = 4`.

---

### Phần 7: Guardrails, Citation & Đánh giá bằng Golden Set (`app/rag/qa.py`, `tests/golden/golden_set.json`)
1. **Prompt Guardrails trong `SYSTEM_PROMPT`:**
   - **Chống Prompt Injection:** tách luật ở `role: "system"`, bọc dữ liệu PDF trong `<context>...</context>` ở `role: "user"`.
   - **Chống ảo giác & sai đơn vị:** giữ nguyên con số và đơn vị gốc (tránh lỗi LLM đọc `60,919 tỷ` thành `60,9 tỷ` hoặc đổi sai `9.414 tỷ ≈ 9.414 triệu`), không trộn 2 bảng khác chuẩn/kỳ, bắt buộc trích `[Trang PDF X]`.
   - **Cơ chế từ chối:** ngoài `<context>` phải trả lời `"Không có trong Báo cáo tài chính."`.
2. **Đánh giá định lượng (`golden_set.json`):**
   - Phân biệt **Kho dữ liệu (ChromaDB chứa đủ 112 trang)** vs **Golden Set (12 câu đề thi mẫu đủ 6 loại + 3 câu `held_out` giữ kín)**.
   - **Kết quả đo thật trên trọn 112 trang VNM (`416` chunks) + FPT (`417` chunks):**
     - `k=1, 2`: Vector **44% (4/9)** → Hybrid **78% (7/9)** (**+34%**)
     - `k=4`: Vector **78% (7/9)** → Hybrid **89% (8/9)** *(đạt 2/2 câu `held_out` retrieval `GS-006`, `GS-008`)*
   - **Giới hạn đã nhận diện (để giải quyết ở GĐ3):** Câu ghép 2 ý từ 2 bảng (`GS-009`: *"cổ tức VÀ lợi nhuận thuần"*) cần **Query Decomposition** (tách thành 2 câu truy vấn nhỏ ở bước Router).