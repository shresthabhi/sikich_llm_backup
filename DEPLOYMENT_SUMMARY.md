# Deployment Infrastructure Summary

## Overview

This document provides a high-level summary of the Azure deployment infrastructure implemented for the Sikich Assistant RAG application.

**Status**: ✅ Complete and ready for deployment

**Last Updated**: 2026-02-01

## What Was Created

### 1. Docker Configuration

**Location**: `/deployment/`

| File | Purpose |
|------|---------|
| `Dockerfile` | Multi-stage Docker build for Python 3.12 FastAPI application with system dependencies (tesseract-ocr, poppler-utils) |
| `.dockerignore` | Excludes unnecessary files from Docker build context (logs, .venv, debug files, etc.) |
| `docker-compose.yml` | Local development environment with volume mounts, health checks, and environment variable loading |

**Container Specs**:
- Base image: `python:3.12-slim`
- Exposed port: 8000
- Entry point: `uvicorn api.main:app --host 0.0.0.0 --port 8000`
- Health check: `/api/health` endpoint every 30 seconds
- Runtime directories: `/app/logs`, `/app/templates`

### 2. Azure Infrastructure as Code (Bicep)

**Location**: `/deployment/azure/app-service.bicep`

**Resources Deployed**:

| Resource | SKU/Tier | Purpose |
|----------|----------|---------|
| Log Analytics Workspace | PerGB2018 | Centralized logging (30/90 day retention) |
| Application Insights | Web | APM, distributed tracing, metrics |
| App Service Plan | B1/S1/P1V2 | Linux container hosting (environment-dependent) |
| App Service | Linux + Docker | FastAPI application runtime |
| Staging Slot | (staging/prod only) | Blue-green deployment target |

**Configuration Highlights**:
- System-assigned managed identity enabled
- HTTPS-only enforcement
- Health check path: `/api/health`
- Always On: true (staging/prod)
- Auto-configured Application Insights integration
- ACR authentication via managed identity (AcrPull role)
- Environment-specific SKU selection:
  - **Dev**: B1 (Basic, 1 instance)
  - **Staging**: S1 (Standard, 1 instance)
  - **Prod**: P1V2 (Premium V2, 2 instances)

**Parameters** (all Azure service credentials passed as secure parameters):
- Azure OpenAI: API key, endpoint, chat/embedding deployments
- Azure AI Search: endpoint, key, index name
- Azure Storage: connection string, container name
- Azure Table Storage: table name
- Application settings: log level, Docker registry URL

### 3. Deployment Automation Script

**Location**: `/deployment/azure/deploy.sh`

**Capabilities**:
- Prerequisite validation (Azure CLI, Docker, .env file)
- Environment variable loading and validation
- Resource group creation (idempotent)
- Azure Container Registry setup and authentication
- Docker image build with timestamp tagging
- ACR image push (multi-tag: specific + latest)
- Bicep template deployment with parameter injection
- Managed identity ACR authentication configuration
- Deployment summary with URLs and next steps

**Usage**:
```bash
./deploy.sh -r <resource-group> -e <environment> [-c <acr-name>] [-t <image-tag>]
```

**Safety Features**:
- Set -e (exit on error)
- Set -u (exit on undefined variable)
- Color-coded output (info/warn/error)
- Comprehensive error messages

### 4. CI/CD Pipeline (GitHub Actions)

**Location**: `.github/workflows/deploy.yml`

**Workflow Stages**:

| Job | Trigger | Actions | Environment |
|-----|---------|---------|-------------|
| `test` | All pushes/PRs | Install deps → Run pytest → Upload coverage | N/A |
| `build` | Push to main | Build Docker → Push to ACR → Tag with SHA + timestamp | N/A |
| `deploy-staging` | Push to main | Deploy Bicep → Configure ACR auth → Health check → Smoke tests | `staging` |
| `deploy-production` | Manual approval | Deploy to staging slot → Health check → Swap → Verify production | `production` |

**Key Features**:
- Docker Buildx with layer caching
- Semantic image tagging: `{branch}-{short-sha}-{timestamp}`
- Blue-green deployments to staging slot before production swap
- Automated health checks with retry logic (10 retries, 10s intervals)
- Smoke tests after staging deployment
- Production requires manual approval via GitHub Environments
- Deployment artifacts (image tags) passed between jobs
- Comprehensive error handling and status reporting

**Required GitHub Secrets**:
- `AZURE_CREDENTIALS` (service principal JSON)
- All Azure service credentials (OpenAI, Search, Storage, etc.)

### 5. Documentation

**Location**: `/deployment/`

| Document | Purpose |
|----------|---------|
| `README.md` | Comprehensive deployment guide with troubleshooting |
| `SETUP_GUIDE.md` | Step-by-step Azure and GitHub setup instructions |

