#!/usr/bin/env python3
"""
Discover AWS resources (via Resource Explorer) and print each resource's tags (key and value).
Saves results to `get-tags.json` as well.
"""

import json
import sys
import os
import argparse
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ProfileNotFound, ClientError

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
# DISCOVER RESOURCES
# -----------------------------

def discover_resources(regions=None):
    """Discover resources across multiple regions using Resource Explorer.

    If `regions` is None, queries all available regions for the service.
    Returns a deduplicated list of ARNs.
    """
    arns = []

    # Determine regions to query
    if not regions:
        try:
            regions = session.get_available_regions("resource-explorer-2")
        except Exception:
            regions = [session.region_name] if session.region_name else ["us-east-1"]

    # Query each region's Resource Explorer
    for region in regions:
        print(f"[+] Searching resources in region: {region}...")
        try:
            re_client = session.client("resource-explorer-2", region_name=region)
            paginator = re_client.get_paginator("search")

            for page in paginator.paginate(QueryString="*"):
                for resource in page.get("Resources", []):
                    arn = resource.get("Arn")
                    if arn and arn not in arns:
                        arns.append(arn)
        except Exception as e:
            print(f"[!] Skipping region {region} due to error: {e}")
            continue

    return arns


# -----------------------------
# FETCH TAGS
# -----------------------------

def fetch_tags_for_resources(resource_arns):
    """Return a list of dicts: {resource_arn, service, region, tags(dict)}"""
    results = []

    for i in range(0, len(resource_arns), 20):  # API batch limit
        batch = resource_arns[i : i + 20]

        try:
            response = tagging_client.get_resources(ResourceARNList=batch)
        except ClientError as e:
            print(f"[!] get_resources failed for batch starting at {i}: {e}", file=sys.stderr)
            # record empty tag lists for these resources and continue
            for arn in batch:
                service = arn.split(":")[2] if ":" in arn else "unknown"
                region = arn.split(":")[3] if ":" in arn else ""
                results.append({"resource_arn": arn, "service": service, "region": region, "tags": {}})
            continue

        tag_map = {
            r["ResourceARN"]: r.get("Tags", [])
            for r in response.get("ResourceTagMappingList", [])
        }

        for arn in batch:
            parts = arn.split(":")
            service = parts[2] if len(parts) > 2 else "unknown"
            region = parts[3] if len(parts) > 3 else ""
            tag_list = tag_map.get(arn, [])
            tags_dict = {t["Key"]: t.get("Value", "") for t in tag_list}
            results.append({"resource_arn": arn, "service": service, "region": region, "tags": tags_dict})

    return results


# -----------------------------
# OUTPUT / CLI
# -----------------------------

def derive_resource_name(arn, tags):
    """Return a human-friendly resource name. Prefer the 'Name' tag, else parse ARN."""
    if tags.get("Name"):
        return tags["Name"]
    try:
        resource_part = arn.split(":", 5)[5]
    except Exception:
        resource_part = arn
    if "/" in resource_part:
        return resource_part.split("/")[-1]
    if ":" in resource_part:
        return resource_part.split(":")[-1]
    return resource_part


