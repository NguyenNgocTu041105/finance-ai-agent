# 🧠 LANGCHAIN CHEAT SHEET (Dành cho dự án Finance AI)

> Mỗi khi quên cú pháp, chỉ cần mở file này ra copy-paste.

## 1. Đọc File (Document Loader)
```python
# Đọc file Text
from langchain_community.document_loaders import TextLoader
loader = TextLoader("file.txt", encoding="utf-8")
docs = loader.load()

# Đọc file PDF (Dùng cho BCTC sắp tới)
from langchain_community.document_loaders import PyPDFLoader
loader = PyPDFLoader("bctc.pdf")
docs = loader.load()

## 2. Cắt nhỏ văn bản (Text Splitter)
python
from langchain_text_splitters import RecursiveCharacterTextSplitter
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,      # Độ dài mỗi đoạn
    chunk_overlap=50     # Độ trùng lặp giữa các đoạn
)
chunks = text_splitter.split_documents(docs)

## 3. Tạo Embeddings (Chuyển chữ thành số)
python
from langchain_google_genai import GoogleGenerativeAIEmbeddings
# Tuyệt đối không dùng text-embedding-004 nữa, nó bị khai tử rồi
embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")
## 4. Lưu vào Vector Database (ChromaDB)
python
from langchain_chroma import Chroma
vectorstore = Chroma.from_documents(
    documents=chunks,
    embedding=embeddings,
    persist_directory="./storage/chroma_db"
)
## 5. Tạo Retriever (Công cụ tìm kiếm)
python
# k=2 nghĩa là lấy ra 2 đoạn văn bản giống nhất với câu hỏi
retriever = vectorstore.as_retriever(search_kwargs={"k": 2})
## 6. Ghép nối và Gọi LLM (LCEL Chain)
python
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser

# Khởi tạo LLM
llm = ChatGoogleGenerativeAI(model="gemini-3.8-flash", temperature=0)

# Tạo Prompt Template
prompt = PromptTemplate(
    template="Dựa vào văn bản sau: {context}\nTrả lời câu hỏi: {question}",
    input_variables=["context", "question"]
)

# Nối chuỗi (LCEL)
chain = prompt | llm | StrOutputParser()

# Thực thi
ket_qua = chain.invoke({"context": "đoạn văn bản...", "question": "câu hỏi..."})