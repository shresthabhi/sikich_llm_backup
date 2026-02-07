[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)
***

# Deployment Layer: Internal Dependency Graph

This diagram illustrates the workflow and dependencies within the `deployment` directory, showing how the application is packaged and deployed.

```mermaid
graph TD
    subgraph subgraph_0 ["CI/CD (External)"]
        GHA(".github/workflows/deploy.yml")
    end;
    
    subgraph subgraph_1 ["Local Development"]
        DC("docker-compose.yml")
    end;

    subgraph subgraph_2 ["Deployment Scripts"]
        DS("azure/deploy.sh")
    end;
    
    subgraph subgraph_3 ["Infrastructure as Code"]
        Bicep("azure/app-service.bicep")
    end;
    
    subgraph subgraph_4 ["Containerization"]
        DF("Dockerfile")
        DI(".dockerignore")
    end;
    
    subgraph subgraph_5 ["Source Code (External)"]
        Code("api/, core/, frontend/")
        Reqs("requirements.txt")
    end;
    
    %% CI/CD Flow
    GHA -->|executes| DS
    
    %% Deployment Script Flow
    DS -->|builds image with| DF
    DS -->|provisions infrastructure with| Bicep
    
    %% Docker Compose Flow
    DC -->|builds image with| DF
    
    %% Dockerfile Dependencies
    DF -->|ignores files in| DI
    DF -->|copies code from| Code
    DF -->|installs packages from| Reqs
    
    %% Style definitions
    style subgraph_0 fill:#f0f0f0,stroke:#333
    style subgraph_1 fill:#f0f0f0,stroke:#333
    style subgraph_2 fill:#f0f0f0,stroke:#333
    style subgraph_3 fill:#f0f0f0,stroke:#333
    style subgraph_4 fill:#f0f0f0,stroke:#333
    style subgraph_5 fill:#f0f0f0,stroke:#333

```

### Dependency Flow Description

The `deployment` assets define both the local containerized development environment and the automated cloud deployment pipeline.

1.  **CI/CD Entry Point (`deploy.yml`)**: The process is initiated by the GitHub Actions workflow. On a push to the `master` branch, it runs tests, builds the Docker image, pushes it to a container registry, and then executes the deployment script.

2.  **Deployment Script (`deploy.sh`)**: This is the orchestrator for cloud deployment.
    -   It uses Docker to build a production image based on the `Dockerfile`.
    -   It uses the Azure CLI to deploy the `app-service.bicep` template, which creates the necessary cloud infrastructure.
    -   It configures the deployed App Service to use the newly built Docker image.

3.  **Local Development (`docker-compose.yml`)**: For local development, `docker-compose.yml` provides a simple way to run the application. It directly references the `Dockerfile` to build and run the backend service, injecting environment variables from the `.env` file.

4.  **Containerization (`Dockerfile`)**: This is the blueprint for the application container. It's a multi-stage `Dockerfile` that defines the entire build process:
    -   **Stage 1**: Builds the static frontend assets from the `frontend/` directory.
    -   **Stage 2**: Sets up a Python environment, installs dependencies from `requirements.txt`, copies the `api/` and `core/` source code, and, crucially, copies the built frontend assets from Stage 1 into a `static/` folder.
    -   The final image is a self-contained unit with the FastAPI server configured to serve both the API and the static frontend files.

5.  **Infrastructure (`app-service.bicep`)**: This Bicep file is a declarative template for the Azure resources. It defines the App Service Plan (hosting environment) and the App Service itself, configured to run a container. It also sets up all the necessary application settings (environment variables) that the running container will need to connect to the various Azure backend services (OpenAI, AI Search, Storage, etc.).

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)
