# Azure RAG Project - Summary

## Overview
This is an **Enhanced Retrieval-Augmented Generation (RAG)** system built on Microsoft Azure, designed for enterprise document-based question answering. The system allows users to upload multiple documents in various formats, track file metadata, prevent duplicates, and get AI-powered answers with source attribution.

---

## Project Purpose
Build an enterprise-grade AI assistant that can:
1. Ingest multiple documents in 7+ formats (PDF, Word, Excel, PowerPoint, images, text)
2. Track file metadata with deduplication and tagging
3. Create searchable vector embeddings of document content
4. Answer user questions with source attribution
5. Provide file management capabilities (list, filter, delete)
6. Maintain clean architecture with separated UI and business logic

---

## Architecture

### Tech Stack
- **Frontend:** Streamlit (Python web UI framework)
- **Storage:** Azure Blob Storage (document persistence)
- **Metadata Store:** Azure Table Storage (file metadata & deduplication)
- **Vector Database:** Azure AI Search (semantic search)
- **Embeddings:** Azure OpenAI Embeddings (text-embedding-3-large)
- **LLM:** Azure OpenAI Chat (GPT-based model)
- **Orchestration:** LangChain (document loading & text splitting)
- **Architecture:** Clean separation (core/ for logic, app.py for UI)

### Data Flow
```
Multi-File Upload → Deduplication Check → Azure Blob Storage →
Multi-Format Loading → Document Chunking → Metadata Storage (Table) →
Vector Embeddings → Azure AI Search → Query →
Vector Search (k=3) → Context Retrieval → LLM Generation →
Answer + Source Attribution
```

---

## Project Structure

### Core Architecture
```
Project_v1/
├── core/                       # Business Logic (NEW)
│   ├── __init__.py            # Package exports
│   ├── orchestrator.py        # Enhanced RAG orchestrator (400+ lines)
│   ├── metadata_manager.py   # Azure Table Storage operations
│   ├── file_processor.py     # Multi-format file handling
│   └── deduplication.py      # SHA-256 hash & duplicate detection
├── ui/                         # UI Components (reserved)
│   └── __init__.py
├── app.py                      # Streamlit UI (UI-ONLY, 230 lines)
├── .env                        # Environment configuration
├── requirements.txt            # Python dependencies
├── SESSION_LOG.md             # Detailed troubleshooting history
└── PROJECT_SUMMARY.md         # This file
```

### Key Files

1. **`app.py`** - Streamlit UI (UI-ONLY CODE)
   - Multi-file upload with tag support
   - Chat interface with source attribution
   - File management tab (list, filter, delete)
   - Duplicate file handling dialogs
   - **NO business logic** - pure UI code

2. **`core/orchestrator.py`** - Main Business Logic
   - `EnhancedAzureRAGOrchestrator` class
   - Multi-file batch processing
   - Deduplication and metadata management
   - Query handling with source extraction
   - File deletion across all storage

3. **`core/metadata_manager.py`** - Metadata Operations
   - Azure Table Storage integration
   - CRUD operations for file metadata
   - Tag management and filtering
   - Automatic table creation

4. **`core/file_processor.py`** - Multi-Format Support
   - Handles PDF, Word, Excel, PowerPoint, images, text
   - UnstructuredLoader with format-specific fallbacks
   - File type detection
   - Placeholder for auto-conversion

5. **`core/deduplication.py`** - Duplicate Detection
   - SHA-256 hash calculation
   - Streaming hash for large files
   - Duplicate lookup via metadata

6. **`.env`** - Environment Configuration
   - Azure OpenAI credentials
   - Azure Search credentials
   - Azure Storage connection string
   - **NEW:** Azure Table Storage table name

7. **`requirements.txt`** - Dependencies
   - **NEW:** azure-data-tables, unstructured, python-magic-bin, filetype, pdf2image, pytesseract

8. **`SESSION_LOG.md`** - Complete History
   - Issue 1-4: Initial bug fixes
   - **Issue 5:** Enhanced RAG system implementation (detailed)

9. **`PROJECT_SUMMARY.md`** - This File
   - Architecture overview
   - Setup and usage instructions

---

## Key Components

### 1. EnhancedAzureRAGOrchestrator (core/orchestrator.py)
Main business logic class - ALL RAG operations coordinated here.

**Initialization:**
- Azure OpenAI Embeddings (text-embedding-3-large)
- Azure AI Search vector store connection
- Azure Chat LLM (temperature=0)
- RecursiveCharacterTextSplitter (1000 chars, 150 overlap)
- Blob Storage client
- Metadata manager, file processor, deduplication service

**Key Methods:**
- `ingest_and_index(files, tags)` - Multi-file batch processing with deduplication
- `ask(query)` - Query with source attribution (returns answer + sources)
- `delete_file(file_hash)` - Remove from blob, vector store, metadata
- `list_files(tags)` - Retrieve file list with optional tag filtering
- `process_single_duplicate()` - Handle duplicate file actions

