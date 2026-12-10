import json

ORIGIN = "https://resume.example.com"


def test_get_returns_zero_when_the_item_does_not_exist(load_app, dynamodb_table):
    app = load_app("get-function-pro")

    response = app.lambda_handler({"httpMethod": "GET"}, None)

    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"count": 0}


def test_get_returns_the_current_count(load_app, dynamodb_table):
    dynamodb_table.put_item(Item={"ID": "visitas", "cantidad": 3869})
    app = load_app("get-function-pro")

    response = app.lambda_handler({"httpMethod": "GET"}, None)

    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"count": 3869}


def test_get_allows_cors(load_app, dynamodb_table):
    app = load_app("get-function-pro")

    response = app.lambda_handler({"httpMethod": "GET"}, None)

    headers = {key.lower(): value for key, value in response["headers"].items()}
    assert headers["access-control-allow-origin"] == ORIGIN
