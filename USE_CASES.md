# ShopStream Use Cases

Hands-on use cases for the **Databricks Certified Data Engineer Professional** exam
(exam guide published Oct 9, 2026). Each use case tells a business story and
says what "done" looks like. **No solutions are given here.** Working out the
"how" is the exercise.

Build them in order. Later use cases reuse tables, code and jobs from earlier ones.

## How to read each use case

| Part | What it gives you |
|------|-------------------|
| **Exam** | The section and objective it trains (S1 = Section 1, and so on) |
| **Story** | What happened at ShopStream and why it matters |
| **Your task** | What to build. It says *what*, never *how* |
| **Done when** | Checks you can run to prove it works |
| **Think about** | Questions to answer in your own notes. These are the kind of trade-offs the exam asks about |

Tags:
- 🧪 = it is fine (even expected) to break something on purpose
- ☁️ = may need a paid or trial workspace (Free Edition is serverless-only and lacks some features)

## The company

**ShopStream** is an online retailer in 6 regions (`EU`, `UK`, `US`, `IN`, `SG`, `BR`).
Every second it receives orders, website clicks and payments. Teams want:

- Finance: one trusted "net revenue" number
- Risk: fraud alerts within a minute
- Marketing: customer history and product-review insights
- Legal: GDPR erasure within 30 days
- Partners: a logistics company and an ad agency need some of the data, but not PII
- Platform team: low cost, CI/CD and alerting when things break

Use one Unity Catalog catalog per environment: `shopstream_dev`, `shopstream_qat`, `shopstream_prod`,
with schemas `bronze`, `silver`, `gold`, `ops`, `security`.

---

## Phase 0: Foundations

### UC-01 · The project skeleton
**Exam:** S1 · Python project structures for Declarative Automation Bundles · S8 · Deploy with bundles

**Story:** Three engineers keep copying notebooks between workspaces by hand. Last week prod ran
a version nobody could find in Git. The CTO says: "One repo, one command, three environments."

**Your task:**
- Create a bundle with `dev`, `qat` and `prod` targets
- Put shared logic in a Python package `shopstream` (transforms, UDFs, utils), separate from the
  entry-point notebooks and scripts
- Each target writes to its own catalog. Dev resources must not clash between engineers
- Leave room for pipelines, jobs and tests to be added later

**Done when:**
- `databricks bundle validate` passes for all three targets
- `databricks bundle deploy -t dev` creates resources that carry your user name or a dev prefix
- Changing one variable switches the target catalog without editing any code

**Think about:**
- What is the difference between `development` and `production` mode in a target?
- Which settings belong in the top-level config and which in a target override?
- Why build the shared code as a wheel instead of `%run`-ing notebooks?

---

### UC-02 · Dependency hell 🧪
**Exam:** S1 · Troubleshoot dependency conflicts and installation failures (PyPI, local wheels, source archives) across serverless, pipeline and bundle environments

**Story:** The fraud team added a library that pins an old `pandas`. Now the pipeline fails
to start, serverless notebooks import the wrong version, and the nightly job dies during install.

**Your task:**
- Install the `shopstream` wheel in three places: a serverless notebook environment, a
  Lakeflow pipeline and a bundle-deployed job task
- Break it on purpose, three ways:
  1. Two libraries that pin versions which can't both be satisfied
  2. A source archive (`.tar.gz`) that needs a build step
  3. A wheel path that doesn't exist or that the job can't read
- For each failure, find the error message, explain the cause, fix it

**Done when:**
- You have a short "failure → where I saw the log → root cause → fix" table for all 3
- All three environments run the same `shopstream` version

**Think about:**
- Where do you look for install errors in each of the three environments?
- Where should a wheel live so every environment can read it, and who needs permission on it?
- What is a serverless "environment version" and how does it affect which libraries you get?

---

### UC-03 · Git-based CI/CD
**Exam:** S8 · Git-based CI/CD with Databricks Git folders · Deploy with bundles

**Story:** Auditors want proof that every prod change was reviewed and came from Git.

**Your task:**
- Connect the repo to the workspace with a Git folder and develop on a feature branch
- Add a CI pipeline (GitHub Actions or similar) that, on a pull request, runs unit tests
  and `bundle validate`, and on merge to `main` deploys to `dev`
- A release tag (`v1.2.0`) on `main` deploys that commit to `qat`
- Prod gets the same tag, only after a manual approval, using a service principal, not your personal account

**Done when:**
- A PR with a broken test is blocked
- A merged PR shows up in dev with no manual step, and a tag shows up in qat
- A tag on a commit that is not on `main`, or that failed in dev, is refused
- Nothing in prod is owned by a human user

**Think about:**
- Why should prod run as a service principal?
- What is the difference between a Git folder used for development and a bundle deployment?

---

## Phase 1: Ingestion

### UC-04 · Order firehose into bronze
**Exam:** S1 · Production streaming pipelines with Lakeflow Pipelines and Auto Loader · S2 · Ingest JSON from cloud storage

**Story:** The web shop drops order events as JSON files into a Volume, thousands per minute.
The mobile team adds new fields without telling anyone.

**Your task:**
- Use [src/generator/event_generator.py](src/generator/event_generator.py) to write order, click and
  payment JSON files to a Volume. Start with `--scenario normal`, then `--drift-after 3`
  (new fields midway) and `--bad-rate 0.05` (malformed records)
- Build bronze tables with a Lakeflow pipeline using Auto Loader
- New columns must appear without a code change. Bad data must not be lost

