# Product Repository

This repository contains one data product and deploys to that product's dedicated Databricks workspaces.

See [ADP_Architecture.md](docs/ADP_Architecture.md) for the initial target-architecture
context, confirmed orchestration decisions, and placeholders for future design work.

## Workspace Targets

The product has one workspace per environment:

```text
<product>-dev
<product>-test
<product>-prod
```

Do not deploy this repository to another product's workspace. Workspace membership provides access only to the product and environment assigned to you.

## Product Repository Structure

This repository delivers **one complete data product**, not one upstream source or one
medallion layer. Each environment's workspace is dedicated to that product. Bronze,
silver, and gold run inside that workspace; the same code revision is promoted through
dev, test, and prod without environment-specific copies of the implementation.

The product can consume many datasets and deliver many gold datasets. There is no
one-input/one-output or one-gold-table assumption. A layer may have multiple named
pipelines, and a pipeline may own multiple dataset definitions and output tables.
Group datasets into a pipeline when they share execution and ownership; separate
pipelines when they need independent execution or different business logic.

```text
src/
  main.py
  runtime.py
  constants.py
  shared/
    configuration/
      config_loader.py
      application-v2.json
      environment-dev-v2.json
      environment-test-v2.json
      environment-prod-v2.json
      schema-v2.json
    extract/
      models.py
      filesystem.py
      extractor.py
      orchestrator.py
      control_table.py
    load/
      __init__.py
      load.py
    transform/
      handlers.py
      models.py
      quality.py
      runner.py
  pipelines/
    bronze/
      example_order/
        bronze-example-order-v2.json
        source.py
        transformation.py
      example_user/
        bronze-example-user-v2.json
        source.py
        transformation.py
    silver/
      example_order/
        silver-example-order-v2.json
        transformation.py
      example_user/
        silver-example-user-v2.json
        transformation.py
    gold/
      example_customer_orders/
        gold-example-customer-orders-v2.json
        transformation.py
tests/
  shared/configuration/
  shared/extract/
  shared/transform/
resources/
airflow/
```

Pipeline-specific configuration is colocated with its owning pipeline. Add tested
business transformation functions in that same folder when required and wire an
explicit supported operation. Config-only pipelines reuse the shared extraction
engine; they do not need empty transformation modules or forwarding wrappers.
Bronze is usually grouped by source system; silver and gold are grouped by business
capability rather than forced beneath the original upstream source.

## Local-First Development

