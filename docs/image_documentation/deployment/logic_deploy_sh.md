[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)
***

# Deployment Logic Diagram: `deploy.sh`

This flowchart visualizes the procedural logic of the `deploy.sh` script, which automates deployment to Azure.

```mermaid
graph TD
    A[Start deploy.sh] --> B{Parse Command-Line Arguments <br> (-r, -e, -l, ...)}
    B --> C{Check Prerequisites <br> (az, docker, .env)}
    C -- Fail --> C_F[Exit with Error]
    C -- Pass --> D[Load .env file];
    D --> E{Create Resource Group <br> (if not exists)}
    E --> F{Setup ACR <br> (if name provided)}
    F --> G{Skip Docker Build?}
    G -- No --> H[Build Docker image from Dockerfile]
    H --> I{ACR Name Provided?}
    I -- Yes --> J[Push image to ACR]
    J --> K[Deploy Bicep Template <br> (az deployment group create)]
    G -- Yes --> K
    I -- No --> K
    K --> L{ACR Name Provided?}
    L -- Yes --> M[Configure ACR Auth for App Service]
    M --> N[Print Deployment Summary]
    L -- No --> N
    N --> Z[End: Success]

    style A fill:#f0f0f0,stroke:#333
    style Z fill:#f0f0f0,stroke:#333
```

### Logic Description

The `deploy.sh` script is a procedural orchestrator for deploying the application to Azure. It wraps a series of Azure CLI and Docker commands into a single, configurable workflow.

1.  **Configuration**: The script begins by parsing command-line arguments to set variables like the environment, resource group, and location. It has built-in defaults and help flags.
2.  **Prerequisites Check**: It validates that all required tools (`az` CLI, `docker`) are installed and that the user is logged into an Azure account.
3.  **Load Secrets**: It sources the `.env` file to load all the necessary secrets (API keys, connection strings) into the script's environment. It validates that all required variables are present.
4.  **Infrastructure Setup**:
    -   It ensures the target Azure Resource Group exists, creating it if necessary.
    -   If an Azure Container Registry (ACR) name is provided, it ensures the ACR exists and logs the Docker client into it.
5.  **Build & Push (Optional)**:
    -   Unless the `--skip-build` flag is used, it executes `docker build` using the project's main `Dockerfile`.
    -   If an ACR is configured, it then `docker push`es the newly built image to the registry.
6.  **Bicep Deployment**: This is the core infrastructure step.
    -   It calls `az deployment group create`.
    -   It points to the `app-service.bicep` template file.
    -   It dynamically constructs a list of parameters to pass to the Bicep template, including the image tag to use and all the secrets loaded from the `.env` file. This securely injects the secrets into the App Service's application settings.
7.  **Authentication**: If an ACR was used, it configures the newly created App Service's managed identity with the `AcrPull` role, allowing the App Service to securely pull the Docker image from the private registry without needing passwords.
8.  **Summary**: Finally, it queries Azure to get the URL of the deployed application and prints a summary to the console for the user.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)