**Done when:**
- After the generator adds a field, the bronze table shows the new column
- Malformed values are kept somewhere you can query, not silently dropped
- Re-running the pipeline doesn't re-ingest the same files

**Think about:**
- Which schema evolution modes does Auto Loader offer, and what does each do when a new column shows up?
- Where does Auto Loader keep track of files it already processed?
- File notification mode vs directory listing: when would you pick each?

---

### UC-05 · The message bus
**Exam:** S2 · Ingest from message buses (Kafka, Kinesis, Pub/Sub)

**Story:** The payments provider only publishes to Kafka. Next year ShopStream may move to
AWS Kinesis or GCP Pub/Sub, so the team wants to know what would change.

**Your task:**
- Read the `payments` topic from Kafka (use a free managed Kafka trial, or a local broker)
- Land the raw key, value, topic, partition, offset and timestamp in bronze
- Write a one-page note: what changes in your code if the source becomes Kinesis or Pub/Sub?

**Done when:**
- Bronze `payments_raw` has every Kafka metadata column
- Restarting the stream continues from where it stopped
- Your note lists the options that differ for each bus

**Think about:**
- Where are Kafka offsets tracked: in Kafka or in your checkpoint?
- How do you keep broker credentials out of notebooks?

---

### UC-06 · Partner file drops in every format
**Exam:** S2 · Ingest Delta, Parquet, JSON, Iceberg, CSV and Binary

**Story:** Four teams send data four different ways:
- Marketing: `promotions` as CSV with a header, sometimes with a semicolon delimiter
- The warehouse partner: `partner_inventory` as Parquet, and newer drops as Iceberg tables
- A sister data team: `returns` already as a Delta table
- The catalog team: `product_images` as JPG/PNG files

**Your task:**
- Ingest all five into bronze incrementally
- Images: keep path, size, modification time and content. Skip files over 5 MB

**Done when:**
- Each source has a bronze table and a re-run adds only new data
- You can show the image bytes for one product

**Think about:**
- Which of these can Auto Loader handle, and which need another reader?
- What do you lose if you `inferSchema` on CSV in production?
- Why is reading an Iceberg table different from reading a folder of Parquet files?

---

### UC-07 · Customer master from Postgres ☁️
**Exam:** S2 · CDC ingestion from SQL Server, MySQL, PostgreSQL using Lakeflow Connect

**Story:** Customer profiles live in a Postgres OLTP database. Updates and deletes must reach the
lakehouse within minutes. The DBA forbids nightly full-table dumps.

**Your task:**
- Set up a small Postgres (cloud free tier) with a `customers` table, and enable what CDC needs
- Ingest it with a Lakeflow Connect managed connector
- Insert, update and delete rows in Postgres and watch them arrive
- Write down what would differ for SQL Server and MySQL sources

**Done when:**
- An update in Postgres shows up in Databricks without you touching anything
- A delete in Postgres is captured as a delete, not ignored

**Think about:**
- What is the gateway and what is the ingestion pipeline, and why are they separate?
- What database-side settings does each of Postgres, MySQL and SQL Server need for CDC?

---

### UC-08 · Query the loyalty DB in place ☁️
**Exam:** S2 · Lakehouse Federation with UC permissions and connection-level credentials

**Story:** The loyalty-points system runs on MySQL. It's small, changes all the time, and the
owner refuses to have it copied. Analysts still want to join it with orders.

**Your task:**
- Create a connection and a foreign catalog for `loyalty_db`
- Give analysts read access to one table only; nobody but the platform team may use the connection
- Join a federated table with a gold table in one query

**Done when:**
- An analyst can query `loyalty_db.points` but not `loyalty_db.admin_users`
- The MySQL password appears nowhere in code or notebooks

**Think about:**
- Federation vs Lakeflow Connect: when is copying better than querying in place?
- What can the query push down to MySQL, and how do you check?

---

## Phase 2: Transformations and data quality

### UC-09 · Clickstream with a shape-shifting payload
**Exam:** S3 · Model and query semi-structured data with VARIANT (`parse_json`, `variant_get`)

**Story:** Each web and app release changes the click event layout. Nested fields like
`device.os` or `cart.items[0].sku` come and go. Analysts are tired of broken schemas.

**Your task:**
- Store the click payload as VARIANT in bronze/silver
- Pull out device OS, page type, and the first cart item SKU, with correct data types
- Handle events where the field is missing or has the wrong type

**Done when:**
- A query returns the OS breakdown of sessions for the last hour
- A new nested field added by the generator can be queried without any table change

**Think about:**
- VARIANT vs STRING vs STRUCT: storage, speed, flexibility
- What's the difference between colon-path access and `variant_get`, and between `variant_get` and `try_variant_get`?

---

### UC-10 · The quality gate
**Exam:** S3 · Expectations in Lakeflow Pipelines to quarantine, drop or fail on bad records

**Story:** Finance found orders with negative amounts and a null `customer_id` in the revenue
report. Risk says: "A payment with no currency must stop the pipeline, full stop."

**Your task:**
- In the orders silver step, define rules at three severity levels:
  - **Warn** (keep the row, count it): e.g. unknown country code
  - **Drop**: e.g. negative amount
  - **Fail the update**: e.g. payment without currency
- Send dropped rows to a **quarantine** table with the rule they broke, so they can be fixed and replayed

**Done when:**
- The pipeline UI shows pass/fail counts per rule
- The quarantine table holds the bad rows and the clean table has none
- A "fail" record really stops the update

**Think about:**
- Expectations don't write a quarantine table by themselves. What pattern gives you one?
- Where are expectation results recorded, apart from the UI? (UC-39 uses this)

---

