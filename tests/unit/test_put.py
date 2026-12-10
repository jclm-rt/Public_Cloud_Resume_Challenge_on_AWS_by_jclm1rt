ORIGIN = "https://resume.example.com"


def test_put_creates_the_item_and_starts_at_one(load_app, dynamodb_table):
    app = load_app("put-function-pro")

    response = app.lambda_handler({}, None)

    assert response["statusCode"] == 200
    item = dynamodb_table.get_item(Key={"ID": "visitas"})["Item"]
    assert int(item["cantidad"]) == 1


def test_put_increments_the_existing_value(load_app, dynamodb_table):
    dynamodb_table.put_item(Item={"ID": "visitas", "cantidad": 41})
    app = load_app("put-function-pro")

    app.lambda_handler({}, None)
    app.lambda_handler({}, None)

    item = dynamodb_table.get_item(Key={"ID": "visitas"})["Item"]
    assert int(item["cantidad"]) == 43


def test_put_does_not_leak_a_token_and_allows_cors(load_app, dynamodb_table):
    app = load_app("put-function-pro")

    response = app.lambda_handler({}, None)

    headers = {key.lower(): value for key, value in response["headers"].items()}
    # Regression guard: an authorizationToken header was hardcoded here in the
    # 2022 version. It is not a valid authentication mechanism.
    assert "authorizationtoken" not in headers
    assert headers["access-control-allow-origin"] == ORIGIN
    assert "POST" in headers["access-control-allow-methods"]
