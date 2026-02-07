// Azure Bicep template for Sikich Assistant deployment
// Deploys: App Service Plan, App Service (Linux + Docker), Application Insights, Log Analytics

@description('Environment name (dev, staging, prod)')
@allowed([
  'dev'
  'staging'
  'prod'
])
param environment string = 'dev'

@description('Azure region for all resources')
param location string = resourceGroup().location

@description('Base name for resources (will be suffixed with environment)')
param appName string = 'sikich-assistant'

@description('Azure Container Registry name (if using ACR)')
param acrName string = ''

@description('Docker image tag to deploy')
param imageTag string = 'latest'

@description('Docker image name')
param imageName string = 'sikich-assistant-api'

// Azure OpenAI Configuration
@secure()
param azureOpenAIKey string

param azureOpenAIEndpoint string
param azureOpenAIChatDeploymentSmart string = 'chat-model'
param azureOpenAIChatDeploymentFast string = 'chat-model-fast'
param azureOpenAIEmbeddingDeployment string = 'text-embedding-3-large'

// Azure AI Search Configuration
param azureSearchEndpoint string

@secure()
param azureSearchKey string

param azureSearchIndexName string = 'sikich_naive_index'

// Azure Storage Configuration
@secure()
param azureStorageConnectionString string

param azureStorageContainer string = 'landing'

// Azure Table Storage Configuration
param azureMetadataTableName string = 'filemetadata'

// Azure Cosmos DB Gremlin Configuration (optional – graph is disabled when empty)
param cosmosGremlinEndpoint string = ''

@secure()
param cosmosGremlinKey string = ''

param cosmosGremlinDatabase string = ''
param cosmosGremlinGraph string = ''

// Optional parameters
param sikichLogLevel string = 'INFO'

// SKU mapping based on environment
var skuMap = {
  dev: {
    name: 'B1'
    tier: 'Basic'
    capacity: 1
  }
  staging: {
    name: 'S1'
    tier: 'Standard'
    capacity: 1
  }
  prod: {
    name: 'S1'
    tier: 'Standard'
    capacity: 1
  }
}

var sku = skuMap[environment]
var fullAppName = '${appName}-${environment}'
var appServicePlanName = '${fullAppName}-plan'
var appServiceName = '${fullAppName}-app'
var logAnalyticsName = '${fullAppName}-logs'
var appInsightsName = '${fullAppName}-insights'

// Determine container image source
var useACR = !empty(acrName)
var containerImage = 'DOCKER|${acrName}.azurecr.io/${imageName}:${imageTag}'


// ============================================================================
// Log Analytics Workspace
// ============================================================================
resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2022-10-01' = {
  name: logAnalyticsName
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: environment == 'prod' ? 90 : 30
  }
  tags: {
    Environment: environment
    Application: appName
  }
}

// ============================================================================
// Application Insights
// ============================================================================
resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
    RetentionInDays: environment == 'prod' ? 90 : 30
  }
  tags: {
    Environment: environment
    Application: appName
  }
}

// ============================================================================
// App Service Plan (Linux)
// ============================================================================
resource appServicePlan 'Microsoft.Web/serverfarms@2022-09-01' = {
  name: appServicePlanName
  location: location
  kind: 'linux'
  sku: {
    name: sku.name
    tier: sku.tier
    capacity: sku.capacity
  }
  properties: {
    reserved: true // Required for Linux
  }
  tags: {
    Environment: environment
    Application: appName
  }
}

// ============================================================================
// App Service (Linux + Docker container)
// ============================================================================
resource appService 'Microsoft.Web/sites@2022-09-01' = {
  name: appServiceName
  location: location
  kind: 'app,linux,container'
  properties: {
    serverFarmId: appServicePlan.id
    httpsOnly: true
    clientAffinityEnabled: false

    siteConfig: {
      linuxFxVersion: containerImage
      alwaysOn: environment != 'dev'
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      http20Enabled: true

      healthCheckPath: '/api/health'

      appSettings: [
        // Application Insights
        {
          name: 'APPINSIGHTS_INSTRUMENTATIONKEY'
          value: appInsights.properties.InstrumentationKey
        }
        {
          name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
          value: appInsights.properties.ConnectionString
        }
        {
          name: 'ApplicationInsightsAgent_EXTENSION_VERSION'
          value: '~3'
        }

        // Azure OpenAI
        {
          name: 'AZURE_OPENAI_API_KEY'
          value: azureOpenAIKey
        }
        {
          name: 'AZURE_OPENAI_ENDPOINT'
          value: azureOpenAIEndpoint
        }
        {
          name: 'AZURE_OPENAI_CHAT_DEPLOYMENT_SMART'
          value: azureOpenAIChatDeploymentSmart
        }
        {
          name: 'AZURE_OPENAI_CHAT_DEPLOYMENT_FAST'
          value: azureOpenAIChatDeploymentFast
        }
        {
          name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT'
          value: azureOpenAIEmbeddingDeployment
        }

        // Azure AI Search
        {
          name: 'AZURE_SEARCH_ENDPOINT'
          value: azureSearchEndpoint
        }
        {
          name: 'AZURE_SEARCH_KEY'
          value: azureSearchKey
        }
        {
          name: 'AZURE_SEARCH_INDEX_NAME'
          value: azureSearchIndexName
        }

        // Azure Storage
        {
          name: 'AZURE_STORAGE_CONNECTION_STRING'
          value: azureStorageConnectionString
        }
        {
          name: 'AZURE_STORAGE_CONTAINER'
          value: azureStorageContainer
        }

        // Azure Table Storage
        {
          name: 'AZURE_METADATA_TABLE_NAME'
          value: azureMetadataTableName
        }

        // Application Configuration
        {
          name: 'SIKICH_LOG_LEVEL'
          value: sikichLogLevel
        }

        // Cosmos DB Gremlin (Graph)
        {
          name: 'COSMOS_GREMLIN_ENDPOINT'
          value: cosmosGremlinEndpoint
        }
        {
          name: 'COSMOS_GREMLIN_KEY'
          value: cosmosGremlinKey
        }
        {
          name: 'COSMOS_GREMLIN_DATABASE'
          value: cosmosGremlinDatabase
        }
        {
          name: 'COSMOS_GREMLIN_GRAPH'
          value: cosmosGremlinGraph
        }

        // Docker settings (if using ACR)
        {
          name: 'DOCKER_REGISTRY_SERVER_URL'
          value: useACR ? 'https://${acrName}.azurecr.io' : ''
        }
        {
          name: 'DOCKER_ENABLE_CI'
          value: 'true'
        }
        {
          name: 'WEBSITES_ENABLE_APP_SERVICE_STORAGE'
          value: 'false'
        }
        {
          name: 'WEBSITES_PORT'
          value: '8000'
        }
      ]
    }
  }

  identity: {
    type: 'SystemAssigned'
  }

  tags: {
    Environment: environment
    Application: appName
  }
}

