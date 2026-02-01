#!/bin/bash
# Azure Deployment Script for Sikich Assistant
#
# This script automates the deployment of the Sikich Assistant application to Azure App Service
# It handles resource group creation, Bicep template deployment, container registry setup,
# Docker image building and pushing, and App Service configuration.

set -e  # Exit on error
set -u  # Exit on undefined variable

# ============================================================================
# Configuration & Parameter Parsing
# ============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
ENV_FILE="$PROJECT_ROOT/.env"

# Default values
ENVIRONMENT="dev"
LOCATION="eastus"
RESOURCE_GROUP=""
APP_NAME="sikich-assistant"
ACR_NAME=""
IMAGE_TAG="$(date +%Y%m%d-%H%M%S)"
SKIP_BUILD=false

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# ============================================================================
# Helper Functions
# ============================================================================

print_usage() {
    cat << EOF
Usage: $0 [OPTIONS]

Deploy Sikich Assistant to Azure App Service

OPTIONS:
    -e, --environment ENV       Environment (dev|staging|prod) [default: dev]
    -l, --location LOCATION     Azure region [default: eastus]
    -r, --resource-group RG     Resource group name [required]
    -a, --app-name NAME         Application base name [default: sikich-assistant]
    -c, --acr-name NAME         Azure Container Registry name (optional)
    -t, --image-tag TAG         Docker image tag [default: YYYYMMDD-HHMMSS]
    -s, --skip-build            Skip Docker build and push
    -h, --help                  Show this help message

EXAMPLES:
    # Deploy to dev environment
    $0 -r sikich-dev-rg -e dev -l eastus

    # Deploy to production with ACR
    $0 -r sikich-prod-rg -e prod -c sikichacr

    # Deploy with custom tag, skip rebuild
    $0 -r sikich-staging-rg -e staging -t v1.2.3 -s

ENVIRONMENT VARIABLES:
    The script loads Azure service credentials from $ENV_FILE
    Required variables: See .env file for complete list

EOF
}

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

check_prerequisites() {
    log_info "Checking prerequisites..."

    # Check Azure CLI
    if ! command -v az &> /dev/null; then
        log_error "Azure CLI not found. Please install: https://docs.microsoft.com/en-us/cli/azure/install-azure-cli"
        exit 1
    fi

    # Check Docker (only if not skipping build)
    if [ "$SKIP_BUILD" = false ]; then
        if ! command -v docker &> /dev/null; then
            log_error "Docker not found. Please install Docker or use --skip-build flag"
            exit 1
        fi
    fi

    # Check .env file
    if [ ! -f "$ENV_FILE" ]; then
        log_error ".env file not found at $ENV_FILE"
        exit 1
    fi

    # Check Azure login
    if ! az account show &> /dev/null; then
        log_error "Not logged in to Azure. Run: az login"
        exit 1
    fi

    log_info "Prerequisites check passed"
}

load_env_file() {
    log_info "Loading environment variables from .env..."

    # Load .env file
    set -a
    source "$ENV_FILE"
    set +a

    # Validate required variables
    local required_vars=(
        "AZURE_OPENAI_API_KEY"
        "AZURE_OPENAI_ENDPOINT"
        "AZURE_OPENAI_CHAT_DEPLOYMENT"
        "AZURE_OPENAI_EMBEDDING_DEPLOYMENT"
        "AZURE_SEARCH_ENDPOINT"
        "AZURE_SEARCH_KEY"
        "AZURE_SEARCH_INDEX_NAME"
        "AZURE_STORAGE_CONNECTION_STRING"
        "AZURE_STORAGE_CONTAINER"
        "AZURE_METADATA_TABLE_NAME"
    )

    for var in "${required_vars[@]}"; do
        if [ -z "${!var:-}" ]; then
            log_error "Required environment variable $var not set in .env"
            exit 1
        fi
    done

    log_info "Environment variables loaded successfully"
}

create_resource_group() {
    log_info "Creating resource group: $RESOURCE_GROUP in $LOCATION..."

    if az group show --name "$RESOURCE_GROUP" &> /dev/null; then
        log_warn "Resource group $RESOURCE_GROUP already exists"
    else
        az group create \
            --name "$RESOURCE_GROUP" \
            --location "$LOCATION" \
            --tags Environment="$ENVIRONMENT" Application="$APP_NAME"
        log_info "Resource group created successfully"
    fi
}

