"""One-time patch: strip bloated DI layout metadata from existing Azure Search chunks.

DI loader was storing ~718KB of layout data (pages, paragraphs, tables, figures
with pixel coordinates) in every chunk's metadata JSON. This script reads all
chunks, strips the bloated fields, and merges back in batches.

Usage:
    cd Project_v1
    source .venv/bin/activate
    python scripts/patch_strip_di_metadata.py
"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

project_root = Path(__file__).resolve().parent.parent
load_dotenv(project_root / ".env")
load_dotenv(project_root / "config.env", override=True)

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient

# Fields to strip from chunk metadata
DI_FIELDS_TO_STRIP = {
    "pages", "paragraphs", "tables", "figures", "sections",
    "content", "contentFormat", "stringIndexType",
}

BATCH_SIZE = 500


def main():
    endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
    key = os.getenv("AZURE_SEARCH_KEY")
    index = os.getenv("AZURE_SEARCH_INDEX_NAME")

    if not all([endpoint, key, index]):
        print("ERROR: Missing AZURE_SEARCH_ENDPOINT, AZURE_SEARCH_KEY, or AZURE_SEARCH_INDEX_NAME")
        return

    client = SearchClient(
        endpoint=endpoint,
        index_name=index,
        credential=AzureKeyCredential(key),
    )

    print(f"Scanning index '{index}' for chunks with bloated DI metadata...")

    to_patch = []
    scanned = 0
    already_clean = 0

    for result in client.search(search_text="*", select=["id", "metadata"]):
        scanned += 1
        raw_meta = result.get("metadata") or "{}"
        try:
            meta = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
        except Exception:
            continue

        # Check if this chunk has DI layout fields
        if not any(k in meta for k in DI_FIELDS_TO_STRIP):
            already_clean += 1
            continue

        # Strip bloated fields
        old_size = len(raw_meta)
        clean_meta = {k: v for k, v in meta.items() if k not in DI_FIELDS_TO_STRIP}
        new_size = len(json.dumps(clean_meta))

        to_patch.append({
            "id": result["id"],
            "metadata": json.dumps(clean_meta),
            "@search.action": "merge",
        })

        if scanned % 200 == 0:
            print(f"  Scanned {scanned} chunks, {len(to_patch)} need patching...")

    print(f"\nScan complete: {scanned} chunks scanned")
    print(f"  Already clean: {already_clean}")
    print(f"  Need patching: {len(to_patch)}")

    if not to_patch:
        print("Nothing to patch!")
        return

    # Calculate savings
    print(f"\nPatching {len(to_patch)} chunks in batches of {BATCH_SIZE}...")
    patched = 0
    for i in range(0, len(to_patch), BATCH_SIZE):
        batch = to_patch[i : i + BATCH_SIZE]
        client.upload_documents(documents=batch)
        patched += len(batch)
        print(f"  Patched {patched}/{len(to_patch)}")

    print(f"\nDone! Stripped DI metadata from {patched} chunks.")


if __name__ == "__main__":
    main()
