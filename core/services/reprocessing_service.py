"""Service for backfilling and reprocessing documents."""

from typing import List, Dict, Optional
import uuid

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
                else:
                    self.logger.warning(f"Reprocessing for '{process_name}' is not yet implemented.")
                    failed.append({"file_hash": file_hash, "reason": f"Process '{process_name}' not implemented."})
                    continue

                # Check if the enrichment method actually stamped the version
                # (they swallow exceptions internally, so we verify the stamp)
                if metadata_obj.processing_versions.get(process_name) == target_version:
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
                        "processing_versions": metadata_obj.processing_versions,
                    }
                    # Re-chunking replaces chunk_ids — persist the updated list
                    if process_name == "chunking":
                        updates["chunk_ids"] = metadata_obj.chunk_ids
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
