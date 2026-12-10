import importlib.util
import os
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

# The Lambda modules build their boto3 client at import time, before moto can
# intercept anything. Without a region and fake credentials boto3 raises
# NoRegionError before the mock starts, so they are set here as well.
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")

REPO_ROOT = Path(__file__).resolve().parents[1]
# Must match the table name used by template.yaml and the Lambda defaults.
TABLE_NAME = "cloud-resume-visits"


def load_function_package(function_dir):
    """Import the real app.py of a function from its code directory."""
    app_path = REPO_ROOT / function_dir / "app.py"
    module_name = "{}_app_under_test".format(function_dir.replace("-", "_"))
    spec = importlib.util.spec_from_file_location(module_name, app_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def aws(monkeypatch):
    """Start moto before any other fixture or application import.

    autouse plus dependency order guarantees the table is created inside the
    mocked context. With the decorator style the fixtures run outside of it
    and create_table fails.
    """
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        yield


@pytest.fixture()
def load_app(aws):
    """Return a loader: load_app('put-function-pro')."""
    return load_function_package


@pytest.fixture()
def dynamodb_table(aws):
    """Create the real table (same name and schema as the template) in moto."""
    resource = boto3.resource("dynamodb", region_name="us-east-1")
    table = resource.create_table(
        TableName=TABLE_NAME,
        KeySchema=[{"AttributeName": "ID", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "ID", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    table.wait_until_exists()
    return table