def main():
    parser = argparse.ArgumentParser(description="Discover resources and print their tags.")
    parser.add_argument("--include-untagged", action="store_true", help="Include resources that have no tags in the output")
    parser.add_argument("--regions", nargs="*", help="Optional list of regions to query (default: all available regions)")
    args = parser.parse_args()
    print("[+] Discovering resources via AWS Resource Explorer...")
    resource_arns = discover_resources(regions=args.regions)
    print(f"[+] Total resources discovered: {len(resource_arns)}")

    print("[+] Fetching tags for resources (batched)...")
    results = fetch_tags_for_resources(resource_arns)

    # By default, show only resources that have tags
    filtered = [r for r in results if r["tags"]] if not args.include_untagged else results

    if not filtered:
        print("[!] No tagged resources found.")

    for r in filtered:
        resource_name = derive_resource_name(r["resource_arn"], r["tags"])
        service = r.get("service", "unknown")
        print("\n---")
        print(f"Resource: {resource_name}  (service: {service})")
        if r["tags"]:
            for k, v in r["tags"].items():
                print(f"    {k}: {v}")
        else:
            print("    <no tags>")

    # Compute per-service and per-region counts for this run
    service_counts = {}
    region_counts = {}
    for r in filtered:
        svc = r.get("service", "unknown")
        region = r.get("region", "") or "global"
        service_counts[svc] = service_counts.get(svc, 0) + 1
        region_counts[region] = region_counts.get(region, 0) + 1

    summary = {
        "total_resources": len(filtered),
        "by_service": service_counts,
        "by_region": region_counts,
    }

    # Save to JSON with a timestamp and resource_name; append this run to history
    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_resources": summary["total_resources"],
        "service_counts": summary["by_service"],
        "resources": [
            {
                "resource_arn": r["resource_arn"],
                "resource_name": derive_resource_name(r["resource_arn"], r["tags"]),
                "service": r.get("service", ""),
                "tags": r["tags"],
            }
            for r in filtered
        ],
    }

    out_file = "get-tags.json"

    # Build new resources map from this run (include region)
    now = datetime.now(timezone.utc).isoformat()
    new_map = {}
    for r in filtered:
        arn = r["resource_arn"]
        new_map[arn] = {
            "resource_name": derive_resource_name(arn, r["tags"]),
            "service": r.get("service", ""),
            "region": r.get("region", "") or "global",
            "tags": r["tags"],
        }

    # Load existing resources (supporting old formats)
    existing_resources = {}
    if os.path.exists(out_file):
        try:
            with open(out_file, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = None

        # Case: current file already uses resources mapping
        if isinstance(existing, dict) and "resources" in existing and isinstance(existing["resources"], dict):
            existing_resources = existing["resources"]
        # Case: legacy runs format -> convert
        elif isinstance(existing, dict) and "runs" in existing and isinstance(existing["runs"], list):
            for run in existing["runs"]:
                for res in run.get("resources", []):
                    arn = res["resource_arn"]
                    existing_resources[arn] = {
                        "resource_name": res.get("resource_name", derive_resource_name(arn, res.get("tags", {}))),
                        "service": res.get("service", ""),
                        "tags": res.get("tags", {}),
                    }
        # Case: single-run legacy format (dict with generated_at and resources list)
        elif isinstance(existing, dict) and "generated_at" in existing and isinstance(existing.get("resources"), list):
            for res in existing.get("resources", []):
                arn = res["resource_arn"]
                existing_resources[arn] = {
                    "resource_name": res.get("resource_name", derive_resource_name(arn, res.get("tags", {}))),
                    "service": res.get("service", ""),
                    "tags": res.get("tags", {}),
                }
        # Case: file is a list of runs
        elif isinstance(existing, list):
            for run in existing:
                if not isinstance(run, dict):
                    continue
                for res in run.get("resources", []):
                    arn = res["resource_arn"]
                    existing_resources[arn] = {
                        "resource_name": res.get("resource_name", derive_resource_name(arn, res.get("tags", {}))),
                        "service": res.get("service", ""),
                        "tags": res.get("tags", {}),
                    }

    # Merge: update existing entries with latest info from new_map
    for arn, entry in new_map.items():
        if arn in existing_resources:
            existing_resources[arn].update(entry)
        else:
            existing_resources[arn] = entry

    # Remove any leftover timestamp keys from existing resources (backwards compatibility cleanup)
    for arn, entry in list(existing_resources.items()):
        if isinstance(entry, dict):
            entry.pop("first_seen", None)
            entry.pop("last_seen", None)

    # Recompute service and region counts from the updated resources map
    service_counts = {}
    region_counts = {}
    for e in existing_resources.values():
        svc = e.get("service", "unknown")
        region = e.get("region", "") or "global"
        service_counts[svc] = service_counts.get(svc, 0) + 1
        region_counts[region] = region_counts.get(region, 0) + 1

    final = {
        "generated_at": now,
        "summary": {
            "total_resources": len(existing_resources),
            "service_counts": service_counts,
            "region_counts": region_counts,
        },
        "resources": existing_resources,
    }

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(final, f, indent=2)

    print(f"\n[✔] Completed. {out_file} updated in-place")


if __name__ == "__main__":
    main()