### UC-11 · Customer history and product catalog with CDC
**Exam:** S1 · AUTO CDC APIs with SCD1 and SCD2 · S2 · Incremental CDC pipelines with Delta or Iceberg targets

**Story:**
- Marketing wants to know which tier a customer was in **at the time of each order** (full history)
- The product catalog only needs the **latest** price and name, and the warehouse partner reads it with an Iceberg engine

**Your task:**
- `dim_customer`: SCD Type 2 from the UC-07 CDC feed
- `dim_product`: SCD Type 1 from a products CDC feed, written so Iceberg clients can read it
- Out-of-order events must be handled correctly, and deletes must work
- Ignore changes to columns that don't matter for history (e.g. `last_login`)

**Done when:**
- A customer who moved from Silver to Gold tier has two rows with correct start/end markers
- Sending an older update after a newer one does not overwrite the newer value
- An Iceberg reader (e.g. PyIceberg, Spark with an Iceberg REST catalog) can read `dim_product`

**Think about:**
- What column decides the order of changes, and what if two changes have the same value?
- What happens to an SCD2 dimension when a delete arrives?
- What do you give up by making a table Iceberg-readable?

---

### UC-12 · Streaming table or materialized view?
**Exam:** S1 · Choose between a streaming table and a materialized view for a given latency, cost and refresh requirement

**Story:** The team argues about every table. You must write the decision down for each one.

**Your task:** For each object below, choose a streaming table or a materialized view, build it,
and write one paragraph explaining why:
1. `silver.orders_clean`: append-only, must be fresh within a minute
2. `gold.daily_revenue_by_region`: must include late refunds for **past** days
3. `gold.customer_lifetime_value`: recomputed hourly, read by BI
4. `silver.clicks_enriched`: clicks joined to the **current** product dimension
5. `gold.top_products_7d`: rolling 7-day ranking

**Done when:**
- You have a decision record with the latency, cost and correctness reason for each
- For at least one object, you built it the "wrong" way and showed the wrong result

**Think about:**
- What happens to a streaming table when an upstream row is updated or deleted?
- How does a materialized view refresh, and when is it incremental?

---

### UC-13 · Sessions, rankings and lifetime value
**Exam:** S3 · Window functions, joins and aggregations with Spark SQL and PySpark

**Story:** Marketing asks for three things:
1. Sessions: a session ends after 30 minutes without a click
2. The top 3 products per category per day by revenue, with ties handled fairly
3. Each customer's running lifetime value, order by order

**Your task:**
- Build all three, **once in SQL and once in PySpark**
- Join orders to customers (as of the order date, from UC-11) and products
- One join must involve a tiny table and a huge one. Make sure it doesn't shuffle the huge one

**Done when:**
- Session counts match between the SQL and PySpark versions
- The top-3 output has a clear tie rule
- The query plan for the small-large join shows the strategy you expected

**Think about:**
- `row_number` vs `rank` vs `dense_rank` for "top 3"
- Rows vs range window frames
- How do you join an order to the customer version that was valid **at order time**?

---

### UC-14 · AI tags for product reviews
**Exam:** S3 · AI functions such as `ai_query` for enrichment and classification in pipelines

**Story:** 50,000 reviews arrive per day. Support wants each tagged with sentiment
(positive/neutral/negative) and a topic (delivery, quality, price, size, other).

**Your task:**
- Add a pipeline step that enriches reviews with sentiment and topic using an AI function
- The output must be structured (two clean columns), not free text
- Process only new reviews; never re-score old ones
- Keep a small hand-labelled set of 50 reviews to measure accuracy

**Done when:**
- `silver.reviews_tagged` has the two columns with only allowed values
- You know the accuracy on your labelled set
- Re-running doesn't call the model again for old reviews

**Think about:**
- Task-specific AI functions vs `ai_query`: when is each better?
- How do you make the model return only the allowed labels?
- What does running this on every row cost, and how would you limit it?

---

## Phase 3: The fraud stream (plain Structured Streaming)

### UC-15 · Pick the engine
**Exam:** S1 · Choose between Spark Structured Streaming and Spark Declarative Pipelines given operational constraints

**Story:** Risk wants the fraud detector to (a) send alerts to an external webhook,
(b) keep custom state per card, and (c) be tuned separately from the rest of ETL.
The platform team prefers everything in Lakeflow pipelines.

**Your task:**
- Write a decision note: what goes in the declarative pipeline, what goes in a standalone
  Structured Streaming job, and why
- Then build the fraud detector the way you decided (UC-16)

**Done when:**
- Your note lists at least 4 constraints and how each engine handles them

**Think about:**
- Who manages checkpoints, retries and the cluster in each option?
- Which one makes arbitrary sinks or custom state easier?

---

### UC-16 · Real-time fraud detection 🧪
**Exam:** S1 · Stateful streaming: watermarks, output modes, `foreachBatch`, checkpoints for exactly-once recovery

**Story:** A fraud ring uses stolen cards: a payment comes in with no matching order, or
from a country far from the shipping address, or 5+ payments on one card in 10 minutes.
Payments can arrive up to 15 minutes late. Kafka sometimes sends duplicates.

**Your task:**
- Join the payments stream with the orders stream. A payment may arrive up to 20 minutes after its order
- Remove duplicate payments without keeping state forever
- Count payments per card in 10-minute windows
- Write alerts into `ops.fraud_alerts` with an upsert, so a replayed batch doesn't create duplicates
- **Kill the stream mid-run, restart it, and prove nothing was counted twice**

**Done when:**
- Late events within the limit are joined; much later events are not, and you can explain why
- The state store size stops growing over time
- Alert counts are the same with and without a crash in the middle

