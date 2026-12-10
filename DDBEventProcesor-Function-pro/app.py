import json
import os

import boto3

# The topic ARN is injected by the template. Hardcoding an account ID in the
# source is both a portability bug and an information leak.
TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")
NOTIFICATION = "Someone visited your website."


def handle_insert(record):
    print("Handling INSERT event")


def handle_modify(record):
    if not TOPIC_ARN:
        print("SNS_TOPIC_ARN is not set, skipping notification")
        return
    client = boto3.client("sns")
    response = client.publish(
        TopicArn=TOPIC_ARN,
        Message=json.dumps({"default": NOTIFICATION}),
        MessageStructure="json",
    )
    print("MODIFY event processed, notification sent (MessageId: {})".format(
        response.get("MessageId")
    ))


def handle_remove(record):
    print("Handling REMOVE event")


def lambda_handler(event, context):
    handlers = {
        "INSERT": handle_insert,
        "MODIFY": handle_modify,
        "REMOVE": handle_remove,
    }
    # Returning "Error" here would make the stream retry the whole batch and
    # repeat the notifications. Unexpected shapes are logged instead.
    for record in event.get("Records", []):
        handler = handlers.get(record.get("eventName"))
        if handler is None:
            print("Unhandled event name: {}".format(record.get("eventName")))
            continue
        handler(record)
    return "Success!"
