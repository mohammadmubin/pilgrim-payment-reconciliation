"""Explicit, operator-only delivery of an aggregate report to a test Slack channel."""
import argparse
import json
import os
import re
from urllib.request import Request, urlopen
from urllib.error import URLError

from app import report
from ledger_db import rupees


def summary(r):
    t = r["totals"]
    return (f"Reconciliation for {r['period']} | {len(r['findings'])} items for review\n"
            f"Net exceptions INR {rupees(t['impact'])} | "
            f"Unexplained INR {rupees(t['residual'])} | Bank through {r['cutoff']}")


def deliver(text, url):
    if not re.fullmatch(r"https://hooks\.slack\.com/services/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+", url):
        raise ValueError("Set SLACK_WEBHOOK_URL to your own test channel webhook.")
    request = Request(url, json.dumps({"text": text}).encode(), {"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=8) as res:
            if res.status == 200 and res.read(128).strip() == b"ok":
                return
    except (URLError,TimeoutError):
        pass
    raise RuntimeError("Slack delivery unconfirmed. Check the channel before retrying.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--send",action="store_true",help="Post the displayed totals to your configured test channel")
    args = parser.parse_args()
    text = summary(report())
    print(text)
    if args.send:
        try:
            deliver(text,os.environ.get("SLACK_WEBHOOK_URL",""))
            print("Slack acknowledged the message.")
        except (ValueError,RuntimeError) as error:
            raise SystemExit(str(error))
    else:
        print("Local preview only.")
