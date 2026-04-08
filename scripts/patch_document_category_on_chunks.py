"""One-time script: patch document_category onto all existing chunks in Azure AI Search.

Run AFTER Steps 1-4 (reprocessing) so that metadata already has document_category populated.

Usage:
    source .venv/bin/activate
    python scripts/patch_document_category_on_chunks.py
"""

import json
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(project_root, ".env"))
load_dotenv(os.path.join(project_root, "config.env"), override=True)

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.data.tables import TableServiceClient


def main():
    # Connect to metadata table
    conn_str = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
    table_name = os.getenv("AZURE_METADATA_TABLE_NAME", "file_metadata")
    table_svc = TableServiceClient.from_connection_string(conn_str)
    table_client = table_svc.get_table_client(table_name)

    # Connect to search index
    search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
    search_key = os.getenv("AZURE_SEARCH_KEY")
    index_name = os.getenv("AZURE_SEARCH_INDEX_NAME")
    search_client = SearchClient(
        endpoint=search_endpoint,
        index_name=index_name,
        credential=AzureKeyCredential(search_key),
    )

    # Step 1: Load all metadata with document_category
    print("Loading file metadata...")
    entities = list(table_client.list_entities())
    category_map = {}  # file_hash -> document_category
    for e in entities:
        fh = e.get("PartitionKey", "")
        cat = e.get("document_category", "")
        if fh and cat:
            category_map[fh] = cat

    print(f"Found {len(category_map)} files with document_category set")
    if not category_map:
        print("No files have document_category yet. Run classification reprocessing first (Step 3).")
        return

    # Step 2: Scan search index and batch-patch document_category
    print("Scanning search index for chunks to patch...")
    patched = 0
    skipped = 0
    batch = []

    for result in search_client.search(search_text="*", select=["id", "metadata"]):
        raw_meta = result.get("metadata") or "{}"
        try:
            meta = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
        except Exception:
            meta = {}

        file_hash = meta.get("file_hash", "")
        category = category_map.get(file_hash)

        if category:
            batch.append({
                "id": result["id"],
                "document_category": category,
                "@search.action": "merge",
            })
        else:
            skipped += 1

        # Flush batch every 500 documents
        if len(batch) >= 500:
            search_client.upload_documents(documents=batch)
            patched += len(batch)
            print(f"  Patched {patched} chunks so far...")
            batch = []

    # Flush remaining
    if batch:
        search_client.upload_documents(documents=batch)
        patched += len(batch)

    print(f"\nDone!")
    print(f"  Patched: {patched} chunks")
    print(f"  Skipped (no category): {skipped} chunks")


if __name__ == "__main__":
    main()