setup_acr() {
    if [ -z "$ACR_NAME" ]; then
        log_info "No ACR name provided, skipping ACR setup"
        return 0
    fi

    log_info "Setting up Azure Container Registry: $ACR_NAME..."

    # Check if ACR exists
    if ! az acr show --name "$ACR_NAME" --resource-group "$RESOURCE_GROUP" &> /dev/null; then
        log_info "Creating ACR: $ACR_NAME..."
        az acr create \
            --name "$ACR_NAME" \
            --resource-group "$RESOURCE_GROUP" \
            --location "$LOCATION" \
            --sku Basic \
            --admin-enabled true
    else
        log_warn "ACR $ACR_NAME already exists"
    fi

    # Login to ACR
    log_info "Logging in to ACR..."
    az acr login --name "$ACR_NAME"

    log_info "ACR setup completed"
}

build_and_push_image() {
    if [ "$SKIP_BUILD" = true ]; then
        log_info "Skipping Docker build (--skip-build flag set)"
        return 0
    fi

    local image_name="sikich-assistant-api"
    local full_image_tag

    if [ -n "$ACR_NAME" ]; then
        full_image_tag="$ACR_NAME.azurecr.io/$image_name:$IMAGE_TAG"
    else
        full_image_tag="$image_name:$IMAGE_TAG"
    fi

    log_info "Building Docker image: $full_image_tag..."

    # Build image
    docker build \
        -f "$PROJECT_ROOT/deployment/Dockerfile" \
        -t "$full_image_tag" \
        "$PROJECT_ROOT"

    # Also tag as latest
    local latest_tag="${full_image_tag%:*}:latest"
    docker tag "$full_image_tag" "$latest_tag"

    log_info "Docker image built successfully"

    # Push to ACR if configured
    if [ -n "$ACR_NAME" ]; then
        log_info "Pushing image to ACR..."
        docker push "$full_image_tag"
        docker push "$latest_tag"
        log_info "Image pushed to ACR successfully"
    else
        log_warn "No ACR configured. Image is built locally only."
        log_warn "For Azure App Service deployment, you'll need to configure ACR or use another registry."
    fi
}

deploy_bicep_template() {
    log_info "Deploying Bicep template..."

    local deployment_name="sikich-deployment-$(date +%Y%m%d-%H%M%S)"

    # Build parameters
    local params=(
        "environment=$ENVIRONMENT"
        "location=$LOCATION"
        "appName=$APP_NAME"
        "imageTag=$IMAGE_TAG"
        "azureOpenAIKey=$AZURE_OPENAI_API_KEY"
        "azureOpenAIEndpoint=$AZURE_OPENAI_ENDPOINT"
        "azureOpenAIChatDeployment=$AZURE_OPENAI_CHAT_DEPLOYMENT"
        "azureOpenAIEmbeddingDeployment=$AZURE_OPENAI_EMBEDDING_DEPLOYMENT"
        "azureSearchEndpoint=$AZURE_SEARCH_ENDPOINT"
        "azureSearchKey=$AZURE_SEARCH_KEY"
        "azureSearchIndexName=$AZURE_SEARCH_INDEX_NAME"
        "azureStorageConnectionString=$AZURE_STORAGE_CONNECTION_STRING"
        "azureStorageContainer=$AZURE_STORAGE_CONTAINER"
        "azureMetadataTableName=$AZURE_METADATA_TABLE_NAME"
    )

    # Add ACR name if provided
    if [ -n "$ACR_NAME" ]; then
        params+=("acrName=$ACR_NAME")
    fi

    # Add log level if set
    if [ -n "${SIKICH_LOG_LEVEL:-}" ]; then
        params+=("sikichLogLevel=$SIKICH_LOG_LEVEL")
    fi

    # Convert params array to az format
    local param_string=""
    for param in "${params[@]}"; do
        param_string="$param_string $param"
    done

    # Deploy
    az deployment group create \
        --name "$deployment_name" \
        --resource-group "$RESOURCE_GROUP" \
        --template-file "$SCRIPT_DIR/app-service.bicep" \
        --parameters $param_string \
        --verbose

    log_info "Bicep deployment completed successfully"

    # Get outputs
    log_info "Deployment outputs:"
    az deployment group show \
        --name "$deployment_name" \
        --resource-group "$RESOURCE_GROUP" \
        --query properties.outputs
}

