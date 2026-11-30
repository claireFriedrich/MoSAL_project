import boto3
import os

BUCKET_NAME = "empatica-us-east-1-prod-data"
PREFIX = "v2/3341/"
LOCAL_DIR = os.path.expanduser("~/Documents/MOSAL-project/data")

s3_resource = boto3.resource('s3')
bucket = s3_resource.Bucket(BUCKET_NAME)
bucket.objects.all()
for my_bucket_object in bucket.objects.filter(Prefix = PREFIX):
    print(my_bucket_object.key)

s3 = boto3.client("s3")

paginator = s3.get_paginator("list_objects_v2")
count = 0

for page in paginator.paginate(Bucket=BUCKET_NAME, Prefix=PREFIX):
    for obj in page.get("Contents", []):
        key = obj["Key"]
        if key.endswith("/"):          # skip folder placeholders
            continue
        local_path = os.path.join(LOCAL_DIR, key[len(PREFIX):])
        if os.path.exists(local_path): # skip files you already have
            continue
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        s3.download_file(BUCKET_NAME, key, local_path)
        print("Downloaded", key)
        count += 1

print(f"Done. {count} new file(s).")