**Think about:**
- Append vs update vs complete output mode: which can you use with which sink and aggregation?
- Why does a stream-stream join need watermarks on **both** sides and a time condition?
- What makes `foreachBatch` writes idempotent?
- What happens if you change the query and reuse the old checkpoint?

---

### UC-17 · The function toolkit
**Exam:** S1 · UDFs with Pandas, Python and SQL, including Unity Catalog functions, for given constraints

**Story:** Several teams need the same small pieces of logic, under different constraints:

| Need | Constraint |
|------|-----------|
| `fraud_score(amount, velocity, distance)` using a scikit-learn model | Must be fast on millions of rows |
| `mask_email(email)` | Usable by SQL analysts in any warehouse, governed in UC |
| `haversine_km(lat1, lon1, lat2, lon2)` | Shared across teams, written in Python, governed in UC |
| `normalize_phone(p)` | Used only inside one notebook, quick to write |

**Your task:**
- Build each one in the type of function that fits its constraint best
- Benchmark `fraud_score` as a row-at-a-time Python UDF vs a vectorized one

**Done when:**
- All four work, and the UC ones show up in Catalog Explorer with grants
- You have a timing table for the benchmark

**Think about:**
- Why is a plain SQL function often faster than any Python UDF?
- Who can call a UC function, and what privileges does that need?

---

## Phase 4: Orchestration

### UC-18 · The nightly job, three ways
**Exam:** S1 · Create and automate ETL with Lakeflow Jobs via UI, API and CLI

**Story:** Ops wants a job: generate data → run the pipeline → refresh gold → run quality checks.
They also want to know it can be rebuilt from scratch without clicking.

**Your task:**
- Build the job in the UI first
- Recreate it with the CLI, then with the REST API or Python SDK
- Finally, move it into the bundle (UC-01) as the source of truth
- Add a schedule, job parameters (`run_date`, `region`) and email or webhook on failure

**Done when:**
- All four versions produce the same task graph
- Triggering with `run_date=2026-01-01` processes only that date

**Think about:**
- Job parameters vs task values vs widgets
- What happens if someone edits a bundle-managed job in the UI?

---

### UC-19 · Branching and looping
**Exam:** S1 · Lakeflow Jobs with control flow: If/Else and For Each

**Story:**
- If more than 2% of yesterday's orders were quarantined, the job must stop publishing gold and
  alert the data steward instead
- Gold must be refreshed for each of the 6 regions, in parallel, but at most 3 at a time

**Your task:**
- A quality-check task that outputs the quarantine rate
- An If/Else task that branches on it
- A For Each task over the region list

**Done when:**
- Pushing bad data through the generator sends the job down the "alert" branch
- The run view shows 6 region iterations, never more than 3 at once

**Think about:**
- How does one task pass a value to a later task?
- What happens to the For Each task if one region fails?

---

### UC-20 · Right compute for each task
**Exam:** S1 · Compute and configuration: serverless environments, dependency management, performance mode, high-memory tasks, auto-optimization (e.g. disallowing retries)

**Story:** The finance team complains about cost; Risk complains about latency.

**Your task:** Choose and configure compute for each task, and justify it:
1. Nightly batch gold refresh: cost matters, nobody waits on it
2. Fraud stream: always on, must not be restarted silently
3. A notebook that loads a 20 GB reference file into pandas
4. Ad-hoc SQL dashboards

**Done when:**
- Every task has a written compute choice
- Serverless tasks use a pinned environment with the `shopstream` wheel
- You can show where retries are turned off, and say why

**Think about:**
- Serverless standard vs performance-optimized mode: what do you trade?
- Why might automatic retries be dangerous for some tasks?

---

### UC-21 · Break it, then repair it 🧪
**Exam:** S8 · Analyze errors and fix failed runs with job repairs and parameter overrides

**Story:** At 3 a.m. the gold task failed because yesterday's `run_date` pointed to a folder
that didn't exist yet. The first 4 tasks took 40 minutes and succeeded.

**Your task:**
- Make a 5-task run fail at task 4 on purpose (bad parameter, missing table or bad data)
- Find the cause from the run output and logs
- Re-run **only** the failed and downstream tasks, with a corrected parameter

**Done when:**
- The repaired run shows successful tasks were not re-run
- The repair used a different parameter value than the original run

**Think about:**
- Repair vs a new run: what's kept, what's re-run?
- When is it not safe to repair, and better to start over?

---

## Phase 5: Testing

### UC-22 · Prove the code is right
**Exam:** S1 · Unit and integration tests with `assertDataFrameEqual`, `assertSchemaEqual`, `DataFrame.transform`, and testing frameworks

**Story:** A small change to the sessionization logic doubled the session count in prod.
Nobody noticed for a week.

**Your task:**
- Refactor transforms in `shopstream` so each takes and returns a DataFrame and can be chained
- Unit tests (pytest): sessionization, top-N, masking, fraud rules, with tiny hand-made DataFrames
- A schema test that fails if someone renames or retypes a silver column
- An integration test that runs the pipeline on a small fixture Volume and checks the gold output
- Run unit tests in CI (UC-03)

**Done when:**
- Changing the 30-minute session gap to 20 makes a test fail
- Renaming a column makes the schema test fail
- The integration test runs against `qat`, never `prod`

**Think about:**
- What should a unit test never need (a cluster? a real table?)
- How do you compare DataFrames when row order doesn't matter?

---

## Phase 6: Performance, cost and data modeling

