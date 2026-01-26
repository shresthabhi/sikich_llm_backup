"""Sikich Assistant - Streamlit UI (UI-ONLY CODE)"""

import os
import base64
import requests
import streamlit as st
import pandas as pd
from dotenv import load_dotenv
from core.orchestrator import EnhancedAzureRAGOrchestrator


@st.cache_data(ttl=300)  # Cache for 5 minutes
def fetch_pdf_as_base64(url: str) -> str:
    """Fetch PDF from URL and return as base64 string"""
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        return base64.b64encode(response.content).decode('utf-8')
    except Exception as e:
        return None

# Load environment variables
load_dotenv()

# Page configuration
st.set_page_config(page_title="Sikich Assistant", page_icon="☁️", layout="wide")

# Custom CSS to fix chat input at bottom
st.markdown("""
<style>
    /* Fix chat input at the bottom of the viewport */
    .stChatInput {
        position: fixed !important;
        bottom: 0 !important;
        left: 21rem !important;  /* Start after sidebar */
        right: 0 !important;
        z-index: 1000 !important;
        background: var(--background-color) !important;
        padding: 1rem 0 !important;
        border-top: 1px solid var(--secondary-background-color) !important;
        box-shadow: 0 -2px 10px rgba(0, 0, 0, 0.1) !important;
    }

    /* Light mode specific */
    [data-theme="light"] .stChatInput {
        background: white !important;
        border-top: 1px solid #e0e0e0 !important;
    }

    /* Dark mode specific */
    [data-theme="dark"] .stChatInput {
        background: #0e1117 !important;
        border-top: 1px solid #262730 !important;
    }

    /* Add padding to main content to prevent overlap with fixed input */
    .main .block-container {
        padding-bottom: 120px !important;
    }

    /* Ensure chat messages container has proper scrolling */
    section[data-testid="stVerticalBlock"] > div:has(.stChatMessage) {
        max-height: calc(100vh - 300px) !important;
        overflow-y: auto !important;
    }

    /* When sidebar is collapsed, extend to full width */
    [data-testid="collapsedControl"] ~ .main .stChatInput {
        left: 0 !important;
    }

    /* Mobile responsive */
    @media (max-width: 768px) {
        .stChatInput {
            left: 0 !important;  /* Full width on mobile */
        }

        .main .block-container {
            padding-bottom: 140px !important;
        }
    }

    /* Smooth scrolling for chat container */
    .stChatMessage {
        scroll-behavior: smooth !important;
    }

    /* Improve chat input focus state */
    .stChatInput input:focus {
        border-color: #FF4B4B !important;
        box-shadow: 0 0 0 0.2rem rgba(255, 75, 75, 0.25) !important;
    }
</style>
""", unsafe_allow_html=True)

# Initialize orchestrator (business logic)
if "orchestrator" not in st.session_state:
    try:
        st.session_state.orchestrator = EnhancedAzureRAGOrchestrator()
    except Exception as e:
        st.error(f"Failed to initialize orchestrator. Check your .env file. Error: {e}")

if "messages" not in st.session_state:
    st.session_state.messages = []

# Initialize duplicate handling state
if "pending_duplicates" not in st.session_state:
    st.session_state.pending_duplicates = []
if "duplicate_tags" not in st.session_state:
    st.session_state.duplicate_tags = []

# Initialize upload cancellation state
if "cancel_upload" not in st.session_state:
    st.session_state.cancel_upload = False
if "upload_in_progress" not in st.session_state:
    st.session_state.upload_in_progress = False

