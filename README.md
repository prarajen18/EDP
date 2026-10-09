# Product Repository

This repository contains one data product and deploys to that product's dedicated Databricks workspaces.

## Workspace Targets

The product has one workspace per environment:

```text
<product>-dev
<product>-test
<product>-prod
```

Do not deploy this repository to another product's workspace. Workspace membership provides access only to the product and environment assigned to you.

## Local-First Development

1. Install Python and the repository's dependencies.
2. Configure the local environment using the project setup instructions.
3. Run unit tests, linting, and formatting locally.
4. Use Databricks only for integration checks, interactive investigation, scheduled execution, and environment validation.

The exact commands and required environment variables must be documented in this repository as the product implementation is added. Do not commit credentials, tokens, or connection secrets.

## Databricks Onboarding

1. Request access to the product's dev workspace through the approved team process.
2. Confirm that your Entra ID group membership and Databricks entitlement are active.
3. Connect this Git repository to the product's dev workspace when interactive Databricks work is required.
4. Authenticate using the approved organisation method; never store credentials in the repository.
5. Deploy the Databricks Asset Bundle to dev through the product pipeline.
6. Configure the dev Airflow deployment and its environment-scoped Databricks connection.
7. Validate jobs, orchestration, and data access in dev before promoting to test or prod.

Production access is read-only for product teams unless a separately approved operational role is granted. Do not create or modify another product's resources.

## Infrastructure Deployment

The `terraform` root owns durable product workload infrastructure only. Add approved private-registry modules for product compute and data objects within the platform-provided scope. Pin module versions to immutable releases.

Databricks Asset Bundles own jobs, pipelines, notebooks, and application releases. Never declare the same resource in Terraform and the bundle.

## Databricks Asset Bundle

The bundle deploys three independent jobs:

```text
<product>-<environment>-bronze
<product>-<environment>-silver
<product>-<environment>-gold
```

Airflow triggers these jobs by name, so keep this naming contract stable or update the DAG in the same change. The example jobs use ephemeral job clusters constrained by a platform-approved cluster policy. They are intentionally unscheduled in Databricks because Airflow owns their execution order and schedule.

When creating a product repository from this template:

1. Replace `ProductKey` in `ci-cd/variables/product.yml`.
2. Replace the workspace host, service connection, state storage, cluster policy, runtime, and node type placeholders in each environment variable file.
3. Replace the no-I/O scripts under `src` with tested product transformations.
4. Confirm the deployment identity can use the cluster policy, create and manage jobs, and write to the bundle workspace path.

Install Databricks CLI `1.18.0`, authenticate to the target workspace, and export the same bundle variables supplied by the pipeline. Then validate a target from the repository root:

```bash
databricks bundle validate --target dev
```

Deployments normally run through the protected product pipeline. For an approved local dev deployment:

```bash
databricks bundle deploy --target dev
```

Terraform owns durable workload infrastructure. The bundle owns the three jobs, their ephemeral job compute, and deployed source files.

## Airflow Orchestration

The `airflow` folder contains the DAG that orchestrates the product's three Databricks jobs:

```text
bronze -> silver -> gold
```

The DAG runs daily, has catchup disabled, and is paused when first created. It triggers bronze, silver, and gold sequentially and waits for each Databricks run to finish before starting the next stage.

Deploy the same DAG separately to each Airflow environment. Configure these non-secret environment variables in that deployment:

```text
PRODUCT_KEY=<product>
DEPLOYMENT_ENVIRONMENT=dev|test|prod
AIRFLOW_DATABRICKS_CONN_ID=databricks_default
```

The referenced Airflow connection must point only to the matching product workspace and must not be reusable across environments. Prefer workload identity, OIDC federation, or managed identity where supported. Otherwise provision an approved service-principal connection through the Airflow secret backend. The Airflow identity needs permission to view and run the three product jobs. Never commit tokens or client secrets.

After deploying the matching Databricks bundle, verify the three stable job names and trigger the DAG manually before unpausing it.

To validate the DAG locally without contacting Databricks, install the Poetry project and run:

```bash
poetry install
poetry run poe test:airflow
```

The tests load the DAG, verify its schedule and connection contract, and assert the bronze-to-silver-to-gold dependency graph. The Poetry development dependencies include Airflow, its Databricks provider, and pytest.

For rollback, redeploy the DAG from the same last known-good repository revision used for the Databricks bundle. Keep the DAG paused while resolving a partial deployment or job-name mismatch.

The product pipeline uses remote state with this key:

```text
products/<product>/<environment>.tfstate
```

Create one Azure DevOps pipeline for each environment entrypoint:

- `ci-cd/deploy-dev-databricks-product.yml`
- `ci-cd/deploy-test-databricks-product.yml`
- `ci-cd/deploy-prod-databricks-product.yml`

Configure each environment in its matching file under `ci-cd/variables`. Replace the example
values for `AzureServiceConnection`, `ProductStateResourceGroup`,
`ProductStateStorageAccount`, and `DatabricksHost`. `TerraformVersion` is pinned separately in
each file so environments can be upgraded independently. All three initially match the platform
infrastructure version, `1.9.8`.

Set the repository's product identity once in `ci-cd/variables/product.yml`. It is not a
pipeline parameter, so a run cannot target another product.

The state resource group and storage account must be dedicated to this product. Do not configure a platform-owned or shared state account.

Replace the example product key in `ci-cd/variables/product.yml` when creating the repository. Each service connection must represent a least-privileged product deployment identity. Configure approvals on the Azure DevOps environments named `databricks-<product>-<environment>`, especially production.

The Plan stage validates the Airflow DAG and Databricks bundle, then publishes the reviewed Terraform plan and its dependency lock file. After approval, the Apply stage applies that exact plan and deploys the bundle to the same environment. Backend credentials and Databricks credentials must come from the service connection and must not be stored in the repository.

Validate the scaffold locally without accessing remote state:

```bash
cd terraform
terraform fmt -check -recursive
terraform init -backend=false -input=false
TF_VAR_databricks_host=https://example.azuredatabricks.net \
TF_VAR_environment=dev \
TF_VAR_product_key=example-product \
terraform validate
```

Promote one repository revision in order: dev, test, then prod. After the first dev deployment, configure Airflow, unpause the DAG explicitly, and run it manually before enabling its daily schedule.

To roll back jobs or source, redeploy the last known-good repository revision to the same bundle target. Use `databricks bundle destroy` only as part of an approved product decommissioning procedure.

## Data Sharing

Product data is private to this product workspace by default. Cross-product access must use an approved published-data contract and an explicit cross-workspace grant. Do not depend on another product's internal tables or grant broad catalog access.
