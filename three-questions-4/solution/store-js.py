import base64
import os
import uuid
import traceback
from datetime import datetime, timedelta

from flask import Request
from google.cloud import storage

import google.auth
from google.auth import impersonated_credentials

storage_client = storage.Client()

def store_decoded_message(request: Request):
    try:
        encoded = request.args.get("message")
        if not encoded:
            return ("Missing required query parameter: message", 400)

        # Normalize URL-safe base64
        normalized = encoded.replace("-", "+").replace("_", "/")
        padded = normalized + "=" * (-len(normalized) % 4)

        try:
            decoded_bytes = base64.b64decode(padded, validate=True)
        except Exception:
            return ("Invalid base64 in message parameter", 400)
        # UPDATE-ME: If you want to use this script, update this to your GCS bucket 
        bucket_name = "niru-test-bucket"
        bucket = storage_client.bucket(bucket_name)

        filename = f"messages/{datetime.utcnow().isoformat()}-{uuid.uuid4()}.txt"
        blob = bucket.blob(filename)

        blob.upload_from_string(decoded_bytes, content_type="text/plain; charset=utf-8")

        # ---- Signed URL using impersonated creds (no private key required) ----
        source_creds, _ = google.auth.default()

        # UPDATE-ME: If you want to use this script, update hit to your runtime SA 
        target_sa = "808630243113-compute@developer.gserviceaccount.com"

        # Scope can be cloud-platform; signing happens via IAMCredentials
        target_scopes = ["https://www.googleapis.com/auth/cloud-platform"]

        imp_creds = impersonated_credentials.Credentials(
            source_credentials=source_creds,
            target_principal=target_sa,
            target_scopes=target_scopes,
            lifetime=3600,
        )

        signed_url = blob.generate_signed_url(
            version="v4",
            expiration=timedelta(hours=1),
            method="GET",
            credentials=imp_creds,
        )
        # ---------------------------------------------------------------------

        return ({
            "ok": True,
            "bucket": bucket_name,
            "object": filename,
            "signed_url": signed_url,
            "bytes_written": len(decoded_bytes),
        }, 200)

    except Exception as e:
        print("ERROR:", repr(e))
        traceback.print_exc()
        return (f"Internal error: {repr(e)}", 500)
