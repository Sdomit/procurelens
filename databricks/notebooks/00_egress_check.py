# Databricks notebook source
# Phase 0: can Free Edition serverless reach the source hosts?
import urllib.request

HOSTS = {
    "data.gouv.fr": "https://www.data.gouv.fr/api/1/datasets/608c055b35eb4e6ee20eb325/",
    "static.data.gouv.fr": "https://static.data.gouv.fr/",
    "ted api": "https://api.ted.europa.eu/v3/notices/search",
    "ted xml": "https://ted.europa.eu/en/notice/1122-2025/xml",
}

for name, url in HOSTS.items():
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            print(f"OK    {name}: HTTP {r.status}")
    except urllib.error.HTTPError as e:
        print(f"OK    {name}: reachable, HTTP {e.code}")
    except Exception as e:
        print(f"BLOCK {name}: {type(e).__name__}: {e}")
