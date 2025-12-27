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

resource_explorer = session.client("resource-explorer-2")
tagging_client = session.client("resourcegroupstaggingapi")

# -----------------------------
# REPORT STRUCTURE
# -----------------------------
report = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "source": "AWS Resource Explorer",
    "criteria": "Tag presence check (no key/value validation)",
    "summary": {
        "total_resources": 0,
        "tagged_resources": 0,
        "untagged_resources": 0
    },
    "tagged_resources": [],
    "untagged_resources": []
}

# -----------------------------
# DISCOVER ALL RESOURCES
# -----------------------------
def discover_resources():
    arns = []
    paginator = resource_explorer.get_paginator("search")

    for page in paginator.paginate(QueryString="*"):
        for resource in page.get("Resources", []):
            arns.append(resource["Arn"])

    return arns

# -----------------------------
# TAG PRESENCE CHECK
# -----------------------------
def check_tag_presence(resource_arns):
    for i in range(0, len(resource_arns), 20):  # API limit
        batch = resource_arns[i:i + 20]

        response = tagging_client.get_resources(
            ResourceARNList=batch
        )

        tag_map = {
            r["ResourceARN"]: r.get("Tags", [])
            for r in response["ResourceTagMappingList"]
        }

        for arn in batch:
            service = arn.split(":")[2]
            report["summary"]["total_resources"] += 1

            if tag_map.get(arn):
                report["summary"]["tagged_resources"] += 1
                report["tagged_resources"].append({
                    "resource_arn": arn,
                    "service": service,
                    "tag_count": len(tag_map[arn])
                })
            else:
                report["summary"]["untagged_resources"] += 1
                report["untagged_resources"].append({
                    "resource_arn": arn,
                    "service": service
                })

# -----------------------------
# EXECUTION
# -----------------------------
print("[+] Discovering resources from AWS Resource Explorer...")
resource_arns = discover_resources()
print(f"[+] Total resources discovered: {len(resource_arns)}")

print("[+] Checking tag presence...")
check_tag_presence(resource_arns)

# -----------------------------
# OUTPUT
# -----------------------------
output_file = "aws_resource_explorer_tag_inventory.json"

with open(output_file, "w") as f:
    json.dump(report, f, indent=2)

print("[✔] Tag inventory completed")
print(f"[✔] Tagged resources   : {report['summary']['tagged_resources']}")
print(f"[✔] Untagged resources : {report['summary']['untagged_resources']}")
print(f"[✔] Output saved to {output_file}")
