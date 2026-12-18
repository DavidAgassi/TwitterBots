$ErrorActionPreference = "Stop"

# Configuration
$resourceGroup = "rg-twitterbots"
$location = "eastus"
$randomSuffix = Get-Random -Minimum 1000 -Maximum 9999
$storageAccount = "sttwitterbots$randomSuffix"
$functionApp = "func-twitterbots$randomSuffix"

# Check for Azure CLI
if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
    Write-Error "Azure CLI (az) is not installed. Please install it first."
}

# Login check
$account = az account show | ConvertFrom-Json
if (-not $account) {
    Write-Host "Please login to Azure..."
    az login
}

Write-Host "Using subscription: $($account.name) ($($account.id))"
$confirm = Read-Host "Is this the correct subscription? (y/n)"
if ($confirm -ne 'y') {
    Write-Host "Please use 'az account set --subscription <id>' to set the correct subscription and run this script again."
    exit
}

# Create Resource Group
Write-Host "Creating Resource Group '$resourceGroup'..."
az group create --name $resourceGroup --location $location

# Create Storage Account
Write-Host "Creating Storage Account '$storageAccount'..."
az storage account create --name $storageAccount --location $location --resource-group $resourceGroup --sku Standard_LRS

# Create Function App
Write-Host "Creating Function App '$functionApp'..."
az functionapp create --resource-group $resourceGroup --name $functionApp --storage-account $storageAccount --consumption-plan-location $location --runtime python --runtime-version 3.11 --os-type linux --functions-version 4

# Get Storage Connection String
Write-Host "Getting Storage Connection String..."
$connString = az storage account show-connection-string --name $storageAccount --resource-group $resourceGroup --query connectionString --output tsv

# Configure App Settings
Write-Host "Configuring App Settings..."
# Bluesky handle/app-password values are placeholders until those accounts exist.
# Twitter keys stay in the list because the disabled handlers still read them.
$settings = @(
    "BLOB_CONNECTION_STRING=$connString",
    "TEHILIM_CONSUMER_KEY=PLACEHOLDER",
    "TEHILIM_CONSUMER_SECRET=PLACEHOLDER",
    "TEHILIM_ACCESS_TOKEN=PLACEHOLDER",
    "TEHILIM_ACCESS_TOKEN_SECRET=PLACEHOLDER",
    "TEHILIM_CREDIT_CREATOR=PLACEHOLDER",
    "GILGAMESH_CONSUMER_KEY=PLACEHOLDER",
    "GILGAMESH_CONSUMER_SECRET=PLACEHOLDER",
    "GILGAMESH_ACCESS_TOKEN=PLACEHOLDER",
    "GILGAMESH_ACCESS_TOKEN_SECRET=PLACEHOLDER",
    "GILGAMESH_CREDIT_CREATOR=PLACEHOLDER",
    "GILGAMESH_CREDIT_INSPIRED=PLACEHOLDER",
    "TEHILIM_BSKY_HANDLE=<your-tehilim-handle>.bsky.social",
    "TEHILIM_BSKY_APP_PASSWORD=<your-tehilim-app-password>",
    "GILGAMESH_BSKY_HANDLE=<your-gilgamesh-handle>.bsky.social",
    "GILGAMESH_BSKY_APP_PASSWORD=<your-gilgamesh-app-password>",
    "BIBI_QUIT_CONSUMER_KEY=PLACEHOLDER",
    "BIBI_QUIT_CONSUMER_SECRET=PLACEHOLDER",
    "BIBI_QUIT_ACCESS_TOKEN=PLACEHOLDER",
    "BIBI_QUIT_ACCESS_TOKEN_SECRET=PLACEHOLDER",
    "BIBI_QUIT_PHRASE=PLACEHOLDER",
    "BIBI_QUIT_HOUR=23",
    "AzureWebJobs.TehilimTrigger.Disabled=1",
    "AzureWebJobs.GilgameshTrigger.Disabled=1",
    "AzureWebJobs.bibi_quit_time_trigger.Disabled=1",
    "AzureWebJobs.bibi_quit_api_trigger.Disabled=1"
)
az functionapp config appsettings set --name $functionApp --resource-group $resourceGroup --settings $settings

Write-Host "Infrastructure created successfully!"
Write-Host "Function App Name: $functionApp"
Write-Host "To deploy the code manually, run:"
Write-Host "  cd ..\AzureFunctions"
Write-Host "  func azure functionapp publish $functionApp"
Write-Host ""
Write-Host "Or push to main branch - GitHub Actions will deploy automatically."
Write-Host ""
Write-Host "IMPORTANT: Tehilim and Gilgamesh post to Bluesky. In the Function App configuration, replace TEHILIM_BSKY_HANDLE, TEHILIM_BSKY_APP_PASSWORD, GILGAMESH_BSKY_HANDLE, and GILGAMESH_BSKY_APP_PASSWORD (Bluesky handle plus an app password). Also set GILGAMESH_CREDIT_INSPIRED (the בהשראת credit). Both Bluesky bios credit @owl-fruit.bsky.social in the מאת line. Until the Bluesky handle and app password are real, the timers log an error and skip the post. Twitter keys are unused while those functions stay unregistered."
