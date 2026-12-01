import boto3
import os
from tqdm import tqdm
import pandas as pd
import numpy as np

from datetime import datetime

from avro.datafile import DataFileReader
from avro.io import DatumReader
import json
import csv
from functools import reduce

from pathlib import Path


def download_empatica_data_from_s3() -> None:
    """
    Download all files from the specified S3 bucket and prefix to the local directory.
    Note: This function will skip files that already exist in the local directory.

    Parameters:
    - None

    Returns:
    - None
    """
    BUCKET_NAME = "empatica-us-east-1-prod-data"
    PREFIX = "v2/3341/1/1/"
    LOCAL_DIR = os.path.expanduser("~/Documents/MoSAL_project/data")

    s3_resource = boto3.resource('s3')
    bucket = s3_resource.Bucket(BUCKET_NAME)
    bucket.objects.all()

    print(f"There are {len(list(bucket.objects.filter(Prefix = PREFIX)))} objects in the -- empatica-us-east-1-prod-data/v2/3341/1/1/-- bucket.")

    s3 = boto3.client("s3")

    paginator = s3.get_paginator("list_objects_v2")
    count = 0

    for page in paginator.paginate(Bucket=BUCKET_NAME, Prefix=PREFIX):
        for obj in tqdm(page.get("Contents", [])):
            key = obj["Key"]
            if key.endswith("/"):          # skip folder placeholders
                continue

            ID = key.split("/")[-1].split("-")[2].split("_")[0] # extract the participant ID from the key

            parts = key.split("/")

            if "metadata" in key:
                local_path = os.path.join(LOCAL_DIR, ID, "EmbracePlus", parts[-1])
            else:
                folder_selection = "/".join(parts[i] for i in (5, 7))
                local_path = os.path.join(LOCAL_DIR, ID, "EmbracePlus", folder_selection, parts[-1])

            if os.path.exists(local_path): # skip files you already have
                continue

            os.makedirs(os.path.dirname(local_path), exist_ok=True)
            s3.download_file(BUCKET_NAME, key, local_path)

            count += 1

    print(f"✅ Done. {count} new file(s).")


def concatenate_empatica_digital_biomarkers(path: str) -> None:
    """
    Concatenate all CSV files in the specified path into a single CSV file.
   

    Parameters:
    - path (str): The directory containing the CSV files to concatenate.
    - output_file (str): The name of the output CSV file. Default is 'aggregated_biomarkers.csv'.

    Returns:
    - None
    """

    output_file = "aggregated_biomarkers.csv"

    parts = path.split("/")
    prefix = "-".join(parts[i] for i in (2, 4))
    output_file = f"{prefix}_{output_file}"

    files = sorted(f for f in Path(path).glob("*.csv") if f.name != output_file)

    if not files:
        print(f"No CSV files in {path}, skipping")
        return
    
    df = reduce(lambda left, right: pd.merge(left, right, how="outer", on=["timestamp_unix", "timestamp_iso", "participant_full_id", "missing_value_reason"]), (pd.read_csv(f) for f in files))
    df.to_csv(os.path.join(path, output_file), index=False)

    print(f"  Wrote {len(df)} rows from {len(files)} files")


