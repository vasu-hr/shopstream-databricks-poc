# ShopStream: Databricks Data Engineer Professional POC

A hands-on streaming POC that covers **every objective** in the
[Databricks Certified Data Engineer Professional exam guide (Oct 9, 2026)](https://www.databricks.com/sites/default/files/2026-10/Databricks-Certified-Data-Engineer-Professional-Exam-Guide-9-Oct-2026.pdf).

**Start here:** [USE_CASES.md](USE_CASES.md) has 43 hands-on use cases, each with a story,
the task and "done when" checks. It gives no solutions. Its last section maps every exam
objective to a use case.

**Scenario:** an online retailer streams orders, clickstream events and payments in real time.
It also needs:
- Customer master data from Postgres, kept with full history (SCD2)
- Product reviews tagged by AI
- Data shared with a logistics partner
- Compliance with GDPR erasure requests
- Live fraud alerts
- Governed revenue numbers on dashboards

**CI/CD:** a pull request runs the checks, a merge to `main` deploys to DEV, a version tag deploys
to QAT, and an approval deploys to PROD. Setup steps: [docs/CICD_SETUP.md](docs/CICD_SETUP.md).

## Exam at a glance

60 scored questions · 120 minutes · USD 200 · valid 2 years

| # | Section | Weight | POC phases |
|---|---------|--------|------------|
| 1 | Developing Code for Data Processing (Python & SQL) | 23% | 0, 1, 2, 3, 4, 5 |
| 2 | Data Ingestion & Acquisition | 12% | 1, 8 |
| 3 | Data Manipulation | 12% | 2 |
| 4 | Monitoring and Alerting | 10% | 9 |
| 5 | Cost & Performance Optimization | 15% | 6 |
| 6 | Data Security and Compliance | 8% | 7 |
| 7 | Data Governance | 5% | 7 |
| 8 | Debugging and Deploying | 10% | 0, 4, 9 |
| 9 | Data Modeling | 5% | 6 |

## Data sources

| Source | Format and transport | Why it's there |
|--------|----------------------|----------------|
| `orders` | JSON events on Kafka (or JSON files written to a Volume) | Main stream, Auto Loader |
| `clickstream` | JSON payloads that change shape | VARIANT, sessionization |
| `payments` | JSON stream | Stream-stream join with orders, watermarks, fraud checks |
| `customers` | Postgres via Lakeflow Connect, as CDC events | AUTO CDC with SCD2, PII |
| `products` | CDC feed | SCD1 into an Iceberg target |
| `promotions` | CSV drops | More file formats |
| `partner_inventory` | Parquet and Iceberg files | More file formats |
| `product_images` | Binary files | `binaryFile` reader |
| `reviews` | Text | `ai_query` to tag sentiment and category |
| `loyalty_db` | MySQL, read in place | Lakehouse Federation |

## Architecture

```
Kafka / Volume files ──► Auto Loader ──► BRONZE (streaming tables, VARIANT payload)
Postgres ──Lakeflow Connect──► customers_cdc ─AUTO CDC─► dim_customer (SCD2)
products CDC ─AUTO CDC─► dim_product (SCD1, Iceberg)
                                 │
BRONZE ──expectations──► SILVER (streaming tables; quarantine table for bad records)
                                 │
payments ⋈ orders (Structured Streaming, watermark, foreachBatch) ──► fraud_alerts
                                 │
SILVER ──► GOLD (materialized views, fact_orders, metric view "net_revenue")
                                 │
     OpenSharing (D2O to logistics, D2D to sister company) · Clean Room with ad partner
     ABAC masks · GDPR purge · system tables · alerts · Bundle CI/CD
```

## Build phases (tick each task off as you finish it)

### Phase 0: Project scaffolding (Sections 1, 8)
- [ ] Lay out the Bundle project: `databricks.yml` with `dev` / `qat` / `prod` targets, `src/shopstream/` package, `resources/`
- [ ] Build `shopstream` as a wheel and use it in a serverless environment, a pipeline and a bundle job
- [ ] Break the dependencies on purpose (conflicting pins, source archive), then fix them from the install logs
- [ ] Connect this repo through a Databricks Git folder, plus a CI step: `databricks bundle validate/deploy -t qat`

### Phase 1: Ingestion (Sections 1, 2)
- [ ] Data generator: writes order, click and payment JSON to a Volume, with Kafka optional
- [ ] Bronze with Lakeflow Pipelines + Auto Loader (schema evolution, `_rescued_data`)
- [ ] Read Kafka, CSV, Parquet, Iceberg and `binaryFile` sources
- [ ] Ingest Postgres `customers` with Lakeflow Connect
- [ ] Federate MySQL `loyalty_db` (connection, foreign catalog, grants)

### Phase 2: Transformations and quality (Sections 1, 3)
- [ ] VARIANT clickstream payload (`parse_json`, `variant_get`, `payload:device.os`)
- [ ] Expectations: warn / drop / fail, plus a quarantine table
- [ ] AUTO CDC: customers SCD2, products SCD1 with an Iceberg target
- [ ] Streaming table vs materialized view decisions, written down
- [ ] Window functions: sessionization, top-N per category, running customer lifetime value
- [ ] `ai_query` review sentiment and category

### Phase 3: Fraud stream in plain Structured Streaming (Section 1)
- [ ] Payments joined to orders as a stream-stream join, with watermarks and a time-range condition
- [ ] `dropDuplicatesWithinWatermark`, windowed aggregation, `append` vs `update` output modes
- [ ] `foreachBatch` MERGE into `fraud_alerts`
- [ ] Checkpoint recovery test (kill, restart, no double-counting)
- [ ] Pandas UDF fraud score, UC SQL function `mask_email()`, UC Python function `haversine_km()`

### Phase 4: Orchestration (Sections 1, 8)
- [ ] Lakeflow Job: generate → pipeline → fraud stream → gold → data-quality check
- [ ] If/Else on quarantine count, For Each over regions
- [ ] Compute choices: serverless performance vs standard mode, high-memory task, retries disabled on the stream
- [ ] Create the job via UI, CLI and REST API/SDK
- [ ] Make a run fail on purpose, then repair it with parameter overrides

### Phase 5: Tests (Section 1)
- [ ] Unit tests with `DataFrame.transform`, `assertDataFrameEqual`, `assertSchemaEqual`
- [ ] Integration test against a small fixture Volume

### Phase 6: Performance and modeling (Sections 5, 9)
- [ ] UC managed tables + Predictive Optimization
- [ ] Liquid Clustering, `CLUSTER BY AUTO`, deletion vectors
- [ ] Partitioning + ZORDER vs Liquid Clustering vs AUTO, compared in the query profile
- [ ] Change Data Feed into incremental gold
- [ ] Disk (Delta) cache demo
- [ ] Star schema, materialized views, UC metric view `net_revenue`

### Phase 7: Security, privacy and governance (Sections 6, 7)
- [ ] Least-privilege grants, and a permission inheritance demo
- [ ] Governed tags + ABAC column masks and row filters
- [ ] Hashing, tokenization, suppression, generalization
- [ ] PII detection and masking across streaming and batch tables
- [ ] GDPR purge: DELETE → propagate via CDF → `REORG … APPLY (PURGE)` → `VACUUM`
- [ ] Tags and comments on every securable

### Phase 8: Sharing (Section 2)
- [ ] OpenSharing D2O to the logistics partner
- [ ] OpenSharing D2D to a sister workspace
- [ ] Clean Room overlap analysis with an ad partner

### Phase 9: Monitoring and alerting (Sections 4, 8)
- [ ] System tables: billing, lakeflow, access, compute
- [ ] Pipeline event log queries
- [ ] Lakehouse alerts: fraud spike, quarantine rate, cost, slow queries
- [ ] SDK/CLI run-monitoring script
- [ ] Debugging drill: Spark UI, driver logs, query profile

## Workspace note

Free Edition is serverless-only. Lakeflow Connect, Clean Rooms, Federation, ABAC and external sharing
may not be available there. Build those phases in a trial workspace.

## Planned layout

```
databricks.yml             # targets: sandbox, dev, qat, prod
pyproject.toml             # builds the shopstream wheel
resources/                 # job and pipeline definitions (YAML only)
src/shopstream/            # transforms, UDFs (built as a wheel)
src/entrypoints/           # scripts and notebooks that jobs run, fraud_detector.py
src/transformations/       # pipeline code: bronze.py, silver.py, gold.sql, cdc.py
src/generator/             # event_generator.py
governance/                # grants.sql, abac.sql, gdpr_purge.sql
monitoring/                # system_tables.sql, alerts.sql
tests/unit/  tests/integration/
```
