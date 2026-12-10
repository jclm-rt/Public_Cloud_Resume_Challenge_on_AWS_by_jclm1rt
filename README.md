# Cloud Resume Challenge on AWS — jclm1rt

[![OpenCode](https://img.shields.io/badge/OpenCode-AI_audit-6E40C9?logo=opencode&logoColor=white)](docs/AI-WORKFLOW.md)
[![AWS MCP](https://img.shields.io/badge/MCP-AWS-232F3E?logo=modelcontextprotocol&logoColor=white)](docs/AI-WORKFLOW.md)
[![AWS SAM](https://img.shields.io/badge/AWS-SAM-FF9900)](#architecture)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](#architecture)
[![DynamoDB](https://img.shields.io/badge/DynamoDB-counter-4053D6)](#architecture)
[![pytest](https://img.shields.io/badge/pytest-6_passed-0A9EDC?logo=pytest&logoColor=white)](tests/unit)
[![license](https://img.shields.io/badge/license-MIT-yellow)](LICENSE)

A serverless resume site with a visit counter, built with AWS SAM, and — the
part that makes it different — **audited and hardened with an AI agent connected
to AWS through an MCP server**, using a read-only identity and human-applied
changes.

**Live demo:** <https://resume.juliocesarlapaca.com>

> This repository is a **reference implementation, not a deployment**. It has no
> CI, no credentials and no connection to AWS. The template is complete and
> deployable in your own account after replacing the parameters; the workflow is
> kept outside `.github/workflows/` on purpose.

![Cloud Resume Challenge architecture on AWS](docs/images/architecture.jpg)

<sub>High-level architecture of the live deployment. The write path additionally
requires the `x-api-key` header and is capped by the usage plan quota — see
[Security posture](#security-posture).</sub>

## Why this one is worth 5 minutes

Anyone can deploy the Cloud Resume Challenge. What is less common is being able
to explain **how the account was audited and fixed**:

- **14 findings** across IAM, CloudTrail, S3, GuardDuty, security groups,
  runtimes and CI — with severity, impact and a reproducible check for each.
- **The audit ran through an AI agent with read-only credentials.** Every write
  was applied by a human or by a scoped deploy role. The agent could inspect
  everything and change nothing.
- **The fixes were verified from the outside**, not from "the command
  succeeded": 403 on the public S3 endpoint while CloudFront stayed 200, an
  anonymous `POST` rejected while `GET` stayed public, a temporary function
  created and destroyed to prove the scoped IAM policy actually worked.
- **The deploy role cannot escalate.** It manages only `CloudResumeChallenge-*`
  roles and attaches only two AWS-managed Lambda policies, with an explicit deny
  on everything else. "Merge to main" is no longer "become account admin".

Read the detail: [Security review](docs/SECURITY.md) ·
[How the AI audit worked](docs/AI-WORKFLOW.md) ·
[Architecture](docs/ARCHITECTURE.md).

## What it demonstrates

| Area | Evidence in this repo |
|---|---|
| Infrastructure as code | One SAM template: S3, CloudFront, Route 53, ACM, API Gateway, DynamoDB, Lambda, SNS, Secrets Manager, usage plan |
| Serverless data modelling | Single-item counter, atomic `UpdateItem`, point-in-time recovery, DynamoDB Streams fan-out |
| API design | Separate read/write paths, POST for mutations, CORS preflight, API key + usage plan quota, stage throttling, access logs |
| Security engineering | Least-privilege deploy role, OIDC instead of static keys, private bucket + OAI, findings-first audit with impact and verification |
| Testing | `pytest` + `moto` against the real handlers, no AWS calls, wired as a deploy gate in the reference pipeline |
| AI-assisted operations | Documented permission model for auditing an account with an agent ([docs/AI-WORKFLOW.md](docs/AI-WORKFLOW.md)) |
| Cost awareness | Usage plan quota, log retention, on-demand billing; total under $2/month |

## Architecture

```mermaid
flowchart LR
    visitor([Visitor]) --> cf[CloudFront]
    cf -->|OAI| s3[(private S3)]
    s3 --> page[index.html]

    page -->|POST /put + x-api-key| api[API Gateway]
    page -->|GET /get| api
    api --> put[PutFunction]
    api --> get[GetFunction]
    put --> ddb[(DynamoDB counter)]
    get --> ddb
    ddb -->|Stream| slack[SlackFunction]
    ddb -->|Stream| snsFn[DDBEventProcesor]
    slack --> slackApi([Slack])
    snsFn --> topic[[SNS]]
```

| Component | Role |
|---|---|
| S3 + CloudFront + OAI | Serves the static site from a private bucket |
| API Gateway (`Prod`) | `/get` public, `/put` keyed, throttled, access-logged |
| `GetFunction` / `PutFunction` | Read the counter / atomic increment |
| DynamoDB | One item, `ID="visitas"`; PITR enabled; stream on |
| `SlackFunction` / `DDBEventProcesorFunction` | Notify Slack and SNS outside the request path |

A visit: load the page → `POST /put` with the key → atomic increment → `GET /get`
→ render the number → the stream notifies Slack and SNS asynchronously.

## Security posture

| Control | State |
|---|---|
| CloudTrail | Logging, multi-region, log integrity validation |
| Pipeline credentials | OIDC, short-lived, one repository + branch |
| Deploy role scope | `role/CloudResumeChallenge-*` + two managed policies, explicit deny otherwise |
| S3 | Block Public Access at account level; site bucket private behind CloudFront |
| Write endpoint | `POST` + API key + 100 requests/day quota + stage throttling |
| Detection | GuardDuty with base plans |
| Residual risks | No WAF, no bot challenge, one shared public key — documented, with the reasoning, in [docs/SECURITY.md](docs/SECURITY.md) |

The audit is honest about what was **not** fixed: Security Hub was declined
because it requires AWS Config and the cost is not justified for this account,
and the API key is not authentication. A public key cannot be.

## The counter, precisely

- `PutFunction` performs a single atomic update:
  `SET cantidad = if_not_exists(cantidad, :zero) + :one`. No lost updates, no
  `KeyError` on a fresh table.
- `GetFunction` returns `count: 0` when the item does not exist.
- `POST /put` requires `x-api-key`. The key ships inside the HTML, so it only
  filters clients that do not run the page's JavaScript. The **usage plan quota
  is the real ceiling** (100/day, 2 rps, burst 5).
- If the quota runs out, the counter freezes until midnight UTC; the site and
  `GET /get` keep working. Someone determined can cause that on purpose. The fix
  would be a bot challenge, not a better key.

## Tests

The only executable part of this repository. `moto` emulates DynamoDB in memory:
no credentials, no network, no AWS account.

```bash
pip install -r tests/requirements.txt
python -m pytest tests/unit -v
```

```
tests/unit/test_get.py ...  3 passed
tests/unit/test_put.py ...  3 passed
6 passed
```

They cover the behaviour that actually broke in the 2022 version: atomic
increment, item creation, `count: 0` fallback, CORS headers, and the absence of
the hardcoded `authorizationToken`.

## Deploying your own copy

Not the point of this repo, but the template is complete. Replace every
placeholder first (`HostedZoneId` is mandatory), then:

```bash
sam build --use-container
sam deploy --guided      # or --resolve-s3 with your own parameters
aws s3 sync ./resume-site s3://<YOUR_SITE_BUCKET> --delete
```

Prerequisites: a Route 53 hosted zone for your domain, an ACM certificate
issued in `us-east-1`, a Secrets Manager secret with the Slack webhook, and a
CloudFront logs bucket. `docs/RUNBOOK.md` has the operational details.

The reference pipeline in [`WorkflowForGithubActions/`](WorkflowForGithubActions/)
shows the OIDC setup. It is deliberately not under `.github/workflows/`, so
GitHub never runs it.

## Repository layout

```
.
├── template.yaml                     # every AWS resource
├── Makefile                          # build / lint / test / deploy helpers
├── get-function-pro/app.py           # GET /get
├── put-function-pro/app.py           # POST /put (atomic)
├── slack-function-pro/app.py         # stream -> Slack
├── DDBEventProcesor-Function-pro/    # stream -> SNS
├── resume-site/                      # static site; counter points to a placeholder
├── tests/                            # pytest + moto
├── WorkflowForGithubActions/         # reference CI/CD (inactive by design)
└── docs/
    ├── ARCHITECTURE.md
    ├── SECURITY.md
    ├── AI-WORKFLOW.md
    └── RUNBOOK.md
```

## Trade-offs and what I would do next

| Decision | Why | Next step |
|---|---|---|
| No WAF | Cost and IAM surface for a personal site | Add a Web ACL if traffic justifies it |
| No captcha | The quota caps abuse cheaply | Turnstile before `POST /put` if the counter is inflated |
| One shared API key | Per-user keys make no sense for an anonymous counter | — |
| 100 requests/day | Protects Slack/SNS noise and cost | Raise it; it is a one-line change |
| Security Hub declined | Requires AWS Config; GuardDuty covers detection | Revisit if the account grows |
| Long-lived admin profile | Interactive account administration | Move to IAM Identity Center |

## License

MIT — see [LICENSE](LICENSE). The code is meant to be copied and adapted.
Replace the parameters, use your own domain, and do not ship a public API key
without a quota.
