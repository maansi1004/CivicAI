# CivicAI — AI-Powered Civic Issue Reporting & Management

CivicAI lets citizens report civic issues (potholes, garbage, waterlogging, drainage,
broken streetlights, damaged public infrastructure) by uploading a photo. AWS services
classify the photo with **Amazon Rekognition**, route the complaint to the responsible
municipal department, and let citizens track it while administrators manage it.

**Live demo:** https://main.d302j2ih4fviad.amplifyapp.com/

**Source code:** https://github.com/maansi1004/CivicAI

## Features

- Passwordless sign-in with a 6-digit email code (Amazon Cognito + Amazon SES)
- Photo upload straight to private S3 storage using presigned URLs
- Automatic classification with Amazon Rekognition label detection, mapped to issue
  categories by rules (for example, *Puddle* on *Tar* = a water-filled pothole)
- Department routing and priority score for every complaint
- Citizen dashboard: report an issue, track complaints, status timeline
- Admin dashboard: all complaints, filters, search, status updates, analytics, CSV export
- Role-based access: admins are members of the Cognito `admin` group, checked on the server
- Every result is labelled with how it was produced; unrecognised photos go to manual review

## Architecture

```
GitHub (main branch) ── AWS Amplify Hosting (build + deploy on every push)
                                │
Browser (React + Vite app served by Amplify)
  ├── Cognito user pool ── Lambda auth trigger ── SES (sign-in codes)
  ├── API Gateway HTTP API (JWT authorizer) ── 6 Lambda functions ── DynamoDB
  └── S3 images bucket (presigned PUT)
          └── upload event ── Lambda process_image ── Amazon Rekognition
                                     └── DynamoDB
All functions log to CloudWatch; each has its own least-privilege IAM role.
```

## AWS services (region ap-southeast-2)

| Service | Used for |
| --- | --- |
| Amazon S3 | Complaint photos (private) |
| AWS Lambda | 8 Python 3.12 functions + 1 shared layer |
| Amazon API Gateway | HTTP API, 6 routes, Cognito JWT authorizer, throttling |
| Amazon DynamoDB | `civicai-complaints` table with 2 global secondary indexes |
| Amazon Cognito | User pool, email OTP sign-in, `admin` group |
| Amazon SES | Sends sign-in codes |
| Amazon Rekognition | `DetectLabels` image classification |
| AWS Amplify Hosting | Builds and hosts the React frontend from GitHub over HTTPS |
| Amazon CloudWatch | Logs and metrics for every function |
| AWS IAM | One least-privilege role per function |

## API

All routes require `Authorization: Bearer <Cognito ID token>`.

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| POST | `/upload-url` | Citizen | Presigned S3 upload URL |
| POST | `/complaints` | Owner | Submit the complaint with note and location |
| GET | `/complaints/my` | Citizen | Own complaints |
| GET | `/complaints/{incident_id}` | Owner or admin | Complaint details and photo |
| GET | `/admin/complaints` | Admin | All complaints with filters |
| PATCH | `/admin/complaints/{incident_id}/status` | Admin | Update status |

Status workflow: Pending → Under Review → In Progress → Resolved (or Rejected).

## Project structure

```
backend/
  functions/
    process_image/            S3 upload -> validate -> Rekognition -> save complaint
    generate_upload_url/      POST  /upload-url
    submit_complaint/         POST  /complaints
    get_my_complaints/        GET   /complaints/my
    get_complaint/            GET   /complaints/{incident_id}
    admin_list_complaints/    GET   /admin/complaints
    update_complaint_status/  PATCH /admin/complaints/{incident_id}/status
    cognito_auth_triggers/    Cognito email OTP (create / send / verify code)
  layers/shared/python/       shared constants, auth helpers, data access
  tests/                      unit tests (no AWS account needed)
src/                          React frontend (pages, components, services)
model/                        YOLOv8 training results (experimental, not used in production)
```

## Lambda configuration

Each function reads its settings from environment variables:

| Variable | Meaning |
| --- | --- |
| `REGION` | `ap-southeast-2` |
| `TABLE_NAME` | `civicai-complaints` |
| `BUCKET_NAME` | the complaint images bucket |
| `CORS_ORIGINS` | allowed website origins (the Amplify URL) |
| `ADMIN_GROUP` | `admin` |
| `REKOGNITION_ENABLED`, `REKOGNITION_MIN_LABEL_CONFIDENCE` | Rekognition settings (`process_image`) |
| `AI_ENABLED` | `false` — the code also contains an optional Amazon Bedrock path, which is disabled |
| `OTP_SENDER_EMAIL` | SES-verified sender (`cognito_auth_triggers`) |

Runtime: Python 3.12, handler `lambda_function.lambda_handler`, with the shared layer
attached. No third-party packages are needed (boto3 is included in the Lambda runtime).

## Frontend deployment (AWS Amplify)

The frontend is hosted on **AWS Amplify Hosting**, connected to this GitHub repository:

1. Amplify app connected to `maansi1004/CivicAI`, branch `main`.
2. Build settings detected automatically for Vite: `npm run build`, output folder `dist`.
3. Environment variables set in the Amplify console (not stored in the repo):

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | API Gateway invoke URL |
| `VITE_COGNITO_REGION` | `ap-southeast-2` |
| `VITE_COGNITO_CLIENT_ID` | Cognito app client ID |
| `VITE_ADMIN_GROUP` | `admin` |

4. Every `git push` to `main` rebuilds and redeploys the site automatically.
5. The Amplify domain is allowed in the API Gateway CORS settings, the photo bucket's CORS rule
   and each Lambda's `CORS_ORIGINS`.

The app uses hash-based routes (`/#/...`), so no Amplify rewrite rules are needed.

## Run the frontend locally

```bash
cp .env.example .env      # Windows: copy .env.example .env
# fill in VITE_API_BASE_URL and VITE_COGNITO_CLIENT_ID
npm install
npm run dev               # http://localhost:5173
```

## Run the backend tests

```bash
python -m unittest discover -s backend/tests -v
```

The tests use in-memory fakes of S3, DynamoDB, Rekognition and SES, so no AWS account
is needed.

## Security

- Identity comes only from the verified Cognito token; user IDs sent by the browser are ignored
- Admin APIs check membership of the `admin` group (HTTP 403 otherwise)
- S3 Block Public Access on; photos uploaded and viewed only via 5-minute presigned URLs
- CORS limited to the app's own origins; API throttled to 20 requests/second
- Sign-in codes, tokens and presigned URLs are never logged

## Tech stack

React 19 · Vite · Python 3.12 · AWS Lambda · API Gateway · DynamoDB · S3 · Cognito ·
SES · Rekognition · Amplify Hosting · CloudWatch · IAM
