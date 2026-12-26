"""Lambda (the backend's Dockerfile) + DynamoDB + HTTP API, and the static web app on S3 behind CloudFront.
Every account, domain and identity-provider value comes from CDK context; see "Deploy it yourself" in the README."""

from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_integrations as integ
from aws_cdk import aws_certificatemanager as acm
from aws_cdk import aws_cloudfront as cf
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_dynamodb as ddb
from aws_cdk import aws_lambda as _lambda
from aws_cdk import aws_route53 as r53
from aws_cdk import aws_route53_targets as r53t
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from constructs import Construct

ROOT = Path(__file__).resolve().parent.parent
# Rewrites /connect/ -> /connect/index.html (static Next export with trailingSlash)
REWRITE = """function handler(e){var r=e.request;if(r.uri.endsWith('/'))r.uri+='index.html';
else if(!r.uri.split('/').pop().includes('.'))r.uri+='/index.html';return r;}"""
API_PATHS = ("/api/*", "/connected/*", "/mcp", "/oauth/*", "/.well-known/*")


class GroceryStack(Stack):
    def __init__(self, scope: Construct, id: str, **kw):
        super().__init__(scope, id, **kw)
        ctx = self.node.try_get_context
        domain, cert_arn = ctx("domain"), ctx("cert_arn")
        if bool(domain) != bool(cert_arn):
            raise ValueError("domain and cert_arn go together (the certificate must be in us-east-1)")

        table = ddb.Table(
            self,
            "Data",
            partition_key=ddb.Attribute(name="PK", type=ddb.AttributeType.STRING),
            sort_key=ddb.Attribute(name="SK", type=ddb.AttributeType.STRING),
            billing_mode=ddb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="ttl",  # expires MCP OAuth clients, codes, tokens and invites
            point_in_time_recovery_specification=ddb.PointInTimeRecoverySpecification(point_in_time_recovery_enabled=True),
            removal_policy=RemovalPolicy.RETAIN,
        )

        # Without an identity provider the API answers 503 "sign-in is not configured" instead of guessing.
        issuer, client_id = (ctx("oidc_issuer") or "").rstrip("/"), ctx("oidc_client_id") or ""
        env = {"ENV": "aws", "TABLE": table.table_name, "AWS_LWA_PORT": "8000"}
        if issuer and client_id:
            jwks = ctx("oidc_jwks_url") or f"{issuer}/.well-known/jwks.json"
            # the `iss` claim must match exactly, so the issuer is passed as written (some providers end it with "/")
            env |= {"JWKS_URL": jwks, "JWT_ISSUER": ctx("oidc_issuer"), "JWT_AUDIENCE": client_id}
        if public_url := f"https://{domain}" if domain else ctx("public_url"):
            env["PUBLIC_URL"] = public_url  # issuer of the MCP OAuth server and where its consent page lives
        if callback := ctx("finance_app_redirect_uri"):
            env["FINANCE_APP_REDIRECT_URI"] = callback

        fn = _lambda.DockerImageFunction(
            self,
            "Api",
            code=_lambda.DockerImageCode.from_image_asset(str(ROOT / "backend")),
            architecture=_lambda.Architecture.X86_64,
            memory_size=512,
            timeout=Duration.seconds(29),
            environment=env,
        )
        table.grant_read_write_data(fn)
        api = apigw.HttpApi(self, "HttpApi", default_integration=integ.HttpLambdaIntegration("Lambda", fn))

        web = s3.Bucket(
            self,
            "Web",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.RETAIN,
        )
        rewrite = cf.Function(self, "Rewrite", code=cf.FunctionCode.from_inline(REWRITE), runtime=cf.FunctionRuntime.JS_2_0)
        custom = {}
        if domain:
            custom = {"domain_names": [domain], "certificate": acm.Certificate.from_certificate_arn(self, "Cert", cert_arn)}
        dist = cf.Distribution(
            self,
            "Cdn",
            default_root_object="index.html",
            **custom,
            default_behavior=cf.BehaviorOptions(
                origin=origins.S3BucketOrigin.with_origin_access_control(web),
                viewer_protocol_policy=cf.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                function_associations=[cf.FunctionAssociation(function=rewrite, event_type=cf.FunctionEventType.VIEWER_REQUEST)],
                # AWS's managed set (HSTS, nosniff, frame-options): no other site may frame the consent page
                response_headers_policy=cf.ResponseHeadersPolicy.SECURITY_HEADERS,
            ),
            additional_behaviors={
                path: cf.BehaviorOptions(
                    origin=origins.HttpOrigin(f"{api.http_api_id}.execute-api.{self.region}.{self.url_suffix}"),
                    allowed_methods=cf.AllowedMethods.ALLOW_ALL,
                    cache_policy=cf.CachePolicy.CACHING_DISABLED,
                    origin_request_policy=cf.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
                    viewer_protocol_policy=cf.ViewerProtocolPolicy.HTTPS_ONLY,
                )
                for path in API_PATHS
            },
        )
        if domain and ctx("zone_id"):
            zone = r53.HostedZone.from_hosted_zone_attributes(
                self, "Zone", hosted_zone_id=ctx("zone_id"), zone_name=ctx("zone_name")
            )
            target = r53.RecordTarget.from_alias(r53t.CloudFrontTarget(dist))
            r53.ARecord(self, "AliasA", zone=zone, record_name=domain, target=target)
            r53.AaaaRecord(self, "AliasAaaa", zone=zone, record_name=domain, target=target)

        s3deploy.BucketDeployment(
            self,
            "Site",
            sources=[
                s3deploy.Source.asset(str(ROOT / "frontend" / "out")),  # `npm run build` in frontend/ first
                s3deploy.Source.json_data(  # what the page needs to start the login
                    "config.json",
                    {
                        "issuer": ctx("oidc_issuer") or "",
                        "clientId": client_id,
                        "logoutUrl": ctx("oidc_logout_url") or "",
                    },
                ),
            ],
            destination_bucket=web,
            distribution=dist,
            distribution_paths=["/*"],
            cache_control=[s3deploy.CacheControl.no_cache()],  # an old index.html must never outlive a deploy
        )
        CfnOutput(self, "AppUrl", value=f"https://{domain or dist.distribution_domain_name}")