# =============================================================================
# SIDEBAR: File Upload & Ingestion
# =============================================================================
with st.sidebar:
    st.header("📤 Data Ingestion")
    st.info("Upload documents to store them in Azure Blob and index them in AI Search.")

    # Multi-file uploader
    uploaded_files = st.file_uploader(
        "Upload documents",
        type=['pdf', 'docx', 'doc', 'pptx', 'ppt', 'xlsx', 'xls', 'txt', 'md', 'png', 'jpg', 'jpeg'],
        accept_multiple_files=True,
        help="Supported formats: PDF, Word, Excel, PowerPoint, Images, Text"
    )

    # Tags input
    tags_input = st.text_input(
        "Add tags (comma-separated)",
        placeholder="e.g., quarterly-report, 2024, finance",
        help="Add tags to organize your documents"
    )
    tags = [t.strip() for t in tags_input.split(',') if t.strip()]

    # Upload button and stop button
    col1, col2 = st.columns([3, 1])

    with col1:
        upload_clicked = st.button("Upload & Index", type="primary", disabled=st.session_state.upload_in_progress)

    with col2:
        if st.session_state.upload_in_progress:
            if st.button("⏹️ Stop", type="secondary"):
                st.session_state.cancel_upload = True
                st.warning("Cancelling upload...")

    if upload_clicked:
        if uploaded_files and "orchestrator" in st.session_state:
            # Reset cancellation flag and set upload in progress
            st.session_state.cancel_upload = False
            st.session_state.upload_in_progress = True

            # Create progress bar and status text
            progress_bar = st.progress(0)
            status_text = st.empty()

            # Process log container
            with st.expander("📋 Detailed Process Log", expanded=True):
                log_container = st.container()
                process_logs = []

            # Stop button placeholder
            stop_button_placeholder = st.empty()

            # Progress callback function with cancellation check
            def update_progress(current, total, message):
                # Check if cancellation requested
                if st.session_state.cancel_upload:
                    process_logs.append(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] ⚠️ Upload cancelled by user")
                    with log_container:
                        st.text("\n".join(process_logs[-10:]))
                    return False  # Signal cancellation

                progress = current / total
                progress_bar.progress(progress)
                status_text.text(f"⏳ [{current}/{total}] {message}")

                # Add to detailed log
                import datetime
                timestamp = datetime.datetime.now().strftime("%H:%M:%S")
                process_logs.append(f"[{timestamp}] {message}")

                # Update log display
                with log_container:
                    st.text("\n".join(process_logs[-10:]))

                return True  # Continue processing

            # Call orchestrator with progress callback
            results = st.session_state.orchestrator.ingest_and_index(
                uploaded_files,
                tags,
                progress_callback=update_progress
            )

            # Clear upload in progress flag
            st.session_state.upload_in_progress = False

            # Clear progress indicators
            progress_bar.empty()
            status_text.empty()
            stop_button_placeholder.empty()

            # Check if upload was cancelled
            if st.session_state.cancel_upload:
                st.warning(f"⚠️ Upload cancelled. Processed: {results['processed']}, Failed: {results['failed']}, Partial files cleaned up.")
                st.session_state.cancel_upload = False  # Reset flag
            else:
                # Store duplicates in session state for handling outside button block
                if results['duplicates']:
                    st.session_state.pending_duplicates = results['duplicates']
                    st.session_state.duplicate_tags = tags
                    st.warning(f"⚠️ Found {len(results['duplicates'])} duplicate file(s). Please review below.")

                # Show results (UI logic)
                if results['processed'] > 0:
                    st.success(f"✅ Successfully processed: {results['processed']} file(s)")
                if results['failed'] > 0:
                    st.error(f"❌ Failed: {results['failed']} file(s)")
                    with st.expander("Error Details"):
                        for detail in results['details']:
                            if '❌' in detail:
                                st.text(detail)
        else:
            st.warning("Please upload at least one file first.")

    # Handle pending duplicates (OUTSIDE upload button block)
    if st.session_state.pending_duplicates:
        st.divider()
        st.subheader("📋 Duplicate Files Detected")
        st.info(f"Found {len(st.session_state.pending_duplicates)} duplicate file(s). Choose an action for each:")

        for idx, dup in enumerate(st.session_state.pending_duplicates):
            with st.expander(f"🔄 {dup['filename']}", expanded=True):
                existing_meta = dup['existing_metadata']

                col1, col2 = st.columns(2)
                with col1:
                    st.markdown("**Current File Info:**")
                    st.caption(f"Date: {existing_meta['upload_timestamp'][:10]}")
                    st.caption(f"Size: {existing_meta['file_size'] / 1024:.2f} KB")
                with col2:
                    st.markdown("**Tags:**")
                    st.caption(', '.join(existing_meta.get('tags', ['None'])))

                action = st.radio(
                    "What would you like to do?",
                    ["Skip (recommended)", "Update tags only", "Force re-index"],
                    key=f"dup_action_{idx}_{dup['filename']}",
                    help="Skip: Don't re-upload | Update tags: Add new tags to existing file | Force: Delete and re-index the file"
                )

                col1, col2 = st.columns([1, 3])
                with col1:
                    if st.button("✅ Apply", key=f"apply_{idx}_{dup['filename']}", type="primary"):
                        # Process user choice through orchestrator
                        action_key = action.lower().split()[0]

                        with st.spinner(f"Processing {dup['filename']}..."):
                            dup_result = st.session_state.orchestrator.process_single_duplicate(
                                dup['file'],
                                existing_meta['file_hash'],
                                action_key,
                                st.session_state.duplicate_tags
                            )

                        st.success(dup_result['message'])

                        # Remove this duplicate from pending list
                        st.session_state.pending_duplicates.pop(idx)

                        # If no more duplicates, clear the session state
                        if not st.session_state.pending_duplicates:
                            st.session_state.pending_duplicates = []
                            st.session_state.duplicate_tags = []

                        st.rerun()

                with col2:
                    if st.button("⏭️ Skip", key=f"skip_{idx}_{dup['filename']}"):
                        # Remove this duplicate from pending list without processing
                        st.session_state.pending_duplicates.pop(idx)

                        # If no more duplicates, clear the session state
                        if not st.session_state.pending_duplicates:
                            st.session_state.pending_duplicates = []
                            st.session_state.duplicate_tags = []

                        st.info(f"Skipped {dup['filename']}")
                        st.rerun()

        # Button to clear all duplicates
        if st.button("🗑️ Clear All Duplicates", type="secondary"):
            st.session_state.pending_duplicates = []
            st.session_state.duplicate_tags = []
            st.info("All duplicate notifications cleared.")
            st.rerun()

    # Document Generation Section
    st.divider()
    st.header("📄 Document Generation")

    if st.button("➕ Create New Document", type="secondary", use_container_width=True):
        if "orchestrator" not in st.session_state:
            st.error("System not initialized")
        else:
            # Add message to chat to start document generation flow
            st.session_state.messages.append({
                "role": "user",
                "content": "I want to create a new document"
            })
            st.rerun()

    st.caption("Use Agent Mode to generate SOWs, proposals, and reports based on templates")

