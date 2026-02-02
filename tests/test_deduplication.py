"""Tests for core/processing/deduplication.py"""

import pytest
import hashlib
from unittest.mock import MagicMock, Mock
from io import BytesIO


def test_calculate_hash_basic():
    """Test SHA-256 hash calculation for simple bytes"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    test_bytes = b"Hello, World!"
    file_hash = service.calculate_hash(test_bytes)

    # Verify it's a valid SHA-256 hash (64 hex characters)
    assert len(file_hash) == 64
    assert all(c in '0123456789abcdef' for c in file_hash)

    # Verify it matches expected hash
    expected = hashlib.sha256(test_bytes).hexdigest()
    assert file_hash == expected


def test_calculate_hash_empty_bytes():
    """Test hash calculation for empty bytes"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    file_hash = service.calculate_hash(b"")

    # Empty bytes should still produce a valid hash
    assert len(file_hash) == 64
    expected = hashlib.sha256(b"").hexdigest()
    assert file_hash == expected


def test_calculate_hash_large_data():
    """Test hash calculation for large data"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    # 1MB of data
    large_data = b"x" * (1024 * 1024)
    file_hash = service.calculate_hash(large_data)

    assert len(file_hash) == 64
    expected = hashlib.sha256(large_data).hexdigest()
    assert file_hash == expected


def test_calculate_hash_unicode_data():
    """Test hash calculation for unicode/UTF-8 data"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    unicode_text = "Hello 世界 🌍"
    test_bytes = unicode_text.encode('utf-8')
    file_hash = service.calculate_hash(test_bytes)

    assert len(file_hash) == 64
    expected = hashlib.sha256(test_bytes).hexdigest()
    assert file_hash == expected


def test_calculate_hash_streaming_basic():
    """Test streaming hash calculation for file-like object"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    # Create file-like object
    file_content = b"Hello, streaming world!"
    file_obj = BytesIO(file_content)

    file_hash = service.calculate_hash_streaming(file_obj)

    assert len(file_hash) == 64
    expected = hashlib.sha256(file_content).hexdigest()
    assert file_hash == expected

    # Verify file pointer is reset to beginning
    assert file_obj.tell() == 0


def test_calculate_hash_streaming_large_file():
    """Test streaming hash calculation for large file"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    # Create 5MB file
    large_content = b"x" * (5 * 1024 * 1024)
    file_obj = BytesIO(large_content)

    file_hash = service.calculate_hash_streaming(file_obj, chunk_size=4096)

    assert len(file_hash) == 64
    expected = hashlib.sha256(large_content).hexdigest()
    assert file_hash == expected
    assert file_obj.tell() == 0


def test_calculate_hash_streaming_custom_chunk_size():
    """Test streaming hash with custom chunk size"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    file_content = b"a" * 10000
    file_obj = BytesIO(file_content)

    # Use very small chunk size
    file_hash = service.calculate_hash_streaming(file_obj, chunk_size=100)

    expected = hashlib.sha256(file_content).hexdigest()
    assert file_hash == expected


def test_calculate_hash_streaming_empty_file():
    """Test streaming hash for empty file"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    file_obj = BytesIO(b"")
    file_hash = service.calculate_hash_streaming(file_obj)

    expected = hashlib.sha256(b"").hexdigest()
    assert file_hash == expected


def test_check_duplicate_exists():
    """Test duplicate detection when file exists"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    existing_metadata = {
        'file_hash': 'abc123',
        'original_filename': 'test.pdf',
        'upload_timestamp': '2026-02-01T10:00:00'
    }
    mock_metadata_manager.get_file_by_hash.return_value = existing_metadata

    service = DeduplicationService(mock_metadata_manager)

    is_duplicate, metadata = service.check_duplicate('abc123')

    assert is_duplicate is True
    assert metadata == existing_metadata
    mock_metadata_manager.get_file_by_hash.assert_called_once_with('abc123')


def test_check_duplicate_not_exists():
    """Test duplicate detection when file doesn't exist"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    mock_metadata_manager.get_file_by_hash.return_value = None

    service = DeduplicationService(mock_metadata_manager)

    is_duplicate, metadata = service.check_duplicate('nonexistent123')

    assert is_duplicate is False
    assert metadata is None
    mock_metadata_manager.get_file_by_hash.assert_called_once_with('nonexistent123')


def test_check_duplicate_empty_hash():
    """Test duplicate detection with empty hash"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    mock_metadata_manager.get_file_by_hash.return_value = None

    service = DeduplicationService(mock_metadata_manager)

    is_duplicate, metadata = service.check_duplicate('')

    assert is_duplicate is False
    assert metadata is None


def test_hash_consistency():
    """Test that same content always produces same hash"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    content = b"Consistent content for testing"

    hash1 = service.calculate_hash(content)
    hash2 = service.calculate_hash(content)

    assert hash1 == hash2


def test_hash_streaming_vs_regular_consistency():
    """Test streaming and regular hash methods produce same result"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    content = b"Test content for consistency check"

    regular_hash = service.calculate_hash(content)
    streaming_hash = service.calculate_hash_streaming(BytesIO(content))

    assert regular_hash == streaming_hash


def test_different_content_different_hash():
    """Test different content produces different hashes"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    content1 = b"Content one"
    content2 = b"Content two"

    hash1 = service.calculate_hash(content1)
    hash2 = service.calculate_hash(content2)

    assert hash1 != hash2


def test_file_pointer_not_modified_after_streaming():
    """Test file pointer position is preserved after streaming hash"""
    from core.processing.deduplication import DeduplicationService

    mock_metadata_manager = MagicMock()
    service = DeduplicationService(mock_metadata_manager)

    file_obj = BytesIO(b"Test content for pointer check")
    file_obj.seek(10)  # Move pointer to middle

    # Calculate hash should reset to 0, then back to 0
    service.calculate_hash_streaming(file_obj)

    # Should be at beginning after hash calculation
    assert file_obj.tell() == 0
