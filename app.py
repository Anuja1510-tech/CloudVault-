import os
import secrets
import uuid
from urllib.parse import quote

import boto3
from botocore.exceptions import ClientError, BotoCoreError
from dotenv import load_dotenv
from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.utils import secure_filename

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")
if not app.secret_key:
    app.secret_key = "change-this-before-deployment"

BUCKET_NAME = os.getenv("S3_BUCKET_NAME")
AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
try:
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "16"))
except ValueError:
    MAX_UPLOAD_MB = 16
if MAX_UPLOAD_MB < 1:
    MAX_UPLOAD_MB = 16
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

s3 = boto3.client("s3", region_name=AWS_REGION)


def get_objects():
    """Return files in the configured private S3 bucket."""
    if not BUCKET_NAME:
        raise RuntimeError("S3_BUCKET_NAME is not configured.")
    objects = []
    continuation_token = None

    while True:
        params = {"Bucket": BUCKET_NAME}
        if continuation_token:
            params["ContinuationToken"] = continuation_token
        response = s3.list_objects_v2(**params)
        objects.extend(response.get("Contents", []))
        if not response.get("IsTruncated"):
            break
        continuation_token = response.get("NextContinuationToken")

    return sorted(objects, key=lambda item: item["LastModified"], reverse=True)


def display_name(object_key):
    """Return the original-looking name stored after the upload UUID."""
    return object_key.split("_", 1)[-1]


def get_csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def validate_csrf():
    submitted = request.form.get("_csrf_token")
    if not submitted or not secrets.compare_digest(submitted, session.get("csrf_token", "")):
        abort(403)


@app.route("/")
def index():
    search = request.args.get("q", "").strip().lower()
    sort = request.args.get("sort", "newest")
    try:
        objects = get_objects()
        if search:
            objects = [
                obj for obj in objects
                if search in display_name(obj["Key"]).lower()
            ]
        if sort == "oldest":
            objects = sorted(objects, key=lambda item: item["LastModified"])
        elif sort == "largest":
            objects = sorted(objects, key=lambda item: item["Size"], reverse=True)
        elif sort == "name":
            objects = sorted(objects, key=lambda item: display_name(item["Key"]).lower())
        else:
            objects = sorted(objects, key=lambda item: item["LastModified"], reverse=True)

        total_size = sum(obj["Size"] for obj in objects)
        return render_template(
            "index.html",
            objects=objects,
            bucket=BUCKET_NAME,
            max_upload_mb=MAX_UPLOAD_MB,
            search=search,
            sort=sort,
            total_size=total_size,
            csrf_token=get_csrf_token(),
        )
    except (ClientError, BotoCoreError, RuntimeError) as error:
        app.logger.exception("Could not list S3 objects")
        flash(f"Could not connect to S3: {error}", "error")
        return render_template(
            "index.html",
            objects=[],
            bucket=BUCKET_NAME,
            max_upload_mb=MAX_UPLOAD_MB,
            search=search,
            sort=sort,
            total_size=0,
            csrf_token=get_csrf_token(),
        )


@app.post("/upload")
def upload():
    validate_csrf()
    uploaded_file = request.files.get("file")
    if not uploaded_file or not uploaded_file.filename:
        flash("Choose a file before uploading.", "error")
        return redirect(url_for("index"))

    if not BUCKET_NAME:
        flash("Set S3_BUCKET_NAME in your environment first.", "error")
        return redirect(url_for("index"))

    safe_name = secure_filename(uploaded_file.filename)
    if not safe_name:
        flash("That filename is not valid.", "error")
        return redirect(url_for("index"))

    # A unique key prevents two files with the same name overwriting each other.
    object_key = f"{uuid.uuid4().hex}_{safe_name}"
    try:
        s3.upload_fileobj(
            uploaded_file,
            BUCKET_NAME,
            object_key,
            ExtraArgs={
                "ContentType": uploaded_file.mimetype or "application/octet-stream",
                "ServerSideEncryption": "AES256",
                "Metadata": {"original-name": safe_name[:100]},
            },
        )
        flash(f"Uploaded {safe_name} successfully.", "success")
    except (ClientError, BotoCoreError) as error:
        app.logger.exception("S3 upload failed")
        flash(f"Upload failed: {error}", "error")
    return redirect(url_for("index"))


@app.get("/download/<path:object_key>")
def download(object_key):
    if not BUCKET_NAME:
        flash("Set S3_BUCKET_NAME in your environment first.", "error")
        return redirect(url_for("index"))
    try:
        filename = display_name(object_key)
        # Short-lived URL; the bucket itself remains private.
        signed_url = s3.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": BUCKET_NAME,
                "Key": object_key,
                "ResponseContentDisposition": f"attachment; filename*=UTF-8''{quote(filename)}",
            },
            ExpiresIn=60,
        )
        return redirect(signed_url)
    except (ClientError, BotoCoreError) as error:
        app.logger.exception("Could not create download link")
        flash(f"Download failed: {error}", "error")
        return redirect(url_for("index"))


@app.post("/delete/<path:object_key>")
def delete(object_key):
    validate_csrf()
    if not BUCKET_NAME:
        flash("Set S3_BUCKET_NAME in your environment first.", "error")
        return redirect(url_for("index"))
    try:
        s3.delete_object(Bucket=BUCKET_NAME, Key=object_key)
        flash(f"Deleted {display_name(object_key)}.", "success")
    except (ClientError, BotoCoreError) as error:
        app.logger.exception("S3 delete failed")
        flash(f"Delete failed: {error}", "error")
    return redirect(url_for("index"))


@app.errorhandler(413)
def too_large(_error):
    flash(f"File is too large. The maximum upload size is {MAX_UPLOAD_MB} MB.", "error")
    return redirect(url_for("index"))


@app.get("/health")
def health():
    if not BUCKET_NAME:
        return {"status": "not_configured"}, 503
    try:
        s3.head_bucket(Bucket=BUCKET_NAME)
        return {"status": "ok", "bucket": BUCKET_NAME}
    except (ClientError, BotoCoreError):
        app.logger.exception("S3 health check failed")
        return {"status": "unavailable"}, 503


if __name__ == "__main__":
    # Local development only. Use a production WSGI server when deploying.
    app.run(host="127.0.0.1", port=5000, debug=True)
