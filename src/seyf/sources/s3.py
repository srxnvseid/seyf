"""S3-compatible buckets: listing, reading and a client with sane defaults."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from ..projects import Bucket
from . import Gone, Item, SourceError


def client(bucket: Bucket, key_id: str, secret: str):
    return boto3.client(
        "s3", endpoint_url=bucket.endpoint or None, region_name=bucket.region or "auto",
        aws_access_key_id=key_id, aws_secret_access_key=secret,
        config=Config(retries={"max_attempts": 4, "mode": "standard"}, connect_timeout=20, read_timeout=120,
                      # R2 and B2 do not accept every checksum that newer SDKs add on their own
                      request_checksum_calculation="when_required", response_checksum_validation="when_required"))


def explain(exc: Exception, name: str) -> str:
    code = exc.response["Error"].get("Code", "") if isinstance(exc, ClientError) else ""
    if code in ("403", "AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch", "Unauthorized"):
        return f"The bucket {name} refused these keys. Check the access key and its permissions."
    if code in ("404", "NoSuchBucket"):
        return f"There is no bucket called {name} at this address."
    return f"The bucket {name} could not be reached ({code or type(exc).__name__})."


def bucket_items(s3, name: str) -> Iterator[Item]:
    try:
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=name):
            for obj in page.get("Contents", []):
                yield Item("file", obj["Key"], _opener(s3, name, obj["Key"]), bucket=name, size=obj["Size"],
                           version=("s3", name, obj["Key"], obj["ETag"], obj["Size"]))
    except (ClientError, BotoCoreError) as exc:
        raise SourceError(explain(exc, name)) from exc


def _opener(s3, bucket: str, key: str):
    @contextmanager
    def opened():
        try:
            body = s3.get_object(Bucket=bucket, Key=key)["Body"]
        except ClientError as exc:
            if exc.response["Error"].get("Code") in ("NoSuchKey", "404"):
                raise Gone(key) from exc
            raise
        try:
            yield body
        finally:
            body.close()

    return opened
