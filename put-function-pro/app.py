import os

import boto3

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ.get("TABLE_NAME", "cloud-resume-visits"))
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "https://resume.example.com")


def lambda_handler(event, context):
    # Atomic increment: safe under concurrent writes and creates the counter
    # attribute when the item does not exist yet. A read-then-write would lose
    # visits and raise KeyError on a fresh table.
    table.update_item(
        Key={"ID": "visitas"},
        UpdateExpression="SET cantidad = if_not_exists(cantidad, :zero) + :one",
        ExpressionAttributeValues={":zero": 0, ":one": 1},
        ReturnValues="UPDATED_NEW",
    )
    return {
        "isBase64Encoded": False,
        "statusCode": 200,
        "headers": {
            "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
            "Access-Control-Allow-Headers": "content-type,x-api-key",
        },
        "body": "visit counter incremented",
    }
