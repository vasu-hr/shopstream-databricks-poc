# CI/CD setup, click by click

You do this once. Work from top to bottom.

**What you are building:** GitHub needs permission to deploy to your Databricks workspace.
You create two robot users in Databricks (service principals), give each one a password
(a client secret), then store those passwords in GitHub.

**You need:** admin rights on the GitHub repo and in the Databricks workspace.

> Databricks recommends a login without stored passwords (workload identity federation, OIDC).
> It needs the account console, which Free Edition doesn't have. Use it in a real project.

| Part | Where | What you do |
|---|---|---|
| A | Databricks workspace | Create two service principals |
| B | Databricks workspace | Share your folder with one of them |
| C | Databricks workspace | Create a secret for each service principal |
| D | GitHub | Create four environments |
| E | GitHub | Add two repository secrets |
| F | GitHub | Open the first pull request and check that it works |
| G | GitHub | Protect `main` and the version tags |
| H | Your laptop | Make the first release |

---

## Part A: Create two service principals

1. Open your Databricks workspace.
2. Click your username at the top right, then **Settings**.
3. Click **Identity and access**.
4. Next to **Service principals**, click **Manage**.
5. Click **Add service principal**, then **Add new**.
6. Name it `shopstream-ci` and save.
7. Repeat steps 5 and 6 with the name `shopstream-deploy`.
8. Open each one and copy its **Application ID** (it looks like `a1b2c3d4-...`) into a note:

```
shopstream-ci      application ID: ____________________
shopstream-deploy  application ID: ____________________
```

**Why two?** `shopstream-ci` only checks pull requests. `shopstream-deploy` does the deploying.
Code nobody has reviewed yet can then never deploy.

## Part B: Share your folder

1. In the workspace, go to your user folder and find `ShopStream`.
2. Open its menu (three dots) and choose **Share**.
3. Add `shopstream-deploy` with **Can Manage**, and save.

Don't add `shopstream-ci`. It doesn't need this folder.

## Part C: Create a secret for each service principal

Do Part D in the same sitting: each secret is shown **only once**.

1. In the workspace, click your username, then **Settings** > **Identity and access**.
2. Next to **Service principals**, click **Manage**, then click `shopstream-ci`.
3. Click the **Secrets** tab, then **Generate secret**.
4. Set the lifetime to 90 days. Under **Scope**, open **Other APIs**, click **Add scope** and pick
   `all-apis`. Remove the `sql` scope if it is listed: it only allows read-only queries.
5. Click **Generate**, and copy the secret and the client ID.
   The client ID is the same as the application ID from Part A.
6. Do the same for `shopstream-deploy`.

Never put a secret in a file in this repo, a chat or a screenshot. If one leaks, delete it on
the same tab and generate a new one.

**When a secret expires,** deployments fail while logging in. Generate a new one and update it in GitHub.

## Part D: Create four GitHub environments

1. Open the repo on GitHub and click **Settings**, then **Environments**.
2. Click **New environment**, type the name, then click **Configure environment**.
3. Set it up using its row in this table:

| Name | Required reviewers | Deployment branches and tags | Use the ID and secret of |
|---|---|---|---|
| `ci` | Off | No restriction | `shopstream-ci` |
| `dev` | Off | Selected: **Branch** `main` | `shopstream-deploy` |
| `qat` | Off | Selected: **Tag** `v*` | `shopstream-deploy` |
| `prod` | **On: add yourself** | Selected: **Tag** `v*` | `shopstream-deploy` |

How to set each column:
- **Required reviewers:** tick the box, add your GitHub username, click **Save protection rules**.
  Leave **Prevent self-review** off while you work alone.
- **Deployment branches and tags:** choose **Selected branches and tags**, click
  **Add deployment branch or tag rule**, pick Branch or Tag as the ref type, type the pattern,
  then click **Add rule**.
- **Secrets:** under **Environment secrets**, click **Add environment secret** and add two:
  - `DATABRICKS_CLIENT_ID`: the client ID
  - `DATABRICKS_CLIENT_SECRET`: the secret from Part C

`dev`, `qat` and `prod` all get the same two values, from `shopstream-deploy`.

**Check:** four environments, each with two secrets. `prod` has you as a reviewer.

## Part E: Add two repository secrets

1. In the repo **Settings**, click **Secrets and variables**, then **Actions**.
2. On the **Secrets** tab, click **New repository secret** and add these two:

| Name | Value |
|---|---|
| `DATABRICKS_HOST` | Your workspace URL: `https://` up to and including `.com`, nothing after it |
| `SHOPSTREAM_ROOT` | `/Workspace/Users/<your Databricks email>/ShopStream` |

These aren't passwords. They are secrets because this repo is public, and so are its logs.

## Part F: First pull request

1. On GitHub, open a pull request from `feature/vasu` into `main`.
2. Wait for the two checks, `unit-tests` and `validate`.
3. When both are green, merge it.
4. Open the **Actions** tab and watch **Deploy DEV**.

**Check:** in Databricks, `ShopStream/DEV` contains files, and the job `shopstream_show_target` has run.

| If you see | Look at |
|---|---|
| `validate` fails while logging in | Part D: the two secrets in `ci` |
| `Deploy DEV` fails while logging in | Part D: the two secrets in `dev` |
| Permission denied on a folder | Part B, and `SHOPSTREAM_ROOT` in Part E |

## Part G: Protect `main` and the version tags

Do this after Part F, because the checks must have run once.

**Branch rule**
1. Repo **Settings** > **Rules** > **Rulesets** > **New ruleset** > **New branch ruleset**.
2. Name it `protect-main` and set the enforcement status to **Active**.
3. Under **Target branches**, add `main`.
4. Tick **Require a pull request before merging**. Keep required approvals at 0 while you work
   alone, because you can't approve your own pull request. Use 1 or more in a team.
5. Tick **Require status checks to pass** and add `unit-tests` and `validate`.
6. Click **Create**.

**Tag rule**
1. **New ruleset** > **New tag ruleset**.
2. Name it `protect-releases` and set the enforcement status to **Active**.
3. In the **Bypass list**, add **Repository admin**, so that you can still create releases.
4. Under **Target tags**, add the pattern `v*`.
5. Tick **Restrict creations**, **Restrict updates** and **Restrict deletions**.
6. Click **Create**.

## Part H: First release

Wait until **Deploy DEV** is green, then run:

```
git switch main
git pull
git tag -a v0.1.0 -m "First release"
git push origin v0.1.0
```

1. In the **Actions** tab, open the **Release** run. It deploys to QAT.
2. It then stops at `prod`. Click **Review deployments**, tick `prod`, then **Approve and deploy**.

**Check:** `ShopStream/QAT` and `ShopStream/PROD` both contain files.

**To roll back:** **Actions** > **Release** > **Run workflow**, pick the older tag and run it.