Use Python 3.12.16 or a later Python 3.12 patch. CI requests `3.12`, selecting
the latest matching version available on the agent, not necessarily the latest
published release. The wheel requires Python `>=3.12.16,<3.13`.
[Databricks Runtime 18 LTS](https://learn.microsoft.com/en-us/azure/databricks/release-notes/runtime/18#system-environment)
is documented as including Python 3.12.3, which is below this requirement. Confirm
the selected runtime provides a compatible Python version before deploying.
The CI environment files select `18.x-scala2.13`, subject to the approved cluster policy.

The setup scripts select an installed Python 3.12 interpreter, check the minimum patch
version, and install Poetry from the approved Nexus registry. They do not update
Python. They replace an existing `.venv`, so do not use them to reset an environment
you need to retain. Alternatively, activate a compatible Python 3.12 environment and
run:

```bash
poetry install
poetry run poe lint:format
poetry run poe lint:check
poetry run poe test
poetry run python build_wheel.py
```

The build produces `dist/example_data_product-0.1.0-py3-none-any.whl`.
The distribution name is **example-data-product**; wheel filenames use its normalized
name `example_data_product`. Python imports use the top-level `shared` and `pipelines`
packages, with `main`, `runtime`, and `constants` modules alongside them under `src`.
The wheel entry point is `main:main`. Databricks `python_wheel_task.package_name`
remains `example_data_product` because it identifies the installed distribution,
not an import folder. The version comes from `pyproject.toml`.
External notebooks or clients that imported the former wrapper package must update
their Python imports after installing the rebuilt wheel. Pipeline IDs, configuration
keys and Databricks job names must be updated for the new examples; the wheel
entry-point name remains unchanged.
The build stages a clean copy of `src` to avoid stale build files and uses PEP 517
without dependency downloads. The wheel includes the product package and its versioned,
non-secret data configuration, not Airflow, tests, compute/workspace variables, Spark,
Delta, or credentials. `build` and `setuptools` are development
tools; `PyYAML` validates bundle and pipeline configuration in tests. There are no wheel
runtime dependencies: Spark and Delta are supplied by Databricks.

Use Databricks for Spark integration checks, interactive investigation, scheduled
execution, and environment validation. Local unit tests mock Spark/storage collaborators;
they do not certify a workspace deployment. Do not commit credentials, tokens, or secrets.

### Run One Config Interactively in Databricks

Use [run_pipeline.py](run_pipeline.py), an ordinary Python script, to
execute one config without submitting a job or running the product workflow.
There are no notebooks, widgets, or notebook magic commands.

1. Open this repository in a Databricks Git folder in the product's dev workspace.
2. Open the script as a Python file and attach approved Spark compute compatible
   with the project's runtime. Your user identity needs access to the configured
   sources, targets, and pipeline load-control table.
3. Edit `CONFIG_KEY`, `ENVIRONMENT`, `WINDOW_START`, `WINDOW_END`, and `BATCH_ID`
   at the top. Keep `ENVIRONMENT = "dev"` for development, matching the workspace.
   Supply timezone-aware windows; use a distinct batch ID for a new logical run
   and retain it when retrying that run.
4. Execute the entire file in the
   [Databricks file editor](https://learn.microsoft.com/en-us/azure/databricks/notebooks/share-code#run-a-file)
   using **Shift+Enter**. Do not run only a selection. The script locates `src`
   from its file path, or from the current directory and its parents when the
   editor does not define `__file__`; keep the current directory inside the Git folder.

Example config selections:

| Layer | `CONFIG_KEY` | Prerequisites |
| --- | --- | --- |
| Bronze | `bronze-example-order-v2` | Generates example orders; no upstream table |
| Silver | `silver-example-order-v2` | Existing Bronze orders |
| Gold | `gold-example-customer-orders-v2` | Existing Silver orders and users |

The script derives the pipeline ID from the selected config and calls the same
entry point as the jobs. It runs all datasets in that config, not its upstream
dependencies. Code and JSON configuration come from the checkout without a wheel
rebuild. Start a fresh Python execution context after changing imported code or
configurations to avoid cached modules, especially if a wheel or another checkout
was previously imported. The default config is Bronze `bronze-example-order-v2`,
which generates fictitious orders without requiring an upstream table.

**These are real writes, not a dry run.** Configured destinations and audit tables
are unchanged. Full-refresh transformations overwrite shared development outputs
and read current inputs; execution windows do not filter those inputs. Coordinate
runs with other engineers and workflows. Errors propagate rather than being
reported as successful tests.

This is a manual integration aid, not a replacement for automated tests or job
orchestration checks. Plain-file execution must provide a Databricks Spark session;
do not assume that a bare `python` process in the web terminal has the same
session. Local mocked tests cannot verify workspace compute or permissions.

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

GDP manages infrastructure provisioning and security. This example repository does
not contain Terraform configuration or provision the underlying platform resources.

Databricks Asset Bundles own jobs, pipelines, notebooks, and application releases
within the platform-provided scope.

## Databricks Asset Bundle

The bundle deploys separate jobs for each example pipeline:

```text
<product>-<environment>-bronze-example-order
<product>-<environment>-bronze-example-user
<product>-<environment>-silver-example-order
<product>-<environment>-silver-example-user
<product>-<environment>-gold-example-customer-orders
```

It also deploys `<product>-<environment>-medallion`, the product workflow
coordinating those five jobs.

The jobs and workflow are defined in [jobs.yml](resources/jobs.yml).
The bundle includes every resource file through `resources/*.yml`. Shared compute
and execution-parameter defaults live in [databricks.yml](databricks.yml), so the
separate files do not rely on YAML anchors defined in another file.

Airflow triggers the product workflow by name, so keep that naming contract stable
or update the DAG in the same change. The pipeline jobs use ephemeral job clusters
constrained by a platform-approved policy. Jobs are intentionally unscheduled in
Databricks: Airflow owns the schedule, while Databricks owns pipeline execution order.

### Product Workflow

The `medallion` job in [jobs.yml](resources/jobs.yml) uses these dependencies:

```mermaid
flowchart LR
    BronzeOrders["bronze_example_order"] --> SilverOrders["silver_example_order"]
    BronzeUsers["bronze_example_user"] --> SilverUsers["silver_example_user"]
    SilverOrders --> GoldOrders["gold_example_customer_orders"]
    SilverUsers --> GoldOrders
```

The parent workflow has no Spark compute of its own; child pipeline jobs own their
compute and each calls [main.py](src/main.py) for exactly one pipeline.

The parent forwards only `window_start`, `window_end`, and `batch_id`, unchanged,
to every child job. Each workflow task has two retries with a five-minute minimum
interval; a retry reruns that child job, not successful upstream jobs. Dataset-level
retry safety remains the pipeline's responsibility. The parent queues runs and allows
one concurrent run. This limit does not prevent separately approved direct child-job
runs, which must not overlap dependent product runs without coordination.

Gold runs only after both Silver jobs succeed. Each Silver job depends on its
corresponding Bronze job.

When creating a product repository from this template:

1. Set `ProductKey` in [global.yml](ci-cd/variables/global.yml) and `PRODUCT_KEY`
   in [product_medallion.py](airflow/dags/product_medallion.py) to the same
   product name. Set `CI_NUMBER` and the shared Databricks compute settings in
   [global.yml](ci-cd/variables/global.yml).
2. Set the workspace host and service connection in each environment variable file.
3. Configure catalogs, source systems, storage roots, and the external
   control-table location for dev/test/prod in the packaged
   [pipeline environment configurations](src/shared/configuration/).
   Configure shared schema aliases and volumes once in
   [application-v2.json](src/shared/configuration/application-v2.json).
   The product uses only the `raw` and `defined` schemas: Bronze maps to `raw`,
   Silver and Gold to `defined`, and the load-control table is in `raw`. See
   [Template Values to Replace](#template-values-to-replace)
   for the complete list of product-specific values to update when adapting this repo.
   Set each pipeline's datasets, source references, and target tables/types in its own
   [JSON definition](src/pipelines/). Use approved product storage
   locations, never credential-bearing URLs.
4. Confirm the deployment identity can use the cluster policy, create and manage jobs,
   and write to the bundle workspace path. The job identity needs `USE CATALOG`,
   `USE SCHEMA`, `SELECT` on source tables, appropriate create/modify privileges on
   target and control tables, and approved external-location access for file sources,
   pipeline outputs, and the control table. Native Unity Catalog access supplies
   table credentials.
5. Ensure the catalog/schema and storage access already exist through the approved
   infrastructure process. The packaged examples create external Delta tables at
   their configured schema-specific storage locations. The shared loader still
   supports managed targets where the workspace permits them. The wheel does not
   provision catalogs, schemas, identities, external locations, or storage credentials.

## Template Values to Replace

When creating a product repository from this template, review the product and
environment settings below. The packaged environment settings are examples, not
portable deployment values. Review the settings in each environment's file:
[environment-dev-v2.json](src/shared/configuration/environment-dev-v2.json),
[environment-test-v2.json](src/shared/configuration/environment-test-v2.json), and
[environment-prod-v2.json](src/shared/configuration/environment-prod-v2.json).
Shared schema aliases and volume names are configured once in
[application-v2.json](src/shared/configuration/application-v2.json), not repeated
or overridden in the environment files.

| Configuration | Example value | Action |
| --- | --- | --- |
| Product key | `example-product` | Replace with your product name in both [product_medallion.py](airflow/dags/product_medallion.py) (`PRODUCT_KEY`) and [global.yml](ci-cd/variables/global.yml) (`ProductKey`). Use the same value for dev, test, and prod. |
| Product catalog | `edl_adherence_adp_dev`, `edl_adherence_adp_test`, `edl_adherence_adp_prod` | Replace with the catalog names provisioned for the new product. |
| Schemas | `raw` and `defined` | Confirm both product schemas are provisioned. Bronze maps to `raw`; Silver and Gold map to `defined`. |
| Raw volume | `edlunityfiles` | Confirm or replace once in `application-v2.json` with the provisioned volume name. It is recorded as the product's raw non-Delta volume; the current file extraction path still uses configured storage roots. |
| Load-control table | `<product catalog>.raw.pipeline_load_control` at `<raw-root>/control/pipeline_load_control` | Confirm the table name, configured storage path, and that the job identity can create and update the external table. It stores pipeline run state such as extract progress, transform outcomes, batch IDs, row counts, timestamps, and failure details; it is operational metadata, not a business dataset. |
| Storage roots | `raw` and `defined` on the approved `adherence-adp` container | Confirm access to the accounts in [Shared Pipeline Locations](#shared-pipeline-locations). Other accounts and cross-environment roots are rejected; adapting this repository to another product requires updating its approved-location validation as well as configuration. |
| Source aliases | `product_bronze` and `product_silver` | These point to the product's `raw` and `defined` schemas. Add approved file sources only when needed. |

Also replace the workspace hosts, service connections, state storage, cluster
policies, runtime, node types, and other deployment placeholders described in
[Infrastructure Deployment](#infrastructure-deployment) and the environment
variable files. Do not put credentials or credential-bearing URLs into this
configuration.

Install Databricks CLI `1.28.0`, authenticate to the target workspace, and export the same bundle variables supplied by the pipeline. Then validate a target from the repository root:

```bash
databricks bundle validate --target dev
```

The required non-secret variables are `BUNDLE_VAR_product_key`,
`BUNDLE_VAR_cluster_policy_id`, `BUNDLE_VAR_spark_version`, `BUNDLE_VAR_node_type_id`,
`BUNDLE_VAR_min_workers`, and `BUNDLE_VAR_max_workers`. `DATABRICKS_HOST` selects
the matching workspace; authentication remains outside ordinary bundle variables.

Deployments normally run through the protected product pipeline. For an approved local dev deployment:

```bash
databricks bundle deploy --target dev
```

The bundle artifact invokes `python build_wheel.py`, uploads the wheel, and installs
that same wheel on each Python wheel task. Source files are not synced as executable
job scripts. Each task loads the wheel's `main` console entry point, which accepts
Databricks named keyword parameters as well as CLI arguments for local use.

GDP manages the underlying infrastructure. The bundle owns the jobs,
their ephemeral job compute, and the deployed wheel.

### Entry Point and Ownership

| Input | Meaning | Owner |
| --- | --- | --- |
| `pipeline` | Stable logical pipeline ID, such as `bronze_example_order`; not a layer name | Fixed in dedicated bundle tasks; a future generic job may accept an Airflow selection |
| `config_key` | Registered, packaged configuration key | Fixed bundle task default; never a path or inline JSON |
| `environment` | Selects dev/test/prod packaged pipeline settings | Bundle target, fixed on each task |
| Catalog, schema, table names, source/target/control locations | Pipeline data configuration, not entry-point arguments | Versioned JSON packaged with the pipeline |
| `window_start`, `window_end`, `batch_id` | Execution window and stable retry identifier | Airflow or an approved manual run |
| Credentials | Access to workspace and data | Approved identities, Unity Catalog storage credentials, or secret stores |

The dedicated jobs expose only the execution inputs as job parameters.
Pipeline/configuration defaults and the environment selector are fixed task parameters.
The only other entry-point arguments are the three execution inputs. Data destinations
cannot be passed by Airflow, bundle variables, or manual run overrides.
Airflow selects the deployed product workflow by its stable name; it does not supply compute,
configuration, catalog/schema, storage paths, or credentials.
Permissions and approvals must also restrict direct Jobs API access; task defaults
are not a substitute for platform authorization.

Pipeline configurations live beneath [pipelines](src/pipelines/).
Their shared environment mappings, loader, and JSON Schema live beneath
[shared/configuration](src/shared/configuration/).
Runtime validation uses typed configuration classes and rejects unknown fields,
wrong types, invalid combinations, and paths escaping the packaged roots.
The registry discovers JSON definitions under `pipelines/<layer>/<pipeline>/` and
verifies that each declared layer matches its folder. Configuration keys are unique
across the whole product. Shared settings and the schema are not runnable keys.
There is no separate Python list of configuration keys to maintain.

The packaged [application-v2.json](src/shared/configuration/application-v2.json)
owns schema aliases and volumes shared by all environments.
The `environment-<environment>-v2.json` files own catalogs, named source systems,
external storage roots, and the external control-table reference and location for their
respective environments. Each pipeline definition owns its
layer and operation: extract pipelines declare an ordered dataset list, while
transformation pipelines declare named inputs and outputs.
Common values are referenced by alias rather than repeated in every dataset.
The loader reads the shared application config plus only the selected environment's
file and verifies that its `environment` field matches the selection.
Schema/volume overrides in environment files are rejected. Missing files and
unsupported environments fail explicitly; there is no fallback to dev.
To change data destinations, review the pipeline configuration, rebuild the wheel,
and redeploy it. No data settings remain in bundle or CI variable files.

#### Breaking ETL Terminology and v2 Migration

Version 2 standardizes the runtime vocabulary as **Extract → Transform → Load**.
The packaged operation formerly called `copy` is now `extract`; transformation
behavior is unchanged. The shared `load` component writes both extracted
datasets and transformation outputs. Version 1 configuration files and keys are
rejected; update the schema version, filenames, pipeline `config_key` values,
and job defaults to their `-v2` versions before deployment.

Existing deployments need a one-time migration before switching to v2:

1. Preserve the records in `<catalog>.raw.ingestion_load_control` when moving them
   to `<catalog>.raw.pipeline_load_control`. This state controls extraction
   retries; starting with an empty table can cause completed source partitions
   to be processed again. The new table also receives transformation run audit.
2. Existing extracted Delta tables use the `ingestion_timestamp` audit column;
   v2 writes `extract_timestamp`. Migrate or fully refresh those outputs using
   the approved Delta schema procedure, and update any consumers that reference
   the old column. The pipeline does not rename existing data or columns.
3. Keep the existing `ingestionsource/...` source directory paths unless the
   source owner separately approves and migrates a path change.

The migration changes names and configuration contracts, not pipeline behavior:
extract retains its configured full-refresh/incremental behavior, transform
remains full-refresh, and both route output writes through the shared load component.

### Environment, Layer, Pipeline, and Dataset

```mermaid
flowchart TD
    Environment["Environment<br/>(dev / test / prod)"] --> Layer["Layer<br/>(bronze / silver / gold)"]
    Layer --> Pipeline["Named pipeline"]
    Pipeline --> Extract["Extract<br/>Independent source to target datasets"]
    Pipeline --> Transform["Transform<br/>Named inputs to Python logic, quality gates, and named outputs"]
```

An environment contains all three layers. A layer can have any number of named
pipelines, and each pipeline can process multiple independently configured datasets.
Dataset IDs must be unique within a pipeline; the same dataset ID can appear in
another pipeline because load progress is isolated by pipeline, dataset, and layer.

| Key | Pipeline ID | Layer | Example behavior |
| --- | --- | --- | --- |
| [bronze-example-order-v2](src/pipelines/bronze/example_order/bronze-example-order-v2.json) | `bronze_example_order` | bronze | Generate fictitious orders to `raw.product_orders` |
| [bronze-example-user-v2](src/pipelines/bronze/example_user/bronze-example-user-v2.json) | `bronze_example_user` | bronze | Generate fictitious users to `raw.product_users` |
| [silver-example-order-v2](src/pipelines/silver/example_order/silver-example-order-v2.json) | `silver_example_order` | silver | Validate orders to `defined.silver_product_orders` |
| [silver-example-user-v2](src/pipelines/silver/example_user/silver-example-user-v2.json) | `silver_example_user` | silver | Validate users to `defined.silver_product_users` |
| [gold-example-customer-orders-v2](src/pipelines/gold/example_customer_orders/gold-example-customer-orders-v2.json) | `gold_example_customer_orders` | gold | Join and aggregate by user to `defined.gold_customer_orders` |

**Do not deploy or run these examples against production data.** The examples use
full refresh, including Bronze mock generation. Each run overwrites the named
tables; use only isolated example data. Mock records are deterministic and contain no real
customer data. Orders require non-null IDs and amounts, unique order IDs, and
non-negative amounts. Users require non-null IDs and names and unique user IDs.
Gold rejects orders without a matching user and returns order count and total
amount per user. In the sample, user `u1` has two orders totaling `20.00`.

`operation: extract` uses the existing extraction engine.
`operation: transform` executes a registered pipeline-owned handler.
An explicit `no_io_example` operation is supported only with an empty dataset list.

### Extract Source and Target Configuration

Each dataset has `id`, `source`, and `target`:

- **File source:** `source.system` selects an environment-owned source of type
  `storage`; `source.storage_path` is relative to that system's root. The existing
  dated/flat Delta and plain-file layouts remain supported. Set `file_format`
  (`parquet`, `csv`, `json`, or `orc`), approved non-secret `read_options`, and optional
  Spark DDL `read_schema`.
- **Unity Catalog Delta source:** `source.system` selects a source of type
  `unity_catalog`; `source.table_name` is the unqualified table name.
  The pipeline resolves its catalog/schema and reads through the native Delta table
  API, never through an assumed table storage path. File reader settings are rejected.
- **Managed target:** `target.type: managed` and `target.table_name` create/write a
  managed Delta table where the workspace permits managed-table creation. Storage
  location fields are forbidden. The supplied examples do not use managed targets.
- **External target:** `target.type: external` additionally requires
  relative `target.storage_path`. The root defaults from the pipeline layer:
  Bronze uses `raw`; Silver and Gold use `defined`. An optional
  `target.storage_root` must match that mapping. The resolver adds
  `<layer>/<pipeline_id>/` before the supplied path. The result is still a
  registered Unity Catalog Delta table, not a path-only dataset. All supplied
  examples use external targets because this Databricks environment cannot create
  managed Unity Catalog tables.

The target catalog comes from the environment, and the target schema defaults to
the pipeline's layer alias. A dataset can select another declared schema alias with
`target.schema`. Catalogs, schema names, and table names are validated identifiers;
do not embed fully qualified names in `table_name`. Follow the [Unity Catalog table
naming convention](docs/ADP_Architecture.md#unity-catalog-table-naming) for
product-owned tables.

### Transformation Framework

The reusable transformation framework supports named Unity Catalog inputs and
full-refresh outputs. A transformation definition uses `inputs` and `outputs`
instead of `datasets`. Output schemas must match the pipeline's layer. Each
pipeline keeps its JSON definition and `HANDLER` contract together in its own
`pipelines/<layer>/<pipeline>/` folder. Its `transformation.py` defines:

- The exact expected input/output names.
- `validate_inputs(inputs)`: blocking source-contract checks.
- `transform(inputs)`: Python logic returning a mapping of output names to DataFrames.
- `validate_outputs(outputs)`: blocking result/business checks.
- Optional `generate(spark)`: synthetic outputs without input tables.

The shared [handlers.py](src/shared/transform/handlers.py) explicitly registers
each transformation folder with a static import of its local `transformation.py`.
Adding a transformation pipeline requires updating this dispatch; JSON configuration
keys are still discovered automatically. The loader rejects unregistered or
invalid handlers, unexpected/missing names, input/output table collisions,
duplicate/overlapping outputs, and control-table overwrites before Spark execution.
JSON cannot select an arbitrary Python import path. The registration and packaged
Python code must be trusted. Keep joins and business
expressions in pipeline code, not a JSON expression language. Pipeline modules must
be importable without creating a Spark session or doing I/O: use `TYPE_CHECKING`
for Spark type annotations and import runtime Spark functions inside handler
functions.

[TransformationRunner](src/shared/transform/runner.py) then:

1. Reads, persists, and materializes all named inputs.
2. Validates inputs and invokes the transformation.
3. Persists and materializes every returned output and validates all results.
4. Preflights every target's type, location, and configured schema-drift checks.
5. Overwrites outputs sequentially and records their row counts/batch outcomes.
6. Releases persisted DataFrames, including on failure.

An input/output quality or preflight failure prevents **all product-output loads**
from that invocation. Operational audit writes may still occur. Existing schema
and external-location protections are shared with extraction through
[load.py](src/shared/load/load.py). Quality errors fail the job; no warn-only or
quarantine behavior is implied.

Transformation outputs contain the selected business columns, not extraction
audit columns. Batch/run lineage is recorded in the pipeline load-control table:
one SUCCESS per loaded output, using its output alias
as `source_name`, and a pipeline-level FAILED record on execution failure when
audit storage is available. Success-audit failures fail the job; failure-audit
errors are logged without replacing the original exception.

#### Refresh and Consistency

- Every transformation run/retry reads the **current full input tables**.
  `window_start` and `window_end` remain required run metadata, not data filters.
  There is no extract-side partition skip logic or incremental/merge behavior here.
- Inputs/outputs are cached and materialized within a run, but reads across
  multiple tables are not an atomic historical snapshot. Cache recomputation,
  upstream changes, and later retries can observe different data. Consistent
  as-of replay needs an explicit versioned-input contract, which is not implemented.
- Quality gates finish before writes, but multiple Delta table overwrites and
  their audit records are **not one transaction**. If a later write fails,
  earlier commits remain. Repair requires approved reruns and reconciliation.

### Shared Pipeline Locations

Use the existing `load_data_settings(environment)` API for shared locations.
Environment values live in separate
[dev](src/shared/configuration/environment-dev-v2.json),
[test](src/shared/configuration/environment-test-v2.json), and
[prod](src/shared/configuration/environment-prod-v2.json) files.
Shared schema aliases and volumes live in
[application-v2.json](src/shared/configuration/application-v2.json); reusable
`Layer`, `Schema`, and `StorageRoot` aliases live in
[constants.py](src/constants.py). Do not build account hosts or catalog strings
inside pipelines.

The only approved ABFSS roots use container `adherence-adp` on these accounts:

| Environment | `raw` account host | `defined` account host |
| --- | --- | --- |
| dev | `edlcoreraweudev0001.dfs.core.windows.net` | `edlcorestdeudev0001.dfs.core.windows.net` |
| test | `edlcoreraweutest0001.dfs.core.windows.net` | `edlcorestdeutest0001.dfs.core.windows.net` |
| prod | `edlcoreraweuprod0001.dfs.core.windows.net` | `edlcorestdeuprod0001.dfs.core.windows.net` |

Configuration loading rejects other containers/accounts, cross-environment
roots, root subfolders, and additional root aliases. Source definitions select a
root alias and a relative folder. The synthetic examples do not read external files.

External output paths are automatically segregated by logical layer and pipeline:

```text
<raw-root>/bronze/<pipeline_id>/<dataset-relative-path>
<defined-root>/silver/<pipeline_id>/<dataset-relative-path>
<defined-root>/gold/<pipeline_id>/<dataset-relative-path>
```

No product folder is added: the environment/container is already product-specific.
Bronze external targets must use schema `raw`; Silver and Gold external targets
must use schema `defined`. Conflicting schema/root overrides are rejected.
The pipeline load-control table is external in `raw`, at the configured path
`<raw-root>/control/pipeline_load_control`. Its table metadata and Delta files
therefore both use the approved Raw storage account.

For an illustrative external Bronze target, configure:

```json
{
  "type": "external",
  "table_name": "product_orders",
  "storage_path": "person"
}
```

In dev this resolves to:

```text
abfss://adherence-adp@edlcoreraweudev0001.dfs.core.windows.net/bronze/bronze_example_order/person
```

The supplied pipeline examples use external targets at their schema-specific
storage roots; for example, Bronze uses the Raw root, while Silver and Gold use
the Defined root.

Python pipelines can use the same validated resolver:

```python
from constants import Layer, Schema, StorageRoot
from shared.configuration import load_data_settings

settings = load_data_settings("dev")  # Use the selected deployment environment.
table = settings.table_name(Schema.DEFINED, "defined_example")
source = settings.storage_path(StorageRoot.RAW, "ingestionsource/example")
output = settings.external_path(Layer.GOLD, "gold_example_customer_orders", "orders")
```

`table` is the quoted name `` `edl_adherence_adp_dev`.`defined`.`defined_example` ``.
`output` ends in `/gold/gold_example_customer_orders/orders` on the dev Defined account.
Use `external_path` for outputs so layer/pipeline prefixes cannot be forgotten;
`storage_path` is the lower-level root-relative helper for inputs.
Unknown aliases, invalid identifiers, absolute paths, and traversal fail explicitly.
Folder separation is a naming convention, not an authorization boundary; access
still depends on platform-managed identities and grants.

**Migration:** The former `landing`/`external` aliases and layer-prefixed dataset
paths have been replaced. External `storage_path` now means only the suffix after
the automatically added layer and pipeline. Rebuild and redeploy the wheel after
updating configuration. If output or control tables already exist as managed
tables or at different external locations, arrange approved data and
table-location migration before execution; the loader rejects type/location
mismatches and does not migrate data. This code does not provision Unity Catalog
external-location objects, credentials, or access grants. An ABFSS root URI is
not a Unity Catalog external-location object name.
Renaming a pipeline also changes its external output prefix and load-control
identity. Before running a renamed pipeline against existing tables, review the
table-location migration and extraction-state transition to avoid unintended replay.

All dataset configurations resolve and validate before Spark work starts. Unknown
aliases, ambiguous locations, duplicate dataset IDs/target tables, overlapping
external output locations, source-overwriting outputs, and control-table overwrites
are rejected. Existing targets, including the control table, must match the
configured external type and location. Give each target a single owning pipeline.

To add a pipeline, create a Python package folder under the appropriate layer, colocate
its JSON definition and any business logic there, and give it a stable pipeline ID
and extract datasets or named transformation inputs/outputs. For transformations,
define its handler contract and transformation functions in the local
`transformation.py` beside the JSON definition, and register its layer and folder
with a static import in [handlers.py](src/shared/transform/handlers.py).
Declare its dedicated bundle
job/defaults under [resources](resources/),
and add a Run Job task and its data dependencies to the Databricks product workflow.
The Airflow DAG does not need another task for each pipeline. Registry discovery
does not require another Python enum member. Do not pass data configuration from Airflow.

### Configuration Sources of Truth

| Concern | Authoritative definition |
| --- | --- |
| Distribution name, version, Python support, and entry points | [pyproject.toml](pyproject.toml); the build reads these values rather than repeating them |
| Layer/schema/storage-root aliases, operation/source/target types, audit columns/statuses, and shared Spark options | [constants.py](src/constants.py) |
| Reusable readers, writers, layout discovery, auditing, and retry orchestration | [shared/extract](src/shared/extract/), independent of every business pipeline and layer |
| Transformation dispatch and handler contracts | [shared/transform/handlers.py](src/shared/transform/handlers.py); each pipeline owns its handler in [pipelines/](src/pipelines/) |
| Shared transformation quality checks and output loading | [shared/transform](src/shared/transform/) and [load.py](src/shared/load/load.py) |
| Environment selector and execution input names | `DeploymentSettings` and `RunParameters` in [runtime.py](src/runtime.py); CLI arguments are derived only from these classes |
| Named pipelines, datasets, and configuration keys | Packaged [JSON configurations](src/pipelines/) and their shared [JSON Schema](src/shared/configuration/schema-v2.json) |
| Common compute and execution-parameter defaults | Complex bundle variables in [databricks.yml](databricks.yml), referenced by the individual [resource files](resources/) |
| Inter-pipeline dependencies, success gates, and task retries | The `medallion` workflow in [jobs.yml](resources/jobs.yml) |
| Product identity, CI number, tooling, and shared Databricks compute settings | [global.yml](ci-cd/variables/global.yml), imported by PR and deployment pipelines |
| Bootstrap settings | Named variables at the start of [python_setup.sh](python_setup.sh) and [python_setup.ps1](python_setup.ps1), checked against shared CI tooling without running the destructive setup steps |
| Databricks CLI invocation and CI-to-bundle variable mapping | Shared [Databricks bundle step](ci-cd/templates/databricks-bundle.yml) |
| Environment-specific aliases/source systems and control table | Separate dev/test/prod files in [shared/configuration](src/shared/configuration/), validated as `PipelineDataSettings` |
| Environment-independent schema aliases and volumes | [application-v2.json](src/shared/configuration/application-v2.json), combined with the selected environment by the loader |
| Workspace host, deployment service connection, and Azure DevOps approval environment | The matching file under [ci-cd/variables](ci-cd/variables/) |

Keep data destinations out of Python constants and deployment YAML. Environment-specific
data settings are reviewed with pipeline code; runtime/compute changes use the deployment
configuration and approval process. Source, Bronze, and control-data locations may use
different platform-managed locations; explicit ABFSS paths are restricted to the two
approved accounts for the selected environment.

Airflow stays deployable without importing the product wheel: it triggers one workflow
and does not duplicate the pipeline dependency graph. Tests verify the workflow covers
the pipeline jobs, enforces success gates, and forwards the typed run inputs unchanged,
alongside JSON Schema and CI mapping checks. Public contract names appear in each tool's own syntax;
those boundaries are checked rather than coupled through generated files or new runtime
dependencies. Repeated test expectations and documentation examples remain independent
checks of the public interface, not alternative configuration sources.

### Extract Dataset Execution and Retry Semantics

The reusable extraction implementation lives in ordinary Python modules under
[shared/extract](src/shared/extract/), not inside bronze.
`DatasetExtractor` and `ExtractOrchestrator` are shared by all layers. Notebook `%run`, linked services,
`StorageConnector`, and `mssparkutils` are no longer needed. Databricks `dbutils.fs`
performs discovery using approved storage access; no account keys are set in Spark.
Listing/access failures fail the run rather than masquerading as an empty source.

Runs require timezone-bearing ISO-8601 `window_start` and `window_end`, with
`window_start < window_end`. The interval is half-open: **start included, end excluded**.
Values are normalized to UTC. `batch_id` is 1-128 letters, digits, hyphens, or underscores.
It must be stable across retries.

- Dated sources select partitions whose timestamps fall within the window.
  Date-only partition values mean midnight UTC. Full snapshots process only the latest
  eligible partition and never regress behind a previously completed snapshot.
  A full load can reload the current snapshot, but skips an older one when a newer
  snapshot has already succeeded.
  Incremental sources process eligible, uncompleted partitions oldest first.
- Flat and Unity Catalog table snapshots read the current source state, not a historical reconstruction.
  Their synthetic partition date is the UTC window-start date.
- Watermark sources read rows within the window and above the target's stored maximum.
  This preserves the existing append/retry strategy; it does **not** support late arrivals
  below the stored watermark or older backfills. A window-bounded watermark full-table
  overwrite is rejected to prevent deleting previously accumulated data.
- Every attempt reads the source directly and writes only the selected layer's data. Incremental
  non-watermark writes replace the same date partition on retry; watermark retries
  recompute the committed maximum and append only newly filtered rows. There is no
  intermediate persisted input snapshot. Deterministic replay therefore requires an
  immutable or versioned upstream source; a changed source can produce a changed retry.
  Use a unique `batch_id` per run and retain the same window and identifier for retries.
  A SUCCESS control record must be written successfully. A failed failure-audit write is
  logged without masking the original extraction exception.

Datasets run in configuration order. If one fails, its error is logged and recorded
where control storage is available, and later datasets are still attempted. Failures
before extracting a partition, such as discovery or layout errors, use
`partition_name=batch_id=<batch_id>` in the dataset's FAILED record. After all
attempts, any failures raise an `ExceptionGroup`, making the Databricks run fail.
There is no multi-table transaction or automatic rollback: successful table commits
remain. A retry skips completed dated partitions for that pipeline/dataset; table and
flat snapshots are reread, and watermark reads recompute the target maximum.

The external control table records the pipeline ID, logical dataset ID (the
`source_name` column), layer (`stage`), partition, batch ID, result, and metrics.
Progress from another pipeline or layer cannot suppress a dataset's processing.
Target tables use the configured environment catalog, layer/schema alias, and table
name; external targets alone use explicitly configured storage locations.

Native `maxRecordsPerFile` controls output without private JVM or RDD
APIs, which are unsuitable for standard-access compute. `target_file_size_mb` is a
Delta table sizing hint, not a guaranteed byte threshold.

For an approved dev manual run after deployment:

```bash
databricks bundle run --target dev \
  --params window_start=2026-09-26T00:00:00Z,window_end=2026-09-29T00:00:00Z,batch_id=manual_20260926 \
  medallion
```

This executes the full dependency graph; Bronze generates its mock inputs directly.
On isolated approved dev compute, verify three orders, two users, and two Gold
customer rows. `u1` must have two orders totaling `20.00`; `u2` must have one
order totaling `5.00`. Repeating a run performs a full refresh, rather than a
dated partition skip. Direct child-job runs bypass workflow dependencies.

The packaged pipeline and environment configurations use schema version 2 and
`-v2` configuration keys. This is the initial configuration contract for the example
repository; no older key aliases or compatibility layer are provided. Deploy the
wheel, bundle, and DAG from the same repository revision.

### Why a Wheel

A wheel plus Databricks Asset Bundle is appropriate for these reusable Python
transformations: code, schemas, configuration keys, and entry points ship together,
while deployment and orchestration remain separate. Notebooks remain useful for
exploration but should call tested package functions. Consider Lakeflow Spark
Declarative Pipelines for managed streaming/declarative tables if those capabilities
become requirements; they are not needed for this existing batch extraction workflow.

## Airflow Orchestration

The [Airflow DAG](airflow/dags/product_medallion.py) schedules and monitors the
Databricks product workflow:

```mermaid
flowchart LR
    Airflow["Airflow run_medallion"] --> Workflow["Databricks product workflow"]
    Workflow --> Dependencies["Databricks pipeline dependency graph"]
```

The DAG runs daily at midnight UTC for the previous UTC calendar day, has catchup
disabled, and is paused when first created. Its single deferrable task waits for
the parent workflow to finish. It passes only the Airflow data-interval start/end
and a SHA-256 batch identifier derived from the DAG run ID.
All child jobs receive that identifier and window. Pipeline/configuration and
environment defaults remain in the bundle.

An idempotency token derived from the DAG ID and run ID prevents submission retries
from starting another product run for the same Airflow run. Clearing/retrying the
Airflow task reconnects to that same run; it is not a request to recompute all layers.
Automatic pipeline retries belong to Databricks workflow tasks. Airflow automatic
repair is disabled, and terminal workflow failure is surfaced explicitly. Use an
approved repair after exhaustion, or a new Airflow run for an intentional full rerun.
Unrelated DAG parameters and OpenLineage parameter injection are disabled for this
operator to preserve its execution-only input contract.

Deploy the same DAG separately to each Airflow environment. The product name is
fixed in the DAG and must match the Databricks bundle's product key; a
`PRODUCT_KEY` environment variable no longer overrides it. Configure these
non-secret environment variables in the Airflow deployment:

```text
DEPLOYMENT_ENVIRONMENT=dev|test|prod
AIRFLOW_DATABRICKS_CONN_ID=databricks_default
```

The referenced Airflow connection must point only to the matching product workspace
and must not be reusable across environments. Prefer workload identity, OIDC federation,
or managed identity where supported; otherwise use an approved service-principal
connection through the Airflow secret backend. Airflow needs permission to view and
run the product workflow. The workflow's run identity must be able to trigger its
child jobs, and operational repair permissions must follow the approved role model.
Never commit tokens or client secrets.

After deploying the matching Databricks bundle, verify all stable job names and
trigger a manual run with an explicit logical date before enabling the daily
schedule. Airflow does not assign a data interval to a manual run without a
logical date. For a manual run with a logical date, the timetable uses the last
completed UTC day before the requested run time.

To validate the DAG locally without contacting Databricks, install the Poetry project and run:

```bash
poetry install
poetry run poe test:airflow
```

The tests load the DAG, verify its single workflow task and execution-only input
contract, render stable run/idempotency inputs, and mock Databricks to check submission
and terminal failure behavior. Bundle tests verify the bronze-to-silver-to-gold graph,
success gates, child-job references, parameter forwarding, and bounded task retries.
The Poetry development dependencies include Airflow, its Databricks provider, and pytest.

For rollback, redeploy the DAG from the same last known-good repository revision used for the Databricks bundle. Keep the DAG paused while resolving a partial deployment or job-name mismatch.

## Product Deployment Pipeline

Create one Azure DevOps pipeline for each environment entrypoint:

- `ci-cd/deploy-dev-databricks-product.yml`
- `ci-cd/deploy-test-databricks-product.yml`
- `ci-cd/deploy-prod-databricks-product.yml`

The pipeline uses the Databricks CLI already on the build agent's `PATH`.
The installed version must satisfy the requirement in [databricks.yml](databricks.yml).
Ensure both validation and deployment agents have that version. CLI 1.28.0 uses
the direct deployment engine; existing Terraform-engine bundle state is
automatically migrated on deployment. Review the
[migration guidance](https://docs.databricks.com/aws/en/dev-tools/bundles/direct)
before deploying an existing bundle.

Set `AzureServiceConnection`, `DatabricksHost`, and `AzureDevOpsEnvironment` in
each environment's file under [ci-cd/variables](ci-cd/variables/). No Terraform
backend or state storage configuration is required.

Set `ProductKey` and the approved compute settings in
[global.yml](ci-cd/variables/global.yml) when creating the repository. The shared
cluster policy ID must be valid in every target workspace. `ProductKey` is not a
pipeline parameter, so a run cannot target another product.

Each service connection must represent a least-privileged product deployment identity.
The deployment job uses the Azure DevOps environment named in `AzureDevOpsEnvironment`.
Dev uses `adherence-example-data-product-dev`. Replace the Test and Prod placeholders
with the actual environment names. Configure approvals on each named Azure DevOps
environment before deploying to it.

The `deploymentAction` parameter defaults to `Validate`, which omits the Deploy stage
and does not require the Azure DevOps deployment environment. Select `Deploy` to
deploy after successful validation and the configured environment approvals.
This replaces the former `terraformAction` parameter and its `Plan`/`Apply` values;
update any callers that supplied it.

Like the [PR build](ci-cd/templates/build.yml), the Validate stage installs Poetry
from the configured package index and runs compilation, linting, tests, and wheel
builds in separate `poetry run` steps. It then validates the Databricks bundle and
publishes the validated wheel. After approval, Deploy
downloads the same wheel. `BUNDLE_VAR_wheel_build_flags=--use-existing` validates its
identity and entry point without rebuilding it. Local deployments omit that flag and
build from source. Promote the same repository revision through all targets; each
environment's reviewed pipeline artifact remains the source of its deployment.
Databricks credentials must come from the service connection, not source.

Promote one repository revision in order: dev, test, then prod. After the first dev
deployment, configure Airflow and follow the [Airflow orchestration checks](#airflow-orchestration)
before enabling the daily schedule.

To roll back jobs or source, redeploy the last known-good repository revision to the same bundle target. Use `databricks bundle destroy` only as part of an approved product decommissioning procedure.

## Data Sharing

Product data is private to this product workspace by default. Cross-product access must use an approved published-data contract and an explicit cross-workspace grant. Do not depend on another product's internal tables or grant broad catalog access.
