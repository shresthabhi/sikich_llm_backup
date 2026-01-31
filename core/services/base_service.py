"""Base service class with common dependencies"""

from typing import Optional
from ..utils.logger import setup_logger


class BaseService:
    """
    Base class for all services providing common functionality.

    All services inherit from this to get:
    - Logger instance
    - Common error handling patterns
    - Shared utilities
    """

    def __init__(self, service_name: str):
        """
        Initialize base service.

        Args:
            service_name: Name for logger identification
        """
        self.logger = setup_logger(service_name)
        self.logger.debug(f"{service_name} initialized")

    def _log_operation_start(self, operation: str, **kwargs):
        """Log the start of an operation with parameters"""
        params_str = ', '.join(f"{k}={v}" for k, v in kwargs.items())
        self.logger.info(f"Starting {operation}: {params_str}")

    def _log_operation_end(self, operation: str, success: bool = True, **kwargs):
        """Log the end of an operation with results"""
        status = "✅ Success" if success else "❌ Failed"
        params_str = ', '.join(f"{k}={v}" for k, v in kwargs.items())
        self.logger.info(f"{status} {operation}: {params_str}")

    def _handle_error(self, operation: str, error: Exception, **context) -> Exception:
        """
        Standardized error handling and logging.

        Args:
            operation: Name of the operation that failed
            error: The exception that occurred
            context: Additional context for debugging

        Returns:
            A new Exception with formatted message
        """
        context_str = ', '.join(f"{k}={v}" for k, v in context.items())
        error_msg = f"{operation} failed: {str(error)}"
        if context_str:
            error_msg += f" (Context: {context_str})"

        self.logger.error(error_msg, exc_info=True)
        return Exception(error_msg)
