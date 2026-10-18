#!/usr/bin/env python3
"""
GSC API — Google Search Console reporting for gipnozfree.com
Fetches: search performance, URL indexing status, sitemap status.

Usage:
    python gsc_report.py                    # Default: last 7 days performance + indexing summary
    python gsc_report.py --days 30           # Last 30 days
    python gsc_report.py --full              # Full report (all dimensions + CSV export)
    python gsc_report.py --indexing          # URL indexing status only
    python gsc_report.py --sitemaps          # Sitemap status only
"""

import sys
import os
import json
import csv
from datetime import datetime, timedelta, date

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
KEY_FILE = os.path.join(SCRIPT_DIR, "gsc-service-account.json")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "gsc-reports")

# Sites: default gipnozfree (URL-prefix resource), fire-ai — domain resource (sc-domain!)
SITES = {
    "gipnozfree": {
        "site_url": "https://gipnozfree.com/",
        "key_urls": [
            "https://gipnozfree.com/",
            "https://gipnozfree.com/modules.html",
            "https://gipnozfree.com/scripts.html",
            "https://gipnozfree.com/en/",
            "https://gipnozfree.com/en/beginner.html",
            "https://gipnozfree.com/en/advanced.html",
            "https://gipnozfree.com/en/self-hypnosis.html",
            "https://gipnozfree.com/en/become-hypnotherapist.html",
            "https://gipnozfree.com/en/how-hypnosis-works.html",
            "https://gipnozfree.com/en/hypnosis-for-sleep.html",
            "https://gipnozfree.com/en/hypnosis-for-weight-loss.html",
            "https://gipnozfree.com/en/anxiety.html",
            "https://gipnozfree.com/en/is-hypnosis-real.html",
        ],
    },
    "fire-ai": {
        "site_url": "sc-domain:fire-ai.ru",
        "key_urls": [
            "https://fire-ai.ru/",
            "https://fire-ai.ru/tools.html",
            "https://fire-ai.ru/tools/protocols.html",
            "https://fire-ai.ru/calculators.html",
            "https://fire-ai.ru/calculators/soue.html",
            "https://fire-ai.ru/pricing.html",
            "https://fire-ai.ru/about.html",
        ],
    },
}
SITE_URL = SITES["gipnozfree"]["site_url"]  # переустанавливается в main() по --site

os.makedirs(OUTPUT_DIR, exist_ok=True)

# Google API imports
from google.oauth2 import service_account
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/webmasters"]

def get_service(api_name="webmasters"):
    """Build and return GSC API service using service account.
    
    api_name='webmasters' → v3 API (search analytics, sitemaps)
    api_name='searchconsole' → v1 API (URL inspection)
    """
    if not os.path.exists(KEY_FILE):
        print(f"ERROR: Service account key not found at {KEY_FILE}")
        sys.exit(1)
    
    creds = service_account.Credentials.from_service_account_file(
        KEY_FILE, scopes=SCOPES
    )
    if api_name == "searchconsole":
        service = build("searchconsole", "v1", credentials=creds)
    else:
        service = build("webmasters", "v3", credentials=creds)
    return service

def get_search_analytics(service, start_date, end_date, dimensions=None, row_limit=1000):
    """Fetch search analytics data."""
    if dimensions is None:
        dimensions = ["query"]
    
    request = {
        "startDate": start_date,
        "endDate": end_date,
        "dimensions": dimensions,
        "rowLimit": row_limit,
    }
    
    response = service.searchanalytics().query(
        siteUrl=SITE_URL, body=request
    ).execute()
    
    return response.get("rows", [])

def get_url_index_status(service, url):
    """Check indexing status of a specific URL via searchconsole v1 API."""
    request = {
        "inspectionUrl": url,
        "siteUrl": SITE_URL,
        "languageCode": "ru",
    }
    try:
        # searchconsole v1: siteUrl goes in body, not as kwarg
        response = service.urlInspection().index().inspect(body=request).execute()
        return response.get("inspectionResult", {})
    except Exception as e:
        return {"error": str(e)}