### UC-23 · Stop babysitting tables
**Exam:** S5 · How UC managed tables, Predictive Optimization and Liquid Clustering reduce maintenance overhead

**Story:** A cron job runs OPTIMIZE and VACUUM on 200 tables every night. Half of them don't need it,
and nobody knows which ones do.

**Your task:**
- Move the silver and gold tables to UC managed tables with Predictive Optimization on
- Remove the manual maintenance job
- After a few days, show what Predictive Optimization did and what it cost

**Done when:**
- You can query the history of automatic maintenance operations
- You can explain in two sentences why an external table wouldn't get the same benefit

**Think about:**
- Where is Predictive Optimization enabled, and how is it inherited?
- Which system table shows what it did?

---

### UC-24 · Match the technique to the access pattern
**Exam:** S5 · Choose the Delta optimization technique (deletion vectors, Liquid Clustering, CLUSTER BY AUTO) for a table access pattern

**Story:** Three tables have three different problems:
1. `ops.fraud_alerts`: thousands of small MERGEs per hour, each touching a few rows
2. `silver.orders_clean`: always filtered by `order_date` and `region`
3. `gold.clicks_explore`: analysts filter on different columns every week

**Your task:**
- Pick and apply a technique for each table
- Measure before and after: files rewritten per MERGE for table 1, files scanned for tables 2 and 3

**Done when:**
- You have a before/after table of numbers for each case

**Think about:**
- What does a deletion vector do to the next read, and what cleans it up?
- When should you choose keys yourself and when let Databricks choose?

---

### UC-25 · The layout bake-off
**Exam:** S5 · Compare Liquid Clustering vs partitioning/ZORDER · S9 · Scalable Delta/Iceberg layouts: partitioning to data grain, clustering to access patterns, balanced file sizes through compaction

**Story:** `silver.clickstream` will reach billions of rows. The architect wants evidence, not opinions.

**Your task:**
- Generate a large clickstream table (at least tens of millions of rows)
- Create 4 copies: no layout, partitioned by date + ZORDER on `customer_id`, Liquid Clustering
  on chosen keys, and `CLUSTER BY AUTO`
- Also make one partitioned by `customer_id` on purpose, to see what bad partitioning looks like
- Run the same 5 queries on each and compare files and bytes read and time
- Write streaming micro-batches into one table for a while, then check file sizes and compact it

**Done when:**
- A results table: layout × query → files scanned, bytes read, time
- A file-size histogram before and after compaction
- A rule-of-thumb section in your notes: when does partitioning still make sense?

**Think about:**
- What is "data grain" and why should a partition column match it?
- Can you change clustering keys later? Can you change partition columns later?
- What does the small-file problem cost, and who fixes it?

---

### UC-26 · Query profile detective 🧪
**Exam:** S5 · Use the query profile to find bottlenecks: data skipping, join strategies, shuffle · S8 · Diagnose with query profiles

**Story:** The "revenue by customer segment" dashboard takes 4 minutes. It used to take 10 seconds.

**Your task:**
- Write 3 deliberately slow queries:
  1. A filter that can't skip files (function on the filter column, or wrong type)
  2. A join that shuffles both large sides instead of broadcasting the small one
  3. A skewed aggregation where one region has 90% of rows
- For each, find the problem in the query profile, fix it, and capture before/after

**Done when:**
- You have 3 screenshots with the operator that shows the problem highlighted
- Each fix is explained in one sentence linked to a metric in the profile

**Think about:**
- Which metrics in the profile show data skipping working or not?
- How does adaptive query execution change join strategy at runtime?

---

### UC-27 · Repeated reads
**Exam:** S5 · How caching (Delta/disk cache) improves performance for repeated reads

**Story:** Fifty analysts open the same dashboard every morning at 9:00.

**Your task:**
- Run the same query several times on cold and warm compute and record the times
- Find the metric in the query profile that shows cache use

**Done when:**
- You have a cold vs warm timing table, backed by the cache metric

**Think about:**
- Disk cache vs Spark `.cache()` vs the SQL warehouse result cache: what does each store, and where?
- When is the cache invalidated?

---

### UC-28 · Only process what changed
**Exam:** S5 · Change Data Feed to expose row-level changes for incremental downstream processing

**Story:** `gold.customer_360` is rebuilt from full silver every hour, but only 0.1% of customers change.

**Your task:**
- Turn on Change Data Feed on the silver customer and orders tables
- Rebuild `gold.customer_360` so it reads only changes since the last run and applies them
- Handle updates and deletes, not just inserts

**Done when:**
- An update to one customer in silver changes one row in gold, and the job reads only that change
- A delete in silver removes the row in gold

**Think about:**
- What do the `_change_type` values mean, especially the two update types?
- What happens if you VACUUM before the downstream reader catches up?
- CDF vs reading the table as a stream: what's the difference?

---

### UC-29 · One truth for revenue
**Exam:** S9 · Dimensional models with materialized views for pre-aggregation and UC metric views for governed metrics

**Story:** Three dashboards show three different "net revenue" numbers for last month.
All of them are slow.

**Your task:**
- Design a star schema: `fact_orders` (one row per order line), `dim_customer` (SCD2),
  `dim_product`, `dim_date`, `dim_region`
- Define the business rules for net revenue (gross − refunds − discounts, excluding test orders and fraud)
- Put that rule in **one** UC metric view, with measures and dimensions
- Pre-compute the heavy aggregations the dashboards need as materialized views
- Point a dashboard at the metric view

**Done when:**
- Two different dashboards show the same number because they read the same definition
- You can draw the star schema with grain stated for each table