# =============================================================================
# MAIN AREA: Tabs for Chat, File Management, and Generated Documents
# =============================================================================
tab1, tab2, tab3 = st.tabs(["💬 Chat", "📁 File Management", "📄 Generated Documents"])

# -----------------------------------------------------------------------------
# TAB 1: Chat Interface
# -----------------------------------------------------------------------------
with tab1:
    st.title("Sikich Assistant")

    # Agent mode toggle
    col1, col2 = st.columns([3, 1])
    with col2:
        agent_mode = st.toggle(
            "Agent Mode",
            value=True,
            help="Enable for complex queries requiring multi-step reasoning, document comparison, summarization, or generating new documents (SOWs, proposals)"
        )
    with col1:
        if agent_mode:
            st.caption("Agent Mode: Multi-step reasoning enabled. Tools: search, compare, summarize, list files, generate documents")
        else:
            st.caption("Simple Q&A: Direct retrieval for quick answers")

    # Chat messages container with scrolling
    chat_container = st.container()

    with chat_container:
        # Display chat history
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

                # Show sources if available
                if "sources" in message and message["sources"]:
                    with st.expander("📚 Sources"):
                        for i, source in enumerate(message["sources"], 1):
                            st.markdown(f"**Source {i}:** {source['filename']} (Page {source['page']})")
                            st.caption(source['snippet'])
                            if source.get('view_url'):
                                with st.expander(f"📄 View PDF - Page {source['page']}", expanded=False):
                                    # Fetch PDF and embed as base64
                                    pdf_base64 = fetch_pdf_as_base64(source['view_url'])
                                    if pdf_base64:
                                        page_num = source.get('page', 1) or 1
                                        pdf_display = f'''
                                        <iframe
                                            src="data:application/pdf;base64,{pdf_base64}#page={page_num}"
                                            width="100%"
                                            height="600px"
                                            style="border: none;">
                                        </iframe>
                                        '''
                                        st.markdown(pdf_display, unsafe_allow_html=True)
                                    else:
                                        st.error("Failed to load PDF")
                            if i < len(message["sources"]):
                                st.divider()

    # Chat input (will be fixed at bottom via CSS)
    if prompt := st.chat_input("Ask a question about your documents"):
        # Add user message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # Get response from orchestrator (business logic)
        with st.chat_message("assistant"):
            if "orchestrator" in st.session_state:
                spinner_text = "Agent reasoning..." if agent_mode else "Searching and generating..."
                with st.spinner(spinner_text):
                    # Business logic call - use agent or simple ask based on toggle
                    if agent_mode:
                        # Pass conversation history for context
                        answer, sources = st.session_state.orchestrator.ask_agent(
                            prompt,
                            chat_history=st.session_state.messages
                        )
                    else:
                        answer, sources = st.session_state.orchestrator.ask(prompt)

                    # Display (UI logic)
                    st.markdown(answer)

                    if sources:
                        with st.expander("📚 Sources"):
                            for i, source in enumerate(sources, 1):
                                st.markdown(f"**Source {i}:** {source['filename']} (Page {source['page']})")
                                st.caption(source['snippet'])
                                if source.get('view_url'):
                                    with st.expander(f"📄 View PDF - Page {source['page']}", expanded=False):
                                        # Fetch PDF and embed as base64
                                        pdf_base64 = fetch_pdf_as_base64(source['view_url'])
                                        if pdf_base64:
                                            page_num = source.get('page', 1) or 1
                                            pdf_display = f'''
                                            <iframe
                                                src="data:application/pdf;base64,{pdf_base64}#page={page_num}"
                                                width="100%"
                                                height="600px"
                                                style="border: none;">
                                            </iframe>
                                            '''
                                            st.markdown(pdf_display, unsafe_allow_html=True)
                                        else:
                                            st.error("Failed to load PDF")
                                if i < len(sources):
                                    st.divider()

                    # Save to history
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": answer,
                        "sources": sources
                    })
            else:
                st.error("Orchestrator not initialized. Fix environment variables (.env)")

