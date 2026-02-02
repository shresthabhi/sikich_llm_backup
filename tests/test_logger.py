"""Tests for core/utils/logger.py"""

import pytest
import logging
import os
import tempfile
import shutil
from unittest.mock import patch, MagicMock


def test_setup_logger_creates_logger():
    """Test setup_logger creates a logger with the correct name"""
    from core.utils.logger import setup_logger

    logger = setup_logger("test_logger")

    assert logger is not None
    assert logger.name == "test_logger"
    assert isinstance(logger, logging.Logger)


def test_setup_logger_default_log_level(monkeypatch):
    """Test logger uses INFO level by default"""
    from core.utils.logger import setup_logger

    monkeypatch.delenv("SIKICH_LOG_LEVEL", raising=False)

    logger = setup_logger("test_default_level")

    assert logger.level == logging.INFO


def test_setup_logger_custom_log_level():
    """Test logger respects custom log level parameter"""
    from core.utils.logger import setup_logger

    logger = setup_logger("test_custom_level", log_level="DEBUG")

    assert logger.level == logging.DEBUG


def test_setup_logger_env_var_log_level(monkeypatch):
    """Test logger uses SIKICH_LOG_LEVEL environment variable"""
    from core.utils.logger import setup_logger

    monkeypatch.setenv("SIKICH_LOG_LEVEL", "WARNING")

    logger = setup_logger("test_env_level")

    assert logger.level == logging.WARNING


def test_setup_logger_avoids_duplicate_handlers():
    """Test logger doesn't add duplicate handlers on multiple calls"""
    from core.utils.logger import setup_logger

    # First call
    logger1 = setup_logger("test_duplicate")
    initial_handler_count = len(logger1.handlers)

    # Second call with same name
    logger2 = setup_logger("test_duplicate")

    # Should return same logger without adding more handlers
    assert logger1 is logger2
    assert len(logger2.handlers) == initial_handler_count


def test_setup_logger_creates_log_directory():
    """Test logger creates logs directory if it doesn't exist"""
    from core.utils.logger import setup_logger
    import os

    # Create a temporary directory for testing
    with tempfile.TemporaryDirectory() as tmpdir:
        # Mock the log directory path
        log_dir = os.path.join(tmpdir, "logs")

        with patch("core.utils.logger.os.path.dirname") as mock_dirname:
            # Make it point to our temp directory
            mock_dirname.return_value = tmpdir

            logger = setup_logger("test_log_dir")

            # Directory should be created
            assert os.path.exists(log_dir)


def test_setup_logger_has_file_and_console_handlers():
    """Test logger has both file and console handlers"""
    from core.utils.logger import setup_logger
    from logging.handlers import RotatingFileHandler

    logger = setup_logger("test_handlers")

    # Should have at least 2 handlers (file and console)
    assert len(logger.handlers) >= 2

    # Check handler types
    handler_types = [type(h).__name__ for h in logger.handlers]
    assert 'RotatingFileHandler' in handler_types
    assert 'StreamHandler' in handler_types


def test_setup_logger_file_handler_rotation():
    """Test file handler is configured with rotation"""
    from core.utils.logger import setup_logger
    from logging.handlers import RotatingFileHandler

    logger = setup_logger("test_rotation")

    # Find the file handler
    file_handler = None
    for handler in logger.handlers:
        if isinstance(handler, RotatingFileHandler):
            file_handler = handler
            break

    assert file_handler is not None
    assert file_handler.maxBytes == 10 * 1024 * 1024  # 10MB
    assert file_handler.backupCount == 5


def test_log_function_call_decorator_success():
    """Test log_function_call decorator logs function entry and exit"""
    from core.utils.logger import log_function_call, setup_logger

    logger = setup_logger("test_decorator")

    @log_function_call(logger)
    def sample_function(x, y):
        return x + y

    with patch.object(logger, 'debug') as mock_debug:
        result = sample_function(5, 3)

        assert result == 8
        # Should log entry and exit
        assert mock_debug.call_count == 2


def test_log_function_call_decorator_error():
    """Test log_function_call decorator logs errors"""
    from core.utils.logger import log_function_call, setup_logger

    logger = setup_logger("test_decorator_error")

    @log_function_call(logger)
    def failing_function():
        raise ValueError("Test error")

    with patch.object(logger, 'error') as mock_error:
        with pytest.raises(ValueError):
            failing_function()

        # Should log the error
        mock_error.assert_called_once()
        assert "Test error" in str(mock_error.call_args)


def test_default_logger_exists():
    """Test default_logger is created on import"""
    from core.utils.logger import default_logger

    assert default_logger is not None
    assert isinstance(default_logger, logging.Logger)
    assert default_logger.name == "sikich_rag"


def test_logger_formatter_includes_required_fields():
    """Test logger formatter includes all required fields"""
    from core.utils.logger import setup_logger
    from logging.handlers import RotatingFileHandler

    logger = setup_logger("test_formatter")

    # Get the file handler
    file_handler = None
    for handler in logger.handlers:
        if isinstance(handler, RotatingFileHandler):
            file_handler = handler
            break

    assert file_handler is not None
    formatter = file_handler.formatter

    # Test format string includes required fields
    assert '%(asctime)s' in formatter._fmt
    assert '%(name)s' in formatter._fmt
    assert '%(levelname)s' in formatter._fmt
    assert '%(module)s' in formatter._fmt
    assert '%(lineno)d' in formatter._fmt
    assert '%(message)s' in formatter._fmt


def test_console_handler_level_is_info():
    """Test console handler only logs INFO and above"""
    from core.utils.logger import setup_logger

    logger = setup_logger("test_console_level")

    # Find console handler
    console_handler = None
    for handler in logger.handlers:
        if type(handler).__name__ == 'StreamHandler' and not isinstance(handler, logging.handlers.RotatingFileHandler):
            console_handler = handler
            break

    assert console_handler is not None
    assert console_handler.level == logging.INFO
