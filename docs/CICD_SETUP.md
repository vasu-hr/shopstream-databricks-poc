# CI/CD setup (once)

Flow: **PR → checks · merge to `main` → DEV · tag `v1.2.0` → QAT · approval → PROD**

## 1. Databricks: two service principals

| Service principal | Used by | Access to your `ShopStream` folder |
|---|---|---|
| `shopstream-ci` | Pull request checks | None |
| `shopstream-deploy` | DEV, QAT and PROD deployments | Can Manage |

They are separate so that code in an unreviewed pull request can never log in as the one that deploys.

In the account console, open each service principal and add GitHub Actions federation
policies (**Credentials & secrets**). Leave the audience at its default. The subjects must match exactly:

| Service principal | Subject |
|---|---|
| `shopstream-ci` | `repo:vasu-hr@58939733/shopstream-databricks-poc@1519106946:environment:ci` |
| `shopstream-deploy` | `repo:vasu-hr@58939733/shopstream-databricks-poc@1519106946:environment:dev` |
| `shopstream-deploy` | `repo:vasu-hr@58939733/shopstream-databricks-poc@1519106946:environment:qat` |
| `shopstream-deploy` | `repo:vasu-hr@58939733/shopstream-databricks-poc@1519106946:environment:prod` |

## 2. GitHub: environments (Settings > Environments)

| Environment | Deployment branches and tags | Required reviewers |
|---|---|---|
| `ci` | No restriction | No |
| `dev` | Branch `main` | No |
| `qat` | Tag `v*` | No |
| `prod` | Tag `v*` | **Yes** |

If you are the only reviewer, leave "Prevent self-review" off.

Add the secret `DATABRICKS_CLIENT_ID` to each environment: the application ID of
`shopstream-ci` for `ci`, and of `shopstream-deploy` for the other three.

## 3. GitHub: repository secrets (Settings > Secrets and variables > Actions)

| Secret | Value |
|---|---|
| `DATABRICKS_HOST` | Workspace URL |
| `SHOPSTREAM_ROOT` | `/Workspace/Users/<your email>/ShopStream` |

Neither is a password. They are secrets because this repo is public, and so are its logs.

## 4. GitHub: rules (Settings > Rules > Rulesets)

- **Branch `main`:** require a pull request, and require the checks `unit-tests` and `validate`
  (they can be picked after CI has run once)
- **Tags `v*`:** restrict creations, updates and deletions to the people who release
