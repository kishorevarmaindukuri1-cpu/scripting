import boto3
from datetime import datetime, timezone
from botocore.exceptions import ClientError

# -------------------------------------------------
# CLIENTS
# -------------------------------------------------
ec2 = boto3.client("ec2")
tagging_client = boto3.client("resourcegroupstaggingapi")

# -------------------------------------------------
# SUMMARY STRUCTURE
# -------------------------------------------------
summary = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "services": {}
}

seen_arns = set()

# -------------------------------------------------
# GET ALL ENABLED REGIONS
# -------------------------------------------------
def get_all_regions():
    response = ec2.describe_regions(AllRegions=True)
    return [
        r["RegionName"]
        for r in response["Regions"]
        if r["OptInStatus"] != "not-opted-in"
    ]

# -------------------------------------------------
# DISCOVER RESOURCES (RESOURCE EXPLORER)
# -------------------------------------------------
def discover_resources(region):
    arns = []
    try:
        re_client = boto3.client("resource-explorer-2", region_name=region)
        paginator = re_client.get_paginator("search")

        for page in paginator.paginate(QueryString="*"):
            for r in page.get("Resources", []):
                arn = r["Arn"]
                if arn not in seen_arns:
                    seen_arns.add(arn)
                    arns.append(arn)

    except ClientError:
        # Region without Resource Explorer index
        pass

    return arns

# -------------------------------------------------
# CHECK TAG PRESENCE
# -------------------------------------------------
def process_tags(resource_arns):
    response = tagging_client.get_resources(
        ResourceARNList=resource_arns
    )

    tag_map = {
        r["ResourceARN"]: r.get("Tags", [])
        for r in response["ResourceTagMappingList"]
    }

    for arn in resource_arns:
        service = arn.split(":")[2]

        if service not in summary["services"]:
            summary["services"][service] = {
                "total": 0,
                "tagged": 0,
                "untagged": 0
            }

        summary["services"][service]["total"] += 1

        if tag_map.get(arn):
            summary["services"][service]["tagged"] += 1
        else:
            summary["services"][service]["untagged"] += 1

# -------------------------------------------------
# MAIN EXECUTION
# -------------------------------------------------
print("[+] Discovering AWS regions...")
regions = get_all_regions()
print(f"[+] Regions found: {len(regions)}")

for region in regions:
    print(f"[+] Scanning region: {region}")
    arns = discover_resources(region)

    for i in range(0, len(arns), 20):
        process_tags(arns[i:i + 20])

# -------------------------------------------------
# FINAL OUTPUT
# -------------------------------------------------
print("\n=========== SERVICE TAG SUMMARY ===========")
for service, data in sorted(summary["services"].items()):
    print(
        f"{service:28} "
        f"Total: {data['total']:5} | "
        f"Tagged: {data['tagged']:5} | "
        f"Untagged: {data['untagged']:5}"
    )
print("==========================================")