def get_sitemaps(service):
    """List all sitemaps submitted to GSC."""
    response = service.sitemaps().list(siteUrl=SITE_URL).execute()
    return response.get("sitemap", [])

def format_number(n):
    """Format number nicely."""
    if isinstance(n, float):
        return f"{n:.2f}"
    return str(n)

def print_performance_report(rows, dimensions, start_date, end_date):
    """Print search performance report."""
    print(f"\n{'='*70}")
    print(f"  GSC Performance Report — {SITE_URL}")
    print(f"  Period: {start_date} → {end_date}")
    print(f"  Dimensions: {', '.join(dimensions)}")
    print(f"{'='*70}\n")
    
    if not rows:
        print("  No data available for this period.")
        return
    
    # Summary
    total_clicks = sum(r.get("clicks", 0) for r in rows)
    total_impressions = sum(r.get("impressions", 0) for r in rows)
    total_ctr = sum(r.get("ctr", 0) for r in rows) / len(rows) if rows else 0
    avg_position = sum(r.get("position", 0) for r in rows) / len(rows) if rows else 0
    
    print(f"  Total queries/pages: {len(rows)}")
    print(f"  Total clicks:        {total_clicks}")
    print(f"  Total impressions:   {total_impressions:,}")
    print(f"  Average CTR:        {total_ctr*100:.2f}%")
    print(f"  Average position:   {avg_position:.1f}")
    print(f"\n{'─'*70}")
    print(f"  Top results (sorted by impressions):")
    print(f"{'─'*70}\n")
    
    # Sort by impressions descending
    sorted_rows = sorted(rows, key=lambda x: x.get("impressions", 0), reverse=True)
    
    dim_labels = {
        "query": "Query",
        "page": "Page",
        "country": "Country",
        "device": "Device",
        "date": "Date",
    }
    
    headers = [dim_labels.get(d, d) for d in dimensions] + ["Clicks", "Impr.", "CTR", "Pos."]
    print(f"  {'  '.join(f'{h:.<30}' for h in headers[:2])}  {'Clicks':>6}  {'Impr.':>8}  {'CTR':>6}  {'Pos':>5}")
    print(f"  {'─'*88}")
    
    for row in sorted_rows[:25]:
        keys = row.get("keys", [])
        dim_strs = [str(k)[:30] for k in keys]
        clicks = int(row.get("clicks", 0))
        impressions = int(row.get("impressions", 0))
        ctr = row.get("ctr", 0) * 100
        position = row.get("position", 0)
        
        print(f"  {dim_strs[0]:<30}  {dim_strs[1] if len(dim_strs) > 1 else '':<30}  {clicks:>6}  {impressions:>8,}  {ctr:>5.1f}%  {position:>5.1f}")
    
    if len(sorted_rows) > 25:
        print(f"\n  ... and {len(sorted_rows) - 25} more rows. Use --full for complete data + CSV export.")

def export_csv(rows, dimensions, filename):
    """Export rows to CSV."""
    filepath = os.path.join(OUTPUT_DIR, filename)
    headers = dimensions + ["clicks", "impressions", "ctr", "position"]
    
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            keys = row.get("keys", [])
            writer.writerow(keys + [
                row.get("clicks", 0),
                row.get("impressions", 0),
                row.get("ctr", 0),
                row.get("position", 0),
            ])
    
    print(f"\n  CSV exported: {filepath}")

