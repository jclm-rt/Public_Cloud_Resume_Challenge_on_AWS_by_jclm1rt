# How an AI agent audited this AWS account

This project was reviewed and hardened with an AI coding agent (OpenCode)
connected to AWS through an MCP server. The interesting part is not that an
agent can call `aws` commands. It is the **permission design** that made it safe
to let one try.

## The setup

Three separate identities, each with one job:

| Identity | Access | Used by |
|---|---|---|
| `opencode-readonly` | `ReadOnlyAccess` + billing read-only | The agent, through the AWS MCP server |
| Admin profile | `AdministratorAccess` | A human in AWS CloudShell |
| Deploy role | Narrow inline policies, assumed via OIDC | GitHub Actions |

The agent never had write credentials. It could inspect everything and change
nothing. When a fix required a write, the agent produced the exact command or
the exact policy JSON, and a human ran it in CloudShell.

This is not ceremony. An agent with write access to a production account is a
prompt-injection target: any log line, issue or web page it reads could contain
instructions. Read-only access turns that from "account takeover" into "wrong
advice", which a human can catch.

## What the agent actually did

### 1. Inventory first

Before touching anything, it enumerated the account: Lambda runtimes, IAM
users/roles/policies, S3 bucket policies and ACLs, security groups, CloudTrail
status, GuardDuty detectors, DynamoDB tables, CloudFormation stacks and costs.
The output was a table, not a narrative. That table is what surfaced findings
that the application code would never reveal, like a trail that existed but was
not recording.

### 2. Evidence per finding

Each finding needed a read call that proved it, not an assumption from a
screenshot or a memory of the console:

```bash
aws cloudtrail get-trail-status --name <TRAIL> --query IsLogging
# false  -> finding #1, critical
```

A finding without a reproducible check was discarded. That rule killed a
plausible-looking "orphan MFA device" finding once it was traced to an account
alias instead of a real orphan.

### 3. One change at a time, verified

The pattern for every fix was the same:

1. State the change and its blast radius.
2. Apply it (human, CloudShell) or commit it (agent, Git).
3. Read back the state and confirm the change.
4. Confirm the site and the counter still work.

That last step caught real problems. Two examples:

- After removing the public ACL from the site bucket, the S3 website endpoint
  went from 200 to 403 **and the CloudFront URL stayed 200**. Without checking
  both, "403 on S3" looks like an outage.
- A dependency upgrade to Python 3.13 needed a full invocation of both stream
  consumers, not just a successful build. A build proves nothing about imports
  at runtime.

### 4. The pipeline was tested, not simulated

For the scoped IAM policy, the IAM simulator said the policy was correct. That
was not enough. The agent added a temporary function to the template, let the
pipeline create its role and attach policies, then removed the function and let
the pipeline delete it. Only then was the policy considered proven.

The simulator had a known blind spot: for `AttachRolePolicy`, which takes two
resources, it only evaluates the first one. That is why the policy has an
explicit `Deny` on any `iam:PolicyARN` outside the allowlist. The deny makes the
intent verifiable both in the simulator and at runtime.

### 5. Fixing the tests before trusting them

The repository had tests that imported a sample that no longer existed. They
passed locally for the wrong reason (nothing imported them) and would have
failed in CI. The agent deleted them and wrote new ones against the deployed
code using `moto`, which emulates DynamoDB in memory. No AWS calls, no
credentials, no network.

One non-obvious detail: with `@mock_aws` as a decorator, pytest fixtures run
outside the mock context, so creating the table fails. The fix is an `autouse`
fixture that opens the mock before any application import. That is the kind of
thing a test suite teaches you only when you actually run it.

## What the agent was good at, and what it was not

| Task | Result |
|---|---|
| Enumerating 50+ resources and cross-checking them | Excellent. Faster and more consistent than manual console work. |
| Turning a vague goal ("harden the IAM policy") into a concrete diff | Good, with a human deciding scope. |
| Writing the policy JSON | Good, but the simulator result needed interpretation. |
| Knowing that removing a public ACL changes the S3 endpoint status | Needed the verification step. It would have declared success too early. |
| Applying account-level changes | Not allowed, by design. |

The failure mode to watch for is **confident completion**. An agent will report
"done" after the command succeeds, even when the user-visible behaviour is
broken. The countermeasure is not a better prompt; it is a verification step
that reads the result from the outside, the way a user would.

## Reproducing this workflow

1. Create an IAM user with `ReadOnlyAccess` and configure it as a named profile.
2. Connect an MCP server that exposes AWS to your agent, restricted to that
   profile.
3. Ask for an inventory and a findings table with a command per finding.
4. Apply changes yourself, or through a scoped deploy role. Never give the agent
   the admin profile.
5. After each change, verify from the outside: HTTP status, counter value,
   CloudTrail event.
6. Keep a written record of what was accepted and why. "Not fixed, because X"
   is a stronger signal than a clean-looking checklist.

## Why this belongs in a portfolio

Most Cloud Resume Challenge repositories show the same architecture. This one
shows how the author **operates**: least privilege, evidence-based findings,
verification after every change, and a documented boundary between what an AI
agent may do alone and what requires a human.

That is the part that transfers to a real job.
