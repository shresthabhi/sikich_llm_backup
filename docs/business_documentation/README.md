# Sikich Assistant Business Documentation Hub

Comprehensive business-oriented documentation for the Sikich Assistant. Learn what the system does, how to use it, what happens behind the scenes, and how to customize it for your needs.

---

## 📖 Quick Start

### For First-Time Users
1. **Understand the System**: [System Overview](system_overview.md)
2. **Learn How to Upload**: [Document Upload Process](processes/document_upload.md)
3. **Learn How to Search**: [AI Question Answering](processes/ai_question_answering.md)
4. **Learn How to Generate Docs**: [Document Generation](processes/document_generation.md)

### For Business Managers
- **How things work behind the scenes**: [Backend Operations Guide](backend_operations/README.md)
- **What information is collected**: [Metadata & Tagging](backend_operations/metadata_and_tagging.md)
- **Complete system timeline**: [Workflow Timeline](backend_operations/workflow_timeline.md)

### For Customization & Configuration
- **Change system settings**: [Configuration Guide](configuration_and_settings/README.md)
- **Customize AI behavior**: [AI Model Settings](configuration_and_settings/ai_model_settings.md)
- **Fine-tune AI responses**: [Prompt Customization](configuration_and_settings/prompt_customization.md)

---

## 🏗️ System Architecture

- [System Overview](system_overview.md): Executive summary and capabilities overview

---

## 👤 User Processes
Detailed explanations of how to use each feature.

### Uploading & Managing Documents
- [Document Upload](processes/document_upload.md) — How to upload files
- [Document Upload Live Progress](processes/document_upload_live_progress.md) — Real-time upload progress
- [File Management](processes/file_management.md) — Delete, organize, tag documents

### Searching & Getting Answers
- [AI Question Answering](processes/ai_question_answering.md) — Ask questions, get answers with citations
- [AI Agent Mode](processes/ai_agent_mode.md) — Multi-step reasoning for complex questions
- [Advanced Search](processes/advanced_search.md) — Fine-tune search results

### Creating Documents
- [Document Generation](processes/document_generation.md) — Auto-generate documents from templates

### Advanced Features
- [Knowledge Graph](processes/knowledge_graph.md) — Understand relationships between documents
- [Document Reprocessing](processes/document_reprocessing.md) — Re-analyze documents with improved algorithms
- [Anonymization](processes/anonymization.md) — Protect sensitive information
- [Background Jobs](processes/background_jobs.md) — Long-running operations

---

## 🔧 Backend Operations
**Non-technical explanations of what happens behind the scenes.**

Complete guide: [Backend Operations Hub](backend_operations/README.md)

Key topics:
- [File Upload Operations](backend_operations/file_upload_operations.md) — From upload to ready for search
- [Chunking & Indexing](backend_operations/chunking_and_indexing.md) — Making documents searchable
- [Metadata & Tagging](backend_operations/metadata_and_tagging.md) — Organizing and finding documents
- [Data Enrichment](backend_operations/data_enrichment.md) — AI-generated insights
- [Search & Retrieval](backend_operations/search_and_retrieval.md) — How search finds answers
- [Workflow Timeline](backend_operations/workflow_timeline.md) — When everything happens and timing

---

## 📚 Core Concepts
Explanations of core concepts and underlying principles.

- [Deduplication](concepts/deduplication.md) — Avoiding duplicate documents
- [Smart Chunking](concepts/smart_chunking.md) — Breaking documents intelligently
- [Enrichment Pipeline](concepts/enrichment_pipeline.md) — Adding AI insights
- [Document Metadata](concepts/document_metadata.md) — Document information
- [OCR and Document Intelligence](concepts/ocr_and_document_intelligence.md) — Reading scanned documents
- [Security and Storage](concepts/security_and_storage.md) — Data protection

---

## ⚙️ Configuration & Settings
**How to customize the system — every setting listed here maps to real code.**

Complete guide: [Configuration & Settings Hub](configuration_and_settings/README.md)

Key topics:
- [Environment Variables Reference](configuration_and_settings/environment_variables.md) — Every `.env` variable, defaults, and what it controls
- [Retrieval & Search Tuning](configuration_and_settings/retrieval_tuning.md) — The five `RETRIEVAL_*` variables
- [Agent Prompt Customization](configuration_and_settings/prompt_customization.md) — How to edit prompts in `core/agent/prompts.py`
- [Anonymization Configuration](configuration_and_settings/anonymization_configuration.md) — Anonymization env vars + name tables
- [Enrichment Text Limits](configuration_and_settings/enrichment_limits.md) — Summary and entity extraction character limits
- [Optional Services](configuration_and_settings/optional_services.md) — Graph DB, Cohere, Document Intelligence
- [Logging & Observability](configuration_and_settings/logging_and_observability.md) — Log level, agent trace level
- [Template Configuration](configuration_and_settings/template_configuration.md) — Document generation templates

---

## 🚀 Capabilities
Descriptions of specific features and capabilities.

- [AI Tools Reference](capabilities/ai_tools_reference.md) — Available AI tools and how to use them
- [Template System](capabilities/template_system.md) — Document templates
- [PPT Generation](capabilities/ppt_generation.md) — PowerPoint generation

---

## 📖 Using This Documentation

### Navigation Tips

- **Blue links** → Links to other documentation
- **Code blocks** → Configuration examples, commands
- **Diagrams** → Visual explanations (Mermaid)
- **Tables** → Quick reference information
- **Callout boxes** → Important notes and tips

### Finding What You Need

**"I want to..."**

| Goal | Go Here |
|------|---------|
| Learn the basics | [System Overview](system_overview.md) |
| Upload documents | [Document Upload](processes/document_upload.md) |
| Ask questions | [AI Question Answering](processes/ai_question_answering.md) |
| Generate documents | [Document Generation](processes/document_generation.md) |
| Understand the system | [Backend Operations](backend_operations/README.md) |
| Change settings | [Configuration Guide](configuration_and_settings/README.md) |
| Improve AI responses | [Agent Prompt Customization](configuration_and_settings/prompt_customization.md) |
| Tune search behavior | [Retrieval & Search Tuning](configuration_and_settings/retrieval_tuning.md) |
| Find every env var | [Environment Variables Reference](configuration_and_settings/environment_variables.md) |

---

## 🆘 Getting Help

- **Something not working?** Check the "What Can Go Wrong" section in relevant process guide
- **Want to customize something?** See Configuration & Settings guides
- **Don't understand something?** Look for diagrams and analogies in the documentation
- **Need IT/Admin help?** See Administrator Settings
