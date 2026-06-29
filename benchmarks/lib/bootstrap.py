"""Standalone bootstrap: build LLM clients + pipeline objects without Azure Storage/Search."""

import os

from dotenv import load_dotenv
from langchain_openai import AzureChatOpenAI

from core.config import Settings
from core.llm import LLMProvider
from core.processing.entity_detector import EntityDetectionPipeline
from core.processing.anonymizer_v2 import AnonymizationServiceV2
from core.processing.file_processor import MultiFormatProcessor

_API_VERSION = "2024-02-01"

# Project root = two levels up from this file (benchmarks/lib/bootstrap.py).
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_env() -> None:
    """Load environment the same way the app does (api/dependencies.py):
    config.env (committed, non-secret defaults — incl. deployment names) first,
    then .env (secrets) with override. Loading only .env would miss the
    AZURE_OPENAI_CHAT_DEPLOYMENT_* names that live in config.env, causing the
    LLM clients to fall back to non-existent deployments (404 DeploymentNotFound).
    """
    load_dotenv(os.path.join(_PROJECT_ROOT, "config.env"))
    load_dotenv(os.path.join(_PROJECT_ROOT, ".env"), override=True)


def build_llm_clients():
    """Return (smart_llm, fast_llm).

    Prefer the app's Settings + LLMProvider. If Settings validation fails
    (e.g. Azure Search/Storage vars absent), fall back to building the two
    Azure OpenAI chat clients directly from AZURE_OPENAI_* only.
    """
    load_env()
    try:
        settings = Settings()
        provider = LLMProvider(settings)
        return provider.get_llm("smart"), provider.get_llm("fast")
    except ValueError:
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        api_key = os.getenv("AZURE_OPENAI_API_KEY")
        smart_dep = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_SMART", "gpt-4")
        fast_dep = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_FAST", "gpt-35-turbo")
        if not endpoint or not api_key:
            raise ValueError(
                "AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY are required."
            )
        smart = AzureChatOpenAI(
            azure_deployment=smart_dep, api_version=_API_VERSION,
            azure_endpoint=endpoint, api_key=api_key, temperature=0,
        )
        fast = AzureChatOpenAI(
            azure_deployment=fast_dep, api_version=_API_VERSION,
            azure_endpoint=endpoint, api_key=api_key, temperature=0,
        )
        return smart, fast


def build_chat_client(deployment: str, api_version: str = "2024-12-01-preview",
                      temperature=None) -> AzureChatOpenAI:
    """Build an Azure chat client for an arbitrary deployment name.

    Used to swap the LLM-verification model (e.g. compare the production
    gpt-4o-mini verifier against a newer model like gpt-5-mini). Newer gpt-5
    models reject temperature=0, so temperature defaults to unset (1).
    """
    load_env()
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    api_key = os.getenv("AZURE_OPENAI_API_KEY")
    if not endpoint or not api_key:
        raise ValueError("AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY are required.")
    kwargs = {"azure_deployment": deployment, "api_version": api_version,
              "azure_endpoint": endpoint, "api_key": api_key}
    if temperature is not None:
        kwargs["temperature"] = temperature
    return AzureChatOpenAI(**kwargs)


def build_anonymizer(spacy_model: str = "en_core_web_lg") -> AnonymizationServiceV2:
    pipeline = EntityDetectionPipeline(spacy_model=spacy_model)
    return AnonymizationServiceV2(pipeline=pipeline)


def build_file_processor() -> MultiFormatProcessor:
    return MultiFormatProcessor()


# Load env on import so every builder (file processor reads Doc Intelligence
# vars at construction) sees config.env + .env, not just build_llm_clients().
load_env()
