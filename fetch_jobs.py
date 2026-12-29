"""Fetch India intern/fresher jobs from public job feeds into jobs.json."""
import json, re, urllib.request
from datetime import datetime, timezone

SOURCES = [
    ("Razorpay", "greenhouse", "razorpaysoftwareprivatelimited"),
    ("InMobi", "greenhouse", "inmobi"),
    ("Rubrik", "greenhouse", "rubrik"),
    ("Okta", "greenhouse", "okta"),
    ("Zscaler", "greenhouse", "zscaler"),
    ("Meesho", "lever", "meesho"),
    ("CRED", "lever", "cred"),
    ("Paytm", "lever", "paytm"),
    ("Atlan", "ashby", "atlan"),
]
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}
INDIA = re.compile(r"\b(india|bengaluru|bangalore|hyderabad|pune|mumbai|delhi|gurgaon|gurugram|noida|chennai|kolkata)\b", re.I)
FRESHER = re.compile(r"\b(intern|internship|fresher|trainee|graduate|apprentice|entry[- ]level|campus)\b", re.I)
SENIOR = re.compile(r"\b(senior|sr|lead|manager|principal|staff|director|head)\b", re.I)

def parse(kind, data):
    if kind == "greenhouse":
        return [(j["title"], (j.get("location") or {}).get("name", ""), j["absolute_url"]) for j in data["jobs"]]
    if kind == "lever":
        return [(j["text"], (j.get("categories") or {}).get("location", ""), j["hostedUrl"]) for j in data]
    return [(j["title"], j.get("location", ""), j["jobUrl"]) for j in data["jobs"] if j.get("isListed", True)]

def wanted(title, location):
    return bool(INDIA.search(location or "") and FRESHER.search(title) and not SENIOR.search(title))

def main():
    try:
        with open("jobs.json", encoding="utf-8") as f:
            old = json.load(f)["jobs"]
    except (OSError, ValueError, KeyError):
        old = []
    jobs, failed = [], []
    for company, kind, slug in SOURCES:
        try:
            req = urllib.request.Request(URLS[kind].format(slug), headers={"User-Agent": "IntervyxJobs/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                rows = parse(kind, json.load(r))
            jobs += [{"company": company, "title": t, "location": l, "url": u} for t, l, u in rows if wanted(t, l)]
        except Exception as e:
            print(f"FAILED {company}: {e}")
            failed.append(company)
            jobs += [j for j in old if j["company"] == company]  # keep last good data
    if len(failed) == len(SOURCES):
        raise SystemExit("All feeds failed; jobs.json left unchanged")
    with open("jobs.json", "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.now(timezone.utc).isoformat(), "jobs": jobs}, f, indent=1)
    print(len(jobs), "jobs saved")

if __name__ == "__main__":
    main()
