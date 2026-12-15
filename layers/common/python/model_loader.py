import os
import boto3

s3_client = boto3.client("s3")

def get_model(model_key):
    bucket = os.environ["AI_MODELS_BUCKET"]

    local_path = os.path.join(
        "/tmp",
        model_key
    )

    os.makedirs(
        os.path.dirname(local_path),
        exist_ok=True
    )

    if not os.path.exists(local_path):
        s3_client.download_file(
            bucket,
            model_key,
            local_path
        )

    return local_path