**Topics Covered**:
- Local Docker development
- Azure resource provisioning
- Service principal creation
- GitHub Actions configuration
- Environment protection rules
- Health check verification
- Log access and monitoring
- Common issues and resolutions

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                      GitHub Repository                       │
│  ┌────────────────────────────────────────────────────┐    │
│  │  Push to main → GitHub Actions Workflow            │    │
│  │    1. Test (pytest)                                │    │
│  │    2. Build Docker → Push to ACR                   │    │
│  │    3. Deploy to Staging → Health check            │    │
│  │    4. Manual approval → Deploy to Prod             │    │
│  └────────────────────────────────────────────────────┘    │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
         ┌─────────────────────────────────────┐
         │   Azure Container Registry (ACR)    │
         │   sikich-assistant-api:latest       │
         │   sikich-assistant-api:{tag}        │
         └─────────────────┬───────────────────┘
                           │
           ┌───────────────┴──────────────┐
           │                              │
           ▼                              ▼
┌──────────────────────┐      ┌──────────────────────┐
│  Staging Environment │      │ Production Environment│
│  ┌────────────────┐  │      │  ┌────────────────┐  │
│  │ App Service    │  │      │  │ App Service    │  │
│  │ (S1 tier)      │  │      │  │ (P1V2 tier)    │  │
│  │ - Production   │  │      │  │ - Staging slot │  │
│  │   slot         │  │      │  │ - Production   │  │
│  │                │  │      │  │   slot (swap)  │  │
│  │ Managed        │  │      │  │                │  │
│  │ Identity       │  │      │  │ Managed        │  │
│  │   ↓            │  │      │  │ Identity       │  │
│  │ ACR Pull       │  │      │  │   ↓            │  │
│  └────────────────┘  │      │  │ ACR Pull       │  │
│                      │      │  └────────────────┘  │
│  ┌────────────────┐  │      │  ┌────────────────┐  │
│  │ App Insights   │  │      │  │ App Insights   │  │
│  │ + Log Analytics│  │      │  │ + Log Analytics│  │
│  └────────────────┘  │      │  └────────────────┘  │
└──────────────────────┘      └──────────────────────┘
           │                              │
           └──────────────┬───────────────┘
                          │
          ┌───────────────┴────────────────┐
          │                                │
          ▼                                ▼
┌─────────────────────┐        ┌─────────────────────┐
│   Azure OpenAI      │        │  Azure AI Search    │
│   - Chat Model      │        │  - Vector Index     │
│   - Embeddings      │        │  - Hybrid Search    │
└─────────────────────┘        └─────────────────────┘
          │
          ▼
┌─────────────────────┐
│  Azure Storage      │
│  - Blob (docs)      │
│  - Table (metadata) │
└─────────────────────┘
```

## Deployment Workflow

### First-Time Setup

1. **Azure Resources** (one-time)
   ```bash
   az login
   az group create --name sikich-{env}-rg --location eastus
   az acr create --name sikichacr --sku Basic
   az ad sp create-for-rbac --name "sikich-github-actions" --sdk-auth
   ```

2. **GitHub Configuration** (one-time)
   - Add all secrets to repository settings
   - Configure staging and production environments
   - Enable branch protection on `main`

3. **Local Testing** (before first deployment)
   ```bash
   cd deployment
   docker-compose up --build
   curl http://localhost:8000/api/health
   ```

4. **Manual Deployment** (validate infrastructure)
   ```bash
   cd deployment/azure
   ./deploy.sh -r sikich-dev-rg -e dev -c sikichacr
   ```

### Automated Deployment (Ongoing)

```bash
# Make changes to code
git add .
git commit -m "Feature: Add new endpoint"
git push origin main

# GitHub Actions automatically:
# 1. Runs tests
# 2. Builds Docker image
# 3. Pushes to ACR
# 4. Deploys to staging
# 5. Waits for production approval

# Approve production deployment in GitHub UI
# → Deployment to staging slot → Health check → Swap → Verify
```

## Configuration Management

### Environment Variables

All Azure service credentials are configured via:

1. **Local development**: `.env` file (not committed)
2. **Azure deployment**: Bicep template parameters → App Service settings
3. **CI/CD**: GitHub Secrets → Workflow parameters → Bicep deployment

**Required Variables**:
- `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`
- `AZURE_OPENAI_CHAT_DEPLOYMENT`, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`
- `AZURE_SEARCH_ENDPOINT`, `AZURE_SEARCH_KEY`, `AZURE_SEARCH_INDEX_NAME`
- `AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_CONTAINER`
- `AZURE_METADATA_TABLE_NAME`
- `SIKICH_LOG_LEVEL` (optional, defaults to INFO)

### Security Considerations

