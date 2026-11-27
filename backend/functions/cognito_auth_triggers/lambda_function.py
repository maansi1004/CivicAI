"""
CivicAI — Cognito custom-auth OTP triggers (one Lambda, four triggers).

Attach this single function to the Cognito User Pool triggers:
    Pre sign-up                       -> PreSignUp_SignUp
    Define auth challenge             -> DefineAuthChallenge_Authentication
    Create auth challenge             -> CreateAuthChallenge_Authentication
    Verify auth challenge response    -> VerifyAuthChallengeResponse_Authentication

Flow (passwordless email OTP, works on the Cognito Lite tier):
    1. Frontend SignUp(email, name, random password) — ignored if user exists.
    2. Frontend InitiateAuth(CUSTOM_AUTH, USERNAME=email).
    3. This Lambda emails a 6-digit code via Amazon SES.
    4. Frontend RespondToAuthChallenge(ANSWER=code) -> Cognito issues JWTs.

The OTP is generated with `secrets`, compared in constant time, limited
to MAX_ATTEMPTS per session, and is NEVER logged or returned to clients.

Environment variables:
    OTP_CHANNEL        email (default) | sms
    OTP_SENDER_EMAIL   verified SES identity (required for email)
    REGION             SES/SNS region (defaults to the Lambda's region)
    MAX_ATTEMPTS       default 3
"""

import hmac
import json
import logging
import os
import secrets

import boto3

REGION = os.environ.get("REGION") or os.environ.get("AWS_REGION") or "ap-southeast-2"
OTP_CHANNEL = os.environ.get("OTP_CHANNEL", "email").lower()
OTP_SENDER_EMAIL = os.environ.get("OTP_SENDER_EMAIL", "")
MAX_ATTEMPTS = int(os.environ.get("MAX_ATTEMPTS", "3"))

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

_ses = None
_sns = None


def _log(event_name, **fields):
    logger.info(json.dumps({"event": event_name, **fields}))


# --------------------------------------------------
# Pre sign-up
# --------------------------------------------------

def pre_sign_up(event):
    attrs = event["request"].get("userAttributes", {})
    name = attrs.get("name", "")
    if len(name) > 100:
        raise Exception("Name is too long")
    # Ownership of the email/phone is proven by the OTP at every login.
    event["response"]["autoConfirmUser"] = True
    if "email" in attrs:
        event["response"]["autoVerifyEmail"] = True
    if "phone_number" in attrs and OTP_CHANNEL == "sms":
        event["response"]["autoVerifyPhone"] = True
    return event


# --------------------------------------------------
# Define auth challenge
# --------------------------------------------------

def define_auth_challenge(event):
    session = event["request"].get("session", [])
    response = event["response"]

    if event["request"].get("userNotFound"):
        response.update(issueTokens=False, failAuthentication=True)
        return event

    if session and session[-1].get("challengeName") == "CUSTOM_CHALLENGE" \
            and session[-1].get("challengeResult") is True:
        response.update(issueTokens=True, failAuthentication=False)
    elif len(session) >= MAX_ATTEMPTS:
        response.update(issueTokens=False, failAuthentication=True)
    else:
        response.update(
            challengeName="CUSTOM_CHALLENGE",
            issueTokens=False,
            failAuthentication=False,
        )
    return event


# --------------------------------------------------
# Create auth challenge
# --------------------------------------------------

def _send_email(address, code):
    global _ses
    if not OTP_SENDER_EMAIL:
        raise Exception("OTP_SENDER_EMAIL is not configured")
    _ses = _ses or boto3.client("ses", region_name=REGION)
    _ses.send_email(
        Source=OTP_SENDER_EMAIL,
        Destination={"ToAddresses": [address]},
        Message={
            "Subject": {"Data": "Your CivicAI sign-in code"},
            "Body": {"Text": {"Data": (
                f"Your CivicAI verification code is {code}.\n\n"
                "It expires in a few minutes. If you did not try to sign in, "
                "you can ignore this email."
            )}},
        },
    )


def _send_sms(phone, code):
    global _sns
    _sns = _sns or boto3.client("sns", region_name=REGION)
    _sns.publish(
        PhoneNumber=phone,
        Message=f"Your CivicAI verification code is {code}.",
        MessageAttributes={"AWS.SNS.SMS.SMSType": {
            "DataType": "String", "StringValue": "Transactional"}},
    )


def _mask(address):
    if "@" in address:
        name, domain = address.split("@", 1)
        return f"{name[:2]}***@{domain}"
    return f"***{address[-4:]}"


def create_auth_challenge(event):
    session = event["request"].get("session", [])
    attrs = event["request"].get("userAttributes", {})

    # Re-use the code for retries within the same sign-in session so the
    # user is not sent a new code after each typo.
    code = None
    if session and session[-1].get("challengeMetadata", "").startswith("CODE-"):
        code = session[-1]["challengeMetadata"][len("CODE-"):]

    destination = attrs.get("phone_number") if OTP_CHANNEL == "sms" else attrs.get("email")
    if not destination:
        raise Exception(f"User has no {OTP_CHANNEL} attribute for OTP delivery")

    if code is None:
        code = f"{secrets.randbelow(1_000_000):06d}"
        if OTP_CHANNEL == "sms":
            _send_sms(destination, code)
        else:
            _send_email(destination, code)
        _log("otp_sent", channel=OTP_CHANNEL, destination=_mask(destination))

    event["response"]["publicChallengeParameters"] = {
        "destination": _mask(destination),
        "channel": OTP_CHANNEL,
    }
    # Private parameters and metadata stay inside Cognito.
    event["response"]["privateChallengeParameters"] = {"answer": code}
    event["response"]["challengeMetadata"] = f"CODE-{code}"
    return event


# --------------------------------------------------
# Verify auth challenge response
# --------------------------------------------------

def verify_auth_challenge(event):
    expected = event["request"].get("privateChallengeParameters", {}).get("answer", "")
    answer = str(event["request"].get("challengeAnswer", "")).strip()
    event["response"]["answerCorrect"] = bool(expected) and hmac.compare_digest(
        expected.encode(), answer.encode()
    )
    return event


HANDLERS = {
    "PreSignUp_SignUp": pre_sign_up,
    "DefineAuthChallenge_Authentication": define_auth_challenge,
    "CreateAuthChallenge_Authentication": create_auth_challenge,
    "VerifyAuthChallengeResponse_Authentication": verify_auth_challenge,
}


def lambda_handler(event, context):
    trigger = event.get("triggerSource")
    handler = HANDLERS.get(trigger)
    if handler is None:
        _log("trigger_ignored", trigger=trigger)
        return event
    return handler(event)