# -----------------------------------------------------------------------------
# TAB 2: File Management
# -----------------------------------------------------------------------------
with tab2:
    st.title("File Management")

    if "orchestrator" not in st.session_state:
        st.error("Orchestrator not initialized.")
    else:
        # Get all files from orchestrator
        all_files = st.session_state.orchestrator.list_files()

        if not all_files:
            st.info("No files uploaded yet. Upload files using the sidebar.")
        else:
            # Extract unique tags for filter
            all_tags = set()
            for f in all_files:
                all_tags.update(f.get('tags', []))

            # Tag filter (UI logic)
            if all_tags:
                selected_tags = st.multiselect(
                    "Filter by tags",
                    sorted(all_tags),
                    help="Select tags to filter files"
                )
            else:
                selected_tags = []

            # Get filtered files from orchestrator
            files = st.session_state.orchestrator.list_files(tags=selected_tags) if selected_tags else all_files

            # Display files table (UI logic)
            if files:
                st.subheader(f"Uploaded Files ({len(files)})")

                # Create DataFrame for display
                df = pd.DataFrame([{
                    'Filename': f['original_filename'],
                    'Size (KB)': f"{f['file_size'] / 1024:.2f}",
                    'Type': f['file_type'],
                    'Uploaded': f['upload_timestamp'][:10],
                    'Tags': ', '.join(f.get('tags', [])) or 'None',
                    'Hash': f['file_hash'][:8] + '...'
                } for f in files])

                st.dataframe(df, use_container_width=True, hide_index=True)

                # Delete functionality (UI logic + orchestrator call)
                st.subheader("Delete File")

                file_to_delete = st.selectbox(
                    "Select file to delete",
                    options=[f['file_hash'] for f in files],
                    format_func=lambda h: next(f['original_filename'] for f in files if f['file_hash'] == h),
                    help="This will remove the file from blob storage, vector index, and metadata"
                )

                col1, col2 = st.columns([1, 4])
                with col1:
                    if st.button("🗑️ Delete Selected File", type="primary"):
                        try:
                            # Business logic in orchestrator
                            st.session_state.orchestrator.delete_file(file_to_delete)
                            st.success("File deleted successfully!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Failed to delete: {str(e)}")

                with col2:
                    st.caption("⚠️ This action cannot be undone")
            else:
                st.info(f"No files match the selected tags: {', '.join(selected_tags)}")

