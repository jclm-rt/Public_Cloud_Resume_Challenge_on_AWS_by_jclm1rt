# Architecture

A static resume site with a serverless visit counter. Small on purpose: the
interesting parts are the constraints (private bucket, atomic counter, keyed
write path, two stream consumers), not the size.

```mermaid
flowchart LR
    visitor([Visitor]) -->|HTTPS| cf[CloudFront]
    cf -->|OAI, private| s3[(S3 site bucket)]
    s3 --> html[index.html<br/>counter script]

    html -->|POST /put<br/>x-api-key| api[API Gateway<br/>stage Prod]
    html -->|GET /get| api

    api --> put[PutFunction]
    api --> get[GetFunction]
    put -->|UpdateItem<br/>atomic| ddb[(DynamoDB<br/>ID=visitas)]
    get -->|GetItem| ddb

    ddb -->|Stream| slack[SlackFunction]
    ddb -->|Stream| snsFn[DDBEventProcesor]
    slack -->|webhook| slackApi([Slack])
    snsFn --> topic[[SNS topic]]

    acm[ACM certificate] --- cf
    r53[Route 53] --- cf
    r53 --- api
```

## Components

| Component | AWS resource | Responsibility |
|---|---|---|
| Edge | CloudFront + ACM + Route 53 | TLS, caching, one hostname for the site |
| Site storage | S3 bucket, private, CloudFront OAI | Holds the static HTML/CSS/JS |
| API | API Gateway REST API, stage `Prod` | Routes `/get` and `/put`, throttling, access logs, API key on `/put` |
| Read path | `GetFunction` (Python 3.13) | Returns the counter; `0` when the item does not exist |
| Write path | `PutFunction` (Python 3.13) | Atomic increment of the counter |
| State | DynamoDB, on-demand, PITR on | One item, `ID="visitas"`, attribute `cantidad` |
| Fan-out | DynamoDB Streams | One stream, two independent consumers |
| Notifications | `SlackFunction` | Reads the webhook from Secrets Manager and posts a message |
| Notifications | `DDBEventProcesorFunction` | Publishes to an SNS topic (email/SMS subscriptions) |

## Data model

```
Table: cloud-resume-visits        (name is a template parameter)
  PK: ID (string)
  Item: { "ID": "visitas", "cantidad": <number> }
  Stream: NEW_AND_OLD_IMAGES
  Billing: PAY_PER_REQUEST
  PITR: enabled
```

One item, one attribute. There is no user data, no PII, no per-visitor record.
The counter is a single number, which is also why PITR is cheap and why the
write path can be a single `UpdateItem`.

## Request flows

### A visit

1. The browser loads `index.html` from CloudFront. The bucket is private; only
   the distribution's Origin Access Identity can read it.
2. The page sends `POST /put` with the `x-api-key` header. Because the header
   makes it a non-simple request, the browser first sends an `OPTIONS`
   preflight, answered by the CORS configuration.
3. API Gateway checks the key and the usage plan quota, throttles if needed,
   and invokes `PutFunction`.
4. `PutFunction` runs one `UpdateItem`:
   `SET cantidad = if_not_exists(cantidad, :0) + :1`. No read, no lost updates,
   no `KeyError` on a fresh table.
5. The page sends `GET /get`, which invokes `GetFunction` and reads the item.
6. The DynamoDB stream delivers the change to both consumers, which notify
   Slack and SNS. Those failures are isolated: a broken webhook does not stop
   the counter.

### Deploy (reference only)

`sam build --use-container` → `sam deploy` → `aws s3 sync`. The pipeline
authenticates with OIDC and a scoped role. Details in the private runbook; the
workflow excerpt in `WorkflowForGithubActions/` shows the shape.

## Failure modes

| Failure | Effect | Why it is acceptable |
|---|---|---|
| Quota exhausted (100/day) | `POST /put` returns 403 until midnight UTC | Counter freezes for the day; the site and `GET /get` keep working |
| Slack webhook invalid | `SlackFunction` logs and returns 200 | The stream batch is not retried, so no duplicate messages |
| SNS publish fails | `DDBEventProcesorFunction` logs the error | The counter already incremented; notification is best effort |
| Counter item missing | `GetFunction` returns `count: 0` | A fresh deployment renders instead of erroring |
| Concurrent writes | All increments apply | `UpdateItem` is atomic at the item level |
| API key leaked | Anyone can call `/put` up to the quota | Known limitation; the quota is the control |
| Stream consumer lag | Notifications arrive late | Counter is already correct; notifications are not part of the read path |

## Cost profile

For a low-traffic personal site (all prices are order-of-magnitude, not a bill):

| Service | Driver | Expected |
|---|---|---|
| Route 53 | Hosted zone | ~$0.50/month |
| CloudFront + ACM + S3 | A few thousand requests/month | cents |
| API Gateway | 100 requests/day ceiling | cents |
| Lambda | 4 functions, 3s timeout, occasional invocations | free tier |
| DynamoDB | On-demand, single item, PITR | cents |
| CloudWatch Logs | 90-day retention | cents |
| Secrets Manager | One secret | ~$0.40/month |
| SNS | Email notifications | cents |
| GuardDuty (account level) | No EC2/RDS/EKS | < $1/month |

Total: **under $2/month**. The design choices that keep it there are the usage
plan quota, log retention and on-demand billing.

## Design decisions worth defending

- **Private bucket + OAI instead of a public S3 website.** Public buckets are
  the classic S3 incident. The extra CloudFront hop costs nothing at this size.
- **Atomic counter instead of read-modify-write.** Correctness under
  concurrency, and one fewer failure mode on a fresh table.
- **POST for writes.** A GET that mutates state gets incremented by crawlers,
  prefetchers and link checkers.
- **API key + quota instead of a captcha.** The key is public; the quota is the
  ceiling. A captcha is the next step if the counter is abused, and it is
  documented as such rather than half-implemented.
- **Two stream consumers instead of one.** Slack and SNS fail independently,
  and neither is in the critical path of the counter.
- **Parameters with placeholder defaults.** A template that only works in the
  author's account is not reusable, and hardcoded account IDs are a leak.
