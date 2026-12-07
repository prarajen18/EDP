# ADP Target Architecture

## Status and Purpose

**Status:** Evolving target architecture and confirmed environment constraints for
engineers and AI agents. Described platform capabilities are not claims that this
repository has implemented every integration.

Confirmed decisions are recorded below. Sections marked **TBD** are placeholders that still need to be filled in.
They are not approved requirements, implementation claims, or permission to invent defaults.
Use the [README](../README.md) for current setup and operational details.

## 1. Product and Environment Boundaries

- Actionable Insights is both a data producer and a data consumer. The area
  contains multiple data products, including STP (Straight Through Processing)
  and Pipeline Compliance.
- Each data product, for example STP, receives its own managed Dev/Prod
  subscription pair.
  Multiple teams may work within that product's managed subscription; a team
  boundary is therefore not necessarily a product or subscription boundary.
- GDAP, the GDP team, provisions the managed Azure environment:
  - A Dev subscription with separate Dev and Test resource groups.
  - A Prod subscription with a Prod resource group.
- Each resource group contains a Databricks workspace, a processing storage
  account, a Key Vault, and infrastructure for network connectivity.
- There is one data product per Databricks workspace, with separate dev, test,
  and prod workspaces and catalogs. Multiple teams can work in one workspace.
- Bronze maps to Raw; silver and gold share the Defined schema. The product uses
  only these two schemas.
- A product may consume multiple datasets and deliver multiple gold datasets.

GDP (Global Data Platform) governs a bank-wide lake of global data backed by an
Azure data lake. GDP manages the lake and access to it, using Collibra to govern
access to data consumed from or produced to the platform, and Unity Catalog for
catalog-based access.

### Platform and Product Boundaries

| Boundary | Confirmed responsibility or constraint |
| --- | --- |
| GDP / GDAP platform | Manage all infrastructure and security, including externally hosted serving components; provision resources and supply compute policies |
| Actionable Insights area | Produce and consume data across several data products |
| Data product teams | Own gold-to-database publication, database changes, API configuration, and front-end contracts; business owners and product-owning teams approve gold outputs |
| Shared managed environment | Multiple teams may work within a product's subscription; workspace users cannot create or manage catalogs or schemas |
| External sources | File-source storage accounts are outside GDP and the managed subscription; source API hosting and ownership are TBD |
| Front-end serving | Function App API and SQL/PostgreSQL serving database are currently outside the managed subscription |

Products are currently data-isolated: no product uses another product's datasets.
Consumed datasets belong to other teams. Access is granted through Collibra for
GDP data, or by source-owning teams for external storage accounts and APIs.
Collibra acts as the access platform; its exact scope for non-GDP sources remains
**TBD**.

One platform team manages infrastructure provisioning. Product teams own their
application and data changes rather than the underlying infrastructure.

Detailed product-team descriptions are outside this document's scope.
Business-domain scope remains **TBD**; this document focuses on architecture,
platform constraints, and technical ownership boundaries.

**TBD:** Multi-team change authority and detailed consumer contracts.

## 2. Repository Structure

Name product repositories `ADHERENCE-<product name>-Data-Product`, replacing
`<product name>` with the product's name.

