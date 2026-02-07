[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Logic Diagram: LLMProvider

This diagram details the structure of the `LLMProvider` class, which serves as a centralized factory for accessing Large Language Models.

```mermaid
classDiagram
    direction TB

    class LLMProvider {
        <<Provider>>
        -Settings settings
        -dict llms
        -AzureOpenAIEmbeddings embedding_model
        
        +__init__(settings) void
        +get_llm(name) BaseChatModel
        +get_embedding_model() AzureOpenAIEmbeddings
    }
    
    class Settings {
        <<Config>>
        +azure_openai_endpoint
        +azure_openai_api_key
        +azure_openai_chat_deployment_smart
        +azure_openai_chat_deployment_fast
        +azure_openai_embedding_deployment
    }
    
    class BaseChatModel {
        <<Interface>>
    }
    class AzureChatOpenAI {
        <<Implementation>>
    }
    class AzureOpenAIEmbeddings {
        <<Implementation>>
    }
    
    BaseChatModel <|-- AzureChatOpenAI
    LLMProvider --> Settings : Uses
    LLMProvider o-- "2" AzureChatOpenAI : Creates & Manages
    LLMProvider o-- "1" AzureOpenAIEmbeddings : Creates & Manages

```

### Class Description

The `LLMProvider` implements the **Provider** or **Factory** design pattern. Its purpose is to encapsulate and centralize all logic related to instantiating and configuring clients for the Azure OpenAI service.

-   **Initialization (`__init__`)**: The provider is initialized with the application's `Settings`. It immediately creates instances for the different language models required by the application:
    -   An **embedding model** (`AzureOpenAIEmbeddings`).
    -   A "smart" chat model (`AzureChatOpenAI`), likely pointing to a powerful deployment like GPT-4 for high-quality reasoning (used by the agent).
    -   A "fast" chat model (`AzureChatOpenAI`), likely pointing to a cheaper and faster deployment for routine tasks like summarization.
    These instances are stored internally.

-   **Public Methods**:
    -   `get_llm(name)`: This method allows any service to request a chat model by its logical name (e.g., `"smart"` or `"fast"`). It returns the appropriate pre-initialized `AzureChatOpenAI` instance from its internal dictionary. This decouples the services from the specific deployment names in the configuration.
    -   `get_embedding_model()`: This method returns the singleton instance of the `AzureOpenAIEmbeddings` client, used for converting text to vectors.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