**Think about:**
- What is the grain of `fact_orders`, and what goes wrong if you mix grains?
- Metric view vs plain view vs materialized view: what does each give you?

---

## Phase 7: Security, privacy and governance

### UC-30 · Least privilege
**Exam:** S6 · Least-privilege ACLs on UC securables and workspace resources · S7 · UC permission inheritance

**Story:** Today everyone is a workspace admin. Create these groups and give each only what it needs:

| Group | Needs |
|-------|-------|
| `data_engineers` | Build in dev; read qat |
| `analysts` | Read gold; nothing in bronze/silver |
| `fraud_team` | Read and write `ops.fraud_alerts`; read silver payments |
| `svc_shopstream_prod` (service principal) | Run prod jobs and own prod tables |

**Your task:**
- Grant at the highest level that is still correct; avoid table-by-table grants where inheritance works
- Also lock down workspace objects: who may view, run or edit the prod job, the pipeline and the SQL warehouse
- Test as each group: a new gold table created **after** the grants should be readable by analysts right away

**Done when:**
- A grants matrix (group × object × privilege)
- Analysts get "permission denied" on silver and can read a brand-new gold table

**Think about:**
- What does `USE CATALOG` / `USE SCHEMA` do on its own?
- Who can grant privileges on an object (owner? metastore admin?)
- What is the difference between UC privileges and workspace object permissions?

---

### UC-31 · Mask PII everywhere with one rule ☁️
**Exam:** S6 · ABAC policies with governed tags for row filters and column masks at scale

**Story:** There are 200 tables and more every week. Legal wants every email, phone and address
masked for non-privileged users, and each regional team to see only its own region's rows.

**Your task:**
- Create governed tags (e.g. `pii: email | phone | address`, `region_scoped: true`)
- Write ABAC policies: a column mask for any column tagged PII, a row filter for any region-scoped table
- Create a **new** table with a PII column, tag it, and confirm it is masked with no extra work

**Done when:**
- A UK analyst sees only UK rows and masked emails; the privacy officer sees everything
- A new tagged table is protected immediately

**Think about:**
- ABAC policy vs a mask set directly on one column: when is each right?
- Who may apply a governed tag, and why does that matter for security?

---

### UC-32 · The anonymized partner extract
**Exam:** S6 · Anonymization and pseudonymization: hashing, tokenization, suppression, generalization

**Story:** The ad agency and the logistics partner want customer-level data. Legal allows it
only if nobody can be re-identified, and ShopStream itself can still link results back.

**Your task:** Produce `gold.partner_customers` that uses all four methods:
- **Hashing:** customer ID they can join on, but can't reverse
- **Tokenization:** a token ShopStream can map back to the real ID through a protected table
- **Suppression:** drop or null fields they must not see; drop tiny groups
- **Generalization:** exact age → age band, full postcode → area, timestamp → week

**Done when:**
- Every column in the extract is labelled with the method used
- Only one group can read the token-to-ID mapping table
- No row belongs to a group smaller than your chosen k (e.g. 10)

**Think about:**
- Why can a plain unsalted hash of an email be reversed in practice?
- Hashing vs tokenization: which is reversible, and by whom?

---

### UC-33 · PII never leaks, batch or streaming
**Exam:** S6 · Compliant pipeline with PII detection and masking across batch and streaming using UC features

**Story:** A developer logged raw customer payloads into a debug table last month. The privacy
officer wants new PII to be found automatically, not by luck.

**Your task:**
- Scan bronze, silver and gold for columns that look like PII (both by name and by content,
  including inside free-text reviews and VARIANT payloads)
- Tag what you find, so the UC-31 ABAC policies apply automatically
- Show masking works on the streaming tables from Phase 1 **and** the batch gold tables

**Done when:**
- A report lists every PII column found, how it was found, and its tag
- A newly added streaming column holding phone numbers gets found and masked

**Think about:**
- What UC features can classify data for you, and what must you add yourself?
- Masking at read time vs removing PII at write time: when do you need each?

---

### UC-34 · The right to be forgotten 🧪
**Exam:** S6 · Data purging for retention and deletion policies (GDPR erasure) with Delta Lake and UC features

**Story:** Customer `C-10042` sent a GDPR erasure request. In 30 days their data must be gone
from **every** layer: bronze, silver, gold, SCD2 history, the partner extract and old file versions.
Also, raw clickstream must be kept for at most 13 months.

**Your task:**
- Keep an `ops.erasure_requests` table
- Build a job that removes the customer everywhere, including streaming tables, and passes
  the deletion down to tables built from them
- Make sure the data is gone from the **files**, not just hidden from queries
- Add a retention rule that removes old raw data on a schedule
- Produce an audit record that the request was completed

**Done when:**
- Time travel to an old version can no longer show `C-10042`
- Downstream streaming jobs don't break after the delete
- Clickstream older than 13 months is gone

**Think about:**
- Why can a DELETE still leave the data in storage? What else must run?
- What do deletion vectors change about a purge?
- Streaming tables reading a source that had deletes: what option or design handles that?

---

### UC-35 · Make data findable
**Exam:** S7 · UC tags and comments as metadata on securables for discoverability

**Story:** A new analyst spent two days finding "the right orders table".

**Your task:**
- Add a comment to every catalog, schema, table and key column
- Tag objects with `domain`, `owner_team`, `layer`, `certified`
- Use AI-generated comments as a first draft, then fix them by hand
- Make sure the tags and comments come from code (bundle or SQL in Git), not only from the UI

**Done when:**
- Searching "net revenue" in Catalog Explorer finds the metric view first
- A query on `information_schema` lists every gold table without a comment, and returns zero rows

