import boto3
import json
from datetime import datetime, timezone
from botocore.exceptions import ProfileNotFound

# -----------------------------
# AWS SESSION
# -----------------------------
try:
    session = boto3.Session(profile_name="default")
except ProfileNotFound:
    session = boto3.Session()

ec2 = session.client("ec2")

# -----------------------------
# TAG STANDARD
# -----------------------------
REQUIRED_TAGS = ["Name", "Environment", "Owner", "Project"]

report = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "service": "EC2",
    "required_tags": REQUIRED_TAGS,
    "results": []
}

# -----------------------------
# TAG PRESENCE CHECK
# -----------------------------
def check_tag_presence():
    reservations = ec2.describe_instances()["Reservations"]

    if not reservations:
        print("[!] No EC2 instances found in this region")

    for r in reservations:
        for instance in r["Instances"]:
            instance_id = instance["InstanceId"]
            tags = instance.get("Tags", [])

            tag_keys = {tag["Key"] for tag in tags}

            tag_status = {
                tag: ("PRESENT" if tag in tag_keys else "MISSING")
                for tag in REQUIRED_TAGS
            }

            report["results"].append({
                "instance_id": instance_id,
                "tag_status": tag_status,
                "compliant": all(v == "PRESENT" for v in tag_status.values())
            })

# -----------------------------
# EXECUTION
# -----------------------------
print("[+] Checking EC2 tag presence...")
check_tag_presence()

# -----------------------------
# OUTPUT
# -----------------------------
with open("ec2_tag_presence_report.json", "w") as f:
    json.dump(report, f, indent=2)
print("[✔] Tag presence check completed")
print("[✔] Output saved to ec2_tag_presence_report.json")


import boto3
import json
from datetime import datetime, timezone
from botocore.exceptions import ProfileNotFound

# -----------------------------
# AWS SESSION
# -----------------------------
try:
    session = boto3.Session(profile_name="default")
except ProfileNotFound:
    session = boto3.Session()

ec2 = session.client("ec2")

# -----------------------------
# REPORT STRUCTURE
# -----------------------------
report = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "service": "EC2",
    "criteria": "Instances with NO tags",
    "results": []
}

# -----------------------------
# UNTAPPED EC2 CHECK
# -----------------------------
def find_untagged_instances():
    paginator = ec2.get_paginator("describe_instances")

    for page in paginator.paginate():
        for reservation in page["Reservations"]:
            for instance in reservation["Instances"]:
                instance_id = instance["InstanceId"]
                tags = instance.get("Tags", [])

                if not tags:
                    report["results"].append({
                        "instance_id": instance_id,
                        "state": instance["State"]["Name"]
                    })

# -----------------------------
# EXECUTION
# -----------------------------
print("[+] Searching for untagged EC2 instances...")
find_untagged_instances()

# -----------------------------
# OUTPUT
# -----------------------------
with open("untagged_ec2_instances.json", "w") as f:
    json.dump(report, f, indent=2)

print(f"[✔] Found {len(report['results'])} untagged EC2 instances")
print("[✔] Output saved to untagged_ec2_instances.json")


import boto3
import json
from datetime import datetime, timezone
from botocore.exceptions import ProfileNotFound

# -----------------------------
# AWS SESSION
# -----------------------------
try:
    session = boto3.Session(profile_name="default")
except ProfileNotFound:
    session = boto3.Session()

ec2 = session.client("ec2")

# -----------------------------
# REPORT STRUCTURE
# -----------------------------
report = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "service": "EC2",
    "results": {
        "untagged_instances": [],
        "tagged_instances": []
    }
}

# -----------------------------
# EC2 TAG CHECK (LOGIC PRESERVED + EXTENDED)
# -----------------------------
def collect_ec2_tag_info():
    paginator = ec2.get_paginator("describe_instances")

    for page in paginator.paginate():
        for reservation in page["Reservations"]:
            for instance in reservation["Instances"]:
                instance_id = instance["InstanceId"]
                state = instance["State"]["Name"]
                tags = instance.get("Tags", [])

                # -----------------------------
                # EXISTING LOGIC: UNTAGGED
                # -----------------------------
                if not tags:
                    report["results"]["untagged_instances"].append({
                        "instance_id": instance_id,
                        "state": state
                    })

                # -----------------------------
                # NEW LOGIC: TAGGED
                # -----------------------------
                else:
                    report["results"]["tagged_instances"].append({
                        "instance_id": instance_id,
                        "state": state,
                        "tags": {tag["Key"]: tag["Value"] for tag in tags}
                    })

# -----------------------------
# EXECUTION
# -----------------------------
print("[+] Collecting EC2 tag information...")
collect_ec2_tag_info()

# -----------------------------
# OUTPUT
# -----------------------------
with open("ec2_tag_inventory_report.json", "w") as f:
    json.dump(report, f, indent=2)

print("[✔] EC2 tag inventory completed")
print(f"[✔] Untagged instances: {len(report['results']['untagged_instances'])}")
print(f"[✔] Tagged instances: {len(report['results']['tagged_instances'])}")
print("[✔] Output saved to ec2_tag_inventory_report.json")