configure_acr_authentication() {
    if [ -z "$ACR_NAME" ]; then
        return 0
    fi

    log_info "Configuring ACR authentication for App Service..."

    local app_service_name="$APP_NAME-$ENVIRONMENT-app"

    # Enable managed identity authentication to ACR
    local app_principal_id=$(az webapp identity show \
        --name "$app_service_name" \
        --resource-group "$RESOURCE_GROUP" \
        --query principalId \
        --output tsv)

    local acr_id=$(az acr show \
        --name "$ACR_NAME" \
        --resource-group "$RESOURCE_GROUP" \
        --query id \
        --output tsv)

    # Assign AcrPull role to the App Service managed identity
    az role assignment create \
        --assignee "$app_principal_id" \
        --role AcrPull \
        --scope "$acr_id" || log_warn "Role assignment may already exist"

    log_info "ACR authentication configured"
}

print_deployment_summary() {
    local app_service_name="$APP_NAME-$ENVIRONMENT-app"

    log_info "=================================="
    log_info "Deployment Summary"
    log_info "=================================="
    log_info "Environment: $ENVIRONMENT"
    log_info "Resource Group: $RESOURCE_GROUP"
    log_info "App Service: $app_service_name"
    log_info "Image Tag: $IMAGE_TAG"

    # Get App Service URL
    local app_url=$(az webapp show \
        --name "$app_service_name" \
        --resource-group "$RESOURCE_GROUP" \
        --query defaultHostName \
        --output tsv 2>/dev/null || echo "N/A")

    if [ "$app_url" != "N/A" ]; then
        log_info "App URL: https://$app_url"
        log_info "Health Check: https://$app_url/api/health"
    fi

    log_info "=================================="
    log_info ""
    log_info "Next steps:"
    log_info "1. Verify health check: curl https://$app_url/api/health"
    log_info "2. Monitor logs: az webapp log tail --name $app_service_name --resource-group $RESOURCE_GROUP"
    log_info "3. View in portal: az webapp browse --name $app_service_name --resource-group $RESOURCE_GROUP"
}

# ============================================================================
# Main Script
# ============================================================================

main() {
    # Parse command-line arguments
    while [[ $# -gt 0 ]]; do
        case $1 in
            -e|--environment)
                ENVIRONMENT="$2"
                shift 2
                ;;
            -l|--location)
                LOCATION="$2"
                shift 2
                ;;
            -r|--resource-group)
                RESOURCE_GROUP="$2"
                shift 2
                ;;
            -a|--app-name)
                APP_NAME="$2"
                shift 2
                ;;
            -c|--acr-name)
                ACR_NAME="$2"
                shift 2
                ;;
            -t|--image-tag)
                IMAGE_TAG="$2"
                shift 2
                ;;
            -s|--skip-build)
                SKIP_BUILD=true
                shift
                ;;
            -h|--help)
                print_usage
                exit 0
                ;;
            *)
                log_error "Unknown option: $1"
                print_usage
                exit 1
                ;;
        esac
    done

    # Validate required parameters
    if [ -z "$RESOURCE_GROUP" ]; then
        log_error "Resource group name is required (-r)"
        print_usage
        exit 1
    fi

    # Validate environment
    if [[ ! "$ENVIRONMENT" =~ ^(dev|staging|prod)$ ]]; then
        log_error "Environment must be dev, staging, or prod"
        exit 1
    fi

    log_info "Starting deployment to Azure..."
    log_info "Environment: $ENVIRONMENT"
    log_info "Resource Group: $RESOURCE_GROUP"
    log_info "Location: $LOCATION"

    # Execute deployment steps
    check_prerequisites
    load_env_file
    create_resource_group
    setup_acr
    build_and_push_image
    deploy_bicep_template
    configure_acr_authentication
    print_deployment_summary

    log_info "Deployment completed successfully!"
}

# Run main function
main "$@"
