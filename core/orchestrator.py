"""Enhanced Azure RAG Orchestrator - ALL business logic lives here"""

import os
import uuid
import tempfile
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions, ContentSettings
from langchain_openai import AzureOpenAIEmbeddings, AzureChatOpenAI
from langchain_community.vectorstores import AzureSearch
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_classic.prompts import PromptTemplate

from .metadata_manager import FileMetadataManager
from .file_processor import MultiFormatProcessor
from .deduplication import DeduplicationService
from .logger import setup_logger
from .agent.agent_executor import RAGAgent


class EnhancedAzureRAGOrchestrator:
    """Main orchestrator for RAG operations - ALL business logic lives here"""

    def __init__(self):
        """Initialize all Azure services and processing components"""

        # Initialize logger
        self.logger = setup_logger("orchestrator")
        self.logger.info("Initializing EnhancedAzureRAGOrchestrator")

        # Initialize Azure OpenAI Embeddings
        self.embeddings = AzureOpenAIEmbeddings(
            azure_deployment=os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            openai_api_version="2024-02-01"
        )

        # Initialize Azure AI Search (Vector Store)
        self.vector_store = AzureSearch(
            azure_search_endpoint=os.getenv("AZURE_SEARCH_ENDPOINT"),
            azure_search_key=os.getenv("AZURE_SEARCH_KEY"),
            index_name=os.getenv("AZURE_SEARCH_INDEX_NAME"),
            embedding_function=self.embeddings.embed_query,
        )

        # Initialize LLM
        self.llm = AzureChatOpenAI(
            azure_deployment=os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT"),
            api_version="2024-02-01",
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            temperature=0
        )

        # Initialize text splitter
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=150
        )

        # Initialize blob storage client
        self.blob_service = BlobServiceClient.from_connection_string(
            os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        )
        self.container_name = os.getenv("AZURE_STORAGE_CONTAINER", "landing")

        # Initialize processing services
        self.metadata_manager = FileMetadataManager()
        self.file_processor = MultiFormatProcessor()
        self.dedup_service = DeduplicationService(self.metadata_manager)

        # Initialize document generation system
        try:
            from .document_generation.template_manager import TemplateManager
            from .document_generation.document_generator import DocumentGenerator

            self.template_manager = TemplateManager(templates_dir="templates")
            self.document_generator = DocumentGenerator(
                blob_service_client=self.blob_service,
                template_manager=self.template_manager
            )
            self.logger.info("Document generation system initialized")
        except Exception as e:
            self.logger.error(f"Failed to initialize document generation: {e}")
            self.template_manager = None
            self.document_generator = None

        # Initialize agent (lazy loading)
        self._agent = None

    def _get_agent(self) -> RAGAgent:
        """Lazy initialization of the RAG agent"""
        if self._agent is None:
            self.logger.info("Initializing RAG Agent...")
            self._agent = RAGAgent(self.llm, self)
        return self._agent

    def ingest_and_index(self, uploaded_files: List, tags: List[str] = None, progress_callback=None) -> Dict:
        """
        Process and index multiple files with deduplication

        Args:
            uploaded_files: List of uploaded file objects from Streamlit
            tags: Optional list of tags to apply to all files
            progress_callback: Optional callback function(current, total, status_message)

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
        self.logger.info(f"Starting ingest_and_index for {len(uploaded_files) if isinstance(uploaded_files, list) else 1} file(s)")
        self.logger.debug(f"Tags provided: {tags}")

        results = {
            'processed': 0,
            'skipped': 0,
            'failed': 0,
            'details': [],
            'duplicates': []
        }

        # Handle single file or list of files
        if not isinstance(uploaded_files, list):
            uploaded_files = [uploaded_files]

        total_files = len(uploaded_files)
        self.logger.info(f"Processing {total_files} file(s)")

        for idx, file in enumerate(uploaded_files, 1):
            if file is None:
                continue

            # Progress update with cancellation check
            if progress_callback:
                should_continue = progress_callback(idx, total_files, f"Processing {file.name}...")
                if should_continue is False:
                    self.logger.warning(f"Upload cancelled by user at file {idx}/{total_files}")
                    results['details'].append(f"⚠️ Upload cancelled after processing {idx-1}/{total_files} files")
                    break  # Exit loop on cancellation

            # 1. Calculate hash
            if progress_callback:
                should_continue = progress_callback(idx, total_files, f"Calculating hash for {file.name}...")
                if should_continue is False:
                    self.logger.warning("Upload cancelled during hash calculation")
                    break
            self.logger.debug(f"[{idx}/{total_files}] Calculating hash for {file.name}")
            file_hash = self.dedup_service.calculate_hash(file.getvalue())
            self.logger.debug(f"File hash: {file_hash[:16]}...")

            # 2. Check duplicates (return info to UI, don't handle UI here)
            if progress_callback:
                should_continue = progress_callback(idx, total_files, f"Checking for duplicates: {file.name}...")
                if should_continue is False:
                    self.logger.warning("Upload cancelled during duplicate check")
                    break
            is_dup, existing = self.dedup_service.check_duplicate(file_hash)
            if is_dup:
                self.logger.warning(f"Duplicate detected: {file.name} (hash: {file_hash[:16]}...)")
                results['duplicates'].append({
                    'file': file,
                    'filename': file.name,
                    'existing_metadata': existing
                })
                results['skipped'] += 1
                continue  # Skip for now, UI will handle user choice

            # 3. Create temporary file for processing
            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{file.name}") as tmp:
                    tmp.write(file.getvalue())
                    tmp_path = tmp.name

                # 4. Detect file type
                if progress_callback:
                    should_continue = progress_callback(idx, total_files, f"Detecting file type: {file.name}...")
                    if should_continue is False:
                        break
                file_type = self.file_processor.detect_file_type(file.name, file.getvalue())
                self.logger.info(f"[{idx}/{total_files}] Detected file type: {file_type} for {file.name}")

                # 5. Auto-convert if unsupported
                if not self.file_processor.is_supported(file_type):
                    self.logger.warning(f"Unsupported file type {file_type}, attempting conversion for {file.name}")
                    try:
                        tmp_path = self.file_processor.convert_to_pdf(tmp_path, file_type)
                        file_type = 'pdf'
                        self.logger.info(f"Successfully converted {file.name} to PDF")
                    except Exception as e:
                        self.logger.error(f"Failed to convert {file.name}: {str(e)}")
                        results['failed'] += 1
                        results['details'].append(f"❌ {file.name}: Unsupported format ({file_type})")
                        continue

                # 6. Upload to Blob Storage
                if progress_callback:
                    should_continue = progress_callback(idx, total_files, f"Uploading to Azure Blob: {file.name}...")
                    if should_continue is False:
                        # Cleanup: Delete temp file before breaking
                        if tmp_path and os.path.exists(tmp_path):
                            try:
                                os.remove(tmp_path)
                            except:
                                pass
                        break
                blob_name = f"{file_hash}_{file.name}"
                self.logger.debug(f"Uploading {file.name} to blob storage as {blob_name}")
                self._upload_to_blob(file, blob_name)
                self.logger.info(f"Successfully uploaded {file.name} to blob storage")

                # 7. Load document with appropriate loader
                if progress_callback:
                    should_continue = progress_callback(idx, total_files, f"Loading document: {file.name}...")
                    if should_continue is False:
                        # Cleanup: Delete blob and temp file
                        try:
                            blob_client = self.blob_service.get_blob_client(container=self.container_name, blob=blob_name)
                            blob_client.delete_blob()
                        except:
                            pass
                        if tmp_path and os.path.exists(tmp_path):
                            try:
                                os.remove(tmp_path)
                            except:
                                pass
                        break
                self.logger.debug(f"Loading document {file.name} using {file_type} loader")
                documents = self.file_processor.load_document(tmp_path, file_type)
                self.logger.info(f"Loaded {len(documents)} document(s) from {file.name}")

                # 8. Add metadata to chunks
                chunk_ids = []
                for doc in documents:
                    doc_id = str(uuid.uuid4())
                    doc.metadata.update({
                        'document_id': doc_id,
                        'file_hash': file_hash,
                        'original_filename': file.name,
                        'upload_timestamp': datetime.utcnow().isoformat()
                    })
                    chunk_ids.append(doc_id)
                self.logger.debug(f"Generated {len(chunk_ids)} document IDs for {file.name}")

                # 9. Chunk and index
                if progress_callback:
                    should_continue = progress_callback(idx, total_files, f"Chunking text: {file.name}...")
                    if should_continue is False:
                        # Cleanup partial upload
                        try:
                            blob_client = self.blob_service.get_blob_client(container=self.container_name, blob=blob_name)
                            blob_client.delete_blob()
                        except:
                            pass
                        break
                chunks = self.text_splitter.split_documents(documents)
                self.logger.info(f"Split {file.name} into {len(chunks)} chunks")

                if progress_callback:
                    should_continue = progress_callback(idx, total_files, f"Indexing {len(chunks)} chunks: {file.name}...")
                    if should_continue is False:
                        # Cleanup partial upload
                        try:
                            blob_client = self.blob_service.get_blob_client(container=self.container_name, blob=blob_name)
                            blob_client.delete_blob()
                        except:
                            pass
                        break
                self.logger.debug(f"Adding {len(chunks)} chunks to vector store")
                self.vector_store.add_documents(chunks)
                self.logger.info(f"Successfully indexed {len(chunks)} chunks for {file.name}")

                # 10. Save metadata
                if progress_callback:
                    should_continue = progress_callback(idx, total_files, f"Saving metadata: {file.name}...")
                    # Note: Even if cancelled here, we complete metadata save since file is already indexed
                    # This prevents orphaned chunks in vector store
                self.logger.debug(f"Saving metadata for {file.name}")
                self.metadata_manager.save_metadata({
                    'file_hash': file_hash,
                    'original_filename': file.name,
                    'file_size': len(file.getvalue()),
                    'file_type': file_type,
                    'tags': tags or [],
                    'blob_name': blob_name,
                    'chunk_ids': chunk_ids,
                    'status': 'indexed',
                    'upload_timestamp': datetime.utcnow().isoformat()
                })
                self.logger.info(f"Metadata saved for {file.name}")

                results['processed'] += 1
                results['details'].append(f"✅ {file.name}: Successfully indexed ({len(chunks)} chunks)")
                self.logger.info(f"[{idx}/{total_files}] ✅ Successfully processed {file.name}")

            except Exception as e:
                self.logger.error(f"[{idx}/{total_files}] ❌ Error processing {file.name}: {str(e)}", exc_info=True)
                results['failed'] += 1
                results['details'].append(f"❌ {file.name}: {str(e)}")

            finally:
                # Cleanup temp file
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                        self.logger.debug(f"Cleaned up temporary file: {tmp_path}")
                    except Exception as cleanup_error:
                        self.logger.warning(f"Failed to cleanup temporary file {tmp_path}: {cleanup_error}")

        # Log final summary
        self.logger.info(
            f"Ingestion complete. Processed: {results['processed']}, "
            f"Skipped: {results['skipped']}, Failed: {results['failed']}, "
            f"Duplicates: {len(results['duplicates'])}"
        )
        return results

    def _upload_to_blob(self, file, blob_name: str) -> str:
        """
        Helper method to upload file to Azure Blob Storage

        Args:
            file: File object to upload
            blob_name: Name for the blob

        Returns:
            URL of the uploaded blob
        """
        blob_client = self.blob_service.get_blob_client(
            container=self.container_name,
            blob=blob_name
        )
        file.seek(0)

        # Determine content type based on file extension
        content_type = 'application/octet-stream'
        ext = blob_name.lower().rsplit('.', 1)[-1] if '.' in blob_name else ''
        content_types = {
            'pdf': 'application/pdf',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'doc': 'application/msword',
            'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            'ppt': 'application/vnd.ms-powerpoint',
            'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'xls': 'application/vnd.ms-excel',
            'txt': 'text/plain',
            'md': 'text/markdown',
            'png': 'image/png',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg'
        }
        content_type = content_types.get(ext, content_type)

        # Set content settings for inline display
        content_settings = ContentSettings(
            content_type=content_type,
            content_disposition='inline'
        )

        blob_client.upload_blob(file, overwrite=True, content_settings=content_settings)
        return blob_client.url

    def generate_document_url(self, file_hash: str, expiry_hours: int = 1) -> Optional[str]:
        """
        Generate a time-limited SAS URL for document access

        Args:
            file_hash: SHA-256 hash of the file
            expiry_hours: Number of hours until URL expires (default: 1)

        Returns:
            SAS URL string or None if file not found
        """
        self.logger.debug(f"Generating SAS URL for file hash: {file_hash[:16]}...")

        try:
            # Get metadata to find blob name
            metadata = self.metadata_manager.get_file_by_hash(file_hash)
            if not metadata:
                self.logger.warning(f"File not found for hash: {file_hash[:16]}...")
                return None

            blob_name = metadata.get('blob_name')
            if not blob_name:
                self.logger.warning(f"No blob_name in metadata for hash: {file_hash[:16]}...")
                return None

            # Parse connection string to get account details
            conn_str = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
            account_name = None
            account_key = None

            for part in conn_str.split(';'):
                if part.startswith('AccountName='):
                    account_name = part.split('=', 1)[1]
                elif part.startswith('AccountKey='):
                    account_key = part.split('=', 1)[1]

            if not account_name or not account_key:
                self.logger.error("Could not parse storage account credentials from connection string")
                return None

            # Determine content type for inline display
            ext = blob_name.lower().rsplit('.', 1)[-1] if '.' in blob_name else ''
            content_types = {
                'pdf': 'application/pdf',
                'png': 'image/png',
                'jpg': 'image/jpeg',
                'jpeg': 'image/jpeg',
                'txt': 'text/plain'
            }
            content_type = content_types.get(ext, 'application/octet-stream')

            # Generate SAS token with content disposition override for inline display
            sas_token = generate_blob_sas(
                account_name=account_name,
                container_name=self.container_name,
                blob_name=blob_name,
                account_key=account_key,
                permission=BlobSasPermissions(read=True),
                expiry=datetime.utcnow() + timedelta(hours=expiry_hours),
                content_disposition='inline',
                content_type=content_type
            )

            # Construct full URL
            sas_url = f"https://{account_name}.blob.core.windows.net/{self.container_name}/{blob_name}?{sas_token}"
            self.logger.info(f"Generated SAS URL for {metadata.get('original_filename', 'unknown')}")

            return sas_url

        except Exception as e:
            self.logger.error(f"Failed to generate SAS URL: {str(e)}", exc_info=True)
            return None

    def get_document_view_url(self, file_hash: str, page: int = None, expiry_hours: int = 1) -> Optional[str]:
        """
        Get a viewable URL for a document, with optional page navigation for PDFs

        Args:
            file_hash: SHA-256 hash of the file
            page: Optional page number for PDF navigation
            expiry_hours: Number of hours until URL expires

        Returns:
            URL string with optional #page=N fragment for PDFs
        """
        sas_url = self.generate_document_url(file_hash, expiry_hours)

        if not sas_url:
            return None

        # Add page fragment for PDFs if page is specified
        if page is not None:
            metadata = self.metadata_manager.get_file_by_hash(file_hash)
            if metadata and metadata.get('file_type', '').lower() == 'pdf':
                # URL fragment for PDF page navigation
                sas_url = f"{sas_url}#page={page}"

        return sas_url

    def ask(self, query: str) -> Tuple[str, List[Dict]]:
        """
        Query the RAG system and return answer with sources

        Args:
            query: User's question

        Returns:
            Tuple of (answer, sources)
            - answer: Generated response string
            - sources: List of source dictionaries with metadata
        """
        self.logger.info(f"Received query: {query[:100]}...")  # Log first 100 chars

        # Retrieve relevant chunks
        self.logger.debug("Performing similarity search in vector store")
        docs = self.vector_store.similarity_search(query, k=3)
        self.logger.info(f"Retrieved {len(docs)} relevant documents")

        # Build context
        context = "\n\n".join([doc.page_content for doc in docs])
        self.logger.debug(f"Built context with {len(context)} characters")

        # Generate response with enhanced prompt
        template = """You are a professional assistant helping with document analysis.
