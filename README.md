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

## Databricks Asset Bundle

The bundle deploys the three medallion jobs:

```text
<product>-<environment>-bronze
<product>-<environment>-silver
<product>-<environment>-gold
```

Airflow triggers the three medallion jobs by name; their naming contract is
unchanged. Jobs use ephemeral compute constrained by an approved cluster
policy and have no Databricks schedules.

### Bronze: one-script ingestion example

The [bronze script](src/bronze/ingest_bronze.py) is a basic batch example. It
reads one source Delta table and writes its rows unchanged to a Delta table
such as `product_dev.raw.customers`. It does not add metadata columns or
transform the data.

**Every run overwrites the target's data and schema**, including when the source
is empty. It is not an append or incremental load. A retry reads the current
source again; it does not pin the original source version or skip completed
runs. Use a separate destination, never the source table itself.

Run on Databricks, or in a Spark environment configured with Delta Lake and
access to the source and catalog:

```bash
python src/bronze/ingest_bronze.py \
  --source-path abfss://landing@storage.dfs.core.windows.net/customers \
  --target-table product_dev.raw.customers
```

The [bronze job](resources/jobs.yml) accepts the same values as the
`source_path` and `target_table` job parameters. Airflow supplies them using
`BRONZE_SOURCE_PATH` and `BRONZE_TARGET_TABLE`. Blank values fail the job.
Local development dependencies do not include Spark or Delta Lake; the unit
tests mock Spark so they can run without a cluster:

```bash
poetry run pytest -q tests/bronze
```

Provision the target catalog and `raw` schema through approved platform/IaC
processes before running. The script creates the target table if absent, but
does not create catalogs or schemas. Grant the job identity source read access,
catalog/schema usage, and target table creation/modification permissions.
Use governed storage paths and platform-managed authentication; never put
credentials in command-line arguments. Avoid concurrent writers to the target.

This example replaces the previous ingestion framework. JSON configuration,
run IDs, control/audit tables, historical snapshots, and streaming are no longer
supported. Update external callers to pass `source_path` and `target_table`,
replace `BRONZE_SOURCE_CONFIG` with the two environment variables above, and
review the removal of the optional streaming job before deploying. Existing
data, audit tables, snapshots, and checkpoints are not deleted by the script;
retire those separately through approved processes. No runtime destination
type checks or archive retention guarantees are provided by this example.

When creating a product repository from this template:

1. Replace `ProductKey` in `ci-cd/variables/product.yml`.
2. Replace workspace, identity, state storage, cluster policy, runtime, and node type placeholders in each environment file.
3. Configure each Bronze source and replace the Silver/Gold no-I/O scripts with tested transformations.
4. Validate permissions, unchanged row values/schema, and full-refresh behavior in dev before promotion.

Install Databricks CLI `1.18.0`, authenticate to the target workspace, and export the same bundle variables supplied by the pipeline. Then validate a target from the repository root:

```bash
databricks bundle validate --target dev
```

Deployments normally run through the protected product pipeline. For an approved local dev deployment:

```bash
databricks bundle deploy --target dev
```

The bundle owns the jobs, their ephemeral job compute, and deployed source files.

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
BRONZE_SOURCE_PATH=abfss://landing@storage.dfs.core.windows.net/customers
BRONZE_TARGET_TABLE=<product_catalog>.raw.customers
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

Create one Azure DevOps pipeline for each environment entrypoint:

- `ci-cd/deploy-dev-databricks-product.yml`
- `ci-cd/deploy-test-databricks-product.yml`
- `ci-cd/deploy-prod-databricks-product.yml`

Configure each environment in its matching file under `ci-cd/variables`. Replace the example
values for `AzureServiceConnection` and `DatabricksHost`, along with the approved cluster policy,
runtime, and node type values.

Set the repository's product identity once in `ci-cd/variables/product.yml`. It is not a
pipeline parameter, so a run cannot target another product.

Replace the example product key in `ci-cd/variables/product.yml` when creating the repository. Each service connection must represent a least-privileged product deployment identity. Configure approvals on the Azure DevOps environments named `databricks-<product>-<environment>`, especially production.

The pipeline runs the Python tests and validates the Airflow DAG and Databricks bundle before deploying the bundle to the selected environment. Credentials must come from the service connection or approved secret store and must not be stored in the repository.

Promote one repository revision in order: dev, test, then prod. After the first dev deployment, configure Airflow, unpause the DAG explicitly, and run it manually before enabling its daily schedule.

To roll back jobs or source, redeploy the last known-good repository revision to the same bundle target. Use `databricks bundle destroy` only as part of an approved product decommissioning procedure.

## Data Sharing

Product data is private to this product workspace by default. Cross-product access must use an approved published-data contract and an explicit cross-workspace grant. Do not depend on another product's internal tables or grant broad catalog access.
