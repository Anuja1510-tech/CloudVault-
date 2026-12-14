# CloudVault — AWS S3 File Storage

A beginner-friendly Flask application that uploads, lists, downloads and deletes files in a private Amazon S3 bucket.

## Requirements

- Python 3.10+
- An AWS account
- AWS CLI configured with credentials for an IAM identity that has access to the project bucket
- A private S3 bucket in a region you choose

## 1. Create a virtual environment

### Windows PowerShell
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2. Configure AWS credentials

Install the AWS CLI, then configure it with an IAM user or role intended for development:

```bash
aws configure
```

Use your chosen region (for example, `ap-south-1`). Do not paste access keys into source code or commit them to GitHub. Prefer temporary credentials or IAM Identity Center where available.

## 3. Create an S3 bucket

In the AWS Console:
1. Open S3 and choose **Create bucket**.
2. Choose a globally unique bucket name.
3. Choose your region (for example, Asia Pacific — Mumbai `ap-south-1`).
4. Keep **Block all public access** enabled.
5. Leave object ownership and encryption at their secure defaults.
6. Create the bucket.

Give your development IAM identity only the permissions needed for this bucket. A starting policy for this learning project is below; replace `YOUR_BUCKET_NAME`:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListProjectBucket",
      "Effect": "Allow",
      "Action": ["s3:ListBucket"],
      "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME"
    },
    {
      "Sid": "ManageProjectObjects",
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME/*"
    }
  ]
}
```

For production, review and narrow permissions further. Never use root-account access keys.

## 4. Set environment variables

Copy `.env.example` to `.env` and set your bucket name and a long random Flask secret.

The app uses the standard AWS credential chain (for example, credentials configured by the AWS CLI). Do not put AWS access keys in `.env`.

Optional environment variables:

- `MAX_UPLOAD_MB` — upload size limit in megabytes (default: `16`)
- `AWS_REGION` — bucket region (default: `ap-south-1`)

## 5. Run the application

```bash
python -m flask --app app run --debug
```

Open http://127.0.0.1:5000 in your browser.

## Features

- Upload a file to S3
- List objects in the bucket
- Download using a 60-second pre-signed URL
- Delete an object
- Private bucket; no public-read access is required
- Search and sort files
- Storage usage summary
- Server-side S3 encryption and secure download filenames
- CSRF protection for upload and delete requests
- Drag-and-drop uploads and a responsive interface
- `/health` endpoint for deployment monitoring

## Important security and cost notes

- This is a learning/demo project, not production-ready. It has no user login, per-user isolation, malware scanning, or CSRF protection.
- The 16 MB limit is enforced by Flask; production deployments also need request-size limits at the proxy/load-balancer layer.
- The development server and `debug=True` are for local development only. Never expose this debug server to the public internet.
- S3 storage, requests, data transfer, and other AWS services may incur charges. Check current AWS pricing, set a billing budget/alert, and delete test objects and the bucket when finished.
- Keep the bucket private and credentials out of source control.
