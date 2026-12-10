import json
import os
import urllib.error
import urllib.request

import boto3
from botocore.exceptions import BotoCoreError, ClientError

# Secrets Manager appends a random suffix to the secret ARN, so the template
# passes the logical name (without suffix) and the client resolves it.
SECRET_NAME = os.environ.get("SLACK_SECRET_NAME", "prod/slack/webhook")
SLACK_MESSAGE = os.environ.get("SLACK_MESSAGE", "Your serverless website was visited")


def get_webhook_url():
    client = boto3.client("secretsmanager")
    response = client.get_secret_value(SecretId=SECRET_NAME)
    # Never log the secret value: it is a bearer credential for the channel.
    return json.loads(response["SecretString"])["SLACK_WEBHOOK_URL"]


def notify(webhook_url):
    payload = json.dumps({"text": SLACK_MESSAGE}).encode("utf-8")
    request = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        if response.status != 200:
            raise RuntimeError("Slack returned HTTP {}".format(response.status))


def lambda_handler(event, context):
    try:
        notify(get_webhook_url())
    except (ClientError, BotoCoreError, KeyError, ValueError,
            urllib.error.URLError) as error:
        # A notification failure must not fail the stream batch: the counter
        # update already happened and retrying it would duplicate the message.
        print("Slack notification skipped: {}".format(type(error).__name__))
        return {"statusCode": 200, "body": "notification skipped"}

    return {"statusCode": 200, "body": "notification sent"}