# -----------------------------------------------------------------------------
# TAB 3: Generated Documents
# -----------------------------------------------------------------------------
with tab3:
    st.title("Generated Documents")

    if "orchestrator" not in st.session_state:
        st.error("Orchestrator not initialized.")
    else:
        # Get all files and filter for generated documents
        all_files = st.session_state.orchestrator.list_files()
        generated_docs = [f for f in all_files if f.get('document_type') == 'generated']

        if not generated_docs:
            st.info("No documents generated yet. Use Agent Mode in the Chat tab to create SOWs, proposals, and reports.")
            st.markdown("**To generate a document:**")
            st.markdown("1. Enable **Agent Mode** in the Chat tab")
            st.markdown("2. Ask the agent to create a document (e.g., 'Create an SOW for Acme Corp')")
            st.markdown("3. Follow the agent's prompts to provide required information")
            st.markdown("4. Download your generated document")
        else:
            st.subheader(f"Generated Documents ({len(generated_docs)})")

            # Create DataFrame for display
            df = pd.DataFrame([{
                'Filename': doc.get('original_filename', 'Unknown'),
                'Client': doc.get('client_name', 'N/A'),
                'Template': doc.get('template_id', 'N/A'),
                'Generated': doc.get('generation_date', doc.get('upload_timestamp', ''))[:10],
                'Status': doc.get('status', 'Unknown')
            } for doc in generated_docs])

            st.dataframe(df, use_container_width=True, hide_index=True)

            # Download section
            st.subheader("Download Documents")
            st.info("Generated documents are stored in Azure Blob Storage. Use the file hash to retrieve the download URL.")

            # File selector for download
            file_to_view = st.selectbox(
                "Select document to view details",
                options=[f['file_hash'] for f in generated_docs],
                format_func=lambda h: next(f.get('original_filename', 'Unknown') for f in generated_docs if f['file_hash'] == h),
                help="Select a generated document to see details and download link"
            )

            if file_to_view:
                # Get the selected file's details
                selected_doc = next(f for f in generated_docs if f['file_hash'] == file_to_view)

                col1, col2 = st.columns(2)
                with col1:
                    st.markdown("**Document Details:**")
                    st.caption(f"Filename: {selected_doc.get('original_filename', 'Unknown')}")
                    st.caption(f"Client: {selected_doc.get('client_name', 'N/A')}")
                    st.caption(f"Template: {selected_doc.get('template_id', 'N/A')}")
                    st.caption(f"Generated: {selected_doc.get('generation_date', selected_doc.get('upload_timestamp', ''))[:10]}")

                with col2:
                    st.markdown("**Metadata:**")
                    st.caption(f"Status: {selected_doc.get('status', 'Unknown')}")
                    st.caption(f"Tags: {', '.join(selected_doc.get('tags', [])) or 'None'}")

                # Get download URL
                try:
                    blob_name = selected_doc.get('blob_name', '')
                    if blob_name:
                        # Generate SAS URL for download
                        from datetime import datetime, timedelta
                        from azure.storage.blob import generate_blob_sas, BlobSasPermissions

                        blob_client = st.session_state.orchestrator.blob_service.get_blob_client(
                            container="documents",
                            blob=blob_name
                        )

                        # Generate SAS token valid for 1 hour
                        sas_token = generate_blob_sas(
                            account_name=st.session_state.orchestrator.blob_service.account_name,
                            container_name="documents",
                            blob_name=blob_name,
                            account_key=st.session_state.orchestrator.blob_service.credential.account_key,
                            permission=BlobSasPermissions(read=True),
                            expiry=datetime.utcnow() + timedelta(hours=1)
                        )

                        download_url = f"{blob_client.url}?{sas_token}"

                        st.markdown("**Download:**")
                        st.markdown(f"[📥 Download {selected_doc.get('original_filename', 'document')}]({download_url})")
                        st.caption("⏰ Download link valid for 1 hour")
                    else:
                        st.warning("Blob name not found in metadata. Cannot generate download link.")

                except Exception as e:
                    st.error(f"Failed to generate download link: {str(e)}")

            # Delete functionality for generated documents
            st.divider()
            st.subheader("Delete Generated Document")

            doc_to_delete = st.selectbox(
                "Select document to delete",
                options=[f['file_hash'] for f in generated_docs],
                format_func=lambda h: next(f.get('original_filename', 'Unknown') for f in generated_docs if f['file_hash'] == h),
                help="This will remove the generated document from blob storage and metadata",
                key="delete_generated_doc"
            )

            col1, col2 = st.columns([1, 4])
            with col1:
                if st.button("🗑️ Delete Selected Document", type="primary"):
                    try:
                        # Business logic in orchestrator
                        st.session_state.orchestrator.delete_file(doc_to_delete)
                        st.success("Document deleted successfully!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Failed to delete: {str(e)}")

            with col2:
                st.caption("⚠️ This action cannot be undone")
