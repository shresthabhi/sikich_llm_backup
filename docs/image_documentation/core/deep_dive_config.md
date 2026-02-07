[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `config`

This document provides a detailed breakdown of the `core/config` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph core/config
        direction LR
        S["settings.py"]
    end
    style core/config fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `config` directory serves as the centralized point for application configuration. Its role is to externalize all environment-specific variables and settings (like API keys, endpoints, and feature flags) from the application code. By using Pydantic for settings management, it also provides automatic validation, type casting, and default values, ensuring that the application starts up in a known, valid state. This makes the application portable and easy to configure for different environments (development, staging, production) without code changes.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`settings.py`** | This file defines a `Settings` class that inherits from Pydantic's `BaseSettings`. Each attribute of the class represents an environment variable (e.g., `AZURE_OPENAI_API_KEY`). Pydantic automatically reads these variables from the system environment or a `.env` file at application startup. The file defines types, default values, and validation rules for each setting, and will raise an error if a required setting is missing. An instance of this class is created and used by the `orchestrator` and other modules to access configuration values. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
