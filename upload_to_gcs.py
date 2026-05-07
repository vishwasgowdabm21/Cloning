import sys
import os
from google.cloud import storage

def upload_file(bucket_name, source_file_name, destination_blob_name):
    """Uploads a file to the bucket."""
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(destination_blob_name)

    print(f"Uploading {source_file_name} to {bucket_name}/{destination_blob_name}...")
    blob.upload_from_filename(source_file_name)

    if os.getenv("UPLOAD_PUBLIC", "").lower() in {"1", "true", "yes"}:
        try:
            blob.make_public()
            print(f"File published at: {blob.public_url}")
        except Exception as e:
            print(f"Warning: Could not make public. Error: {e}")
    else:
        print(f"Stored at: gs://{bucket_name}/{destination_blob_name}")

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python3 upload_to_gcs.py <bucket_name> <source_file> <dest_blob>")
        sys.exit(1)
    upload_file(sys.argv[1], sys.argv[2], sys.argv[3])
