# MOSAL-project

# Access the S3 AWS Bucket
## AWS CLI
- List available files: `aws s3 ls ${ACCESS_URL} --recursive`
- Copy files locally: `aws s3 cp ${ACCESS_URL} ${LOCAL_PATH} --recursive`
- Set local path: `export LOCAL_PATH=path/to/data`
- Sync the files locally (!! *files that are no longer available on S3 will be deleted*): `aws s3 sync ${ACCESS_URL} ${LOCAL_PATH}`

## AWS SDK
- execute the python script "data_access/empatica_aws_bucket"