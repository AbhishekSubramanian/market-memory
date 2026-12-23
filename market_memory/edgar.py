"""Explicit, low-volume retrieval. Running the demo never contacts the SEC."""
import json
import os
from decimal import Decimal
from pathlib import Path
import re
from time import sleep
from urllib.request import Request, urlopen

from .engine import collect

DEMO = Path(__file__).with_name("data") / "apple.json"


def decode(data):
    return json.loads(data, parse_float=Decimal)


def concept_url(cik, tag, taxonomy="us-gaap"):
    if not re.fullmatch(r"[0-9]{1,10}", str(cik)) or int(cik) == 0:
        raise ValueError("CIK must be a positive number of up to ten digits.")
    if not all(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", part) for part in (taxonomy, tag)):
        raise ValueError("Invalid taxonomy or concept.")
    return f"https://data.sec.gov/api/xbrl/companyconcept/CIK{int(cik):010d}/{taxonomy}/{tag}.json"


def fetch(cik, tag):
    url = concept_url(cik, tag)
    identity = os.getenv("SEC_USER_AGENT", "").strip()
    if not (identity.isascii() and identity.isprintable()
            and re.fullmatch(r".+ [^\s@]+@[^\s@]+\.[^\s@]+", identity)):
        raise ValueError("Set SEC_USER_AGENT to your real name or organization and contact email.")
    request = Request(url, headers={"User-Agent": "MarketMemory/1.0 " + identity,
                                    "Accept": "application/json"})
    with urlopen(request, timeout=20) as response:
        result = decode(response.read())
    if (int(result["cik"]), result["tag"], result["taxonomy"]) != (int(cik), tag, "us-gaap"):
        raise ValueError("The SEC response does not match the requested issuer and tag.")
    return result


def verify_demo():
    """Compare all matching records, including unexpected additions, avoiding frame drift."""
    demo = decode(DEMO.read_bytes())
    expected = collect(demo)
    for index, doc in enumerate(demo):
        if index:
            sleep(1)
        live = collect([fetch(doc["cik"], doc["tag"])])
        for key, rows in expected.items():
            if key.tag == doc["tag"] and live.get(key) != rows:
                raise ValueError(f"EDGAR differs for {key}. Inspect both sources before updating.")
    print(f"Verified {sum(map(len, expected.values()))} records across {len(expected)} contexts.")
