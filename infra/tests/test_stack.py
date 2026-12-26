import json
import runpy

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Template

import stack

DOMAIN = {
    "domain": "grocery.example.com",
    "cert_arn": "arn:aws:acm:us-east-1:000000000000:certificate/example",
    "zone_id": "ZEXAMPLE",
    "zone_name": "example.com",
}
OIDC = {"oidc_issuer": "https://id.example.com/", "oidc_client_id": "cid"}


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    """A stand-in repository: tests need no built site and no Docker."""
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / "Dockerfile").write_text("FROM scratch\n")
    (tmp_path / "frontend" / "out").mkdir(parents=True)
    (tmp_path / "frontend" / "out" / "index.html").write_text("<html></html>")
    monkeypatch.setattr(stack, "ROOT", tmp_path)


def build(context=None):
    return Template.from_stack(stack.GroceryStack(cdk.App(context=context or {}), "Grocery"))


def api_env(t):
    functions = t.find_resources("AWS::Lambda::Function").values()
    return next(f["Properties"]["Environment"]["Variables"] for f in functions if "TABLE" in json.dumps(f))


def test_without_context_nothing_guesses_an_identity_or_a_domain():
    t = build()
    assert set(api_env(t)) == {"ENV", "TABLE", "AWS_LWA_PORT"}
    t.resource_count_is("AWS::Route53::RecordSet", 0)


def test_data_is_kept_and_the_bucket_is_private():
    t = build()
    t.has_resource("AWS::DynamoDB::Table", {"DeletionPolicy": "Retain"})
    t.has_resource_properties("AWS::DynamoDB::Table", {"TimeToLiveSpecification": {"AttributeName": "ttl", "Enabled": True}})
    t.has_resource("AWS::S3::Bucket", {"DeletionPolicy": "Retain"})
    t.has_resource_properties("AWS::S3::Bucket", {"PublicAccessBlockConfiguration": {"BlockPublicPolicy": True}})


def test_example_domain_and_provider_wire_up_sign_in_and_dns():
    t = build(DOMAIN | OIDC | {"finance_app_redirect_uri": "https://finance.example.com/callback"})
    env = api_env(t)
    assert env["JWKS_URL"] == "https://id.example.com/.well-known/jwks.json"
    assert env["JWT_ISSUER"] == "https://id.example.com/" and env["JWT_AUDIENCE"] == "cid"
    assert env["PUBLIC_URL"] == "https://grocery.example.com"
    assert env["FINANCE_APP_REDIRECT_URI"] == "https://finance.example.com/callback"
    t.resource_count_is("AWS::Route53::RecordSet", 2)
    t.has_resource_properties("AWS::CloudFront::Distribution", {"DistributionConfig": {"Aliases": ["grocery.example.com"]}})


def test_public_url_without_a_domain():
    assert api_env(build({"public_url": "https://d1.example.net"}))["PUBLIC_URL"] == "https://d1.example.net"


def test_a_domain_needs_its_certificate():
    with pytest.raises(ValueError, match="cert_arn"):
        build({"domain": "grocery.example.com"})


def test_cloudfront_routes_api_paths_and_forces_https():
    cfg = next(iter(build().find_resources("AWS::CloudFront::Distribution").values()))["Properties"]["DistributionConfig"]
    assert sorted(b["PathPattern"] for b in cfg["CacheBehaviors"]) == sorted(stack.API_PATHS)
    assert cfg["DefaultCacheBehavior"]["ViewerProtocolPolicy"] == "redirect-to-https"


def test_the_app_synthesizes():
    runpy.run_path("app.py")
