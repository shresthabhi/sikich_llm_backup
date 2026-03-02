"""LLM Provider for managing multiple LLM clients."""

from typing import Literal
from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings

from ..config import Settings


class LLMProvider:
    """
    Centralized provider for initializing and accessing various LLM clients.
    This allows for using different models for different tasks (e.g., a smart model
    for agent chat and a fast, cheaper model for summarization).
    """

    def __init__(self, settings: Settings):
        """
        Initializes all configured LLM clients.

        Args:
            settings: The application settings object.
        """
        # Initialize the "smart" model (e.g., GPT-4) for complex reasoning
        self.smart_llm = AzureChatOpenAI(
            azure_deployment=settings.azure_openai_chat_deployment_smart,
            api_version=settings.azure_openai_api_version,
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            temperature=settings.llm_temperature,
            streaming=True,
        )

        # Initialize the "fast" model (e.g., GPT-3.5-Turbo) for simpler tasks
        self.fast_llm = AzureChatOpenAI(
            azure_deployment=settings.azure_openai_chat_deployment_fast,
            api_version=settings.azure_openai_api_version,
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            temperature=settings.llm_temperature
        )

        # Initialize the embedding model
        self.embedding_model = AzureOpenAIEmbeddings(
            azure_deployment=settings.azure_openai_embedding_deployment,
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            openai_api_version=settings.azure_openai_api_version
        )

    def get_llm(self, model_type: Literal["smart", "fast"] = "smart") -> AzureChatOpenAI:
        """
        Gets a specific chat model client.

        Args:
            model_type: The type of model to get ('smart' or 'fast').

        Returns:
            An instance of AzureChatOpenAI.
        """
        if model_type == "fast":
            return self.fast_llm
        return self.smart_llm

    def get_embedding_model(self) -> AzureOpenAIEmbeddings:
        """
        Gets the embedding model client.
        """
        return self.embedding_model