### 2. FileMetadataManager (core/metadata_manager.py)
Azure Table Storage integration for file metadata.

**Schema:**
- PartitionKey: file_hash (SHA-256)
- RowKey: upload_timestamp
- Fields: filename, size, type, tags (JSON), blob_name, chunk_ids (JSON), status

**Operations:**
- `save_metadata()` - Insert/update file metadata
- `get_file_by_hash()` - Retrieve by hash (deduplication check)
- `list_all_files(tags)` - List with optional tag filtering
- `delete_file()` - Remove metadata
- `update_tags()` - Modify file tags

### 3. MultiFormatProcessor (core/file_processor.py)
Handles 7+ document formats with appropriate loaders.

**Supported Formats:**
- PDF → UnstructuredLoader + PyPDFLoader fallback
- Word (.docx, .doc) → UnstructuredWordDocumentLoader
- Excel (.xlsx, .xls) → UnstructuredExcelLoader
- PowerPoint (.pptx, .ppt) → UnstructuredPowerPointLoader
- Text (.txt, .md, .csv) → TextLoader
- Images (.png, .jpg, .jpeg) → UnstructuredImageLoader with OCR

### 4. DeduplicationService (core/deduplication.py)
SHA-256 hash-based duplicate detection.

**Methods:**
- `calculate_hash()` - Generate SHA-256 for file contents
- `calculate_hash_streaming()` - Memory-efficient hashing for large files
- `check_duplicate()` - Returns (is_duplicate, existing_metadata)

### 5. Document Ingestion Pipeline
```
Multi-File Upload → Hash Calculation → Duplicate Check →
(if new) Blob Upload → Format Detection → Document Loading →
Metadata Enrichment → Chunking → Vector Indexing →
Metadata Storage → Cleanup
```

**Chunking Strategy:**
- Chunk Size: 1000 characters
- Chunk Overlap: 150 characters
- Method: RecursiveCharacterTextSplitter
- Custom metadata: document_id, file_hash, original_filename, upload_timestamp

### 6. Query Pipeline with Source Attribution
```
User Question → Vector Similarity Search (k=3) →
Context Building → Prompt Formatting → LLM Generation →
Source Extraction → Return (answer, sources)
```

**Retrieval Settings:**
- Top K: 3 (retrieves 3 most relevant chunks)
- Temperature: 0 (factual, deterministic responses)
- Search Method: Direct similarity_search() (bypasses as_retriever bug)

---

## Environment Variables Required

The `.env` file must contain:

```env
# Azure OpenAI
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_API_KEY=your-api-key
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-ada-002
AZURE_OPENAI_CHAT_DEPLOYMENT=gpt-4

# Azure AI Search
AZURE_SEARCH_ENDPOINT=https://your-search.search.windows.net
AZURE_SEARCH_KEY=your-search-key
AZURE_SEARCH_INDEX_NAME=your-index-name

# Azure Storage
AZURE_STORAGE_CONNECTION_STRING=DefaultEndpointsProtocol=https;...
AZURE_STORAGE_CONTAINER=your-container-name

# Azure Table Storage (NEW)
AZURE_METADATA_TABLE_NAME=file_metadata
```

---

## Setup Instructions

### First Time Setup
```bash
# 1. Clone/navigate to project directory
cd "/Users/abhinavshresth/Documents/Personal/Boston University/Courses/DBI/Sikich/Project_v1"

# 2. Create virtual environment (if not exists)
python3 -m venv .venv

# 3. Activate virtual environment
source .venv/bin/activate  # macOS/Linux
# OR
.venv\Scripts\activate     # Windows

# 4. Install dependencies
pip install -r requirements.txt

# 5. Configure environment variables
# Edit .env file with your Azure credentials

# 6. Run the application
streamlit run app.py
```

### Running the Application

**Streamlit UI (Recommended):**
```bash
source .venv/bin/activate
streamlit run app.py
```

**Command Line Interface:**
```bash
source .venv/bin/activate
python rag_orchestrator.py
```

---

## Usage Guide

### 1. Multi-File Document Upload
- **Sidebar:** "Upload documents" section
- **Formats:** PDF, Word, Excel, PowerPoint, Images, Text
- **Features:**
  - Select multiple files at once
  - Add tags (comma-separated) for organization
  - Click "Upload & Index"
- **Deduplication:**
  - If duplicate detected, dialog appears
  - Options: Skip / Update tags / Force re-index
- **Confirmation:** Success/failure count with details

### 2. Asking Questions with Sources
- **Tab 1:** Chat interface
- Type questions in chat input
- **Response includes:**
  - AI-generated answer
  - Source attribution (expandable)
  - For each source: filename, page, text snippet
- Chat history preserved in session

