"""Service for file ingestion and indexing operations"""

import os
import uuid
import json
import tempfile
from datetime import datetime
from typing import List, Dict, Optional, Callable, Any
from langchain_community.vectorstores import AzureSearch
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .base_service import BaseService
from ..llm import LLMProvider
from ..models.metadata import FileMetadata
from ..repositories import MetadataRepository, BlobRepository
from ..repositories.graph_repository import GraphRepository
from ..processing.file_processor import MultiFormatProcessor
from ..processing.deduplication import DeduplicationService


class IngestService(BaseService):
    """
    Handles file upload, processing, and indexing operations.

    Responsibilities:
    - File upload to blob storage
    - Document processing (multi-format loading)
    - Text chunking and embedding
    - Vector store indexing
    - Metadata management
    - Deduplication handling
    """

    def __init__(
        self,
        metadata_repo: MetadataRepository,
        blob_repo: BlobRepository,
        vector_store: AzureSearch,
        text_splitter,  # RecursiveCharacterTextSplitter or SmartChunker
        file_processor: MultiFormatProcessor,
        dedup_service: DeduplicationService,
        llm_provider: LLMProvider,
        graph_repo: Optional[GraphRepository] = None,
        search_client: Optional[Any] = None,
        name_list_service=None,
    ):
        super().__init__("ingest_service")

        self.metadata_repo = metadata_repo
        self.blob_repo = blob_repo
        self.vector_store = vector_store
        self.text_splitter = text_splitter
        self.file_processor = file_processor
        self.dedup_service = dedup_service
        self.llm_provider = llm_provider
        self.graph_repo = graph_repo
        self.search_client = search_client
        self.name_list_service = name_list_service

    def _patch_chunk_field(self, chunk_ids: list, field_name: str, value: str) -> None:
        """Patch a top-level field on indexed chunks in Azure AI Search."""
        if not self.search_client or not chunk_ids:
            return
        try:
            batch = [{"id": cid, field_name: value, "@search.action": "merge"} for cid in chunk_ids]
            for i in range(0, len(batch), 500):
                self.search_client.upload_documents(documents=batch[i:i+500])
            self.logger.debug(f"Patched {field_name}={value} on {len(chunk_ids)} chunks")
        except Exception as e:
            self.logger.warning(f"Failed to patch {field_name} field: {e}")

    def _patch_anonymization_field(self, chunk_ids: list, is_anonymized: str) -> None:
        """Patch the top-level 'is_anonymized' field on indexed chunks."""
        if not self.search_client or not chunk_ids:
            return
        try:
            batch = [{"id": cid, "is_anonymized": is_anonymized, "@search.action": "merge"} for cid in chunk_ids]
            for i in range(0, len(batch), 500):
                self.search_client.upload_documents(documents=batch[i:i+500])
            self.logger.debug(f"Patched is_anonymized={is_anonymized} on {len(chunk_ids)} chunks")
        except Exception as e:
            self.logger.warning(f"Failed to patch is_anonymized field: {e}")

    def ingest_and_index(
        self,
        uploaded_files: List,
        tags: List[str] = None,
        progress_callback: Optional[Callable[[int, int, str], Optional[bool]]] = None
    ) -> Dict:
        """
        Process and index multiple files with deduplication.

        Args:
            uploaded_files: List of uploaded file objects from Streamlit
            tags: Optional list of tags to apply to all files
            progress_callback: Optional callback function(current, total, status_message)
                             Returns False to cancel processing

        Returns:
            Dictionary with results:
            {
                'processed': int,
                'skipped': int,
                'failed': int,
                'details': List[str],
                'duplicates': List[Dict]  # Files that need user decision
            }
        """
        self._log_operation_start("ingest_and_index", file_count=len(uploaded_files) if isinstance(uploaded_files, list) else 1)

        results = {
            'processed': 0,
            'skipped': 0,
            'failed': 0,
            'details': [],
            'duplicates': [],
            'name_conflicts': []
        }

        # Handle single file or list of files
        if not isinstance(uploaded_files, list):
            uploaded_files = [uploaded_files]

        total_files = len(uploaded_files)

        for idx, file in enumerate(uploaded_files, 1):
            if file is None:
                continue

            # Progress update with cancellation check
            if progress_callback:
                should_continue = progress_callback(idx, total_files, f"Processing {file.name}...")
                if should_continue is False:
                    self.logger.warning(f"Upload cancelled by user at file {idx}/{total_files}")
                    results['details'].append(f"⚠️ Upload cancelled after processing {idx-1}/{total_files} files")
                    break

            try:
                # Process single file
                file_result = self._process_single_file(
                    file, tags, idx, total_files, progress_callback
                )

                # Update results based on file_result
                if file_result['status'] == 'processed':
                    results['processed'] += 1
                    results['details'].append(file_result['message'])
                elif file_result['status'] == 'duplicate':
                    results['duplicates'].append(file_result['data'])
                    results['skipped'] += 1
                elif file_result['status'] == 'name_conflict':
                    results['name_conflicts'].append(file_result['data'])
                    results['skipped'] += 1
                elif file_result['status'] == 'cancelled':
                    results['details'].append(file_result['message'])
                    break
                elif file_result['status'] == 'failed':
                    results['failed'] += 1
                    results['details'].append(file_result['message'])

            except Exception as e:
                self.logger.error(f"[{idx}/{total_files}] Error processing {file.name}: {str(e)}", exc_info=True)
                results['failed'] += 1
                results['details'].append(f"❌ {file.name}: {str(e)}")

        self._log_operation_end(
            "ingest_and_index",
            success=True,
            processed=results['processed'],
            skipped=results['skipped'],
            failed=results['failed']
        )

        return results

    def _process_single_file(
        self,
        file,
        tags: List[str],
        idx: int,
        total_files: int,
        progress_callback: Optional[Callable],
        step_callback: Optional[Callable] = None,
        skip_conflict_check: bool = False,
    ) -> Dict:
        """
        Process a single file through the ingestion pipeline.

        Args:
            step_callback: Optional callable(filename, step_id, state, message)
                           state is "start" or "done". Called around each major step.
            skip_conflict_check: When True, bypass the same-filename conflict
                           detection (used by the Replace flow, which already
                           knows it is overwriting an existing document).
        """
        tmp_path = None
        blob_name = None

        def _cb(step: str, state: str, message: str) -> None:
            if step_callback:
                try:
                    step_callback(file.name, step, state, message)
                except Exception:
                    pass

        try:
            # 0. Reject empty files up front — every 0-byte file shares one hash,
            #    so without this guard the second empty upload is falsely "duplicate".
            file_bytes = file.getvalue()
            if not file_bytes:
                self.logger.warning(f"Empty file rejected: {file.name}")
                return {
                    'status': 'failed',
                    'reason': 'empty_file',
                    'message': f"{file.name}: File is empty (0 bytes)",
                }

            # 1. Calculate hash & check for duplicates
            _cb("hash", "start", "Computing file hash")
            file_hash = self.dedup_service.calculate_hash(file_bytes)
            _cb("hash", "done", f"{file_hash[:12]}...")

            try:
                is_dup, existing = self.dedup_service.check_duplicate(file_hash)
            except Exception as e:
                # Don't silently treat a Table Storage outage as "new file" —
                # that would re-index a document that already exists.
                self.logger.error(f"Duplicate check failed for {file.name}: {e}", exc_info=True)
                return {
                    'status': 'failed',
                    'reason': 'dedup_lookup_failed',
                    'message': f"{file.name}: Could not verify duplicate status ({str(e)})",
                }

            if is_dup:
                self.logger.warning(f"Duplicate detected: {file.name} (hash: {file_hash[:16]}...)")
                return {
                    'status': 'duplicate',
                    'reason': 'duplicate',
                    'file_hash': file_hash,
                    'data': {'file': file, 'filename': file.name, 'existing_metadata': existing},
                }

            # 1b. Same-name, different-content check → offer Replace.
            #     Hash already differs here (not a duplicate). If a stored doc
            #     shares this filename, surface it so the user can choose to
            #     replace rather than silently creating a second version.
            if not skip_conflict_check:
                try:
                    name_matches = self.metadata_repo.find_by_filename(file.name)
                except Exception as e:
                    self.logger.error(f"Filename lookup failed for {file.name}: {e}", exc_info=True)
                    return {
                        'status': 'failed',
                        'reason': 'name_lookup_failed',
                        'message': f"{file.name}: Could not check for existing versions ({str(e)})",
                    }

                if name_matches:
                    candidates = [
                        {
                            'file_hash': m.get('file_hash'),
                            'original_filename': m.get('original_filename'),
                            'upload_timestamp': m.get('upload_timestamp'),
                            'file_size': m.get('file_size'),
                        }
                        for m in name_matches
                    ]
                    self.logger.info(
                        f"Name conflict for {file.name}: {len(candidates)} existing version(s)"
                    )
                    return {
                        'status': 'name_conflict',
                        'reason': 'name_conflict',
                        'file_hash': file_hash,
                        'data': {'filename': file.name, 'candidates': candidates},
                    }

            with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{file.name}") as tmp:
                tmp.write(file.getvalue())
                tmp_path = tmp.name

            # 2. Process, convert, and load document
            file_type = self.file_processor.detect_file_type(file.name, file.getvalue())
            if not self.file_processor.is_supported(file_type):
                tmp_path = self.file_processor.convert_to_pdf(tmp_path, file_type)
                file_type = 'pdf'

            _cb("extract", "start", "Extracting text")
            documents = self.file_processor.load_document(tmp_path, file_type)
            _cb("extract", "done", f"{len(documents)} page(s) extracted")

            # 3. Upload to Blob Storage
            blob_name = f"{file_hash}_{file.name}"
            file.seek(0)
            _cb("upload", "start", "Uploading to storage")
            self.blob_repo.upload(file.getvalue(), blob_name)
            _cb("upload", "done", f"{len(file.getvalue()) // 1024} KB uploaded")

            # 4. Add metadata to chunks (ORIGINAL)
            chunk_ids = []
            for doc in documents:
                doc_id = str(uuid.uuid4())
                doc.metadata.update({
                    'document_id': doc_id, 'file_hash': file_hash,
                    'original_filename': file.name, 'upload_timestamp': datetime.utcnow().isoformat(),
                    'is_anonymized': 'false',
                })
                chunk_ids.append(doc_id)

            # 5. Chunk and index
            _cb("chunk", "start", "Chunking & indexing")
            chunks = self.text_splitter.split_documents(documents)
            for chunk in chunks:
                chunk.metadata['is_anonymized'] = 'false'
            indexed_ids = self.vector_store.add_documents(chunks)
            self._patch_anonymization_field(indexed_ids, 'false')
            _cb("chunk", "done", f"{len(chunks)} chunks indexed")

            # 6. Prepare metadata object
            file_metadata = FileMetadata(
                file_hash=file_hash,
                original_filename=file.name,
                file_size=len(file.getvalue()),
                file_type=file_type,
                tags=tags or [],
                blob_name=blob_name,
                chunk_ids=chunk_ids,
                status='indexed',
                upload_timestamp=datetime.utcnow().isoformat(),
                processing_versions={"chunking": "v2_smart_headers", "embedding": "v1_text-embedding-3-large"},
            )

            # 7. Enrichment Steps
            _cb("summary", "start", "Generating summary")
            self._generate_and_save_summary(file_hash, "v1_gpt35_fast", file_metadata)
            summary_text = file_metadata.short_summary or ""
            _cb("summary", "done", summary_text[:100] + ("..." if len(summary_text) > 100 else ""))

            _cb("entities", "start", "Extracting entities")
            self._extract_and_save_entities(file_hash, "v2_enriched", file_metadata)
            entities = file_metadata.extracted_entities or {}
            client = entities.get("client_name") if isinstance(entities, dict) else ""
            entities_preview = f"Client: {client}" if client else "Entities extracted"
            _cb("entities", "done", entities_preview)

            # 7b. Document classification (best-effort)
            _cb("classify", "start", "Classifying document type")
            self._classify_document_type(file_hash, "v1_gpt35_fast", file_metadata)
            doc_cat = file_metadata.document_category or "Unknown"
            _cb("classify", "done", f"Category: {doc_cat}")

            # Patch document_category onto already-indexed chunks
            if file_metadata.document_category and self.search_client:
                try:
                    self._patch_chunk_field(indexed_ids, "document_category", file_metadata.document_category)
                except Exception as e:
                    self.logger.warning(f"Failed to patch document_category on chunks: {e}")

            # 7c. Graph population (if configured, best-effort)
            if self.graph_repo:
                try:
                    _cb("graph", "start", "Populating knowledge graph")
                    self._populate_graph(file_hash, "v1_initial", file_metadata)
                    _cb("graph", "done", "Graph updated")
                except Exception as e:
                    self.logger.warning(f"Graph population failed for {file_hash}, continuing: {e}")

            # 7c. Dynamic graph extraction (if configured, best-effort)
            if self.graph_repo:
                try:
                    self._extract_dynamic_graph(file_hash, "v1", file_metadata)
                except Exception as e:
                    self.logger.warning(f"Dynamic graph extraction failed for {file_hash}, continuing: {e}")

            # 8. Save final metadata
            self.metadata_repo.save(file_metadata.to_dict())

            self.logger.info(f"[{idx}/{total_files}] Successfully processed and enriched {file.name}")
            return {
                'status': 'processed',
                'file_hash': file_hash,
                'message': f" {file.name}: Successfully indexed ({len(chunks)} chunks)",
                'chunks': len(chunks),
            }

        except Exception as e:
            self.logger.error(f"Error processing {file.name}: {e}", exc_info=True)
            # Cleanup on failure
            if blob_name:
                self.blob_repo.delete(blob_name)
            return {'status': 'failed', 'message': f" {file.name}: {str(e)}"}

        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    def _quick_extract_client_name(self, documents: list) -> Optional[str]:
        """Single fast LLM call on first 2000 chars to get client name for anonymization."""
        try:
            text = " ".join([d.page_content for d in documents])[:2000]
            fast_llm = self.llm_provider.get_llm("fast")
            prompt = (
                "Extract ONLY the client/company name (not the service provider). "
                "Return just the name, nothing else. If none found, return 'UNKNOWN'.\n\n" + text
            )
            result = fast_llm.invoke(prompt).content.strip().strip('"\'')
            return result if result and result != "UNKNOWN" else None
        except Exception as e:
            self.logger.warning(f"Quick client name extraction failed: {e}")
            return None

    def _retrieve_chunks_for_file(self, file_hash: str, filename: str, min_chunks: int = 3) -> list:
        """Retrieve chunks for a specific file using multiple search strategies.

        Tries progressively broader searches to find chunks belonging to the file.
        Falls back to reading from blob storage if the vector store yields nothing.
        Always filters to original (non-anonymized) chunks to prevent placeholder leakage.
        """
        seen_ids = set()
        retrieved = []

        queries = [
            filename,
            f"scope deliverables services overview {filename}",
            "document content overview summary scope deliverables services client",
        ]

        for query in queries:
            try:
                all_chunks = self.vector_store.similarity_search(
                    query=query, k=50, filters="is_anonymized eq 'false'",
                )
                for c in all_chunks:
                    if c.metadata.get('file_hash') == file_hash:
                        doc_id = c.metadata.get('document_id', id(c))
                        if doc_id not in seen_ids:
                            seen_ids.add(doc_id)
                            retrieved.append(c)
            except Exception as e:
                self.logger.warning(f"Search query failed for '{query[:40]}': {e}")

            if len(retrieved) >= min_chunks:
                break

        # Fallback: read directly from blob storage
        if not retrieved:
            self.logger.info(f"No chunks found via search for {file_hash[:16]}, reading from blob storage.")
            try:
                meta_dict = self.metadata_repo.get_by_hash(file_hash)
                blob_name = meta_dict.get('blob_name', '') if meta_dict else ''
                if blob_name:
                    blob_data = self.blob_repo.download(blob_name)
                    if blob_data:
                        import tempfile, os
                        suffix = os.path.splitext(filename)[1] or '.pdf'
                        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                            tmp.write(blob_data)
                            tmp_path = tmp.name
                        try:
                            docs = self.file_processor.load_file(tmp_path)
                            chunks = self.text_splitter.split_documents(docs)
                            retrieved = chunks
                            self.logger.info(f"Read {len(retrieved)} chunks from blob for {file_hash[:16]}")
                        finally:
                            os.remove(tmp_path)
            except Exception as e:
                self.logger.warning(f"Blob fallback failed for {file_hash[:16]}: {e}")

        self.logger.debug(f"Retrieved {len(retrieved)} chunks for {file_hash[:16]}")
        return retrieved

    def _get_text_limit(self, setting_name: str, default: int) -> int:
        """Get configurable text limit from orchestrator settings, with fallback."""
        try:
            orch = self.metadata_repo  # access settings via any service with orchestrator ref
            settings = getattr(self, '_settings', None)
            if settings:
                return getattr(settings, setting_name, default)
        except Exception:
            pass
        return default

    def _generate_and_save_summary(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        self.logger.debug(f"Starting summary generation for {file_hash}")
        try:
            retrieved_chunks = self._retrieve_chunks_for_file(file_hash, metadata_obj.original_filename)
            if not retrieved_chunks:
                self.logger.warning(f"Cannot generate summary: no chunks for {file_hash}.")
                return

            text_for_summary = " ".join([chunk.page_content for chunk in retrieved_chunks])
            fast_llm = self.llm_provider.get_llm("fast")

            short_limit = self._get_text_limit("summary_short_chars", 8000)
            long_limit = self._get_text_limit("summary_long_chars", 16000)

            # Short summary (3 sentences)
            short_prompt = f"Provide a brief, 3-sentence summary of the following document content:\n\n{text_for_summary[:short_limit]}"
            metadata_obj.short_summary = fast_llm.invoke(short_prompt).content

            # Long summary (detailed paragraph)
            long_prompt = (
                "Provide a comprehensive, detailed summary of the following document. "
                "Cover the document type, parties involved, scope of work, key deliverables, "
                "timelines, financial terms, and any notable conditions. "
                "Write 2-3 paragraphs.\n\n"
                f"{text_for_summary[:long_limit]}"
            )
            metadata_obj.long_summary = fast_llm.invoke(long_prompt).content

            metadata_obj.processing_versions["summarization"] = version
            self.logger.info(f"Successfully generated short + long summaries for {file_hash}")
        except Exception as e:
            self.logger.error(f"Failed to generate summary for {file_hash}: {e}", exc_info=True)

    def _extract_and_save_entities(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        self.logger.debug(f"Starting entity extraction for {file_hash}")
        try:
            retrieved_chunks = self._retrieve_chunks_for_file(file_hash, metadata_obj.original_filename)
            if not retrieved_chunks:
                self.logger.warning(f"Cannot extract entities: no chunks for {file_hash}.")
                return

            text_for_extraction = " ".join([chunk.page_content for chunk in retrieved_chunks])
            entity_limit = self._get_text_limit("entity_extraction_chars", 20000)

            entity_prompt = (
                "From the following document content, extract key entities as a valid JSON object with these keys:\n"
                "- client_name: The END CLIENT (law firm or company receiving services). "
                "IMPORTANT: Filevine, Litify, Actionstep, Neos, CasePeer are technology VENDORS, not clients. "
                "The client is usually named 'Client XXX' or is the law firm / company the SOW is ultimately serving. "
                f"The filename is: \"{metadata_obj.original_filename}\" — use it as a hint.\n"
                "- project_name: Name or description of the project/engagement\n"
                "- technologies: Technologies or products mentioned (comma-separated)\n"
                "- total_value: Total contract or project value (e.g., \"$52,550.00\")\n"
                "- effective_date: Contract start or effective date\n"
                "- billing_rates: Hourly rates by role as a JSON object (e.g., {\"Senior Director\": \"$325/hr\", \"Consultant\": \"$235/hr\"})\n"
                "- billing_type: One of \"Fixed Price\", \"Time and Materials\", or \"Hybrid\"\n"
                "- key_deliverables: Main deliverables or services (comma-separated)\n"
                "- project_duration: Estimated project duration\n"
                "- payment_terms: Payment schedule or invoicing terms\n\n"
                "If a value is not found, use null.\n\n"
                f"Content:\n{text_for_extraction[:entity_limit]}\n\nJSON Output:"
            )

            fast_llm = self.llm_provider.get_llm("fast")
            response = fast_llm.invoke(entity_prompt).content

            json_response = response[response.find('{'):response.rfind('}')+1]
            entities = json.loads(json_response)

            metadata_obj.extracted_entities = entities

            # Promote client_name to top-level metadata field
            extracted_client = entities.get("client_name")
            if extracted_client:
                metadata_obj.client_name = extracted_client

            metadata_obj.processing_versions["entity_extraction"] = version
            self.logger.info(f"Successfully extracted entities for {file_hash}")
        except Exception as e:
            self.logger.error(f"Failed to extract entities for {file_hash}: {e}", exc_info=True)

    def _classify_document_type(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        """Classify the document into a semantic category (SOW, MSA, Meeting Notes, etc.)."""
        self.logger.debug(f"Starting document classification for {file_hash}")
        try:
            retrieved_chunks = self._retrieve_chunks_for_file(file_hash, metadata_obj.original_filename)
            if not retrieved_chunks:
                self.logger.warning(f"Cannot classify document: no chunks for {file_hash}.")
                return

            text = " ".join([chunk.page_content for chunk in retrieved_chunks])
            classify_prompt = (
                "Classify this document into exactly ONE of the following categories:\n"
                "- SOW (Statement of Work — scope, deliverables, pricing, timelines)\n"
                "- MSA (Master Service Agreement — legal terms, conditions, general agreement)\n"
                "- Change Order (amendments or additions to an existing SOW)\n"
                "- Meeting Notes (meeting minutes, action items, discussion summaries)\n"
                "- NDA (Non-Disclosure Agreement)\n"
                "- Proposal (sales proposal, pitch, estimate)\n"
                "- Invoice (billing, payment request)\n"
                "- Data Map (data mapping, field mapping, migration mapping)\n"
                "- Risk Register (risk assessment, risk log)\n"
                "- Training Material (guides, manuals, training docs)\n"
                "- Other\n\n"
                f"Document content:\n{text[:6000]}\n\n"
                "Respond with ONLY the category name (e.g., \"SOW\"), nothing else."
            )

            fast_llm = self.llm_provider.get_llm("fast")
            response = fast_llm.invoke(classify_prompt).content.strip()

            # Normalize: extract just the category keyword
            valid_categories = {
                "SOW", "MSA", "Change Order", "Meeting Notes", "NDA",
                "Proposal", "Invoice", "Data Map", "Risk Register",
                "Training Material", "Other"
            }
            category = response.split("(")[0].strip().strip('"').strip("'")
            if category not in valid_categories:
                # Try matching prefix
                for vc in valid_categories:
                    if category.upper().startswith(vc.upper()):
                        category = vc
                        break
                else:
                    category = "Other"

            metadata_obj.document_category = category
            metadata_obj.processing_versions["classification"] = version
            self.logger.info(f"Classified {file_hash} as '{category}'")
        except Exception as e:
            self.logger.error(f"Failed to classify document {file_hash}: {e}", exc_info=True)

    def _populate_graph(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        """Create graph vertices and edges from extracted entities.

        Raises on failure so callers can decide how to handle it.
        During normal ingest the caller wraps this in try/except to
        keep graph population best-effort.
        """
        if not self.graph_repo:
            return

        self.logger.debug(f"Starting graph population for {file_hash}")
        entities = metadata_obj.extracted_entities or {}

        # Document vertex (pk = "Document")
        self.graph_repo.upsert_node("Document", file_hash, {
            "filename": metadata_obj.original_filename,
            "file_type": metadata_obj.file_type,
            "short_summary": (metadata_obj.short_summary or "")[:500],
        })

        # Client vertex + edge
        client_name = entities.get("client_name")
        if client_name:
            client_id = f"client_{client_name.lower().replace(' ', '_')}"
            self.graph_repo.upsert_node("Client", client_id, {"name": client_name})
            self.graph_repo.upsert_edge(client_id, file_hash, "HAS_DOCUMENT",
                                        from_pk="Client", to_pk="Document")

        # Project vertex + edges
        project_name = entities.get("project_name")
        if project_name:
            project_id = f"project_{project_name.lower().replace(' ', '_')}"
            self.graph_repo.upsert_node("Project", project_id, {"name": project_name})
            self.graph_repo.upsert_edge(file_hash, project_id, "DESCRIBES_PROJECT",
                                        from_pk="Document", to_pk="Project")
            if client_name:
                client_id = f"client_{client_name.lower().replace(' ', '_')}"
                self.graph_repo.upsert_edge(client_id, project_id, "HAS_PROJECT",
                                            from_pk="Client", to_pk="Project")

        # Technology vertices + edges
        technologies = entities.get("technologies") or []
        if isinstance(technologies, str):
            technologies = [t.strip() for t in technologies.split(",") if t.strip()]
        for tech in technologies:
            tech_id = f"tech_{tech.lower().replace(' ', '_')}"
            self.graph_repo.upsert_node("Technology", tech_id, {"name": tech})
            self.graph_repo.upsert_edge(file_hash, tech_id, "USES_TECHNOLOGY",
                                        from_pk="Document", to_pk="Technology")

        metadata_obj.processing_versions["graph_population"] = version
        self.logger.info(f"Successfully populated graph for {file_hash}")

    def _extract_dynamic_graph(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        """
        Run LLM-based dynamic entity/relationship extraction on document chunks
        and push results into the Gremlin graph.

        Designed to run AFTER _populate_graph() so the Document vertex already exists.
        Gated by self.graph_repo — skips silently if graph is not configured.

        Args:
            file_hash: Document hash (used as Document vertex ID).
            version: Version string to stamp in processing_versions (e.g., "v1").
            metadata_obj: FileMetadata instance (version stamp is written here).
        """
        if not self.graph_repo:
            self.logger.warning("Graph repo not configured; skipping dynamic graph extraction")
            return

        try:
            from ..processing.graph_extractor import DynamicGraphExtractor

            chunks = self._retrieve_chunks_for_file(file_hash, metadata_obj.original_filename)
            if not chunks:
                self.logger.warning(f"No chunks found for {file_hash[:8]}, skipping dynamic graph")
                return

            extractor = DynamicGraphExtractor(
                llm=self.llm_provider.get_llm("fast"),
                graph_repo=self.graph_repo,
            )
            stats = extractor.extract_and_upsert(chunks, file_hash)

            metadata_obj.processing_versions["dynamic_graph_extraction"] = version
            self.logger.info(f"Dynamic graph extraction complete: {stats}")

        except Exception as e:
            self.logger.error(f"Dynamic graph extraction failed for {file_hash[:8]}: {e}")
            # Do not raise — enrichment methods must not break the ingestion pipeline

    def _delete_chunks_from_index(self, file_hash: str) -> int:
        """
        Delete all Azure AI Search documents belonging to a file_hash.

        Scans the index (auto-paginated), parses the JSON metadata field of each
        document, collects IDs where file_hash matches, then deletes in batches.

        Args:
            file_hash: The document hash to purge from the index.

        Returns:
            Number of chunks deleted.

        Raises:
            RuntimeError if search_client is not configured.
        """
        if not self.search_client:
            raise RuntimeError(
                "search_client not configured — cannot delete chunks from index. "
                "Pass search_client= when constructing IngestService."
            )

        try:
            ids_to_delete = []
            # Iterate all documents; SearchItemPaged auto-paginates
            for result in self.search_client.search(
                search_text="*",
                select=["id", "metadata"],
            ):
                raw_meta = result.get("metadata") or "{}"
                try:
                    meta = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
                except Exception:
                    meta = {}
                if meta.get("file_hash") == file_hash:
                    ids_to_delete.append(result["id"])

            if not ids_to_delete:
                self.logger.info(f"No index chunks found for {file_hash[:8]}")
                return 0

            # Delete in batches of 1000 (Azure Search limit per request)
            batch_size = 1000
            deleted = 0
            for i in range(0, len(ids_to_delete), batch_size):
                batch = [{"id": id_} for id_ in ids_to_delete[i : i + batch_size]]
                self.search_client.delete_documents(documents=batch)
                deleted += len(batch)

            self.logger.info(f"Deleted {deleted} index chunks for {file_hash[:8]}")
            return deleted

        except Exception as e:
            self.logger.error(f"Failed to delete index chunks for {file_hash[:8]}: {e}")
            raise

    def _rechunk_and_reindex(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        """
        Re-chunk a document with the SmartChunker and re-index it in Azure AI Search.

        Pipeline:
          1. Download original file from blob storage
          2. Delete existing chunks from the vector index
          3. Load and re-chunk with SmartChunker
          4. Index new chunks
          5. Stamp processing_versions["chunking"] = version

        Args:
            file_hash: Document hash.
            version: Version string to stamp (e.g., "v2_smart_headers").
            metadata_obj: FileMetadata instance — chunk_ids and processing_versions are updated in place.
        """
        from ..processing.chunker import SmartChunker

        tmp_path = None
        try:
            # 1. Fetch blob
            meta_dict = self.metadata_repo.get_by_hash(file_hash)
            blob_name = (meta_dict or {}).get("blob_name", "")
            if not blob_name:
                raise ValueError(f"No blob_name in metadata for {file_hash[:8]}")

            blob_data = self.blob_repo.download(blob_name)
            if not blob_data:
                raise ValueError(f"Could not download blob '{blob_name}' for {file_hash[:8]}")

            # 2. Delete old chunks from the vector index (best-effort)
            try:
                deleted = self._delete_chunks_from_index(file_hash)
                self.logger.info(f"Removed {deleted} old chunks for {file_hash[:8]}")
            except Exception as e:
                self.logger.warning(f"Could not delete old chunks (continuing anyway): {e}")

            # 3. Write blob to temp file and load
            filename = metadata_obj.original_filename
            file_type = metadata_obj.file_type
            suffix = os.path.splitext(filename)[1] or f".{file_type}"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(blob_data)
                tmp_path = tmp.name

            documents = self.file_processor.load_document(tmp_path, file_type)

            # 4. Annotate each loaded document with file-level metadata
            new_chunk_ids = []
            for doc in documents:
                doc_id = str(uuid.uuid4())
                doc.metadata.update({
                    "document_id": doc_id,
                    "file_hash": file_hash,
                    "original_filename": filename,
                    "upload_timestamp": metadata_obj.upload_timestamp,
                    "is_anonymized": "false",
                })
                new_chunk_ids.append(doc_id)

            # 5. Chunk with SmartChunker (or fall back to text_splitter)
            chunk_size = getattr(self.text_splitter, "chunk_size", 1000)
            chunk_overlap = getattr(self.text_splitter, "chunk_overlap", 150)
            chunker = SmartChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
            chunks = chunker.split_documents(documents)
            for chunk in chunks:
                chunk.metadata["is_anonymized"] = "false"

            # 6. Re-index and patch top-level is_anonymized field
            indexed_ids = self.vector_store.add_documents(chunks)
            self._patch_anonymization_field(indexed_ids, "false")

            # 7. Update metadata in place
            metadata_obj.chunk_ids = new_chunk_ids
            metadata_obj.processing_versions["chunking"] = version

            self.logger.info(
                f"Re-chunked {file_hash[:8]}: {len(chunks)} chunks with SmartChunker ({version})"
            )

        except Exception as e:
            self.logger.error(f"Re-chunking failed for {file_hash[:8]}: {e}", exc_info=True)
            raise  # caller decides how to handle

        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    def process_single_duplicate(
        self,
        file,
        file_hash: str,
        action: str,
        new_tags: List[str] = None
    ) -> Dict:
        # ... (method logic)
        return {'status': 'error', 'message': 'Invalid action'}
