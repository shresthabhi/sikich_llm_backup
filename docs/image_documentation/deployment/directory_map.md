[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)
***

# Deployment Layer: Directory Map

This document provides a visual map and functional description of the `deployment` directory, which contains assets for packaging and deploying the application.

```mermaid
graph TD
    subgraph deployment
        direction TB
        
        %% Top-level files
        F1("Dockerfile")
        F2("docker-compose.yml")
        F3(".dockerignore")
        F4("README.md")
        F5("SETUP_GUIDE.md")
        
        %% Directories
        D1("azure/")
        
        %% Connections
        deployment --> F1 & F2 & F3 & F4 & F5
        deployment --> D1
        
        subgraph azure
            D1 --> D1F1("app-service.bicep")
            D1 --> D1F2("deploy.sh")
        end
    end

    style deployment fill:#f0f0f0,stroke:#333,stroke-width:2px
```

### Functional Descriptions

| Path | Item | Description |
| :--- | :--- | :--- |
| `deployment/` | **Dockerfile** | Instructions for building the production Docker image for the backend application (FastAPI). |
| `deployment/` | **docker-compose.yml** | Defines the multi-container Docker application, likely specifying the backend service and potentially other services like a database or reverse proxy. |
| `deployment/` | **.dockerignore** | Lists files and directories to exclude from the Docker build context to keep the image small and secure. |
| `deployment/` | **README.md** | Instructions and notes specific to the deployment process. |
| `deployment/` | **SETUP_GUIDE.md** | A step-by-step guide for setting up the deployment environment. |
| `deployment/` | **azure/** | Contains files and scripts specifically for deploying the application to Microsoft Azure. |
| `deployment/azure/`| app-service.bicep | An Infrastructure-as-Code (IaC) file defining the Azure resources (like App Service, App Service Plan) needed for the application. |
| `deployment/azure/`| deploy.sh | A shell script that automates the deployment process to Azure, likely using the Azure CLI to apply the Bicep template and deploy the container. |

---

### Deep Dive & Logic Flows

- **[Internal Dependency Graph](./internal_dependencies.md)**: See the workflow from CI/CD to Docker builds and cloud infrastructure.
- **Sub-folder Analysis**:
    - [Azure](./deep_dive_azure.md)
- **Key File Logic Diagrams**:
    - [Dockerfile](./logic_dockerfile.md)
    - [deploy.sh](./logic_deploy_sh.md)

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)