✅ **Implemented**:
- HTTPS-only enforcement
- Secrets stored in GitHub Secrets (encrypted)
- Managed identity for ACR authentication
- Service principal with least privilege
- Environment variables (no hardcoded secrets)
- Production deployment requires manual approval
- Staging slot for safe deployments

🔒 **Recommended for Production**:
- Migrate secrets to Azure Key Vault
- Enable Azure AD authentication for App Service
- Configure custom domain with SSL
- Set up Web Application Firewall (WAF)
- Enable private endpoints for Azure services
- Implement secret rotation policies

## Monitoring and Observability

### Application Insights

**Automatically configured** for all environments:

- Request telemetry (response times, status codes)
- Dependency tracking (Azure OpenAI, Search, Storage calls)
- Exception tracking with stack traces
- Custom events and metrics (via application code)
- Live metrics stream
- Application map (service topology)

**Access**:
```bash
# Get instrumentation key
az monitor app-insights component show \
  --app sikich-assistant-{env}-insights \
  --resource-group sikich-{env}-rg

# View in portal
https://portal.azure.com → Application Insights
```

### Log Analytics

**Centralized logging** with configurable retention:

- Dev: 30 days
- Staging: 30 days
- Production: 90 days

**Query examples**:
```kusto
// Recent exceptions
exceptions
| where timestamp > ago(1h)
| order by timestamp desc

// Slow requests (>2s)
requests
| where duration > 2000
| order by timestamp desc

// Dependency failures
dependencies
| where success == false
| summarize count() by name, resultCode
```

### Health Checks

**Endpoint**: `GET /api/health`

**Response**:
```json
{
  "success": true,
  "data": {
    "status": "ok",
    "version": "1.0.0"
  }
}
```

**Configured at**:
- Docker container: Health check every 30s
- App Service: Health check path in site config
- CI/CD pipeline: Automated verification after deployment

## Cost Estimation

### Development Environment

| Service | SKU | Monthly Cost (USD) |
|---------|-----|-------------------|
| App Service Plan | B1 | $13.14 |
| Application Insights | Pay-as-you-go | ~$5-10 |
| Log Analytics | Pay-as-you-go | ~$2-5 |
| **Total** | | **~$20-30/month** |

### Production Environment

| Service | SKU | Monthly Cost (USD) |
|---------|-----|-------------------|
| App Service Plan | P1V2 (2 instances) | $292.00 |
| Application Insights | Pay-as-you-go | ~$20-50 |
| Log Analytics | Pay-as-you-go | ~$10-20 |
| **Total** | | **~$320-360/month** |

**Note**: Does not include costs for Azure OpenAI, AI Search, or Storage (existing services).

## Next Steps

### Immediate Actions

1. **Review configuration**
   - [ ] Update workflow variables if resource groups differ
   - [ ] Verify all required GitHub secrets
   - [ ] Configure production environment protection

2. **Test locally**
   - [ ] Run `docker-compose up` and verify health endpoint
   - [ ] Test document upload and query endpoints

3. **Deploy to development**
   - [ ] Run `./deploy.sh` for dev environment
   - [ ] Verify deployment via health check
   - [ ] Review logs in Application Insights

### Future Enhancements

- [ ] Implement Azure Key Vault integration
- [ ] Set up custom domain and SSL certificate
- [ ] Configure auto-scaling rules
- [ ] Add integration and performance tests to pipeline
- [ ] Implement blue-green deployment strategy for zero downtime
- [ ] Set up alerting rules (Application Insights)
- [ ] Configure backup and disaster recovery
- [ ] Implement cost optimization (reserved instances, spot instances)

## Support and Resources

### Documentation

- [Deployment README](deployment/README.md) - Comprehensive deployment guide
- [Setup Guide](deployment/SETUP_GUIDE.md) - Step-by-step Azure and GitHub setup
- [Project README](CLAUDE.md) - Application architecture and development guide

### Azure Documentation

- [App Service Documentation](https://docs.microsoft.com/en-us/azure/app-service/)
- [Azure Bicep Documentation](https://docs.microsoft.com/en-us/azure/azure-resource-manager/bicep/)
- [Application Insights](https://docs.microsoft.com/en-us/azure/azure-monitor/app/app-insights-overview)

### Troubleshooting

Common issues and resolutions are documented in:
- [deployment/README.md#troubleshooting](deployment/README.md#troubleshooting)
- [deployment/SETUP_GUIDE.md#troubleshooting](deployment/SETUP_GUIDE.md#troubleshooting)

For issues not covered:
1. Check Application Insights for exceptions
2. Review App Service logs: `az webapp log tail --name <app> --resource-group <rg>`
3. Verify environment variables: `az webapp config appsettings list`
4. Contact DevOps team or create GitHub issue

---

**Deployment Infrastructure Version**: 1.0
**Compatible with**: Sikich Assistant v1.x
**Last Validated**: 2026-02-01