Packaged pipeline and environment configurations use schema version `2`;
configuration filenames and keys use the `-v2` suffix. Treat this as the initial
Extract/Transform/Load configuration contract for a new product repository.
Version 2 is a breaking change from version 1; follow the README's
[ETL terminology and v2 migration guidance](../README.md#breaking-etl-terminology-and-v2-migration)
before upgrading an existing deployment.

| Location | Responsibility |
| --- | --- |
| [src/pipelines](../src/pipelines/) | Layer-specific, named pipelines and colocated configuration/business logic |
| [src/shared](../src/shared/) | Reusable extraction, transformation execution, quality, load, and configuration components |
| [src/main.py](../src/main.py) | Validate inputs and execute one named pipeline |
| [resources](../resources/) | Databricks pipeline jobs and product workflow |
| [airflow](../airflow/) | External scheduling and workflow triggering |
| [tests](../tests/) | Behavior and configuration validation |

The Function App API code must also live in this repository alongside the other
product setup. Its repository location and deployment configuration are **TBD**;
this is a requirement, not a statement that the API is already implemented.

**TBD:** API location and module boundaries.

## 3. Pipeline Execution and Orchestration

| Component | Responsibility |
| --- | --- |
| Airflow | Schedule and trigger one product workflow; supply execution inputs and monitor completion |
| Databricks product workflow | Pipeline dependencies, parallel execution, success gates, and bounded task retries |
| Dedicated pipeline job | Execute the wheel entry point for one fixed pipeline/configuration |
| Pipeline and shared code | Read, transform, validate, write, audit, and propagate execution failures |

The wheel entry point runs **one pipeline**, not the entire medallion chain.
Pipeline-local dataset processing is distinct from orchestration between pipelines.
One pipeline can consume or produce multiple datasets; separate jobs/tasks are useful
when independent execution, retries, or compute are required.

The current example [product workflow](../resources/jobs.yml) is:

```mermaid
flowchart TD
    Airflow["Airflow"] --> Workflow["Databricks product workflow"]
    Workflow --> BronzeOrders["Bronze orders"]
    Workflow --> BronzeUsers["Bronze users"]
    BronzeOrders --> SilverOrders["Silver orders"]
    BronzeUsers --> SilverUsers["Silver users"]
    SilverOrders --> GoldOrders["Gold customer orders"]
    SilverUsers --> GoldOrders
```

- The two Bronze jobs generate mock data independently. Each Silver job validates
  its corresponding table; Gold waits for both Silver jobs.
- Future dependencies should represent actual data prerequisites.
- Successful writes remain committed; there is no multi-table rollback.
- Pipeline writes must be retry-safe. Prefer approved repair of failed workflow
  tasks over restarting successful prerequisites.
- Direct child-job runs bypass workflow dependencies and require approved use.
- Successful execution must also establish any required downstream data readiness.

**TBD:** Data-readiness checks, repair procedures, timeout policies, and capacity limits.

## 4. Configuration Ownership

- Wheel: pipeline definitions and versioned, non-secret data configuration.
- Bundle: jobs, compute, environment selection, pipeline/configuration defaults,
  and orchestration dependencies.
- Airflow or approved manual runs: execution windows and batch identifiers.
- Provisioned Key Vault in the subscription: storage and retrieval of secrets and
  keys. Credentials must not be embedded in wheel, bundle, or source configuration.

Shared pipeline locations are resolved through the existing packaged environment
files (`environment-dev-v2.json`, `environment-test-v2.json`, and
`environment-prod-v2.json`), shared
[application-v2.json](../src/shared/configuration/application-v2.json), and the
`load_data_settings(environment)` API, not per-pipeline account
or catalog literals. Typed schema/storage aliases and table/path helpers support
Python consumers of the same settings. The loader restricts explicit ABFSS roots
to the selected environment's two approved accounts on container `adherence-adp`;
only the selected environment file and shared application file are read, and the
environment identity must match. Schema aliases and volumes belong exclusively
to the application config and cannot be overridden per environment. There
are no runtime destination overrides or environment fallbacks.
See [Shared Pipeline Locations](../README.md#shared-pipeline-locations) for the
account matrix, API examples, and migration requirements.

**TBD:** Configuration lifecycle, compatibility, and release/versioning policy.

## 5. Sources, Storage, and Unity Catalog

### Source Types

GDP is one source, not the only source. Source extraction must account for:

- GDP-governed data accessed through approved catalog permissions.
- CSV, JSON, and XML files in external storage accounts that are neither in a
  Unity Catalog nor within GDP or the managed subscription.
- Data retrieved from API endpoints.

Extracting from external sources does not imply that GDP grants or manages access to
those sources. Source access, extraction identity, and connectivity must be agreed
with the relevant owners.

### Managed Catalog and Schemas

Each Databricks workspace has one available managed Unity Catalog. In this example
repository, the environment catalogs are `edl_adherence_adp_dev`,
`edl_adherence_adp_test`, and `edl_adherence_adp_prod`. A team adopting the example
must replace these with the catalogs provisioned for its product. Workspace users
do not have permission to create or manage catalogs or schemas. The product uses only two schemas:

| Schema | Layer and purpose | Format constraints |
| --- | --- | --- |
| `raw` | Bronze source-aligned data and the external pipeline load-control table; includes the `edlunityfiles` volume for non-Delta files | Non-Delta files can be held in the supplied raw volume |
| `defined` | Silver and gold in a single schema | All data must be in Delta format |

Silver and gold are logical layers, not separate schemas in this environment.
Other Unity Catalog schemas, if present, are outside this product's schema model.
Catalogs are separate for the dev, test, and prod workspaces.

### Explicit External Storage Paths

The approved Raw account (`edlcoreraweu<environment>0001`) backs explicitly
configured Bronze external outputs; the Defined account
(`edlcorestdeu<environment>0001`) backs Silver and Gold external outputs.
Both use `abfss://adherence-adp@<account>.dfs.core.windows.net`.
The shared resolver builds these paths:

```text
<raw-root>/bronze/<pipeline_id>/<dataset-relative-path>
<defined-root>/silver/<pipeline_id>/<dataset-relative-path>
<defined-root>/gold/<pipeline_id>/<dataset-relative-path>
```

There is no redundant product folder. Each pipeline owns its output subtree;
Silver and Gold remain physically distinct despite sharing schema `defined`.
Explicit external schema/storage overrides must match the logical layer. All
packaged pipeline outputs use these external paths because workspace users cannot
create managed Unity Catalog tables.

The external `pipeline_load_control` table is in schema `raw` at
`<raw-root>/control/pipeline_load_control`. Its root and relative path are explicit
in each environment configuration and are validated against the table schema.
Existing managed tables or external tables at another location must be migrated
before execution; the loader rejects type/location mismatches and does not move
data. These paths do not grant access; pipeline folder segregation is not a
security boundary.

Existing file-source paths remain beneath the Raw root at
`ingestionsource/<source-system>/<dataset>`; this existing source-path prefix is
unchanged by the terminology update, and source owners must confirm their
availability. Upstream Unity Catalog sources continue to use table names, not
assumed physical storage paths. The repository provisions neither storage nor
Unity Catalog external-location objects; platform access remains a prerequisite.
Existing external tables at different locations require an approved migration,
not automatic relocation by the extraction/load code.

### Unity Catalog Table Naming

This specification applies to product-owned tables in the product catalog. For
this example, the development form is:

```text
edl_adherence_adp_dev.<schema>.<table_name>
```

The equivalent test and production catalogs are
`edl_adherence_adp_test` and `edl_adherence_adp_prod`. Upstream tables read from
another team's catalog remain governed by that source owner's naming convention;
this standard applies to tables the product creates and owns.

The schema identifies the table's architectural role:

| Schema | Purpose | Medallion mapping |
| --- | --- | --- |
| `raw` | Source-aligned extracted data and operational pipeline run state | Bronze data; load-control table |
| `defined` | Published, business-defined data | Silver and Gold |

Because `defined` contains both Silver and Gold, table names identify the logical
layer using a prefix.

Naming rules:

1. Use lowercase `snake_case` containing only letters, numbers, and underscores.
   Names must start with a letter.
2. Use descriptive business terms. Do not repeat the catalog or schema name in
   the table name.
3. Do not include storage formats or generic object labels such as `delta` or
   `tbl`.
4. Use the schema-specific patterns below:

   | Schema / layer | Pattern | Example |
   | --- | --- | --- |
   | `raw` / Bronze | `<source_system>_<source_object>` | `raw.ehr_medication_administrations` |
   | `defined` / Silver | `silver_<business_entity>` | `defined.silver_medication_administrations` |
   | `defined` / Gold | `gold_<business_output>` | `defined.gold_daily_adherence_by_patient` |

5. In `raw`, retain enough source-object identity to trace a table to its
   upstream feed. Use a consistent, documented short name for each source
   system.
6. In `defined`, name Silver tables for standardized business entities,
   independent of source systems. Name Gold tables for their analytical output;
   include the grain when it is not otherwise obvious, such as
   `daily_adherence_by_patient`.
7. Do not use `silver_` or `gold_` in `raw`. The raw-schema load-control
   table is operational metadata, not a consumer-facing business dataset.
8. Avoid routine version suffixes. Use a `_v<number>` suffix only when distinct,
   supported data contracts must coexist.

Examples (fully qualified for the development catalog):

```text
edl_adherence_adp_dev.raw.ehr_medication_administrations
edl_adherence_adp_dev.raw.pipeline_load_control
edl_adherence_adp_dev.defined.silver_medication_administrations
edl_adherence_adp_dev.defined.gold_daily_adherence_by_patient
```

The catalog identifies the data product and environment; the schema distinguishes
raw and defined data, and the `silver_`/`gold_` prefix resolves the layer ambiguity
within `defined`.

The resource group's processing storage account is for data processing only.
It must not be used as a durable product storage location or as a distribution
channel. The `raw` and `defined` schemas register tables whose Delta files reside
in their respective approved schema storage accounts. Raw data itself represents
the archive. Product teams do not manage archive or retention policies; those
remain within the GDP-managed storage boundary.

**TBD:** Source contracts, any managed-table use cases outside this workspace,
external-location provisioning and creation rights, GDP retention/deletion
guarantees and available replay history, processing-data cleanup, and publication
to consumers outside the current product-isolation boundary.

## 6. Data Quality and Transformations

The executable example distinguishes `extract` pipelines from registered
`transform` pipelines. Extract reads configured sources and uses the shared `load`
component to write targets. Transform pipelines use named Unity Catalog input
tables and pipeline-owned Python for joins and business rules, then use the same
`load` component to write outputs. Configuration declares data references and
outputs, not arbitrary Python imports or expression strings.
Transformation handlers are explicitly registered in trusted Python code; JSON
configuration discovery does not automatically authorize a new handler.

The initial transformation runner performs full refresh only. It materializes
inputs, runs blocking input checks, computes/materializes all outputs, validates
business results, and preflights every target before publishing any product
output. All target overwrites share the load component's type/location and schema checks.
Output schemas follow the layer mapping; the code does not provision schemas.

The illustrative Silver orders and users pipelines independently validate and
publish their corresponding Bronze tables. Gold joins both Silver tables and
calculates order counts and total amounts per user. These sample
contracts and strict checks are not approved production business requirements.
See [the transformation guide](../README.md#transformation-framework)
for required columns, exact behavior, and migration implications.

Execution windows do not filter transformation inputs; each attempt reads current
tables. Caching/materialization is not an atomic snapshot across tables and does
not guarantee historical replay. Retries recompute current inputs rather than
skip extraction partitions. Output writes and control-table audit records commit
independently; a later failure cannot roll back earlier outputs.

**TBD:** Production business/quality contracts, cross-table snapshot and freshness
guarantees, incremental/merge and late-arrival rules, quarantine policies,
lineage beyond existing run auditing, and multi-output reconciliation procedures.

### Serving and Source of Truth

The platform must serve data to a front-end team through an Azure Function App
API. For now, the Function App is hosted in a separate subscription. GDP is
expected to migrate it into the managed subscription later; timing and migration
criteria are **TBD**.

The API reads from a SQL or PostgreSQL database, also hosted in a different
subscription. The database is a serving representation of gold data, not the
source of truth for gold-derived data. The API supports both reads and writes.
The meaning, persistence, and source-of-truth ownership of API-written data are
**TBD**; API write support does not establish permission to override gold-derived
data. The choice of database engine and the subscriptions' relationship to each
other are **TBD**. Migration of the Function App does not imply an agreed migration
of the database.

Each product team owns its gold-to-database publication, database changes, API
configuration, and front-end contract. The platform team provisions infrastructure,
and GDP manages infrastructure and security even while serving components are
hosted outside the managed product subscriptions. Business owners together with
the product-owning teams approve gold outputs.

```mermaid
flowchart TD
    GDP["GDP-governed data"] --> Extraction["Approved extraction"]
    Files["External CSV / JSON / XML"] --> Extraction
    APIs["Source APIs"] --> Extraction
    Extraction --> Product["Managed product environment"]
    Product --> Raw["Raw<br/>(Bronze + raw volume)"]
    Raw --> Defined["Defined<br/>(Silver + Gold)"]
    Defined --> Gold["Gold<br/>(source of truth)"]
    Gold --> Publication["Publication mechanism: TBD"]
    Publication --> Database["External SQL/PostgreSQL serving database"]
    Database --> API["External Function App API<br/>(read/write)"]
    API --> Frontend["Front-end team"]
```

This is a logical data-flow view, not a prescribed job dependency graph or
physical network topology.
The diagram shows the gold-derived serving path; the API write path is not yet
defined.
GDP publication and cross-product consumption are separate possible output
paths, not current cross-product integrations; their contracts remain **TBD**.

**TBD:** Gold-to-database synchronization, freshness and consistency guarantees,
delete/correction propagation, API contracts and authorization, API write-back
flow and authority, and behavior when extraction, publication, or serving fails.
Freshness and failure-handling decisions are explicitly deferred.

## 7. Security and Access

- GDP manages all infrastructure and security, including the externally hosted
  Function App and database, and manages access to its lake.
- Collibra is the access platform. Source-owning teams grant access to external
  storage accounts and APIs.
- Workspace users cannot create or manage catalogs or schemas; changes requiring
  those privileges must go through the platform team's provisioning process.
- GDAP provides shared and single-user compute policies. Compute must use a
  supplied policy directly or use it as the base for a new policy.
- Secrets and keys must be stored in and fetched from the provisioned Key Vault
  in the subscription.

**TBD:** Workload identities, table/volume permissions, policy-creation approvals,
network routes and controls across subscriptions, Collibra approval workflow, and
secret access/rotation. Confirm how the
external Function App and database meet the Key Vault requirement.

## 8. Delivery and Operations

The expected monitoring approach uses an Azure Log Analytics workspace together
with Splunk to log and monitor platform operation. Workspace placement, telemetry
routing, alerting, and operational ownership are not yet decided.

**TBD:** CI/CD, promotion, rollback, recovery, support ownership, log retention and
redaction, correlation across extraction/publication/API requests, alert routing,
and service objectives. Monitoring must include the external serving components,
not only Databricks jobs; the integration approach remains **TBD**.

## 9. Local Development (TBD)

Code should be tested during local development.

**TBD:** Further local development details.

## 10. Open Architecture Boundary Decisions

The following decisions are needed to turn the environment description into
implementable architecture and operational contracts:

1. **Shared workspace:** How are teams' table, job, and deployment changes
   coordinated within one product workspace? Who approves conflicting changes?
2. **Layer contract (TBD):** Criteria distinguishing silver from approved gold
   and whether consumers may access silver are deferred. Table naming within
   Defined follows the `silver_` and `gold_` prefixes above.
3. **Storage lifecycle:** What retention and deletion guarantees does GDP provide,
   and how much Raw history is available for replay? What processing storage is
   temporary, and who enforces cleanup?
4. **Governed access:** Does Collibra approval cover external sources and product
   outputs, or only GDP data? Who creates tables/volumes and approves access
   between environments? Cross-product dataset use is currently out of scope.
5. **Serving contract:** What can API writes change, where are those changes
   authoritative, and how do they interact with gold publication? Freshness,
   availability, and failure/recovery decisions remain deferred.
6. **Trust boundaries:** Which identities and network paths cross subscriptions?
   Which provisioned Key Vault serves external components, and what controls
   change when the Function App migrates into the managed subscription?
7. **Operations:** Who responds to failures across GDP, the product pipelines,
   serving, and the front end? Which telemetry goes to Log Analytics versus
   Splunk, and what data must never appear in logs?

Business-domain details are **TBD** and are not expanded here into product-team
documentation.
