# Azure Deployment Infrastructure

This directory contains all infrastructure-as-code and deployment automation for the Sikich Assistant application.

## Table of Contents

- [Overview](#overview)
- [Directory Structure](#directory-structure)
- [Prerequisites](#prerequisites)
- [Local Development with Docker](#local-development-with-docker)
- [Azure Deployment](#azure-deployment)
- [CI/CD Pipeline](#cicd-pipeline)
- [Environment Configuration](#environment-configuration)
- [Troubleshooting](#troubleshooting)

## Overview

The Sikich Assistant is deployed as a containerized FastAPI application on Azure App Service with the following architecture:

- **Container Runtime**: Docker (Linux)
- **Hosting**: Azure App Service (B1/S1/P1V2 based on environment)
- **Container Registry**: Azure Container Registry (ACR)
- **Monitoring**: Application Insights + Log Analytics
- **Deployment Slots**: Staging slot for blue-green deployments (staging/prod only)

## Directory Structure

```
deployment/
├── README.md                    # This file
├── .dockerignore                # Files excluded from Docker build
├── Dockerfile                   # Multi-stage Docker build configuration
├── docker-compose.yml           # Local development orchestration
└── azure/
    ├── app-service.bicep        # Infrastructure as Code (Bicep)
    └── deploy.sh                # Automated deployment script
```

## Prerequisites

### Required Tools

1. **Docker Desktop** (v20.10+)
   - Download: https://www.docker.com/products/docker-desktop

2. **Azure CLI** (v2.50+)
   - Installation: https://docs.microsoft.com/en-us/cli/azure/install-azure-cli
   - Login: `az login`

3. **Git** (for version control)

### Azure Resources

Before deployment, ensure you have:

1. **Azure Subscription** with sufficient permissions
2. **Existing Azure Services** (created via portal or separate IaC):
   - Azure OpenAI Service (with chat and embedding deployments)
   - Azure AI Search (with index created)
   - Azure Storage Account (with blob container and table)

3. **Environment Variables** configured in `.env` file (see [Environment Configuration](#environment-configuration))

## Local Development with Docker

### Quick Start

```bash
# 1. Navigate to deployment directory
cd deployment

# 2. Ensure .env file exists in project root
ls ../.env

# 3. Build and run with docker-compose
docker-compose up --build

# 4. Access the API
curl http://localhost:8000/api/health
```

### Docker Compose Commands

```bash
# Start services in background
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down

# Rebuild after code changes
docker-compose up --build

# Remove volumes (reset state)
docker-compose down -v
```

### Manual Docker Build

```bash
# Build image
docker build -f deployment/Dockerfile -t sikich-assistant-api:dev .

# Run container
docker run -p 8000:8000 \
  --env-file .env \
  sikich-assistant-api:dev

# Interactive shell for debugging
docker run -it --entrypoint /bin/bash sikich-assistant-api:dev
```

## Azure Deployment

### One-Time Azure Setup

#### 1. Create Azure Container Registry (Optional but Recommended)

```bash
# Create ACR
az acr create \
  --name sikichacr \
  --resource-group sikich-shared-rg \
  --location eastus \
  --sku Basic \
  --admin-enabled true

# Login to ACR
az acr login --name sikichacr
```

#### 2. Create Resource Groups

```bash
# Development
az group create --name sikich-dev-rg --location eastus

# Staging
az group create --name sikich-staging-rg --location eastus

# Production
az group create --name sikich-prod-rg --location eastus
```

### Deployment Script Usage

The `deploy.sh` script automates the entire deployment process:

```bash
cd deployment/azure

# Deploy to development
./deploy.sh \
  --resource-group sikich-dev-rg \
  --environment dev \
  --location eastus

# Deploy to staging with ACR
./deploy.sh \
  --resource-group sikich-staging-rg \
  --environment staging \
  --acr-name sikichacr \
  --location eastus

# Deploy to production with custom tag
./deploy.sh \
  --resource-group sikich-prod-rg \
  --environment prod \
  --acr-name sikichacr \
  --image-tag v1.2.3

# Skip Docker build (if image already exists)
./deploy.sh \
  --resource-group sikich-dev-rg \
  --environment dev \
  --skip-build
```

### Script Parameters

| Parameter | Description | Required | Default |
|-----------|-------------|----------|---------|
| `-r, --resource-group` | Azure resource group name | Yes | - |
| `-e, --environment` | Environment (dev/staging/prod) | No | dev |
| `-l, --location` | Azure region | No | eastus |
| `-a, --app-name` | Application base name | No | sikich-assistant |
| `-c, --acr-name` | Azure Container Registry name | No | - |
| `-t, --image-tag` | Docker image tag | No | YYYYMMDD-HHMMSS |
| `-s, --skip-build` | Skip Docker build/push | No | false |
| `-h, --help` | Show help message | No | - |

### What the Script Does

1. **Checks prerequisites** (Azure CLI, Docker, .env file)
2. **Loads environment variables** from `.env`
3. **Creates resource group** if it doesn't exist
4. **Sets up ACR** (if ACR name provided)
5. **Builds Docker image** (unless `--skip-build`)
6. **Pushes to ACR** (if ACR configured)
7. **Deploys Bicep template** with all parameters
8. **Configures ACR authentication** using managed identity
9. **Outputs deployment summary** with URLs

### Manual Bicep Deployment

```bash
# Deploy infrastructure
az deployment group create \
  --name sikich-deployment-$(date +%Y%m%d-%H%M%S) \
  --resource-group sikich-dev-rg \
  --template-file deployment/azure/app-service.bicep \
  --parameters \
    environment=dev \
    appName=sikich-assistant \
    azureOpenAIKey="<key>" \
    azureOpenAIEndpoint="<endpoint>" \
    # ... (all other parameters from .env)

# View outputs
az deployment group show \
  --name <deployment-name> \
  --resource-group sikich-dev-rg \
  --query properties.outputs
```

### Post-Deployment Verification

```bash
# Get App Service URL
APP_NAME="sikich-assistant-dev-app"
APP_URL=$(az webapp show \
  --name $APP_NAME \
  --resource-group sikich-dev-rg \
  --query defaultHostName \
  --output tsv)

# Test health endpoint
curl https://$APP_URL/api/health

# View logs
az webapp log tail \
  --name $APP_NAME \
  --resource-group sikich-dev-rg

# Open in browser
az webapp browse \
  --name $APP_NAME \
  --resource-group sikich-dev-rg
```

## CI/CD Pipeline

### GitHub Actions Workflow

The `.github/workflows/deploy.yml` pipeline automates deployments on every push to `main`:

**Pipeline Stages:**

1. **Test** (on all branches)
   - Run pytest with coverage
   - Upload coverage reports

2. **Build** (on push to main)
   - Build Docker image
   - Push to Azure Container Registry
   - Tag with commit SHA and timestamp

3. **Deploy to Staging** (on push to main)
   - Deploy to staging environment
   - Run health checks
   - Run smoke tests

4. **Deploy to Production** (manual approval required)
   - Deploy to production staging slot
   - Health check on staging slot
   - Swap to production
   - Verify production health

### Required GitHub Secrets

Configure these in your GitHub repository settings (Settings → Secrets and variables → Actions):

| Secret Name | Description | Example |
|-------------|-------------|---------|
| `AZURE_CREDENTIALS` | Service principal JSON | `{"clientId":"...","clientSecret":"...","subscriptionId":"...","tenantId":"..."}` |
| `AZURE_OPENAI_API_KEY` | Azure OpenAI API key | `DjAmh5y6Uvz7HE...` |
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI endpoint URL | `https://sikichllmcall.openai.azure.com/` |
| `AZURE_OPENAI_CHAT_DEPLOYMENT` | Chat model deployment name | `chat-model` |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Embedding model deployment | `text-embedding-3-large` |
| `AZURE_SEARCH_ENDPOINT` | Azure AI Search endpoint | `https://skch27.search.windows.net` |
| `AZURE_SEARCH_KEY` | Azure AI Search admin key | `l9Pc7YH3CFk...` |
| `AZURE_SEARCH_INDEX_NAME` | Search index name | `sikich_naive_index` |
| `AZURE_STORAGE_CONNECTION_STRING` | Storage account connection string | `DefaultEndpointsProtocol=https;...` |
| `AZURE_STORAGE_CONTAINER` | Blob container name | `landing` |
| `AZURE_METADATA_TABLE_NAME` | Table storage name | `filemetadata` |

### Creating Azure Service Principal for GitHub Actions

```bash
# Create service principal with contributor role
az ad sp create-for-rbac \
  --name "sikich-github-actions" \
  --role contributor \
  --scopes /subscriptions/<subscription-id>/resourceGroups/sikich-prod-rg \
  --sdk-auth

# Copy the entire JSON output to AZURE_CREDENTIALS secret
```

### Environment Protection Rules

Configure in GitHub (Settings → Environments):

1. **staging** environment:
   - No protection rules (auto-deploy)

2. **production** environment:
   - Required reviewers (add team members)
   - Deployment branches: `main` only

### Triggering Deployments

```bash
# Automatic: Push to main
git push origin main

# Manual: Trigger via GitHub UI
# Go to Actions → Build and Deploy to Azure → Run workflow

# Manual: Trigger via CLI (requires gh CLI)
gh workflow run deploy.yml
```

## Environment Configuration

### .env File Template

Create a `.env` file in the project root with the following variables:

```bash
# Azure OpenAI (Embedding & LLM)
AZURE_OPENAI_API_KEY="your-openai-key"
AZURE_OPENAI_ENDPOINT="https://your-instance.openai.azure.com/"
AZURE_OPENAI_CHAT_DEPLOYMENT="chat-model"
AZURE_OPENAI_EMBEDDING_DEPLOYMENT="text-embedding-3-large"

# Azure AI Search (Vector DB)
AZURE_SEARCH_ENDPOINT="https://your-search.search.windows.net"
AZURE_SEARCH_KEY="your-search-key"
AZURE_SEARCH_INDEX_NAME="sikich_naive_index"

# Azure Storage (Data Sources)
AZURE_STORAGE_CONNECTION_STRING="DefaultEndpointsProtocol=https;AccountName=..."
AZURE_STORAGE_CONTAINER="landing"

# Azure Table Storage (File Metadata)
AZURE_METADATA_TABLE_NAME="filemetadata"

# Optional: Logging
SIKICH_LOG_LEVEL="INFO"  # DEBUG, INFO, WARNING, ERROR
```

### Security Best Practices

1. **Never commit .env to version control**
   - Already in `.gitignore`
   - Verify: `git status` should not show `.env`

2. **Use Azure Key Vault in production**
   - Store secrets in Key Vault
   - Reference via App Service configuration
   - Enable managed identity

3. **Rotate secrets regularly**
   - Azure OpenAI keys: Every 90 days
   - Storage keys: Every 90 days
   - Service principal credentials: Every 180 days

4. **Use managed identity where possible**
   - App Service → ACR (AcrPull role)
   - App Service → Storage (Storage Blob Data Contributor)
   - App Service → Search (Search Service Contributor)

## Troubleshooting

### Docker Build Issues

**Problem**: Build fails with "No such file or directory"

```bash
# Solution: Ensure you're in the project root, not deployment/
cd /path/to/project/root
docker build -f deployment/Dockerfile -t sikich-api .
```

**Problem**: System dependencies missing (tesseract, poppler)

```bash
# Solution: Ensure apt-get packages are installed in Dockerfile
# Already included in provided Dockerfile
```

### Deployment Script Issues

**Problem**: "Azure CLI not found"

```bash
# Solution: Install Azure CLI
brew install azure-cli  # macOS
# OR follow https://docs.microsoft.com/en-us/cli/azure/install-azure-cli
```

**Problem**: "Not logged in to Azure"

```bash
# Solution: Login to Azure
az login

# Verify subscription
az account show
```

**Problem**: "Resource group not found"

```bash
# Solution: Create resource group first
az group create --name sikich-dev-rg --location eastus

# Or let the script create it (it should auto-create)
```

### Azure App Service Issues

**Problem**: Container doesn't start (Application Error)

```bash
# View container logs
az webapp log tail \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg

# Check deployment logs
az webapp log deployment show \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg

# Common causes:
# 1. Environment variables not set correctly
# 2. ACR authentication not configured
# 3. Port mismatch (ensure WEBSITES_PORT=8000)
```

**Problem**: Health check fails

```bash
# Verify health endpoint locally first
docker run -p 8000:8000 --env-file .env sikich-assistant-api:latest
curl http://localhost:8000/api/health

# Check App Service configuration
az webapp config show \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg

# Ensure healthCheckPath is set to /api/health
```

**Problem**: ACR authentication fails

```bash
# Verify ACR exists
az acr show --name sikichacr

# Verify managed identity has AcrPull role
az role assignment list \
  --assignee <app-service-principal-id> \
  --scope <acr-resource-id>

# Manually assign role
az role assignment create \
  --assignee <principal-id> \
  --role AcrPull \
  --scope <acr-id>
```

### CI/CD Pipeline Issues

**Problem**: GitHub Actions fails at "Build and push Docker image"

```bash
# Solution: Verify AZURE_CREDENTIALS secret is set correctly
# Re-create service principal:
az ad sp create-for-rbac \
  --name "sikich-github-actions" \
  --role contributor \
  --scopes /subscriptions/<sub-id> \
  --sdk-auth
```

**Problem**: Deployment fails with "Parameter validation failed"

```bash
# Solution: Check all required secrets are set in GitHub
# Go to Settings → Secrets → Actions
# Verify all secrets from the table above are present
```

**Problem**: Health check times out in pipeline

```bash
# Solution: Increase timeout or check App Service startup time
# In deploy.yml, increase sleep time after deployment
# Check Application Insights for startup errors
```

### General Debugging

**Enable verbose logging:**

```bash
# In .env
SIKICH_LOG_LEVEL=DEBUG

# In App Service
az webapp config appsettings set \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg \
  --settings SIKICH_LOG_LEVEL=DEBUG

# Restart app
az webapp restart \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg
```

**Access container shell:**

```bash
# SSH into App Service container
az webapp ssh \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg

# Or via portal: https://portal.azure.com → App Service → SSH
```

**Check Application Insights:**

```bash
# View recent exceptions
az monitor app-insights query \
  --app <app-insights-name> \
  --analytics-query "exceptions | take 50 | order by timestamp desc"

# View recent traces
az monitor app-insights query \
  --app <app-insights-name> \
  --analytics-query "traces | where severityLevel >= 3 | take 50"
```

## Additional Resources

- [Azure App Service Documentation](https://docs.microsoft.com/en-us/azure/app-service/)
- [Azure Bicep Documentation](https://docs.microsoft.com/en-us/azure/azure-resource-manager/bicep/)
- [Docker Documentation](https://docs.docker.com/)
- [GitHub Actions Documentation](https://docs.github.com/en/actions)
- [FastAPI Deployment](https://fastapi.tiangolo.com/deployment/)

## Support

For issues or questions:

1. Check logs: `az webapp log tail --name <app-name> --resource-group <rg-name>`
2. Review Application Insights for errors
3. Consult troubleshooting section above
4. Contact DevOps team or create an issue in the repository
