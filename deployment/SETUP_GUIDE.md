# Azure and GitHub Setup Guide

This guide walks you through the complete setup process for deploying the Sikich Assistant to Azure with automated CI/CD via GitHub Actions.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Azure Setup](#azure-setup)
3. [GitHub Setup](#github-setup)
4. [First Deployment](#first-deployment)
5. [Verification](#verification)

## Prerequisites

### Install Required Tools

#### 1. Azure CLI

**macOS:**
```bash
brew install azure-cli
```

**Windows:**
```powershell
# Download installer from: https://aka.ms/installazurecliwindows
# Or use winget
winget install Microsoft.AzureCLI
```

**Linux:**
```bash
curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash
```

**Verify installation:**
```bash
az --version
# Expected: azure-cli 2.50.0 or higher
```

#### 2. Docker Desktop

Download from: https://www.docker.com/products/docker-desktop

**Verify installation:**
```bash
docker --version
# Expected: Docker version 20.10.0 or higher
```

#### 3. Git

Should already be installed. Verify:
```bash
git --version
```

## Azure Setup

### Step 1: Login to Azure

```bash
# Login to Azure
az login

# List subscriptions
az account list --output table

# Set active subscription (if you have multiple)
az account set --subscription "<subscription-id-or-name>"

# Verify
az account show
```

### Step 2: Create Resource Groups

Create separate resource groups for each environment:

```bash
# Development
az group create \
  --name sikich-dev-rg \
  --location eastus \
  --tags Environment=dev Application=sikich-assistant

# Staging
az group create \
  --name sikich-staging-rg \
  --location eastus \
  --tags Environment=staging Application=sikich-assistant

# Production
az group create \
  --name sikich-prod-rg \
  --location eastus \
  --tags Environment=prod Application=sikich-assistant

# Shared resources (ACR, Key Vault)
az group create \
  --name sikich-shared-rg \
  --location eastus \
  --tags Environment=shared Application=sikich-assistant
```

### Step 3: Create Azure Container Registry

```bash
# Create ACR in shared resource group
az acr create \
  --name sikichacr \
  --resource-group sikich-shared-rg \
  --location eastus \
  --sku Basic \
  --admin-enabled true

# Login to ACR
az acr login --name sikichacr

# Verify
az acr list --output table
```

### Step 4: Create Service Principal for GitHub Actions

This service principal allows GitHub Actions to deploy to Azure.

```bash
# Get subscription ID
SUBSCRIPTION_ID=$(az account show --query id --output tsv)

# Create service principal with contributor access to all environments
az ad sp create-for-rbac \
  --name "sikich-github-actions" \
  --role contributor \
  --scopes \
    /subscriptions/$SUBSCRIPTION_ID/resourceGroups/sikich-dev-rg \
    /subscriptions/$SUBSCRIPTION_ID/resourceGroups/sikich-staging-rg \
    /subscriptions/$SUBSCRIPTION_ID/resourceGroups/sikich-prod-rg \
    /subscriptions/$SUBSCRIPTION_ID/resourceGroups/sikich-shared-rg \
  --sdk-auth

# IMPORTANT: Copy the entire JSON output! You'll need it for GitHub Secrets.
# It should look like:
# {
#   "clientId": "...",
#   "clientSecret": "...",
#   "subscriptionId": "...",
#   "tenantId": "...",
#   ...
# }
```

**Save this JSON output securely!** You'll use it in the next section.

### Step 5: Grant Service Principal ACR Access

```bash
# Get the service principal's client ID from the JSON output above
SP_CLIENT_ID="<client-id-from-above>"

# Get ACR resource ID
ACR_ID=$(az acr show --name sikichacr --resource-group sikich-shared-rg --query id --output tsv)

# Grant AcrPush role (to push images)
az role assignment create \
  --assignee $SP_CLIENT_ID \
  --role AcrPush \
  --scope $ACR_ID

# Verify role assignment
az role assignment list \
  --assignee $SP_CLIENT_ID \
  --scope $ACR_ID \
  --output table
```

### Step 6: Verify Existing Azure Services

Ensure these services already exist (they should be created as per project requirements):

```bash
# Check Azure OpenAI
az cognitiveservices account list \
  --query "[?kind=='OpenAI']" \
  --output table

# Check Azure AI Search
az search service list --output table

# Check Azure Storage
az storage account list --output table

# Get connection strings (save for .env file)
az storage account show-connection-string \
  --name sikichdocs112233 \
  --resource-group <rg-name> \
  --output tsv
```

## GitHub Setup

### Step 1: Configure Repository Secrets

Navigate to your GitHub repository:

1. Go to **Settings** → **Secrets and variables** → **Actions**
2. Click **New repository secret**
3. Add the following secrets:

#### Required Secrets

| Secret Name | Value | Where to Find |
|-------------|-------|---------------|
| `AZURE_CREDENTIALS` | Complete JSON output from service principal creation | Step 4 above |
| `AZURE_OPENAI_API_KEY` | Your Azure OpenAI API key | Azure Portal → OpenAI resource → Keys and Endpoint |
| `AZURE_OPENAI_ENDPOINT` | Your Azure OpenAI endpoint URL | Azure Portal → OpenAI resource → Keys and Endpoint |
| `AZURE_OPENAI_CHAT_DEPLOYMENT` | Chat model deployment name | Azure Portal → OpenAI resource → Deployments |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Embedding model deployment name | Azure Portal → OpenAI resource → Deployments |
| `AZURE_SEARCH_ENDPOINT` | Azure AI Search endpoint | Azure Portal → Search service → Url |
| `AZURE_SEARCH_KEY` | Azure AI Search admin key | Azure Portal → Search service → Keys |
| `AZURE_SEARCH_INDEX_NAME` | Search index name | Usually `sikich_naive_index` |
| `AZURE_STORAGE_CONNECTION_STRING` | Storage account connection string | From Step 6 above |
| `AZURE_STORAGE_CONTAINER` | Blob container name | Usually `landing` |
| `AZURE_METADATA_TABLE_NAME` | Table storage name | Usually `filemetadata` |

**Example: Adding AZURE_CREDENTIALS secret**

1. Click "New repository secret"
2. Name: `AZURE_CREDENTIALS`
3. Value: Paste the entire JSON from service principal creation:
```json
{
  "clientId": "12345678-1234-1234-1234-123456789abc",
  "clientSecret": "your-client-secret",
  "subscriptionId": "87654321-4321-4321-4321-cba987654321",
  "tenantId": "abcdefgh-ijkl-mnop-qrst-uvwxyz123456",
  "activeDirectoryEndpointUrl": "https://login.microsoftonline.com",
  "resourceManagerEndpointUrl": "https://management.azure.com/",
  "activeDirectoryGraphResourceId": "https://graph.windows.net/",
  "sqlManagementEndpointUrl": "https://management.core.windows.net:8443/",
  "galleryEndpointUrl": "https://gallery.azure.com/",
  "managementEndpointUrl": "https://management.core.windows.net/"
}
```
4. Click "Add secret"

Repeat for all secrets in the table above.

### Step 2: Configure Environments

GitHub Environments provide deployment protection rules and environment-specific secrets.

#### Create Staging Environment

1. Go to **Settings** → **Environments**
2. Click **New environment**
3. Name: `staging`
4. Click **Configure environment**
5. (Optional) Add deployment protection rules:
   - Require reviewers: No
   - Wait timer: 0 minutes
   - Deployment branches: `main` only

#### Create Production Environment

1. Click **New environment**
2. Name: `production`
3. Click **Configure environment**
4. **Enable deployment protection rules:**
   - **Required reviewers**: Add team members who must approve production deployments
   - **Wait timer**: 0 minutes (or set a delay if desired)
   - **Deployment branches**: Select "Selected branches" → Add pattern: `main`

This ensures production deployments require manual approval.

### Step 3: Update Workflow Variables (Optional)

If your resource groups or ACR names differ from the defaults, update the workflow file:

Edit `.github/workflows/deploy.yml`:

```yaml
env:
  AZURE_RESOURCE_GROUP: sikich-prod-rg  # Change if different
  AZURE_APP_NAME: sikich-assistant       # Change if different
  ACR_NAME: sikichacr                     # Change if different
  IMAGE_NAME: sikich-assistant-api        # Usually no need to change
```

## First Deployment

### Option 1: Manual Deployment (Recommended for First Time)

This allows you to verify everything works before setting up automated deployments.

#### 1. Create .env File

In the project root, create a `.env` file:

```bash
cd /path/to/project
cp .env.example .env  # If .env.example exists
# OR
nano .env
```

Add all environment variables:

```bash
# Azure OpenAI
AZURE_OPENAI_API_KEY="your-key"
AZURE_OPENAI_ENDPOINT="https://your-instance.openai.azure.com/"
AZURE_OPENAI_CHAT_DEPLOYMENT="chat-model"
AZURE_OPENAI_EMBEDDING_DEPLOYMENT="text-embedding-3-large"

# Azure AI Search
AZURE_SEARCH_ENDPOINT="https://your-search.search.windows.net"
AZURE_SEARCH_KEY="your-search-key"
AZURE_SEARCH_INDEX_NAME="sikich_naive_index"

# Azure Storage
AZURE_STORAGE_CONNECTION_STRING="DefaultEndpointsProtocol=https;AccountName=..."
AZURE_STORAGE_CONTAINER="landing"

# Azure Table Storage
AZURE_METADATA_TABLE_NAME="filemetadata"

# Logging
SIKICH_LOG_LEVEL="INFO"
```

**IMPORTANT**: Never commit `.env` to Git!

#### 2. Test Locally with Docker

```bash
cd deployment
docker-compose up --build
```

In another terminal:
```bash
curl http://localhost:8000/api/health
```

Expected response:
```json
{
  "success": true,
  "data": {
    "status": "ok",
    "version": "1.0.0"
  }
}
```

Stop the container:
```bash
docker-compose down
```

#### 3. Deploy to Azure Development Environment

```bash
cd deployment/azure

./deploy.sh \
  --resource-group sikich-dev-rg \
  --environment dev \
  --location eastus \
  --acr-name sikichacr
```

This will:
- Build the Docker image
- Push to ACR
- Deploy infrastructure via Bicep
- Configure the App Service
- Output the deployment URL

**Wait for completion** (5-10 minutes).

#### 4. Verify Development Deployment

```bash
# Get the URL from the script output, or:
APP_URL=$(az webapp show \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg \
  --query defaultHostName \
  --output tsv)

# Test health endpoint
curl https://$APP_URL/api/health

# View logs
az webapp log tail \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg
```

### Option 2: Automated Deployment via GitHub Actions

Once manual deployment succeeds, enable automated deployments:

#### 1. Push Code to GitHub

```bash
git add .
git commit -m "Add Azure deployment infrastructure"
git push origin main
```

#### 2. Monitor GitHub Actions

1. Go to **Actions** tab in GitHub
2. Watch the "Build and Deploy to Azure" workflow
3. The workflow will:
   - Run tests
   - Build and push Docker image
   - Deploy to staging
   - Wait for manual approval for production

#### 3. Approve Production Deployment

1. Go to **Actions** → Select the running workflow
2. Click on the "deploy-production" job
3. Click **Review deployments**
4. Select **production** environment
5. Click **Approve and deploy**

## Verification

### Health Check

```bash
# Development
curl https://sikich-assistant-dev-app.azurewebsites.net/api/health

# Staging
curl https://sikich-assistant-staging-app.azurewebsites.net/api/health

# Production
curl https://sikich-assistant-prod-app.azurewebsites.net/api/health
```

Expected response:
```json
{
  "success": true,
  "data": {
    "status": "ok",
    "version": "1.0.0"
  }
}
```

### Test API Endpoints

```bash
# Upload a document (requires authentication if implemented)
curl -X POST https://<app-url>/api/documents/upload \
  -F "file=@test.pdf"

# Query documents
curl -X POST https://<app-url>/api/query/search \
  -H "Content-Type: application/json" \
  -d '{"query": "test query"}'
```

### Monitor Application Insights

```bash
# Get Application Insights instrumentation key
az monitor app-insights component show \
  --app sikich-assistant-dev-insights \
  --resource-group sikich-dev-rg \
  --query instrumentationKey \
  --output tsv

# View in portal
az monitor app-insights component show \
  --app sikich-assistant-dev-insights \
  --resource-group sikich-dev-rg \
  --query id \
  --output tsv

# Use the ID to navigate to portal
echo "https://portal.azure.com/#@/resource/<id>/overview"
```

### View Logs in Real-Time

```bash
# Stream logs
az webapp log tail \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg

# Download logs
az webapp log download \
  --name sikich-assistant-dev-app \
  --resource-group sikich-dev-rg \
  --log-file app-logs.zip
```

## Troubleshooting

### Common Issues

#### 1. "az: command not found"

```bash
# Install Azure CLI (see Prerequisites section)
# Then logout and login again to refresh PATH
```

#### 2. "ERROR: No subscriptions found"

```bash
# Login to Azure
az login

# Select subscription
az account set --subscription "<name-or-id>"
```

#### 3. "Docker daemon not running"

```bash
# Start Docker Desktop application
# Wait for it to fully start, then retry
```

#### 4. GitHub Actions fails with authentication error

```bash
# Re-create service principal
az ad sp create-for-rbac --name "sikich-github-actions" --role contributor --scopes /subscriptions/<id> --sdk-auth

# Update AZURE_CREDENTIALS secret in GitHub
```

#### 5. App Service shows "Application Error"

```bash
# Check logs
az webapp log tail --name <app-name> --resource-group <rg-name>

# Common causes:
# - Environment variables not set
# - ACR authentication failed
# - Application startup error

# Verify environment variables
az webapp config appsettings list \
  --name <app-name> \
  --resource-group <rg-name> \
  --output table
```

## Next Steps

1. **Set up custom domain** (optional)
   - Configure custom domain in App Service
   - Add SSL certificate

2. **Enable monitoring alerts**
   - Configure Application Insights alerts
   - Set up email notifications

3. **Implement automated testing**
   - Add integration tests
   - Add performance tests

4. **Set up staging slot for blue-green deployments**
   - Already configured in Bicep template
   - Use swap commands for zero-downtime deployments

5. **Configure auto-scaling** (production only)
   - Set up auto-scale rules in App Service Plan
   - Monitor performance metrics

## Security Checklist

- [ ] Service principal has minimum required permissions
- [ ] All secrets stored in GitHub Secrets (not in code)
- [ ] .env file is in .gitignore
- [ ] Production environment requires manual approval
- [ ] HTTPS only enabled on App Service
- [ ] Managed identity used for ACR authentication
- [ ] Application Insights enabled for monitoring
- [ ] Regular secret rotation schedule established

## Support

If you encounter issues not covered here:

1. Check the [main README](./README.md)
2. Review [Azure App Service troubleshooting](https://docs.microsoft.com/en-us/azure/app-service/troubleshoot-diagnostic-logs)
3. Check Application Insights for errors
4. Contact the DevOps team

---

**Congratulations!** Your Sikich Assistant is now deployed to Azure with automated CI/CD.
