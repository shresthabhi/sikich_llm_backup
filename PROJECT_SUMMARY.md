# Azure RAG Project - Summary

## Overview
This is a **Retrieval-Augmented Generation (RAG)** system built on Microsoft Azure, designed for document-based question answering. The system allows users to upload PDF documents, which are then indexed and searchable through natural language queries.

---

## Project Purpose
Build an AI assistant that can:
1. Ingest PDF documents into cloud storage
2. Create searchable vector embeddings of document content
3. Answer user questions based on uploaded documents
4. Provide accurate, context-aware responses using Azure OpenAI

---

## Architecture

### Tech Stack
- **Frontend:** Streamlit (Python web UI framework)
- **Storage:** Azure Blob Storage (document persistence)
- **Vector Database:** Azure AI Search (semantic search)
- **Embeddings:** Azure OpenAI Embeddings (text-embedding-ada-002)
- **LLM:** Azure OpenAI Chat (GPT-based model)
- **Orchestration:** LangChain (RAG pipeline management)

### Data Flow
```
PDF Upload → Azure Blob Storage → Document Chunking →
Vector Embeddings → Azure AI Search → Query →
Vector Search → Context Retrieval → LLM Generation → Answer
```

---

## Project Structure

### Files
1. **`app.py`** - Main Streamlit application
   - Web-based UI for document upload and chat
   - Handles file ingestion and user queries
   - Provides visual feedback and chat history

2. **`rag_orchestrator.py`** - Command-line RAG system
   - Terminal-based alternative to the web UI
   - Same RAG functionality without Streamlit
   - Useful for testing and automation

3. **`.env`** - Environment configuration (credentials)
   - Azure OpenAI API keys and endpoints
   - Azure Search credentials
   - Azure Storage connection strings

4. **`requirements.txt`** - Python dependencies
   - All required packages with versions
   - Generated via `pip freeze`

5. **`SESSION_LOG.md`** - Troubleshooting log
   - Documents bug fixes and investigations
   - Step-by-step resolution records

6. **`PROJECT_SUMMARY.md`** - This file
   - High-level project overview
   - Quick reference for new sessions

---

## Key Components

### 1. AzureRAGOrchestrator Class (app.py:16)
Main orchestration class that coordinates all RAG operations.

**Initialization:**
- Sets up Azure OpenAI Embeddings
- Connects to Azure AI Search vector store
- Initializes Azure Chat LLM

**Key Methods:**
- `ingest_and_index(uploaded_file)` - Processes and indexes documents
- `ask(query)` - Handles user queries through RAG pipeline

### 2. Document Ingestion Pipeline (app.py:45-79)
```
Upload → Blob Storage → PDF Parsing → Chunking → Vectorization → Indexing
```

**Chunking Strategy:**
- Chunk Size: 1000 characters
- Chunk Overlap: 150 characters
- Method: RecursiveCharacterTextSplitter

### 3. Query Pipeline (app.py:81-102)
```
User Question → Vector Search (top 3) → Context Retrieval →
Prompt Template → LLM Generation → Answer
```

**Retrieval Settings:**
- Top K: 3 (retrieves 3 most relevant chunks)
- Temperature: 0 (factual, deterministic responses)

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

### 1. Document Upload
- Use sidebar "Upload a PDF" section
- Click "Upload & Index" button
- Wait for processing confirmation
- Documents are stored in Azure Blob + indexed in AI Search

### 2. Asking Questions
- Type questions in the main chat interface
- System retrieves relevant document chunks
- AI generates answers based on context
- Chat history is maintained in session

### 3. Best Practices
- Upload domain-specific documents for better accuracy
- Ask specific questions rather than broad queries
- Questions should relate to uploaded content
- System will indicate if it doesn't know the answer

---

## Technical Details

### Dependencies (Key Packages)
- `streamlit` - Web UI framework
- `langchain` - RAG orchestration
- `langchain-openai` - Azure OpenAI integration
- `langchain-community` - Vector stores and loaders
- `azure-storage-blob` - Azure Blob Storage SDK
- `azure-search-documents` - Azure AI Search SDK
- `pypdf` - PDF parsing
- `python-dotenv` - Environment variable management

### Python Version
- **Required:** Python 3.12.8
- **Environment:** Virtual environment (`.venv/`)

### LangChain Components Used
- `AzureOpenAIEmbeddings` - Text vectorization
- `AzureChatOpenAI` - LLM for generation
- `AzureSearch` - Vector database
- `PyPDFLoader` - Document loading
- `RecursiveCharacterTextSplitter` - Text chunking
- `RetrievalQA` - RAG chain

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

## Future Enhancement Ideas
- Support for multiple file formats (Word, Excel, text)
- Document management (view, delete uploaded files)
- Source citation in responses
- Multi-language support
- Advanced filtering and metadata search
- User authentication and document access control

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

**Last Updated:** 2026-01-02
**Status:** Active and functional
