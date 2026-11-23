import boto3

BUCKET_NAME = "empatica-us-east-1-prod-data"
PREFIX = "v2/3341/"

s3_resource = boto3.resource('s3')
bucket = s3_resource.Bucket(BUCKET_NAME)
bucket.objects.all()
for my_bucket_object in bucket.objects.filter(Prefix = PREFIX):
    print(my_bucket_object.key)