import json
import os

import boto3

# The table name and the allowed origin come from the SAM template. The
# fallbacks keep the module importable outside Lambda (tests, local runs).
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ.get("TABLE_NAME", "cloud-resume-visits"))
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "https://resume.example.com")


def lambda_handler(event, context):
    # A missing item is not an error: a brand new deployment has no counter
    # yet, and the site must render 0 instead of failing.
    response = table.get_item(Key={"ID": "visitas"})
    count = int(response.get("Item", {}).get("cantidad", 0))
    return {
        "statusCode": 200,
        "headers": {
            "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
            "Access-Control-Allow-Methods": "GET,OPTIONS",
            "Access-Control-Allow-Headers": "content-type",
        },
        "body": json.dumps({"count": count}),
    }
