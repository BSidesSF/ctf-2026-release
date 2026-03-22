import json
from google.cloud import storage
from flask import Request

storage_client = storage.Client()
# UPDATE-ME: If you want to use this script, update this to your GCS bucket 
BUCKET_NAME = "niru-test-bucket"

def pop_most_recent_file(request: Request):
    """
    Fetch the most recently created object in the bucket,
    return its contents, then delete it.
    Optional query param:
      - prefix: limit search to a prefix (e.g. messages/)
    """
    try:
        prefix = request.args.get("prefix")

        latest_blob = None
        latest_time = None

        # Scan bucket for newest object
        for blob in storage_client.list_blobs(BUCKET_NAME, prefix=prefix):
            if blob.time_created is None:
                continue

            if latest_time is None or blob.time_created > latest_time:
                latest_time = blob.time_created
                latest_blob = blob

        if latest_blob is None:
            return (json.dumps({
                "ok": False,
                "error": "No objects found",
                "bucket": BUCKET_NAME,
                "prefix": prefix
            }), 404, {"Content-Type": "application/json"})

        # Download contents
        contents = latest_blob.download_as_bytes()

        # Save metadata before deletion
        response_payload = {
            "ok": True,
            "bucket": BUCKET_NAME,
            "object": latest_blob.name,
            "size": latest_blob.size,
            "time_created": latest_blob.time_created.isoformat() if latest_blob.time_created else None,
            "contents": contents.decode("utf-8", errors="replace")
        }

        # Delete the object
        latest_blob.delete()

        return (json.dumps(response_payload), 200, {"Content-Type": "application/json"})

    except Exception as e:
        import traceback
        print("ERROR:", repr(e))
        traceback.print_exc()
        return (json.dumps({
            "ok": False,
            "error": repr(e)
        }), 500, {"Content-Type": "application/json"})
