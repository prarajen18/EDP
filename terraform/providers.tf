terraform {
  required_version = "~> 1.9"

  backend "azurerm" {}

  required_providers {
    databricks = {
      source  = "databricks/databricks"
      version = "~> 1.55"
    }
  }
}

provider "databricks" {
  host      = var.databricks_host
  auth_type = "azure-cli"
}
