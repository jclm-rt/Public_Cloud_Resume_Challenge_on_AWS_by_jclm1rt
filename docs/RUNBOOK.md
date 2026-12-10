# Runbook

Operational procedures for a deployed copy of this template. Every identifier
is a placeholder: substitute your own. Nothing here is executed by this
repository.

## Before you start

- Admin work goes through a vaulted profile (`aws-vault exec <ADMIN_PROFILE>`),
  never through static keys in a shell history.
- Read-only checks can use any profile with `ReadOnlyAccess`.
- After any change, verify from the outside: HTTP status codes and the counter
  value. A successful CloudFormation update is not proof.

## Rotate the API key

The key is embedded in `resume-site/index.html`, so both sides must change in
the same deploy.

1. Generate a new value (32 hex characters is plenty):
   ```bash
   openssl rand -hex 16
   ```
2. Update the `ApiKeyValue` parameter (a `samconfig.toml` entry, a parameter
   override, or the template default in your fork).
3. Update the constant in `resume-site/index.html`.
4. Commit both files in one commit and deploy.
5. Verify:
   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' -X POST https://<API_HOST>/put
   # 403
   curl -s -o /dev/null -w '%{http_code}\n' -X POST https://<API_HOST>/put \
     -H "x-api-key: <NEW_KEY>"
   # 200
   ```
6. Confirm the site's own request still works (open it in a browser and watch
   the counter).

If you change the key without updating the HTML, the counter freezes but the
site stays up. That is the expected failure mode.

## Change the usage plan quota

```bash
aws apigateway update-usage-plan \
  --usage-plan-id <USAGE_PLAN_ID> \
  --patch-operations op=replace,path=/quota/limit,value=1000
```

Notes:

- The quota is per key and per period; the default period here is `DAY`.
- Raising it raises the maximum Slack/SNS noise and cost for the same abuse.
- Lowering it below normal traffic will freeze the counter.

## Rotate the Slack webhook

1. Create a new webhook in the Slack app settings.
2. Store it in Secrets Manager as JSON with a `SLACK_WEBHOOK_URL` key:
   ```bash
   aws secretsmanager put-secret-value \
     --secret-id <SLACK_SECRET_NAME> \
     --secret-string '{"SLACK_WEBHOOK_URL":"https://hooks.slack.com/services/..."}'
   ```
3. Revoke the old webhook in Slack.
4. Verify by incrementing the counter once and checking the channel.

The Lambda reads the secret on every invocation, so no redeploy is needed.

## Roll back a bad deploy

```bash
git revert <SHA>
git push origin main
```

The pipeline redeploys the previous state. For account-level changes that are
not in the template (Block Public Access, IAM allowlist), reverting the commit
does nothing; reverse them manually.

For a stack-level emergency:

```bash
aws cloudformation cancel-update-stack --stack-name <STACK_NAME>
# or, last resort:
aws cloudformation rollback-stack --stack-name <STACK_NAME>
```

## Common failures

| Symptom | Likely cause | Check |
|---|---|---|
| Counter stays at 0 | `POST /put` failing | Browser devtools, then `curl` without and with the key |
| `POST /put` returns 403 with a key | Key in HTML differs from deployed key | `aws apigateway get-api-key --api-key <ID> --include-value` |
| `POST /put` returns 403 on a fresh setup | Key not linked to the usage plan | `aws apigateway get-usage-plan-keys --usage-plan-id <ID>` |
| Counter freezes midday | Quota exhausted | `aws apigateway get-usage --usage-plan-id <ID> --start-date <today> --end-date <today>` |
| No Slack messages | Secret name/ARN mismatch or revoked webhook | Lambda logs; never print the URL itself |
| Deploy fails creating a role | IAM allowlist does not include a new managed policy | Add it explicitly to the deploy role, then redeploy |
| Deploy fails on `DependsOn` | Logical ID of the generated stage changed | Check the stack's resources for the stage logical ID |
| Site 403 from S3 directly | Expected: the bucket is private | The CloudFront URL is the one that matters |
| Preflight `OPTIONS` fails | CORS headers do not list `x-api-key` | API Gateway CORS config and the `Access-Control-Allow-Headers` response |

## Verify a deployment

```bash
# Public read path
curl -s https://<API_HOST>/get

# Write path without a key (must fail)
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://<API_HOST>/put

# Write path with a key
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://<API_HOST>/put \
  -H "x-api-key: <API_KEY>"

# Preflight
curl -s -o /dev/null -w '%{http_code}\n' -X OPTIONS https://<API_HOST>/put \
  -H 'Origin: https://<SITE_HOST>' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: x-api-key'

# Counter moved
curl -s https://<API_HOST>/get
```

## Rotate the deploy role credentials

There are none to rotate. The pipeline uses OIDC and receives temporary
credentials. If the role itself is compromised:

1. Edit its trust policy to remove the repository/branch condition.
2. Delete its inline policies if you need to stop it immediately.
3. Recreate the role from the documented policy set.

## Costs

Check the two things that can grow without a code change:

```bash
aws cloudwatch describe-alarms            # add an alarm on LogsIncomingBytes if missing
aws logs describe-log-groups \
  --query 'logGroups[?retentionInDays==null].[logGroupName]'   # expect []
```

No log group should be without a retention policy.