# 1TODO: merge the avro files of each participant per day like the digital biomarkers.
def convert_empatica_avro_to_csv(avro_file_path: str, output_dir: str) -> None:
    """
    Convert an Avro file to CSV files for each sensor type.
    Note: Script copied from the the Empatica "Data Access Documentation" Appendix.

    Parameters:
    - avro_file_path (str): The path to the Avro file.
    - output_dir (str): The directory where the CSV files will be saved.

    Returns:
    - None
    """

    prefix = Path(avro_file_path).stem.split("-")[2]  # Extract the prefix from the Avro file name 
    date = output_dir.split("/")[-2]
    prefix = f"{prefix}_{date}"

    
    ## Read Avro file
    reader = DataFileReader(open(avro_file_path, "rb"), DatumReader())
    schema = json.loads(reader.meta.get('avro.schema').decode('utf-8'))
    data = next(reader)

    ## Print the Avro schema
    #print(schema)

    ## Export sensors data to csv files
    avro_version = (data['schemaVersion']['major']), (data['schemaVersion']['minor']), (data['schemaVersion']['patch'])


    ## Accelerometer
    acc = data["rawData"]["accelerometer"]
    timestamp = [round(acc["timestampStart"] + i * (1e6 / acc["samplingFrequency"]))
    for i in range(len(acc["x"]))]

    # Convert ADC counts in g
    if avro_version < (6,5,0):
        delta_physical = acc["imuParams"]["physicalMax"] - acc["imuParams"]["physicalMin"]
        delta_digital = acc["imuParams"]["digitalMax"] - acc["imuParams"]["digitalMin"]
        x_g = [val * delta_physical / delta_digital for val in acc["x"]]
        y_g = [val * delta_physical / delta_digital for val in acc["y"]]
        z_g = [val * delta_physical / delta_digital for val in acc["z"]]
    else:
        conversion_factor = acc["imuParams"]["conversionFactor"]
        x_g = [val * conversion_factor for val in acc["x"]]
        y_g = [val * conversion_factor for val in acc["y"]]
        z_g = [val * conversion_factor for val in acc["z"]]

    with open(os.path.join(output_dir, prefix+'-accelerometer.csv'), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["unix_timestamp", "x", "y", "z"])
        writer.writerows([[ts, x, y, z] for ts, x, y, z in zip(timestamp, x_g, y_g, z_g)])


    ## EDA
    eda = data["rawData"]["eda"]
    timestamp = [round(eda["timestampStart"] + i * (1e6 / eda["samplingFrequency"]))
    for i in range(len(eda["values"]))]
    with open(os.path.join(output_dir, prefix+'-eda.csv'), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["unix_timestamp", "eda"])
        writer.writerows([[ts, eda] for ts, eda in zip(timestamp, eda["values"])])


    ## Temperature
    tmp = data["rawData"]["temperature"]
    timestamp = [round(tmp["timestampStart"] + i * (1e6 / tmp["samplingFrequency"]))
    for i in range(len(tmp["values"]))]
    with open(os.path.join(output_dir, prefix+'-temperature.csv'), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["unix_timestamp", "temperature"])
        writer.writerows([[ts, tmp] for ts, tmp in zip(timestamp, tmp["values"])])


    ## Tags
    tags = data["rawData"]["tags"]
    with open(os.path.join(output_dir, prefix+'-tags.csv'), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["tags_timestamp"])
        writer.writerows([[tag] for tag in tags["tagsTimeMicros"]])


    ## BVP (PPG)
    bvp = data["rawData"]["bvp"]
    timestamp = [round(bvp["timestampStart"] + i * (1e6 / bvp["samplingFrequency"]))
    for i in range(len(bvp["values"]))]
    with open(os.path.join(output_dir, prefix+'-bvp.csv'), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["unix_timestamp", "bvp"])
        writer.writerows([[ts, bvp] for ts, bvp in zip(timestamp, bvp["values"])])


    ## Systolic peaks
    sps = data["rawData"]["systolicPeaks"]
    with open(os.path.join(output_dir, prefix+'-systolic_peaks.csv'), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["systolic_peak_timestamp"])
        writer.writerows([[sp] for sp in sps["peaksTimeNanos"]])


    ## Steps
    # TODO: Check if we have steps (we don't have the belt so we should not have steps)
    steps = data["rawData"]["steps"]
    timestamp = [round(steps["timestampStart"] + i * (1e6 / steps["samplingFrequency"]))
    for i in range(len(steps["values"]))]
    with open(os.path.join(output_dir, prefix+'-steps.csv'), 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(["unix_timestamp", "steps"])
        writer.writerows([[ts, step] for ts, step in zip(timestamp, steps["values"])])



def concatenate_empatica_raw_csv(path: str) -> None:
    """
    Concatenate all raw CSV files in the specified path into a single CSV file.
    Per subject and per day.
   

    Parameters:
    - path (str): The directory containing the CSV files to concatenate.

    Returns:
    - None
    """
    prefix = "-".join(path.split("/")[i] for i in (2, 4))
    print(f"Prefix: {prefix}")
    
    sensors = np.unique([s for s in sorted(f.stem.split("-")[-1] for f in Path(path).glob("*.csv"))])
    print(f"Found sensors: {sensors}")

    for sensor in sensors:
        sensor_path = os.path.join(path, f"{prefix}-{sensor}.csv")
        if os.path.exists(sensor_path):
            print(f"        ✅ Found {sensor} file: {sensor_path}")
            continue
        else:
            files = sorted(Path(path).glob(f"*{sensor}.csv"))
            if len(files) > 0:
                print(f"Found {len(files)} {sensor} files, concatenating them into {sensor_path}")
                dfs = [pd.read_csv(f) for f in files]
                df_total = pd.concat(dfs, ignore_index=True)

                if df_total.shape[0] != sum(df.shape[0] for df in dfs):
                    print(f"!!! Warning: number of rows in total df ({df_total.shape[0]}) does not match sum of rows in individual dfs ({sum(df.shape[0] for df in dfs)})")
                    continue
                else:
                    if "unix_timestamp" in df_total.columns:
                        start_time_ok = df_total['unix_timestamp'].min() == dfs[0]['unix_timestamp'].min()
                        end_time_ok = df_total['unix_timestamp'].max() == dfs[-1]['unix_timestamp'].max()

                        if not start_time_ok:
                            print(f"!!! Warning: start time of total df ({df_total['unix_timestamp'].min()}) does not match start time of first df ({dfs[0]['unix_timestamp'].min()})")
                        if not end_time_ok:
                            print(f"!!! Warning: end time of total df ({df_total['unix_timestamp'].max()}) does not match end time of last df ({dfs[-1]['unix_timestamp'].max()})")
                        else:
                            print(f"Total recording duration : {datetime.utcfromtimestamp(int(df_total['unix_timestamp'].max() - df_total['unix_timestamp'].min())*1e-6).strftime('%H:%M:%S')} (%HH:MM:SS)")
                    df_total.to_csv(sensor_path, index=False)
            else:
                print(f"No {sensor} files found in {path}")

        print("---------------")
    