Use the following context to answer the question. If you don't know the answer based on the context, say so clearly.

Context:
{context}

Question: {question}

Answer:"""

        prompt = PromptTemplate.from_template(template)
        formatted_prompt = prompt.format(context=context, question=query)
        self.logger.debug("Invoking LLM for response generation")
        response = self.llm.invoke(formatted_prompt)
        self.logger.info(f"Generated response with {len(response.content)} characters")

        # Extract sources for display with view URLs
        sources = []
        for doc in docs:
            file_hash = doc.metadata.get('file_hash', '')
            page = doc.metadata.get('page', None)

            # Generate view URL for the source document
            view_url = None
            if file_hash:
                view_url = self.get_document_view_url(file_hash, page=page)

            sources.append({
                'filename': doc.metadata.get('original_filename', 'Unknown'),
                'page': page if page is not None else 'N/A',
                'snippet': doc.page_content[:200] + '...' if len(doc.page_content) > 200 else doc.page_content,
                'file_hash': file_hash,
                'view_url': view_url
            })
        self.logger.debug(f"Extracted {len(sources)} sources with view URLs")

        return response.content, sources

    def ask_agent(self, query: str, chat_history: List[Dict] = None) -> Tuple[str, List[Dict]]:
        """
        Query the RAG system using the agentic approach with multi-step reasoning.

        This method uses the RAG Agent which can:
        - Search documents with semantic similarity
        - List available files and filter by tags
        - Compare information across multiple documents
        - Summarize specific documents
        - Perform multi-step reasoning for complex queries

        Args:
            query: User's question
            chat_history: Optional list of previous messages for context
                         [{"role": "user"|"assistant", "content": "..."}]

        Returns:
            Tuple of (answer, sources)
            - answer: Generated response string
            - sources: List of source dictionaries with metadata and view URLs
        """
        self.logger.info(f"Agent query received: {query[:100]}...")

        try:
            # Get or initialize the agent
            agent = self._get_agent()

            # Execute the agent with conversation history for context
            answer, sources = agent.invoke(query, chat_history=chat_history)

            self.logger.info(f"Agent completed. Answer length: {len(answer)}, Sources: {len(sources)}")

            return answer, sources

        except Exception as e:
            self.logger.error(f"Agent query failed: {str(e)}", exc_info=True)
            # Fallback to simple ask() on error
            self.logger.warning("Falling back to simple ask() due to agent error")
            return self.ask(query)

    def delete_file(self, file_hash: str) -> bool:
        """
        Delete file from all storage locations

        Args:
            file_hash: SHA-256 hash of the file to delete

        Returns:
            True if successful

        Raises:
            Exception if deletion fails
        """
        self.logger.info(f"Starting file deletion for hash: {file_hash[:16]}...")

        try:
            # 1. Get metadata with chunk IDs
            self.logger.debug(f"Retrieving metadata for file hash: {file_hash[:16]}...")
            metadata = self.metadata_manager.get_file_by_hash(file_hash)
            if not metadata:
                self.logger.error(f"File with hash {file_hash[:16]}... not found in metadata")
                raise ValueError(f"File with hash {file_hash} not found")

            filename = metadata.get('original_filename', 'Unknown')
            self.logger.info(f"Deleting file: {filename}")

            # 2. Delete from vector store
            # Note: Azure Search deletion by custom IDs
            chunk_count = len(metadata.get('chunk_ids', []))
            self.logger.info(f"Deleting {chunk_count} chunks from vector store")
            for chunk_id in metadata.get('chunk_ids', []):
                try:
                    # Attempt to delete by document_id
                    # This may not work with Azure Search's current implementation
                    self.vector_store.delete([chunk_id])
                    self.logger.debug(f"Deleted chunk: {chunk_id}")
                except Exception as e:
                    # Fallback: mark for manual cleanup
                    self.logger.warning(f"Could not delete chunk {chunk_id}: {e}")
                    pass

            # 3. Delete from blob storage
            self.logger.debug(f"Deleting blob: {metadata['blob_name']}")
            blob_client = self.blob_service.get_blob_client(
                container=self.container_name,
                blob=metadata['blob_name']
            )
            blob_client.delete_blob()
            self.logger.info(f"Deleted blob: {metadata['blob_name']}")

            # 4. Delete metadata
            self.logger.debug(f"Deleting metadata for file hash: {file_hash[:16]}...")
            self.metadata_manager.delete_file(file_hash)
            self.logger.info(f"Successfully deleted file: {filename}")

            return True

        except Exception as e:
            self.logger.error(f"Failed to delete file {file_hash[:16]}...: {str(e)}", exc_info=True)
            raise Exception(f"Failed to delete file: {str(e)}")

    def list_files(self, tags: Optional[List[str]] = None) -> List[Dict]:
        """
        List all uploaded files with optional tag filtering

        Args:
            tags: Optional list of tags to filter by

        Returns:
            List of file metadata dictionaries
        """
        return self.metadata_manager.list_all_files(tags)

    def update_file_tags(self, file_hash: str, tags: List[str]) -> bool:
        """
        Update tags for an existing file

        Args:
            file_hash: SHA-256 hash of the file
            tags: New list of tags

        Returns:
            True if successful
        """
        self.metadata_manager.update_tags(file_hash, tags)
        return True

    def process_single_duplicate(self, file, file_hash: str, action: str, new_tags: List[str] = None) -> Dict:
        """
        Handle a single duplicate file based on user action

        Args:
            file: Uploaded file object
            file_hash: SHA-256 hash (from existing metadata)
            action: 'skip', 'update', or 'force'
            new_tags: New tags to add if action is 'update'

        Returns:
            Result dictionary with status and message
        """
        if action == 'skip':
            return {'status': 'skipped', 'message': f"Skipped duplicate: {file.name}"}

        elif action == 'update':
            if new_tags:
                self.update_file_tags(file_hash, new_tags)
            return {'status': 'updated', 'message': f"Updated tags for: {file.name}"}

        elif action == 'force':
            # First delete the existing entry
            try:
                self.delete_file(file_hash)
            except:
                pass  # If deletion fails, we'll just overwrite

            # Re-index the file (process as new)
            result = self.ingest_and_index([file], new_tags)
            if result['processed'] > 0:
                return {'status': 'reindexed', 'message': f"Re-indexed: {file.name}"}
            else:
                return {'status': 'error', 'message': f"Failed to re-index: {file.name}"}

        return {'status': 'error', 'message': 'Invalid action'}

    def store_generated_document_metadata(self, generation_result: Dict) -> None:
        """
        Store metadata for a generated document

        Args:
            generation_result: Result dictionary from document_generator.generate()
        """
        try:
            import hashlib

            # Create unique ID for generated document
            doc_id = hashlib.sha256(
                f"{generation_result['filename']}{generation_result['generation_date']}".encode()
            ).hexdigest()

            # Store in Azure Table Storage
            metadata = {
                'file_hash': doc_id,  # Using doc_id as partition key
                'original_filename': generation_result['filename'],
                'document_id': doc_id,
                'template_id': generation_result['template_id'],
                'blob_name': f"generated/{generation_result['filename']}",
                'file_size': 0,  # TODO: Get actual file size
                'file_type': 'docx',
                'upload_timestamp': generation_result['generation_date'],
                'generation_date': generation_result['generation_date'],
                'client_name': generation_result.get('variables_used', {}).get('client_name', 'Unknown'),
                'document_type': 'generated',
                'variables_used': str(generation_result.get('variables_used', {})),
                'status': 'generated',
                'tags': ['generated'],
                'chunk_ids': []  # Generated documents are not indexed in vector store
            }

            # Use existing metadata manager
            self.metadata_manager.save_metadata(metadata)

            self.logger.info(f"Stored metadata for generated document: {doc_id}")

        except Exception as e:
            self.logger.error(f"Failed to store generated document metadata: {e}")