// ============================================================================
// Staging Deployment Slot (for staging and prod environments)
// ============================================================================
resource stagingSlot 'Microsoft.Web/sites/slots@2022-09-01' = if (environment != 'dev') {
  parent: appService
  name: 'staging'
  location: location
  kind: 'app,linux,container'

  properties: {
    serverFarmId: appServicePlan.id
    httpsOnly: true
    clientAffinityEnabled: false
    acrUseManagedIdentityCreds: true

    siteConfig: {
      linuxFxVersion: containerImage
      alwaysOn: true

      appSettings: [
        // Application Insights
        {
          name: 'APPINSIGHTS_INSTRUMENTATIONKEY'
          value: appInsights.properties.InstrumentationKey
          slotSetting: true
        }
        {
          name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
          value: appInsights.properties.ConnectionString
          slotSetting: true
        }
        {
          name: 'ApplicationInsightsAgent_EXTENSION_VERSION'
          value: '~3'
          slotSetting: true
        }

        // Azure OpenAI
        {
          name: 'AZURE_OPENAI_API_KEY'
          value: azureOpenAIKey
          slotSetting: true
        }
        {
          name: 'AZURE_OPENAI_ENDPOINT'
          value: azureOpenAIEndpoint
          slotSetting: true
        }
        {
          name: 'AZURE_OPENAI_CHAT_DEPLOYMENT_SMART'
          value: azureOpenAIChatDeploymentSmart
          slotSetting: true
        }
        {
          name: 'AZURE_OPENAI_CHAT_DEPLOYMENT_FAST'
          value: azureOpenAIChatDeploymentFast
          slotSetting: true
        }
        {
          name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT'
          value: azureOpenAIEmbeddingDeployment
          slotSetting: true
        }

        // Azure AI Search
        {
          name: 'AZURE_SEARCH_ENDPOINT'
          value: azureSearchEndpoint
          slotSetting: true
        }
        {
          name: 'AZURE_SEARCH_KEY'
          value: azureSearchKey
          slotSetting: true
        }
        {
          name: 'AZURE_SEARCH_INDEX_NAME'
          value: azureSearchIndexName
          slotSetting: true
        }

        // Azure Storage
        {
          name: 'AZURE_STORAGE_CONNECTION_STRING'
          value: azureStorageConnectionString
          slotSetting: true
        }
        {
          name: 'AZURE_STORAGE_CONTAINER'
          value: azureStorageContainer
          slotSetting: true
        }

        // Azure Table Storage
        {
          name: 'AZURE_METADATA_TABLE_NAME'
          value: azureMetadataTableName
          slotSetting: true
        }

        // Application Configuration
        {
          name: 'SIKICH_LOG_LEVEL'
          value: sikichLogLevel
          slotSetting: true
        }

        // Cosmos DB Gremlin (Graph)
        {
          name: 'COSMOS_GREMLIN_ENDPOINT'
          value: cosmosGremlinEndpoint
          slotSetting: true
        }
        {
          name: 'COSMOS_GREMLIN_KEY'
          value: cosmosGremlinKey
          slotSetting: true
        }
        {
          name: 'COSMOS_GREMLIN_DATABASE'
          value: cosmosGremlinDatabase
          slotSetting: true
        }
        {
          name: 'COSMOS_GREMLIN_GRAPH'
          value: cosmosGremlinGraph
          slotSetting: true
        }

        // Docker settings
        {
          name: 'DOCKER_REGISTRY_SERVER_URL'
          value: useACR ? 'https://${acrName}.azurecr.io' : ''
          slotSetting: true
        }
        {
          name: 'DOCKER_ENABLE_CI'
          value: 'true'
          slotSetting: true
        }
        {
          name: 'WEBSITES_ENABLE_APP_SERVICE_STORAGE'
          value: 'false'
          slotSetting: true
        }
        {
          name: 'WEBSITES_PORT'
          value: '8000'
          slotSetting: true
        }
      ]
    }
  }

  identity: {
    type: 'SystemAssigned'
  }

  tags: {
    Environment: '${environment}-staging'
    Application: appName
  }
}

// ============================================================================
// Outputs
// ============================================================================
output appServiceUrl string = 'https://${appService.properties.defaultHostName}'
output appServiceName string = appService.name
output appServicePrincipalId string = appService.identity.principalId
output appInsightsInstrumentationKey string = appInsights.properties.InstrumentationKey
output appInsightsConnectionString string = appInsights.properties.ConnectionString
output stagingSlotUrl string = environment != 'dev' ? 'https://${stagingSlot.properties.defaultHostName}' : ''