**Think about:**
- Governed tag vs ordinary tag
- Where can you query tags and comments with SQL?

---

## Phase 8: Sharing and collaboration

### UC-36 · Share with partners ☁️
**Exam:** S2 · OpenSharing: Databricks-to-Databricks (D2D) and Databricks-to-Open (D2O)

**Story:**
- The logistics partner does **not** use Databricks. They read with pandas or Power BI
- ShopStream's sister company **does** use Databricks, in another account and region

**Your task:**
- Share `gold.partner_customers` (UC-32) and a daily shipment table with the logistics partner, open protocol
- Share gold sales, plus a notebook, with the sister company, Databricks-to-Databricks
- Share only part of a table (e.g. only their region's rows), and share change history to the sister company
- Read the D2O share from a local Python script

**Done when:**
- The local script reads the share
- The sister workspace sees the data in its own catalog and can query it with its own compute
- You can revoke access and show it stops working

**Think about:**
- How does the recipient authenticate in D2O vs D2D?
- Who pays for the compute when a recipient queries a share?

---

### UC-37 · Clean room with the ad agency ☁️
**Exam:** S2 · Clean Rooms for privacy-preserving collaboration

**Story:** The ad agency wants to measure how many of its campaign audience bought at ShopStream.
Neither side will show its customer list to the other.

**Your task:**
- Create a clean room, add the hashed customer table from your side
- Write an approved notebook that outputs only overlap counts per campaign, with small counts suppressed
- Run it as the partner (or a second account)

**Done when:**
- The output has counts only, no customer-level rows
- Neither side can read the other's raw table

**Think about:**
- Clean Room vs OpenSharing: when do you need which?
- What stops a collaborator from running a query that leaks raw rows?

---

## Phase 9: Monitoring, alerting and debugging

### UC-38 · Where did the money go?
**Exam:** S4 · System tables (billing, compute, access, lakeflow) for cost, auditing and monitoring

**Story:** The cloud bill went up 40% this month. The CFO wants names: which job, which warehouse, which team.

**Your task:** Write SQL against system tables to answer:
1. DBU cost per job and per pipeline last month, in dollars
2. Top 5 most expensive SQL warehouses, and when they were idle but running
3. Which jobs failed most often, and how long they ran before failing
4. Who read `dim_customer` (PII) last week
5. Which clusters still have no auto-termination

Tag jobs and compute with `team` and `cost_center` first, so you can group cost by team.

**Done when:**
- All 5 questions have a saved query and a result
- Cost per team works because of the tags

**Think about:**
- Which system table holds which answer, and how do they join?
- Why do you need the list-prices table to get dollars?

---

### UC-39 · Pipeline health from the event log
**Exam:** S4 · Pipeline event logs to monitor pipeline health and data quality

**Story:** The pipeline was "green" but silver rows dropped 30% overnight.

**Your task:** From the event log, build a small health view:
- Rows written per table per update
- Expectation pass/fail per rule per day (from UC-10)
- Update duration and backlog trends
- Recent errors and who changed the pipeline

**Done when:**
- A dashboard shows the 30% drop and the rule that caused it

**Think about:**
- How do you query the event log of a pipeline, and what's in its `details` column?
- Event log vs `system.lakeflow` tables: what's in each?

---

### UC-40 · The ops script
**Exam:** S4 · REST API / CLI / SDK to monitor jobs and pipelines · Lakeflow Jobs UI and Jobs API for job status and performance metrics

**Story:** The on-call engineer wants one command each morning that says "all green" or what's broken.

**Your task:**
- Write a Python SDK script that lists all ShopStream jobs and pipelines, last-run status, duration,
  and how that compares to the 7-day average
- Do one of the checks again with the CLI and once with plain REST calls
- In the Jobs UI, find the duration trend and the slowest task of the nightly job
- Set a duration threshold on the job so it warns when a run is slower than usual

**Done when:**
- The script prints a table and exits non-zero if anything failed
- You can say what the UI showed as the slowest task and why

**Think about:**
- How does the script authenticate in CI vs on your laptop?
- What information does the Jobs API give you that system tables don't, and the other way round?

---

### UC-41 · The alerting suite
**Exam:** S4 · Lakehouse alerts for business metrics, data quality and anomalies, usage and cost, warehouse/query health, audit and security events, AI agent quality and job branching

**Story:** Each team wants to be told **before** they notice themselves.

**Your task:** Build one alert for each signal:

| # | Signal | Example condition |
|---|--------|-------------------|
| 1 | Governed business metric | Net revenue (from the UC-29 metric view) drops > 30% vs the same day last week |
| 2 | Data quality / anomaly | Quarantine rate > 2%, or order volume outside the normal range |
| 3 | Usage and cost | Daily DBU spend > budget |
| 4 | SQL warehouse / query health | Queries running > 5 minutes or queueing |
| 5 | Audit and security | Someone was denied access to PII tables more than 5 times in an hour |
| 6 | AI quality | Share of reviews tagged "other" or failing to parse in UC-14 > 10% |
| 7 | Fraud | Fraud alerts per 10 minutes 3× above normal |
| 8 | Job branching | A job runs an alert and takes a different path depending on its result |

**Done when:**
- Each alert fires at least once in a test (force the condition with the generator)
- Each has an owner and a destination (email, Slack or webhook)
- Alert 8 makes the job branch on the alert result

**Think about:**
- How often should each alert run, and what does checking cost?
- How do you avoid alert fatigue (thresholds, notify only on change, mute)?

---

### UC-42 · The debugging drill 🧪
**Exam:** S8 · Find diagnostic information with Spark UI, cluster logs, system tables and query profiles

**Story:** Four incidents happen in one week. Create each one yourself, then find the cause
using **only** the diagnostic tools:

1. A job dies with out-of-memory (e.g. `collect()` on a large table to the driver)
2. A stage runs for ages because one task has 100× more data (skew)
3. A pipeline fails because a source path was renamed
4. A streaming query gets slower every hour (state keeps growing)

**Your task:** For each incident, write a short incident report:
- Symptom → where you looked (Spark UI tab, driver log, event log, system table, query profile)
  → the evidence → root cause → fix → how to stop it happening again

**Done when:**
- 4 incident reports, each with a screenshot or log snippet as evidence

**Think about:**
- Which of these tools are available on serverless compute and which only on classic clusters?
- Driver log vs executor log: what goes where?

---

## Capstone

### UC-43 · Go live
**Exam:** All sections

**Story:** It's launch day. Everything you built goes to prod, through the proper path.

**Your task:**
- Merge to `main` → CI → qat deploy → integration tests → approval → prod deploy
- Prod runs as the service principal, with Predictive Optimization, ABAC, alerts and system-table dashboards on
- Run a 1-hour "game day": the generator sends normal traffic, then late data, a schema change,
  bad records, a duplicate burst and one GDPR request
- Write a one-page summary: what broke, what alerted, how you fixed it

**Done when:**
- Every alert from UC-41 fired once and was handled
- You can explain each component's design choice in one or two sentences, as if in an interview

---

## Coverage matrix: every exam objective → use cases

| Sec | Objective (exam guide, Oct 9, 2026) | Use cases |
|-----|-------------------------------------|-----------|
| 1 | Python project structures for Declarative Automation Bundles | UC-01, UC-03 |
| 1 | Troubleshoot dependency/install failures (PyPI, wheels, source archives) | UC-02 |
| 1 | UDFs with Pandas, Python, SQL, incl. UC functions | UC-17 |
| 1 | Streaming pipelines with Lakeflow Pipelines and Auto Loader | UC-04, UC-10 |
| 1 | Lakeflow Jobs via UI, API, CLI | UC-18 |
| 1 | Streaming table vs materialized view | UC-12 |
| 1 | AUTO CDC with SCD1 / SCD2 (`stored_as_scd_type`) | UC-11 |
| 1 | Structured Streaming vs Declarative Pipelines | UC-15 |
| 1 | Jobs control flow: If/Else, For Each | UC-19 |
| 1 | Compute: serverless envs, performance mode, high-memory, disallow retries | UC-20, UC-02 |
| 1 | Unit and integration tests (`assertDataFrameEqual`, `assertSchemaEqual`, `transform`) | UC-22 |
| 1 | Stateful streaming: watermarks, output modes, `foreachBatch`, checkpoints | UC-16 |
| 2 | Ingest Delta, Parquet, JSON, Iceberg, CSV, Binary from buses and cloud storage | UC-04, UC-05, UC-06 |
| 2 | Incremental CDC with Delta or Iceberg targets | UC-11 |
| 2 | Lakeflow Connect CDC from SQL Server, MySQL, PostgreSQL | UC-07 |
| 2 | OpenSharing (D2D, D2O) and Clean Rooms | UC-36, UC-37 |
| 2 | Lakehouse Federation with UC permissions and connection credentials | UC-08 |
| 3 | Window functions, joins, aggregations in SQL and PySpark | UC-13 |
| 3 | VARIANT with `parse_json`, `variant_get` | UC-09 |
| 3 | AI functions (`ai_query`) for enrichment and classification | UC-14 |
| 3 | Expectations: quarantine, drop, fail | UC-10 |
| 4 | System tables: billing, compute, access, lakeflow | UC-38 |
| 4 | REST API / CLI / SDK monitoring | UC-40 |
| 4 | Pipeline event logs | UC-39 |
| 4 | Lakehouse alerts (business metrics, DQ, cost, warehouse, audit, AI quality, job branching) | UC-41 |
| 4 | Jobs UI and Jobs API for status and performance | UC-40 |
| 5 | UC managed tables, Predictive Optimization, Liquid Clustering | UC-23 |
| 5 | Deletion vectors vs Liquid Clustering vs CLUSTER BY AUTO | UC-24 |
| 5 | Delta cache for repeated reads | UC-27 |
| 5 | Change Data Feed for incremental processing | UC-28 |
| 5 | Query profile: data skipping, join strategy, shuffle | UC-26 |
| 5 | Liquid Clustering vs partitioning/ZORDER | UC-25 |
| 6 | Least-privilege ACLs on UC and workspace objects | UC-30 |
| 6 | ABAC with governed tags: row filters, column masks | UC-31 |
| 6 | Hashing, tokenization, suppression, generalization | UC-32 |
| 6 | PII detection and masking across batch and streaming | UC-33 |
| 6 | Purging for retention and GDPR erasure | UC-34 |
| 7 | Tags and comments for discoverability | UC-35 |
| 7 | Permission inheritance model | UC-30 |
| 8 | Diagnose with Spark UI, cluster logs, system tables, query profile | UC-42, UC-26, UC-02 |
| 8 | Job repair and parameter overrides | UC-21 |
| 8 | Deploy with Declarative Automation Bundles | UC-01, UC-03, UC-43 |
| 8 | Git-based CI/CD with Git folders | UC-03 |
| 9 | Delta/Iceberg layouts: partition to grain, cluster to access, compaction | UC-25, UC-11 |
| 9 | Dimensional models with materialized views and metric views | UC-29, UC-12 |
