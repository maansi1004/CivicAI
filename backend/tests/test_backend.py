"""
Offline unit tests for the CivicAI Lambdas.

Run (Windows CMD, from the project root):
    python -m unittest discover -s backend\\tests -v
"""

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
sys.path.insert(0, str(HERE))

import fake_aws  # noqa: E402

fake_aws.install()
sys.path.insert(0, str(BACKEND / "layers" / "shared" / "python"))
sys.path.insert(0, str(BACKEND / "functions" / "process_image"))
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173")


def load(function_name):
    path = BACKEND / "functions" / function_name / "lambda_function.py"
    spec = importlib.util.spec_from_file_location(f"{function_name}_lambda", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


S = fake_aws.STATE
USER = "11111111-2222-3333-4444-555555555555"
INCIDENT = "0f8fad5b-d9cb-469f-a165-70867728950e"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200

GOOD_AI = json.dumps({
    "category": "pothole",
    "confidence": 0.92,
    "observed_issue": "Large pothole in road",
    "visual_description": "A large pothole filled with water occupies part of the lane.",
    "severity_indicators": {"size": "large", "extent": "localized",
                            "safety_hazard": True, "immediate_danger": False,
                            "blocks_access": False},
})


def api_event(method="GET", body=None, groups=None, sub=USER, path=None, query=None):
    claims = {"sub": sub, "email": "citizen@example.com", "name": "Test Citizen"}
    if groups is not None:
        claims["cognito:groups"] = groups
    return {
        "requestContext": {"http": {"method": method},
                           "authorizer": {"jwt": {"claims": claims}} if sub else {}},
        "headers": {"origin": "http://localhost:5173"},
        "body": json.dumps(body) if body is not None else None,
        "pathParameters": path or {},
        "queryStringParameters": query,
    }


def s3_event(key):
    return {"Records": [{
        "eventName": "ObjectCreated:Put",
        "s3": {"bucket": {"name": "civicai-images-cloud"}, "object": {"key": key}},
    }]}


def body_of(response):
    return json.loads(response["body"])


# --------------------------------------------------
# process_image
# --------------------------------------------------

class ProcessImageTests(unittest.TestCase):
    def setUp(self):
        fake_aws.reset()
        self.mod = load("process_image")
        self.mod._key_names = None
        self.key = f"complaints/{USER}/{INCIDENT}.jpg"
        S.s3.objects[self.key] = (JPEG, "image/jpeg")

    def test_ai_path_creates_pending_complaint(self):
        S.bedrock.responses = [GOOD_AI, "A large pothole has been reported. Please act."]
        result = self.mod.lambda_handler(s3_event(self.key), None)
        self.assertEqual(result["results"][0]["status"], "Processed")
        item = S.table.items[INCIDENT]
        self.assertEqual(item["user_id"], USER)
        self.assertEqual(item["status"], "Pending")
        self.assertEqual(item["category"], "pothole")
        self.assertEqual(item["classification_source"], "ai_vision")
        self.assertEqual(item["description_source"], "ai_text")
        # Medium base, +1 for large, at least High for safety hazard -> High
        self.assertEqual(item["severity"], "High")
        self.assertEqual(item["department"], "Roads Department")
        self.assertFalse(item["needs_review"])
        self.assertEqual(str(item["confidence"]), "0.92")   # stored as Decimal
        self.assertNotIn("submitted_at", item)

    def test_description_prompt_has_no_location(self):
        S.bedrock.responses = [GOOD_AI, "text"]
        self.mod.lambda_handler(s3_event(self.key), None)
        prompt = S.bedrock.calls[1]["messages"][0]["content"][0]["text"]
        self.assertIn("do NOT mention or invent any location", prompt)

    def test_ai_unavailable_uses_labelled_fallback(self):
        S.bedrock.responses = []   # every converse call -> AccessDenied
        self.mod.lambda_handler(s3_event(self.key), None)
        item = S.table.items[INCIDENT]
        self.assertEqual(item["classification_source"], "fallback")
        self.assertEqual(item["category"], "unknown")
        self.assertNotIn("confidence", item)          # not fabricated
        self.assertEqual(item["severity"], "Unassessed")
        self.assertEqual(item["description_source"], "template")
        self.assertTrue(item["needs_review"])

    # Real labels returned by Rekognition for the user's test photo.
    REAL_LABELS = [
        {"Name": "Water", "Confidence": 99.22},
        {"Name": "Puddle", "Confidence": 90.93},
        {"Name": "Tar", "Confidence": 79.09},
    ]

    def test_rekognition_used_when_bedrock_unavailable(self):
        S.bedrock.responses = []                    # Bedrock throttled / blocked
        S.rekognition.labels = self.REAL_LABELS
        self.mod.lambda_handler(s3_event(self.key), None)
        item = S.table.items[INCIDENT]
        self.assertEqual(item["classification_source"], "rekognition")
        # Puddle on tar with no flood -> water-filled pothole (the user's real photo).
        self.assertEqual(item["category"], "pothole")
        self.assertEqual(str(item["confidence"]), "0.909")
        self.assertEqual(item["department"], "Roads Department")
        self.assertEqual(item["severity"], "Medium")
        self.assertEqual(item["description_source"], "template")
        self.assertTrue(item["description"].startswith("A pothole has been reported."))
        self.assertIn("Puddle (91%)", item["description"])
        self.assertEqual(item["observed_issue"], "Likely pothole: Puddle on road surface (tar)")
        self.assertFalse(item["needs_review"])
        self.assertEqual(item["detected_labels"][1]["name"], "Puddle")
        call = S.rekognition.calls[0]
        self.assertEqual(call["Image"]["S3Object"]["Name"], self.key)

    def test_busy_street_full_of_potholes(self):
        # Many vehicle labels rank above "Puddle"; puddles appear as several instances.
        S.bedrock.responses = []
        noise = ["Car", "Vehicle", "Transportation", "Automobile", "Motorcycle", "Scooter",
                 "Moped", "Wheel", "Machine", "Tire", "Person", "Helmet", "City", "Urban",
                 "Outdoors", "Road", "Tarmac", "Asphalt", "Highway", "Freeway", "Spoke",
                 "Alloy Wheel", "Car Wheel", "License Plate", "Intersection", "Street"]
        S.rekognition.labels = (
            [{"Name": n, "Confidence": 99 - i * 0.5} for i, n in enumerate(noise)]
            + [{"Name": "Puddle", "Confidence": 72.0, "Instances": [{}] * 6},
               {"Name": "Water", "Confidence": 70.0}])
        self.mod.lambda_handler(s3_event(self.key), None)
        item = S.table.items[INCIDENT]
        self.assertEqual(S.rekognition.calls[0]["MaxLabels"], 100)
        self.assertEqual(item["category"], "pothole")
        self.assertEqual(item["department"], "Roads Department")
        self.assertIn("(6 instances)", item["observed_issue"])
        self.assertEqual(item["severity_indicators"]["extent"], "widespread")
        self.assertEqual(item["severity"], "High")   # Medium + widespread

    def test_rekognition_without_civic_label_needs_review(self):
        S.bedrock.responses = []
        S.rekognition.labels = [{"Name": "Cat", "Confidence": 98.0}]
        self.mod.lambda_handler(s3_event(self.key), None)
        item = S.table.items[INCIDENT]
        self.assertEqual(item["classification_source"], "rekognition")
        self.assertEqual(item["category"], "unknown")
        self.assertEqual(item["severity"], "Unassessed")
        self.assertTrue(item["needs_review"])
        self.assertNotIn("confidence", item)
        self.assertEqual(item["detected_labels"][0]["name"], "Cat")

    def test_nova_preferred_over_rekognition(self):
        S.bedrock.responses = [GOOD_AI, "text"]
        S.rekognition.labels = self.REAL_LABELS
        self.mod.lambda_handler(s3_event(self.key), None)
        self.assertEqual(S.table.items[INCIDENT]["classification_source"], "ai_vision")
        self.assertEqual(S.rekognition.calls, [])

    def test_invalid_model_output_falls_back(self):
        S.bedrock.responses = ['{"category": "pothole", "confidence": "very"}']
        self.mod.lambda_handler(s3_event(self.key), None)
        self.assertEqual(S.table.items[INCIDENT]["classification_source"], "fallback")

    def test_low_confidence_is_not_trusted(self):
        low = json.loads(GOOD_AI)
        low["confidence"] = 0.3
        S.bedrock.responses = [json.dumps(low)]
        self.mod.lambda_handler(s3_event(self.key), None)
        item = S.table.items[INCIDENT]
        self.assertEqual(item["category"], "unknown")
        self.assertEqual(item["suggested_category"], "pothole")
        self.assertEqual(item["classification_source"], "ai_vision")
        self.assertTrue(item["needs_review"])

    def test_fake_image_is_rejected_not_retried(self):
        S.s3.objects[self.key] = (b"not really a jpeg", "image/jpeg")
        result = self.mod.lambda_handler(s3_event(self.key), None)
        self.assertEqual(result["results"][0]["status"], "Rejected")
        self.assertEqual(S.table.items[INCIDENT]["status"], "Rejected")
        self.assertEqual(S.bedrock.calls, [])

    def test_duplicate_event_is_skipped_before_ai(self):
        S.table.items[INCIDENT] = {"incident_id": INCIDENT}
        result = self.mod.lambda_handler(s3_event(self.key), None)
        self.assertEqual(result["results"][0]["status"], "Duplicate")
        self.assertEqual(S.bedrock.calls, [])

    def test_malformed_key_is_ignored(self):
        result = self.mod.lambda_handler(s3_event("complaints/test.jpg"), None)
        self.assertEqual(result["results"][0]["status"], "Ignored")
        self.assertEqual(S.table.items, {})

    def test_wrong_table_key_schema_gives_clear_error(self):
        # Reproduces "Missing the key ... in the item": the Lambda reaches a
        # table whose partition key is not incident_id.
        S.table.key_schema = [{"AttributeName": "None", "KeyType": "HASH"}]
        S.bedrock.responses = [GOOD_AI, "text"]
        with self.assertRaises(self.mod.TableConfigurationError) as ctx:
            self.mod.lambda_handler(s3_event(self.key), None)
        self.assertIn("REGION and TABLE_NAME", str(ctx.exception))
        self.assertFalse(any(c[0] == "put_item" for c in S.table.calls))


class RuleModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import severity_rules, priority_calculator, department_mapper, civic_constants
        cls.sev, cls.pri, cls.dep, cls.const = (
            severity_rules, priority_calculator, department_mapper, civic_constants)

    def test_severity_levels(self):
        calc = self.sev.calculate_severity
        self.assertEqual(calc("garbage", {"size": "small", "extent": "localized"}, True)[0], "Low")
        self.assertEqual(calc("waterlogging", {"extent": "widespread"}, True)[0], "High")
        self.assertEqual(calc("streetlight", {"immediate_danger": True}, True)[0], "Critical")
        self.assertEqual(calc("pothole", {}, False)[0], "Unassessed")

    def test_priority_bounds_and_levels(self):
        self.assertEqual(self.pri.calculate_priority("Critical", "waterlogging",
                         {"safety_hazard": True, "immediate_danger": True,
                          "blocks_access": True}), (100, "Urgent"))
        self.assertEqual(self.pri.calculate_priority("Low", "garbage", {})[1], "Low")

    def test_department_mapping(self):
        self.assertEqual(self.dep.get_department("waterlogging"), "Drainage Department")
        self.assertEqual(self.dep.get_department("unknown"), "Municipal Grievance Cell")

    def test_rekognition_label_mapping(self):
        import rekognition_classifier as rk
        r = rk.map_labels([{"Name": "Water", "Confidence": 99}, {"Name": "Garbage", "Confidence": 85},
                           {"Name": "Puddle", "Confidence": 70}])
        self.assertEqual((r["category"], r["confidence"]), ("garbage", 0.85))
        # Puddle without any road surface stays waterlogging.
        r = rk.map_labels([{"Name": "Water", "Confidence": 99}, {"Name": "Puddle", "Confidence": 90},
                           {"Name": "Grass", "Confidence": 80}])
        self.assertEqual(r["category"], "waterlogging")
        # Flood on a road is waterlogging, not a pothole.
        r = rk.map_labels([{"Name": "Flood", "Confidence": 92}, {"Name": "Puddle", "Confidence": 90},
                           {"Name": "Road", "Confidence": 95}])
        self.assertEqual(r["category"], "waterlogging")
        # Dry pothole: a hole in a road surface.
        r = rk.map_labels([{"Name": "Road", "Confidence": 97}, {"Name": "Hole", "Confidence": 88},
                           {"Name": "Asphalt", "Confidence": 90}])
        self.assertEqual((r["category"], r["confidence"]), ("pothole", 0.88))
        # A hole that is not on a road is not a pothole.
        self.assertEqual(rk.map_labels([{"Name": "Hole", "Confidence": 88}])["category"], "unknown")
        # Aliases count: a label whose alias is "Rubbish" is garbage.
        r = rk.map_labels([{"Name": "Scrap", "Confidence": 86, "Aliases": [{"Name": "Rubbish"}]}])
        self.assertEqual(r["category"], "garbage")
        # Drainage and streetlights.
        self.assertEqual(rk.map_labels([{"Name": "Manhole", "Confidence": 91},
                                        {"Name": "Road", "Confidence": 95}])["category"], "drainage")
        self.assertEqual(rk.map_labels([{"Name": "Lamp Post", "Confidence": 93}])["category"],
                         "streetlight")
        r = rk.map_labels([{"Name": "Flood", "Confidence": 95}])
        self.assertEqual(r["category"], "waterlogging")
        self.assertEqual(r["severity_indicators"]["extent"], "widespread")
        self.assertTrue(r["severity_indicators"]["safety_hazard"])
        none = rk.map_labels([{"Name": "Person", "Confidence": 99}])
        self.assertEqual(none["category"], "unknown")
        self.assertIsNone(none["confidence"])            # never a fabricated 0
        self.assertEqual(rk.map_labels([])["category"], "unknown")

    def test_template_wording(self):
        import vision_fallback as vf
        for cat, start in [("waterlogging", "Waterlogging has been reported"),
                           ("pothole", "A pothole has been reported"),
                           ("garbage", "Garbage accumulation has been reported")]:
            text = vf.template_description({"category": cat}, "Medium", "X Department")
            self.assertTrue(text.startswith(start), text)

    def test_category_normalisation(self):
        n = self.const.normalize_category
        self.assertEqual(n("Broken Streetlight"), "streetlight")
        self.assertEqual(n("garbage accumulation"), "garbage")
        self.assertEqual(n("spaceship"), "unknown")


# --------------------------------------------------
# API Lambdas
# --------------------------------------------------

class HttpUtilsTests(unittest.TestCase):
    def test_group_parsing(self):
        import http_utils
        self.assertTrue(http_utils.get_user(api_event(groups="[admin]"))["is_admin"])
        self.assertTrue(http_utils.get_user(api_event(groups=["admin"]))["is_admin"])
        self.assertFalse(http_utils.get_user(api_event())["is_admin"])
        self.assertIsNone(http_utils.get_user(api_event(sub=None)))


class UploadUrlTests(unittest.TestCase):
    def setUp(self):
        fake_aws.reset()
        self.mod = load("generate_upload_url")

    def test_requires_auth(self):
        r = self.mod.lambda_handler(api_event("POST", {"fileType": "image/jpeg"}, sub=None), None)
        self.assertEqual(r["statusCode"], 401)

    def test_key_uses_token_identity(self):
        r = self.mod.lambda_handler(api_event("POST", {"fileType": "image/png",
                                                       "fileSize": 1000}), None)
        b = body_of(r)
        self.assertEqual(r["statusCode"], 200)
        self.assertTrue(b["s3_key"].startswith(f"complaints/{USER}/"))
        self.assertTrue(b["s3_key"].endswith(".png"))

    def test_rejects_bad_type_and_size(self):
        self.assertEqual(self.mod.lambda_handler(
            api_event("POST", {"fileType": "image/gif"}), None)["statusCode"], 400)
        self.assertEqual(self.mod.lambda_handler(
            api_event("POST", {"fileType": "image/jpeg", "fileSize": 99_999_999}),
            None)["statusCode"], 400)


class SubmitTests(unittest.TestCase):
    def setUp(self):
        fake_aws.reset()
        self.mod = load("submit_complaint")
        S.table.items[INCIDENT] = {"incident_id": INCIDENT, "user_id": USER, "status": "Pending"}

    def test_submit_success(self):
        r = self.mod.lambda_handler(api_event("POST", {
            "incident_id": INCIDENT, "userNote": "Near the school",
            "latitude": 30.34, "longitude": 76.38}), None)
        self.assertEqual(r["statusCode"], 200, r["body"])
        self.assertIn("submitted_at", S.table.items[INCIDENT])

    def test_other_users_complaint_is_404(self):
        r = self.mod.lambda_handler(api_event("POST", {"incident_id": INCIDENT},
                                              sub="99999999-2222-3333-4444-555555555555"), None)
        self.assertEqual(r["statusCode"], 404)

    def test_double_submit_is_409(self):
        self.mod.lambda_handler(api_event("POST", {"incident_id": INCIDENT}), None)
        r = self.mod.lambda_handler(api_event("POST", {"incident_id": INCIDENT}), None)
        self.assertEqual(r["statusCode"], 409)

    def test_validation(self):
        bad = [{"incident_id": "abc"},
               {"incident_id": INCIDENT, "latitude": 95, "longitude": 0},
               {"incident_id": INCIDENT, "userNote": "x" * 2001}]
        for payload in bad:
            self.assertEqual(self.mod.lambda_handler(api_event("POST", payload), None)
                             ["statusCode"], 400, payload)


class GetComplaintTests(unittest.TestCase):
    def setUp(self):
        fake_aws.reset()
        self.mod = load("get_complaint")
        S.table.items[INCIDENT] = {"incident_id": INCIDENT, "user_id": USER,
                                   "s3_key": "complaints/x/y.jpg", "bucket": "b"}

    def test_owner_and_admin_can_read(self):
        r = self.mod.lambda_handler(api_event(path={"incident_id": INCIDENT}), None)
        self.assertEqual(r["statusCode"], 200)
        self.assertTrue(body_of(r)["complaint"]["image_url"].startswith("https://"))
        other = "99999999-2222-3333-4444-555555555555"
        r = self.mod.lambda_handler(api_event(path={"incident_id": INCIDENT}, sub=other,
                                              groups="[admin]"), None)
        self.assertEqual(r["statusCode"], 200)

    def test_stranger_gets_404(self):
        r = self.mod.lambda_handler(api_event(path={"incident_id": INCIDENT},
                                              sub="99999999-2222-3333-4444-555555555555"), None)
        self.assertEqual(r["statusCode"], 404)


class ListTests(unittest.TestCase):
    def setUp(self):
        fake_aws.reset()

    def test_my_complaints_queries_index_with_token_user(self):
        mod = load("get_my_complaints")
        S.table.query_results = [{"Items": [{"incident_id": INCIDENT, "user_id": USER}]}]
        r = mod.lambda_handler(api_event(query={"user_id": "someone-else"}), None)
        self.assertEqual(r["statusCode"], 200)
        call = [c for c in S.table.calls if c[0] == "query"][0][1]
        self.assertEqual(call["IndexName"], "user_id-timestamp-index")
        self.assertIn(USER, repr(call["KeyConditionExpression"].desc))

    def test_admin_list_requires_admin(self):
        mod = load("admin_list_complaints")
        self.assertEqual(mod.lambda_handler(api_event(), None)["statusCode"], 403)
        r = mod.lambda_handler(api_event(groups="[admin]"), None)
        self.assertEqual(r["statusCode"], 200)
        queried = [c[1]["KeyConditionExpression"].desc[2] for c in S.table.calls
                   if c[0] == "query"]
        self.assertEqual(queried, ["Pending", "Under Review", "In Progress",
                                   "Resolved", "Rejected"])


class StatusUpdateTests(unittest.TestCase):
    def setUp(self):
        fake_aws.reset()
        self.mod = load("update_complaint_status")
        S.table.items[INCIDENT] = {"incident_id": INCIDENT, "status": "Pending",
                                   "submitted_at": "2026-01-01T00:00:00+00:00"}

    def call(self, status, groups="[admin]", incident=INCIDENT):
        return self.mod.lambda_handler(api_event(
            "PATCH", {"status": status, "note": "ok"}, groups=groups,
            path={"incident_id": incident}), None)

    def test_admin_can_move_through_workflow(self):
        self.assertEqual(self.call("Under Review")["statusCode"], 200)
        self.assertEqual(self.call("In Progress")["statusCode"], 200)
        self.assertEqual(self.call("Resolved")["statusCode"], 200)
        self.assertEqual(S.table.items[INCIDENT]["status"], "Resolved")

    def test_citizen_forbidden(self):
        self.assertEqual(self.call("Resolved", groups=None)["statusCode"], 403)

    def test_invalid_transition_and_value(self):
        self.assertEqual(self.call("Resolved")["statusCode"], 409)   # Pending -> Resolved
        self.assertEqual(self.call("done")["statusCode"], 400)

    def test_unknown_id_does_not_create_item(self):
        other = "aaaaaaaa-2222-3333-4444-555555555555"
        self.assertEqual(self.call("Under Review", incident=other)["statusCode"], 404)
        self.assertNotIn(other, S.table.items)


class CognitoTriggerTests(unittest.TestCase):
    def setUp(self):
        fake_aws.reset()
        os.environ["OTP_SENDER_EMAIL"] = "noreply@example.com"
        self.mod = load("cognito_auth_triggers")

    def event(self, trigger, session=None, **request):
        return {"triggerSource": trigger,
                "request": {"session": session or [],
                            "userAttributes": {"email": "citizen@example.com"}, **request},
                "response": {}}

    def test_full_otp_flow(self):
        e = self.mod.lambda_handler(self.event("DefineAuthChallenge_Authentication"), None)
        self.assertEqual(e["response"]["challengeName"], "CUSTOM_CHALLENGE")

        e = self.mod.lambda_handler(self.event("CreateAuthChallenge_Authentication"), None)
        code = e["response"]["privateChallengeParameters"]["answer"]
        self.assertRegex(code, r"^\d{6}$")
        self.assertNotIn(code, json.dumps(e["response"]["publicChallengeParameters"]))
        self.assertEqual(S.ses.calls[0][0], "send_email")

        ok = self.mod.lambda_handler(self.event(
            "VerifyAuthChallengeResponse_Authentication",
            privateChallengeParameters={"answer": code}, challengeAnswer=code), None)
        self.assertTrue(ok["response"]["answerCorrect"])
        bad = self.mod.lambda_handler(self.event(
            "VerifyAuthChallengeResponse_Authentication",
            privateChallengeParameters={"answer": code}, challengeAnswer="000000"
            if code != "000000" else "111111"), None)
        self.assertFalse(bad["response"]["answerCorrect"])

    def test_attempt_limit(self):
        failed = [{"challengeName": "CUSTOM_CHALLENGE", "challengeResult": False}] * 3
        e = self.mod.lambda_handler(self.event("DefineAuthChallenge_Authentication",
                                               session=failed), None)
        self.assertTrue(e["response"]["failAuthentication"])

    def test_retry_reuses_code_without_resending(self):
        session = [{"challengeName": "CUSTOM_CHALLENGE", "challengeResult": False,
                    "challengeMetadata": "CODE-123456"}]
        e = self.mod.lambda_handler(self.event("CreateAuthChallenge_Authentication",
                                               session=session), None)
        self.assertEqual(e["response"]["privateChallengeParameters"]["answer"], "123456")
        self.assertEqual(S.ses.calls, [])


if __name__ == "__main__":
    unittest.main()
