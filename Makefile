.PHONY: build lint test deploy-infra deploy-site

# Override on the command line: make deploy-infra AWS_PROFILE=my-admin
AWS_PROFILE ?= <ADMIN_PROFILE>
SITE_BUCKET ?= example-cloud-resume-site

build:
	sam build --use-container

lint:
	flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics

test:
	python -m pytest tests/unit -v

# Destructive: deploys the stack into the AWS account of the current profile.
deploy-infra:
	sam build --use-container
	aws-vault exec $(AWS_PROFILE) --no-session -- sam deploy --resolve-s3

deploy-site:
	aws-vault exec $(AWS_PROFILE) --no-session -- aws s3 sync ./resume-site s3://$(SITE_BUCKET) --delete
