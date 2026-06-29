"""Service for backfilling and reprocessing documents."""

import uuid
from typing import List, Dict, Optional

from .base_service import BaseService
from ..repositories import MetadataRepository
from ..models.metadata import FileMetadata
from .ingest_service import IngestService


class ReprocessingService(BaseService):
    """
    Handles reprocessing of existing documents for new or updated processing steps.
    (e.g., backfilling summaries, re-chunking with a new strategy).
    """

    def __init__(self, metadata_repo: MetadataRepository, ingest_service: IngestService):
        super().__init__("reprocessing_service")
        self.metadata_repo = metadata_repo
        self.ingest_service = ingest_service

    def submit_reprocessing_job(
        self, process_name: str, target_version: str, file_hashes: Optional[List[str]] = None
    ) -> Dict:
        """
        Finds and re-processes documents with new or updated logic.

        Args:
            process_name: The name of the process to run (e.g., "summarization", "entity_extraction", "graph_population").
            target_version: The new version to apply (e.g., "v1", "v2_new_model").
            file_hashes: Optional list of specific file hashes to reprocess. If None, all files
                         that don't have the target version will be processed.

        Returns:
            A summary of the completed job.
        """
        job_id = str(uuid.uuid4())
        self._log_operation_start(
            "submit_reprocessing_job",
            job_id=job_id,
            process_name=process_name,
            target_version=target_version,
            file_count=len(file_hashes) if file_hashes else "all",
        )

        succeeded = []
        failed = []

        files_to_process = self.metadata_repo.find_files_without_version(process_name, target_version)
        self.logger.info(f"Found {len(files_to_process)} files to process for '{process_name}' with version '{target_version}'.")

        for metadata in files_to_process:
            file_hash = metadata.get("file_hash")
            if not file_hash:
                continue

            # If a specific list of file hashes is provided, only process those files.
            if file_hashes and file_hash not in file_hashes:
                continue

            self.logger.info(f"Reprocessing file '{file_hash}' for process '{process_name}'.")
            success = False
            try:
                # Reconstruct a FileMetadata object from the stored dict
                metadata_obj = FileMetadata(**metadata)

                if process_name == "chunking":
                    if not hasattr(self.ingest_service, '_rechunk_and_reindex'):
                        failed.append({"file_hash": file_hash, "reason": "_rechunk_and_reindex not available."})
                        continue
                    self.ingest_service._rechunk_and_reindex(file_hash, target_version, metadata_obj)
                elif process_name == "summarization":
                    self.ingest_service._generate_and_save_summary(file_hash, target_version, metadata_obj)
                elif process_name == "entity_extraction":
                    # Extraction is category-driven. If this doc has no category yet
                    # (old corpus), classify first so the right schema is selected.
                    if not metadata_obj.document_category:
                        self.ingest_service._classify_document_type(
                            file_hash, "v3_contrastive_signals", metadata_obj
                        )
                    self.ingest_service._extract_and_save_entities(file_hash, target_version, metadata_obj)
                elif process_name == "reclassify_and_extract":
                    # Combined backfill: always classify (full-text, smart) then
                    # extract the category-specific schema, in the correct order.
                    self.ingest_service._classify_document_type(
                        file_hash, "v3_contrastive_signals", metadata_obj
                    )
                    self.ingest_service._extract_and_save_entities(file_hash, target_version, metadata_obj)
                elif process_name == "graph_population":
                    if hasattr(self.ingest_service, '_populate_graph') and self.ingest_service.graph_repo:
                        self.ingest_service._populate_graph(file_hash, target_version, metadata_obj)
                    else:
                        self.logger.warning("Graph population requested but graph_repo is not configured.")
                        failed.append({"file_hash": file_hash, "reason": "Graph repository not configured."})
                        continue
                elif process_name == "dynamic_graph_extraction":
                    if hasattr(self.ingest_service, '_extract_dynamic_graph') and self.ingest_service.graph_repo:
                        self.ingest_service._extract_dynamic_graph(file_hash, target_version, metadata_obj)
                    else:
                        self.logger.warning("Dynamic graph extraction requested but graph_repo is not configured.")
                        failed.append({"file_hash": file_hash, "reason": "Graph repository not configured."})
                        continue
                elif process_name == "classification":
                    self.ingest_service._classify_document_type(file_hash, target_version, metadata_obj)
                elif process_name == "anonymization":
                    nls = getattr(self.ingest_service, 'name_list_service', None)
                    if not nls:
                        failed.append({"file_hash": file_hash, "reason": "NameListService not configured."})
                        continue
                    self._run_anonymization_reprocessing_v2(file_hash, target_version, metadata_obj, nls)
                else:
                    self.logger.warning(f"Reprocessing for '{process_name}' is not yet implemented.")
                    failed.append({"file_hash": file_hash, "reason": f"Process '{process_name}' not implemented."})
                    continue

                # Check if the enrichment method actually stamped the version
                # (they swallow exceptions internally, so we verify the stamp).
                # The combined process stamps "entity_extraction", not its own name.
                stamp_key = "entity_extraction" if process_name == "reclassify_and_extract" else process_name
                if metadata_obj.processing_versions.get(stamp_key) == target_version:
                    success = True
                else:
                    failed.append({"file_hash": file_hash, "reason": f"{process_name} failed internally (check logs)"})
                    continue

                if success:
                    # Persist updated metadata back to storage
                    updates = {
                        "short_summary": metadata_obj.short_summary,
                        "long_summary": metadata_obj.long_summary,
                        "extracted_entities": metadata_obj.extracted_entities,
                        "client_name": metadata_obj.client_name,
                        "document_category": metadata_obj.document_category,
                        "processing_versions": metadata_obj.processing_versions,
                    }
                    # Re-chunking replaces chunk_ids — persist the updated list
                    if process_name == "chunking":
                        updates["chunk_ids"] = metadata_obj.chunk_ids
                    # Anonymization adds anonymized fields
                    if process_name == "anonymization":
                        updates["anonymized_blob_name"] = metadata_obj.anonymized_blob_name
                        updates["anonymized_chunk_ids"] = metadata_obj.anonymized_chunk_ids
                        updates["anonymization_stats"] = metadata_obj.anonymization_stats
                    self.metadata_repo.update_metadata(file_hash, updates)
                    succeeded.append(file_hash)

            except Exception as e:
                self.logger.error(f"An unexpected error occurred while reprocessing {file_hash}: {e}", exc_info=True)
                failed.append({"file_hash": file_hash, "reason": str(e)})

        self.logger.info(f"Reprocessing job {job_id} complete. Succeeded: {len(succeeded)}, Failed: {len(failed)}")
        return {
            "job_id": job_id,
            "status": "completed",
            "succeeded": succeeded,
            "failed": failed,
        }

    def _run_anonymization_reprocessing_v2(
        self, file_hash: str, version: str, metadata_obj: FileMetadata, name_list_service
    ):
        """Run anonymization v2 pipeline using approved redact-list names.

        Downloads the original blob, runs redaction with curated approved names,
        uploads the anonymized blob, chunks and indexes, updates metadata.
        """
        import os
        import tempfile

        ingest = self.ingest_service
        anonymizer_v2 = getattr(ingest, 'name_list_service', name_list_service)

        # Get approved names
        approved_names = name_list_service.get_approved_names()
        if not approved_names:
            raise ValueError("No approved names in redact list")

        # 1. Download original blob
        blob_name = metadata_obj.blob_name
        if not blob_name:
            raise ValueError(f"No blob_name for {file_hash[:8]}")

        blob_data = ingest.blob_repo.download(blob_name)
        if not blob_data:
            raise ValueError(f"Could not download blob '{blob_name}'")

        # 2. Load and extract text from blob
        tmp_path = None
        try:
            suffix = os.path.splitext(metadata_obj.original_filename)[1] or f".{metadata_obj.file_type}"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(blob_data)
                tmp_path = tmp.name

            documents = ingest.file_processor.load_document(tmp_path, metadata_obj.file_type)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

        # 3. Run v2 redaction with approved names
        from ..processing.anonymizer_v2 import AnonymizationServiceV2
        anon_v2 = name_list_service.anonymizer or AnonymizationServiceV2()
        anon_documents, anon_stats = anon_v2.redact_documents(documents, approved_names)

        # 4. Upload anonymized blob
        anon_blob_name = f"{file_hash}_anon_{metadata_obj.original_filename}"
        anon_text = "\n\n".join([d.page_content for d in anon_documents])
        ingest.blob_repo.upload(anon_text.encode("utf-8"), anon_blob_name, "text/plain")

        # 5. Chunk and index anonymized version
        anon_chunk_ids = []
        for doc in anon_documents:
            doc_id = str(uuid.uuid4())
            doc.metadata.update({
                'document_id': doc_id, 'file_hash': file_hash,
                'original_filename': metadata_obj.original_filename,
                'upload_timestamp': metadata_obj.upload_timestamp,
                'is_anonymized': 'true',
            })
            anon_chunk_ids.append(doc_id)

        anon_chunks = ingest.text_splitter.split_documents(anon_documents)
        for chunk in anon_chunks:
            chunk.metadata['is_anonymized'] = 'true'
        anon_indexed_ids = ingest.vector_store.add_documents(anon_chunks)
        ingest._patch_anonymization_field(anon_indexed_ids, 'true')

        # Carry over document_category to anonymized chunks so they're filterable
        if metadata_obj.document_category and ingest.search_client:
            try:
                ingest._patch_chunk_field(anon_indexed_ids, "document_category", metadata_obj.document_category)
            except Exception as e:
                self.logger.warning(f"Failed to patch document_category on anon chunks: {e}")

        # 6. Update metadata in place
        metadata_obj.anonymized_blob_name = anon_blob_name
        metadata_obj.anonymized_chunk_ids = anon_chunk_ids
        metadata_obj.anonymization_stats = anon_stats
        metadata_obj.processing_versions["anonymization"] = version

        self.logger.info(
            f"Anonymization v2 reprocessing complete for {file_hash[:8]}: "
            f"{len(anon_chunks)} anon chunks indexed"
        )
