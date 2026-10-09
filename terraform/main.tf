locals {
  deployment_scope = "${var.product_key}/${var.environment}"
}

# Add only approved product workload modules from the private Terraform registry.
# Jobs, pipelines, and notebooks remain owned by the Databricks Asset Bundle.
