"""
fake_aws.py — Minimal in-memory stand-ins for boto3/botocore so the
backend can be unit-tested offline with no AWS account.

Tests call install() before importing any Lambda module.
"""

import sys
import types


class ClientError(Exception):
    def __init__(self, error_response, operation_name):
        super().__init__(f"{error_response.get('Error', {}).get('Code')}: {operation_name}")
        self.response = error_response
        self.operation_name = operation_name


class BotoCoreError(Exception):
    pass


def client_error(code, op="Op"):
    return ClientError({"Error": {"Code": code, "Message": code}}, op)


class _Cond:
    def __init__(self, desc):
        self.desc = desc

    def __and__(self, other):
        return _Cond(("and", self.desc, other.desc))


class _Attr:
    def __init__(self, name):
        self.name = name

    def __getattr__(self, op):
        return lambda *args: _Cond((op, self.name) + args)


class FakeTable:
    def __init__(self, key_schema=None):
        self.items = {}
        self.key_schema = key_schema or [{"AttributeName": "incident_id", "KeyType": "HASH"}]
        self.table_arn = "arn:aws:dynamodb:ap-southeast-2:000000000000:table/Complaints"
        self.calls = []
        self.query_results = []

    def get_item(self, Key, **kwargs):
        self.calls.append(("get_item", Key))
        item = self.items.get(Key["incident_id"])
        return {"Item": dict(item)} if item else {}

    def put_item(self, Item, ConditionExpression=None):
        self.calls.append(("put_item", Item))
        key_name = self.key_schema[0]["AttributeName"]
        if key_name not in Item:
            raise client_error("ValidationException", "PutItem")
        if ConditionExpression and "attribute_not_exists" in ConditionExpression \
                and Item[key_name] in self.items:
            raise client_error("ConditionalCheckFailedException", "PutItem")
        self.items[Item[key_name]] = dict(Item)
        return {}

    def update_item(self, **kwargs):
        self.calls.append(("update_item", kwargs))
        item = self.items.get(kwargs["Key"]["incident_id"])
        values = kwargs.get("ExpressionAttributeValues", {})
        cond = kwargs.get("ConditionExpression", "")
        ok = item is not None
        if ok and ":uid" in values and "user_id = :uid" in cond:
            ok = item.get("user_id") == values[":uid"]
        if ok and ":pending" in values:
            ok = item.get("status") == values[":pending"]
        if ok and "attribute_not_exists(submitted_at)" in cond:
            ok = "submitted_at" not in item
        if ok and ":old" in values:
            ok = item.get("status") == values[":old"]
        if not ok:
            raise client_error("ConditionalCheckFailedException", "UpdateItem")
        if ":new" in values:
            item["status"] = values[":new"]
        if ":now" in values and "submitted_at = :now" in kwargs["UpdateExpression"]:
            item["submitted_at"] = values[":now"]
        return {"Attributes": dict(item)}

    def query(self, **kwargs):
        self.calls.append(("query", kwargs))
        return self.query_results.pop(0) if self.query_results else {"Items": []}


class FakeS3:
    def __init__(self):
        self.objects = {}

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise client_error("404", "HeadObject")
        body, ctype = self.objects[Key]
        return {"ContentType": ctype, "ContentLength": len(body)}

    def get_object(self, Bucket, Key, **kwargs):
        body, _ = self.objects[Key]
        return {"Body": types.SimpleNamespace(read=lambda: body)}

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn, HttpMethod=None):
        return f"https://signed.example/{Params['Key']}?X-Amz-Expires={ExpiresIn}"


class FakeBedrock:
    def __init__(self):
        self.responses = []   # list of str (model text) or Exception
        self.calls = []

    def converse(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise client_error("AccessDeniedException", "Converse")
        nxt = self.responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return {"output": {"message": {"content": [{"text": nxt}]}}}


class FakeRekognition:
    def __init__(self):
        self.labels = None      # None -> service unavailable
        self.calls = []

    def detect_labels(self, **kwargs):
        self.calls.append(kwargs)
        if self.labels is None:
            raise client_error("AccessDeniedException", "DetectLabels")
        return {"Labels": self.labels}


class FakeSimple:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def method(**kwargs):
            self.calls.append((name, kwargs))
            return {}
        return method


STATE = types.SimpleNamespace()


def reset():
    STATE.table = FakeTable()
    STATE.s3 = FakeS3()
    STATE.bedrock = FakeBedrock()
    STATE.rekognition = FakeRekognition()
    STATE.ses = FakeSimple()
    STATE.sns = FakeSimple()


def install():
    reset()

    boto3 = types.ModuleType("boto3")

    def client(service, **kwargs):
        return {
            "s3": lambda: _Proxy("s3"),
            "bedrock-runtime": lambda: _Proxy("bedrock"),
            "rekognition": lambda: _Proxy("rekognition"),
            "ses": lambda: _Proxy("ses"),
            "sns": lambda: _Proxy("sns"),
        }[service]()

    class _Resource:
        def Table(self, name):
            return _Proxy("table")

    boto3.client = client
    boto3.resource = lambda service, **kwargs: _Resource()

    dynamodb = types.ModuleType("boto3.dynamodb")
    conditions = types.ModuleType("boto3.dynamodb.conditions")
    conditions.Attr = _Attr
    conditions.Key = _Attr
    boto3.dynamodb = dynamodb
    dynamodb.conditions = conditions

    botocore = types.ModuleType("botocore")
    exceptions = types.ModuleType("botocore.exceptions")
    exceptions.ClientError = ClientError
    exceptions.BotoCoreError = BotoCoreError
    config = types.ModuleType("botocore.config")
    config.Config = lambda **kwargs: kwargs
    botocore.exceptions = exceptions
    botocore.config = config

    sys.modules.update({
        "boto3": boto3,
        "boto3.dynamodb": dynamodb,
        "boto3.dynamodb.conditions": conditions,
        "botocore": botocore,
        "botocore.exceptions": exceptions,
        "botocore.config": config,
    })


class _Proxy:
    """Delegates to whatever fake is current in STATE (survives reset())."""

    def __init__(self, attr):
        object.__setattr__(self, "_attr", attr)

    def __getattr__(self, name):
        return getattr(getattr(STATE, object.__getattribute__(self, "_attr")), name)