### 3. File Management
- **Tab 2:** File Management
- **Features:**
  - View all uploaded files in table
  - Filter by tags
  - See metadata (filename, size, type, upload date, tags)
  - Delete files (removes from all storage locations)

### 4. Best Practices
- Use tags to organize files by project/category
- Upload domain-specific documents for better accuracy
- Check "Sources" section to verify answer provenance
- Use file management to clean up outdated documents
- Ask specific questions rather than broad queries

---

## Technical Details

### Dependencies (Key Packages)

**Core:**
- `streamlit` - Web UI framework
- `langchain` - RAG orchestration
- `langchain-openai` - Azure OpenAI integration
- `langchain-community` - Vector stores and document loaders
- `langchain-text-splitters` - Text chunking
- `python-dotenv` - Environment variable management

**Azure Services:**
- `azure-storage-blob` - Blob Storage SDK
- `azure-data-tables` - **NEW:** Table Storage SDK for metadata
- `azure-search-documents` - AI Search SDK

**Document Processing:**
- `pypdf` - PDF parsing
- `unstructured[all-docs]` - **NEW:** Multi-format document loading
- `python-magic-bin` - **NEW:** File type detection
- `filetype` - **NEW:** MIME type detection
- `pdf2image` - **NEW:** Image to PDF conversion support
- `pytesseract` - **NEW:** OCR for images

**Utilities:**
- `pandas` - DataFrame for file list display

### Python Version
- **Required:** Python 3.12.8
- **Environment:** Virtual environment (`.venv/`)

### LangChain Components Used
- `AzureOpenAIEmbeddings` - Text vectorization
- `AzureChatOpenAI` - LLM for generation
- `AzureSearch` - Vector database
- `PyPDFLoader` - PDF document loading (fallback)
- `UnstructuredFileLoader` - Multi-format document loading
- `UnstructuredWordDocumentLoader` - Word documents
- `UnstructuredPowerPointLoader` - PowerPoint slides
- `UnstructuredExcelLoader` - Excel spreadsheets
- `UnstructuredImageLoader` - Images with OCR
- `TextLoader` - Plain text files
- `RecursiveCharacterTextSplitter` - Text chunking
- `PromptTemplate` - Prompt formatting (langchain_classic)

---

## Common Issues & Solutions

### Issue: ModuleNotFoundError
**Problem:** `No module named 'azure.storage'`
**Solution:** Activate virtual environment before running
```bash
source .venv/bin/activate
streamlit run app.py
```

### Issue: Azure Authentication Errors
**Problem:** Invalid credentials or endpoints
**Solution:** Verify all values in `.env` file match Azure portal settings

### Issue: No Documents Retrieved
**Problem:** Queries return "I don't know"
**Solution:**
- Ensure documents are uploaded and indexed
- Check Azure AI Search index has data
- Verify embedding deployment is active

---

## Current Features (Implemented)
✅ Multi-file batch upload (7+ formats)
✅ SHA-256 deduplication with user choice
✅ Azure Table Storage for metadata
✅ Source attribution in chat responses
✅ File management UI (list, filter by tags, delete)
✅ Clean architecture (UI/logic separation)
✅ Tag-based file organization

## Future Enhancement Ideas
- **High Priority:**
  - Auto-conversion for unsupported file types
  - Improved vector store deletion mechanism
  - File size limits with progress bars
  - Chunked upload for large files

- **Medium Priority:**
  - User authentication (Azure AD)
  - Access control and permissions
  - Advanced search (faceted, date range)
  - Analytics dashboard (usage metrics)

- **Low Priority:**
  - Multi-language support
  - Webhooks and notifications
  - Document version control
  - Collaborative annotations

---

## Contact & Resources
- **Project Location:** `/Users/abhinavshresth/Documents/Personal/Boston University/Courses/DBI/Sikich/Project_v1`
- **Course:** Boston University - DBI
- **Company:** Sikich
- **Documentation:** See `SESSION_LOG.md` for troubleshooting history

---

## Quick Reference Commands

```bash
# Activate environment
source .venv/bin/activate

# Run Streamlit app
streamlit run app.py

# Run CLI version
python rag_orchestrator.py

# Install/update dependencies
pip install -r requirements.txt

# Check installed packages
pip list

# Deactivate environment
deactivate
```

---

## Version History

**v2.0** (2026-01-12) - Enhanced RAG System
- Multi-file batch upload with 7+ format support
- Deduplication with SHA-256 hashing
- Azure Table Storage for metadata
- Source attribution in responses
- File management UI
- Clean architecture refactoring

**v1.0** (2026-01-02) - Initial RAG System
- Single PDF upload
- Basic chat interface
- Azure integration (OpenAI, Search, Blob Storage)
- Bug fixes for LangChain compatibility

---

**Last Updated:** 2026-01-12
**Status:** Production-ready with enhanced features
