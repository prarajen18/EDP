variable "databricks_host" {
  description = "URL of this product's Databricks workspace for the selected environment."
  type        = string

  validation {
    condition     = can(regex("^https://", var.databricks_host))
    error_message = "databricks_host must be an HTTPS URL."
  }
}

variable "environment" {
  description = "Deployment environment for this product workload."
  type        = string

  validation {
    condition     = contains(["dev", "test", "prod"], var.environment)
    error_message = "environment must be dev, test, or prod."
  }
}

variable "product_key" {
  description = "Stable lowercase product identifier used in resource names and state scope."
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9]+(?:-[a-z0-9]+)*$", var.product_key))
    error_message = "product_key must contain lowercase letters, numbers, and single hyphens only."
  }
}
