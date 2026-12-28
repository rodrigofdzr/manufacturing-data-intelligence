// The API on Azure Container Apps. Applied by hand; the pipeline only changes the image.
//
// First look at what would change, then apply it with `create` instead of `what-if`:
//   az deployment group what-if -g rg-mdi -f infra/main.bicep \
//     -p image=<image with digest> sqlServerName=<name of the SQL server>

@description('The full image reference with its digest. Pass the one that should keep running.')
param image string

@description('Web addresses that may call the API, separated by commas.')
param allowedOrigins string = 'https://rodrigofdzr.github.io'

@description('Copies that always run. Use 1 to avoid the wait when nobody has used the API.')
@minValue(0)
@maxValue(3)
param minReplicas int = 0

param sqlServerName string
param databaseName string = 'mdi'

// These exist already. The file only reads them.
resource environment 'Microsoft.App/managedEnvironments@2025-07-01' existing = {
  name: 'cae-mdi'
}

resource apiIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2024-11-30' existing = {
  name: 'id-mdi-api'
}

resource sqlServer 'Microsoft.Sql/servers@2023-08-01' existing = {
  name: sqlServerName
}

// There is no password: the API signs in with its managed identity.
var connectionString = 'Server=${sqlServer.properties.fullyQualifiedDomainName};Database=${databaseName};Authentication=ActiveDirectoryMSI;UID=${apiIdentity.properties.clientId};Encrypt=yes'

resource api 'Microsoft.App/containerApps@2025-07-01' = {
  name: 'ca-mdi-api'
  location: resourceGroup().location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${apiIdentity.id}': {} }
  }
  properties: {
    environmentId: environment.id
    workloadProfileName: 'Consumption'
    configuration: {
      // The old version keeps answering until the new one is ready.
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'http'
        allowInsecure: false
      }
    }
    template: {
      containers: [
        {
          name: 'ca-mdi-api'
          image: image
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'ALLOWED_ORIGINS', value: allowedOrigins }
            { name: 'DATABASE_CONNECTION_STRING', value: connectionString }
          ]
          // `/health` never uses the database, so a paused one doesn't make the API look broken.
          probes: [
            {
              type: 'Startup'
              httpGet: { path: '/health', port: 8000 }
              periodSeconds: 5
              timeoutSeconds: 5
              failureThreshold: 24
            }
            {
              type: 'Liveness'
              httpGet: { path: '/health', port: 8000 }
              periodSeconds: 10
              timeoutSeconds: 5
              failureThreshold: 6
            }
            {
              type: 'Readiness'
              httpGet: { path: '/health', port: 8000 }
              periodSeconds: 10
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: minReplicas
        maxReplicas: 3
        rules: [
          { name: 'http-concurrency', http: { metadata: { concurrentRequests: '10' } } }
        ]
      }
    }
  }
}

output address string = 'https://${api.properties.configuration.ingress.fqdn}'
