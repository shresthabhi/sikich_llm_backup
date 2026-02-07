[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)
***

# Deployment Deep Dive: `azure`

This document provides a detailed breakdown of the `deployment/azure` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph deployment/azure
        direction LR
        B["app-service.bicep"]
        S["deploy.sh"]
    end
    style deployment/azure fill:#f0f0f0,stroke:#333
```

### Architectural Role

The `azure` directory contains all the assets required to deploy the application to the Microsoft Azure cloud platform. It follows modern DevOps best practices by separating the **procedural deployment logic** (the "how," in `deploy.sh`) from the **declarative infrastructure definition** (the "what," in `app-service.bicep`). This makes the deployment process automated, repeatable, and version-controllable.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`app-service.bicep`** | This is an **Infrastructure-as-Code (IaC)** file written in Azure's Bicep language. It declaratively defines all the Azure resources needed to run the application, including the App Service Plan (the underlying compute), the App Service itself (configured for Linux containers), and associated monitoring resources like Application Insights. It parameterizes key settings like environment names and secrets, allowing the same template to be used for deploying to different environments (dev, staging, prod). |
| **`deploy.sh`** | This is a procedural shell script that orchestrates the entire deployment to Azure. It acts as the "glue" that connects the Docker build process with the Azure infrastructure. Its key responsibilities are: parsing command-line arguments, logging into Azure, building the Docker image, pushing the image to a container registry, and finally, executing an `az deployment group create` command to apply the `app-service.bicep` template with the correct parameters (including secrets loaded from the `.env` file). It is the single entry point for an automated deployment. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Deployment Overview](./directory_map.md)