def main():
    global SITE_URL
    import argparse
    parser = argparse.ArgumentParser(description="GSC API Report (gipnozfree.com / fire-ai.ru)")
    parser.add_argument("--site", choices=sorted(SITES.keys()), default="gipnozfree",
                        help="Which site to report (default: gipnozfree)")
    parser.add_argument("--days", type=int, default=7, help="Number of days to report (default: 7)")
    parser.add_argument("--full", action="store_true", help="Full report with CSV export")
    parser.add_argument("--indexing", action="store_true", help="URL indexing status only")
    parser.add_argument("--sitemaps", action="store_true", help="Sitemap status only")
    args = parser.parse_args()
    SITE_URL = SITES[args.site]["site_url"]
    key_urls = SITES[args.site]["key_urls"]
    
    service = get_service()  # webmasters v3 for analytics/sitemaps
    sc_service = get_service("searchconsole")  # v1 for URL inspection
    
    end_date = date.today() - timedelta(days=1)  # GSC data has 1-2 day delay
    start_date = end_date - timedelta(days=args.days - 1)
    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # ── Sitemaps ──
    if args.sitemaps or args.full or (not args.indexing):
        print(f"\n{'='*70}")
        print(f"  Sitemap Status — {SITE_URL}")
        print(f"{'='*70}\n")
        
        sitemaps = get_sitemaps(service)
        if sitemaps:
            for sm in sitemaps:
                print(f"  Path:       {sm.get('path', 'N/A')}")
                print(f"  Last submitted: {sm.get('lastSubmitted', 'N/A')}")
                print(f"  Last download:  {sm.get('lastDownloaded', 'N/A')}")
                print(f"  Status:     {sm.get('status', 'N/A')}")
                print(f"  Processed:  {sm.get('isPending', 'N/A')}")
                print(f"  Errors:     {sm.get('errors', '0')}")
                print(f"  Warnings:   {sm.get('warnings', '0')}")
                print(f"  Indexed:    {sm.get('indexed', 'N/A')} URLs")
                print(f"  Submitted:  {sm.get('submitted', 'N/A')} URLs")
                print(f"{'─'*70}")
        else:
            print("  No sitemaps found. Submit one at https://gipnozfree.com/sitemap.xml")
    
    # ── Indexing (URL inspection for key pages) ──
    if args.indexing:
        print(f"\n{'='*70}")
        print(f"  URL Indexing Status — {SITE_URL}")
        print(f"{'='*70}\n")
        
        # key_urls берутся из SITES[args.site] (выше)
        for url in key_urls:
            result = get_url_index_status(sc_service, url)
            index_status = result.get("indexStatusResult", {})
            
            print(f"  URL: {url}")
            print(f"  Index status:    {index_status.get('verdict', 'N/A')}")
            print(f"  Coverage state:  {index_status.get('coverageState', 'N/A')}")
            print(f"  Last crawled:     {index_status.get('lastCrawlTime', 'N/A')}")
            print(f"  Google canonical: {index_status.get('googleCanonical', 'N/A')}")
            print(f"  User canonical:  {index_status.get('userCanonical', 'N/A')}")
            print(f"  Robots.txt:      {index_status.get('robotsTxtState', 'N/A')}")
            print(f"  Fetch state:     {index_status.get('pageFetchState', 'N/A')}")
            print(f"{'─'*70}")
    
    # ── Performance ──
    if not args.indexing and not args.sitemaps or args.full:
        # By query
        rows_query = get_search_analytics(service, start_str, end_str, ["query"])
        print_performance_report(rows_query, ["query"], start_str, end_str)
        
        if args.full:
            export_csv(rows_query, ["query"], f"queries_{timestamp}.csv")
        
        # By page
        rows_page = get_search_analytics(service, start_str, end_str, ["page"])
        print_performance_report(rows_page, ["page"], start_str, end_str)
        
        if args.full:
            export_csv(rows_page, ["page"], f"pages_{timestamp}.csv")
        
        # By device
        rows_device = get_search_analytics(service, start_str, end_str, ["device"])
        print_performance_report(rows_device, ["device"], start_str, end_str)
        
        if args.full:
            export_csv(rows_device, ["device"], f"devices_{timestamp}.csv")
        
        # By country
        rows_country = get_search_analytics(service, start_str, end_str, ["country"])
        print_performance_report(rows_country, ["country"], start_str, end_str)
        
        if args.full:
            export_csv(rows_country, ["country"], f"countries_{timestamp}.csv")
    
    print(f"\n{'='*70}")
    print(f"  Report complete. Files saved in: {OUTPUT_DIR}")
    print(f"{'='*70}\n")

if __name__ == "__main__":
    main()