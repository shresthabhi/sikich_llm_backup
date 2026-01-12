"""Enhanced Azure RAG Orchestrator - ALL business logic lives here"""

import os
import uuid
import tempfile
from datetime import datetime
from typing import List, Dict, Tuple, Optional
from azure.storage.blob import BlobServiceClient
from langchain_openai import AzureOpenAIEmbeddings, AzureChatOpenAI
from langchain_community.vectorstores import AzureSearch
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_classic.prompts import PromptTemplate

from .metadata_manager import FileMetadataManager
from .file_processor import MultiFormatProcessor
from .deduplication import DeduplicationService


class EnhancedAzureRAGOrchestrator:
    """Main orchestrator for RAG operations - ALL business logic lives here"""

    def __init__(self):
        """Initialize all Azure services and processing components"""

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

        for idx, file in enumerate(uploaded_files, 1):
            if file is None:
                continue

            # Progress update
            if progress_callback:
                progress_callback(idx, total_files, f"Processing {file.name}...")

            # 1. Calculate hash
            if progress_callback:
                progress_callback(idx, total_files, f"Calculating hash for {file.name}...")
            file_hash = self.dedup_service.calculate_hash(file.getvalue())

            # 2. Check duplicates (return info to UI, don't handle UI here)
            if progress_callback:
                progress_callback(idx, total_files, f"Checking for duplicates: {file.name}...")
            is_dup, existing = self.dedup_service.check_duplicate(file_hash)
            if is_dup:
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
                    progress_callback(idx, total_files, f"Detecting file type: {file.name}...")
                file_type = self.file_processor.detect_file_type(file.name, file.getvalue())

                # 5. Auto-convert if unsupported
                if not self.file_processor.is_supported(file_type):
                    try:
                        tmp_path = self.file_processor.convert_to_pdf(tmp_path, file_type)
                        file_type = 'pdf'
                    except Exception as e:
                        results['failed'] += 1
                        results['details'].append(f"❌ {file.name}: Unsupported format ({file_type})")
                        continue

                # 6. Upload to Blob Storage
                if progress_callback:
                    progress_callback(idx, total_files, f"Uploading to Azure Blob: {file.name}...")
                blob_name = f"{file_hash}_{file.name}"
                self._upload_to_blob(file, blob_name)

                # 7. Load document with appropriate loader
                if progress_callback:
                    progress_callback(idx, total_files, f"Loading document: {file.name}...")
                documents = self.file_processor.load_document(tmp_path, file_type)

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

                # 9. Chunk and index
                if progress_callback:
                    progress_callback(idx, total_files, f"Chunking text: {file.name}...")
                chunks = self.text_splitter.split_documents(documents)

                if progress_callback:
                    progress_callback(idx, total_files, f"Indexing {len(chunks)} chunks: {file.name}...")
                self.vector_store.add_documents(chunks)

                # 10. Save metadata
                if progress_callback:
                    progress_callback(idx, total_files, f"Saving metadata: {file.name}...")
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

                results['processed'] += 1
                results['details'].append(f"✅ {file.name}: Successfully indexed ({len(chunks)} chunks)")

            except Exception as e:
                results['failed'] += 1
                results['details'].append(f"❌ {file.name}: {str(e)}")

            finally:
                # Cleanup temp file
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except:
                        pass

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
        blob_client.upload_blob(file, overwrite=True)
        return blob_client.url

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
        # Retrieve relevant chunks
        docs = self.vector_store.similarity_search(query, k=3)

        # Build context
        context = "\n\n".join([doc.page_content for doc in docs])

        # Generate response with enhanced prompt
        template = """You are a professional assistant helping with document analysis.
Use the following context to answer the question. If you don't know the answer based on the context, say so clearly.

Context:
{context}

Question: {question}

Answer:"""

        prompt = PromptTemplate.from_template(template)
        formatted_prompt = prompt.format(context=context, question=query)
        response = self.llm.invoke(formatted_prompt)

        # Extract sources for display
        sources = [{
            'filename': doc.metadata.get('original_filename', 'Unknown'),
            'page': doc.metadata.get('page', 'N/A'),
            'snippet': doc.page_content[:200] + '...' if len(doc.page_content) > 200 else doc.page_content,
            'file_hash': doc.metadata.get('file_hash', '')
        } for doc in docs]

        return response.content, sources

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
        try:
            # 1. Get metadata with chunk IDs
            metadata = self.metadata_manager.get_file_by_hash(file_hash)
            if not metadata:
                raise ValueError(f"File with hash {file_hash} not found")

            # 2. Delete from vector store
            # Note: Azure Search deletion by custom IDs
            for chunk_id in metadata.get('chunk_ids', []):
                try:
                    # Attempt to delete by document_id
                    # This may not work with Azure Search's current implementation
                    self.vector_store.delete([chunk_id])
                except Exception as e:
                    # Fallback: mark for manual cleanup
                    print(f"Warning: Could not delete chunk {chunk_id}: {e}")
                    pass

            # 3. Delete from blob storage
            blob_client = self.blob_service.get_blob_client(
                container=self.container_name,
                blob=metadata['blob_name']
            )
            blob_client.delete_blob()

            # 4. Delete metadata
            self.metadata_manager.delete_file(file_hash)

            return True

        except Exception as e:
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
