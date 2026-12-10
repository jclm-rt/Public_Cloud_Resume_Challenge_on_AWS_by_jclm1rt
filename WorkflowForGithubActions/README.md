# Reference CI/CD pipeline (NOT executed by GitHub)

This file is **documentation, not configuration**. GitHub only runs workflows
stored in `.github/workflows/`, and this repository deliberately keeps it out
of that directory:

- The public repository is a showcase. It must not deploy anything.
- Running it would require an AWS account, a hosted zone, an ACM certificate
  and an OIDC role, none of which belong to this repository.
- The committed site is inert on purpose (the counter points to a placeholder
  API), so a deploy would push a non-working page.

Read it as "this is how the pipeline was built". To use it in your own fork:

1. Move or copy it to `.github/workflows/cicd_resume_website.yaml`.
2. Replace `<ACCOUNT_ID>` in the role ARN with your account.
3. Create the OIDC provider and the deploy role (see `docs/SECURITY.md`).
4. Set the repository variables `AWS_REGION`, `SITE_BUCKET` and `STACK_NAME`.
5. Pin every `uses:` reference to a commit SHA.

The original 2022 pipeline is preserved in this repository's git history. It
is not reproduced here because it deployed with long-lived access keys, ran
`actions/checkout@v2`, and used `jakejarvis/s3-sync-action@master` on a path
that does not exist in this repo.
