"""Sikich Assistant - Streamlit UI (UI-ONLY CODE)"""

import os
import streamlit as st
import pandas as pd
from dotenv import load_dotenv
from core.orchestrator import EnhancedAzureRAGOrchestrator

# Load environment variables
load_dotenv()

# Page configuration
st.set_page_config(page_title="Sikich Assistant", page_icon="☁️", layout="wide")

# Initialize orchestrator (business logic)
if "orchestrator" not in st.session_state:
    try:
        st.session_state.orchestrator = EnhancedAzureRAGOrchestrator()
    except Exception as e:
        st.error(f"Failed to initialize orchestrator. Check your .env file. Error: {e}")

if "messages" not in st.session_state:
    st.session_state.messages = []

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

    # Upload button
    if st.button("Upload & Index", type="primary"):
        if uploaded_files and "orchestrator" in st.session_state:
            # Create progress bar and status text
            progress_bar = st.progress(0)
            status_text = st.empty()

            # Process log container
            with st.expander("📋 Detailed Process Log", expanded=True):
                log_container = st.container()
                process_logs = []

            # Progress callback function
            def update_progress(current, total, message):
                progress = current / total
                progress_bar.progress(progress)
                status_text.text(f"⏳ [{current}/{total}] {message}")

                # Add to detailed log
                import datetime
                timestamp = datetime.datetime.now().strftime("%H:%M:%S")
                process_logs.append(f"[{timestamp}] {message}")

                # Update log display
                with log_container:
                    st.text("\n".join(process_logs[-10:]))  # Show last 10 entries

            # Call orchestrator with progress callback
            results = st.session_state.orchestrator.ingest_and_index(
                uploaded_files,
                tags,
                progress_callback=update_progress
            )

            # Clear progress indicators
            progress_bar.empty()
            status_text.empty()

            # Handle duplicates (UI logic)
            if results['duplicates']:
                st.warning(f"⚠️ Found {len(results['duplicates'])} duplicate file(s)")

                for dup in results['duplicates']:
                    with st.expander(f"Duplicate: {dup['filename']}", expanded=True):
                        existing_meta = dup['existing_metadata']
                        st.info(f"""
                        **Already uploaded:**
                        - Date: {existing_meta['upload_timestamp'][:10]}
                        - Size: {existing_meta['file_size'] / 1024:.2f} KB
                        - Tags: {', '.join(existing_meta.get('tags', ['None']))}
                        """)

                        action = st.radio(
                            "What would you like to do?",
                            ["Skip (recommended)", "Update tags only", "Force re-index"],
                            key=f"dup_action_{dup['filename']}",
                            help="Skip: Don't re-upload | Update tags: Just add new tags | Force: Re-index the file"
                        )

                        if st.button("Apply", key=f"apply_{dup['filename']}"):
                            # Process user choice through orchestrator
                            action_key = action.lower().split()[0]
                            dup_result = st.session_state.orchestrator.process_single_duplicate(
                                dup['file'],
                                existing_meta['file_hash'],
                                action_key,
                                tags
                            )
                            st.success(dup_result['message'])
                            st.rerun()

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

# =============================================================================
# MAIN AREA: Tabs for Chat and File Management
# =============================================================================
tab1, tab2 = st.tabs(["💬 Chat", "📁 File Management"])

# -----------------------------------------------------------------------------
# TAB 1: Chat Interface
# -----------------------------------------------------------------------------
with tab1:
    st.title("Sikich Assistant")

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
                        if i < len(message["sources"]):
                            st.divider()

    # Chat input
    if prompt := st.chat_input("Ask a question about your documents"):
        # Add user message
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # Get response from orchestrator (business logic)
        with st.chat_message("assistant"):
            if "orchestrator" in st.session_state:
                with st.spinner("Searching and generating..."):
                    # Business logic call
                    answer, sources = st.session_state.orchestrator.ask(prompt)

                    # Display (UI logic)
                    st.markdown(answer)

                    if sources:
                        with st.expander("📚 Sources"):
                            for i, source in enumerate(sources, 1):
                                st.markdown(f"**Source {i}:** {source['filename']} (Page {source['page']})")
                                st.caption(source['snippet'])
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
