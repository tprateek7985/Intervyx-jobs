"""Fetch India intern/fresher jobs from public job feeds into jobs.json."""
import html, json, os, re, urllib.error, urllib.parse, urllib.request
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
    ("Netskope", "greenhouse", "netskope"),
    ("HighRadius", "greenhouse", "highradius"),
    ("Twilio", "greenhouse", "twilio"),
    ("Pure Storage", "greenhouse", "purestorage"),
    ("Zeta", "lever", "zeta"),
    ("Mindtickle", "lever", "mindtickle"),
    ("FamPay", "lever", "fampay"),
    ("Sarvam AI", "ashby", "sarvam"),
    ("Swiggy", "smartrecruiters", "Swiggy"),
    ("Freshworks", "smartrecruiters", "Freshworks"),
    ("MongoDB", "greenhouse", "mongodb"),
    ("Databricks", "greenhouse", "databricks"),
    ("Cloudflare", "greenhouse", "cloudflare"),
    ("Stripe", "greenhouse", "stripe"),
    ("Elastic", "greenhouse", "elastic"),
    ("GitLab", "greenhouse", "gitlab"),
    ("Coinbase", "greenhouse", "coinbase"),
    ("Airbnb", "greenhouse", "airbnb"),
    ("Samsara", "greenhouse", "samsara"),
    ("Groww", "greenhouse", "groww"),
    ("Visa", "smartrecruiters", "Visa"),
    ("ServiceNow", "smartrecruiters", "ServiceNow"),
    ("Bosch", "smartrecruiters", "BoschGroup"),
    ("Western Digital", "smartrecruiters", "WesternDigital"),
]
URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{}/postings?limit=100&country=in",
}
INDIA = re.compile(r"\b(india|bengaluru|bangalore|hyderabad|pune|mumbai|delhi|gurgaon|gurugram|noida|chennai|kolkata)\b", re.I)
FRESHER = re.compile(r"\b(intern|internship|fresher|trainee|graduate|apprentice|apprenticeship|entry[- ]level|campus|university|new grad)\b", re.I)
SENIOR = re.compile(r"\b(senior|sr|lead|manager|principal|staff|director|head|architect|vp|avp|ii|iii|iv|expert|sde[- ]?[234]|[2-9]\+? ?(years|yrs))\b", re.I)
EARLY = re.compile(r"\b(associate|junior|jr)\b|\b(engineer|developer|analyst|sde|sdet)[\s-]*(i|1)\b", re.I)
CATEGORIES = [
    ("HR", r"talent|recruit|human resources|\bhr\b|people"),
    ("Product", r"product (manag|design|analy|intern|owner)|\bux\b|\bui\b|designer"),
    ("Business", r"business|sales|marketing|finance|account|growth|operations|customer|legal"),
    ("Software", r"software|developer|engineer|\bsde|\bsdet|data|devops|\bqa\b|security|machine learning"),
]
CITIES = {"Bengaluru": "bengaluru|bangalore", "Hyderabad": "hyderabad", "Pune": "pune", "Mumbai": "mumbai",
          "Delhi NCR": "delhi|gurgaon|gurugram|noida", "Chennai": "chennai", "Kolkata": "kolkata"}

def tag(job):
    title, location = job["title"].replace("_", " "), job["location"]
    years = job.get("years", YEARS.get(job["url"]))
    job["years"] = years
    if re.search(r"\bintern(ship)?\b", title, re.I):
        job["level"] = "Internship"
    elif years is not None and years >= 1:
        job["level"] = "Experienced"
    elif years == 0 or FRESHER.search(title):
        job["level"] = "Fresher"
    else:
        job["level"] = "Not stated"
    job["category"] = next((n for n, p in CATEGORIES if re.search(p, title, re.I)), "Other")
    job["city"] = next((c for c, p in CITIES.items() if re.search(p, location, re.I)), "Other or remote")
    return job

YEARS = {}  # apply link -> minimum years of experience the job asks for (0 means freshers can apply)
NO_EXP = re.compile(r"freshers? (can|may|are welcome|welcome|eligible)|no (prior |previous |work )?experience (is )?(required|needed)", re.I)
NUMBER = re.compile(r"(?<![\d.])(\d{1,2})\s*(?:\+|(?:-|–|—|to)\s*\d{1,2}\s*\+?)?\s*(?:years?|yrs?)\b", re.I)

def min_years(text):
    """Return the lowest experience asked for, or None when the text doesn't say."""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(text or "")))
    if NO_EXP.search(text):
        return 0
    found = [int(m[1]) for m in NUMBER.finditer(text)
             if int(m[1]) <= 15 and "experience" in text[max(0, m.start() - 60):m.end() + 60].lower()]
    return min(found) if found else None

def remember(kind, data, slug):
    for j in data if kind == "lever" else data["content" if kind == "smartrecruiters" else "jobs"]:
        if kind == "greenhouse":
            url, years = j["absolute_url"], min_years(j.get("content"))
        elif kind == "lever":
            parts = [j.get("descriptionPlain"), j.get("additionalPlain")] + [x.get("content") for x in j.get("lists") or []]
            url, years = j["hostedUrl"], min_years(" ".join(p or "" for p in parts))
        elif kind == "ashby":
            url, years = j["jobUrl"], min_years(j.get("descriptionPlain"))
        else:
            level = (j.get("experienceLevel") or {}).get("id")
            url = f"https://jobs.smartrecruiters.com/{slug}/{j['id']}"
            years = {"internship": 0, "entry_level": 0, "associate": 1, "mid_senior_level": 3, "director": 8, "executive": 10}.get(level)
        YEARS[url] = years

def parse(kind, data, slug=""):
    if kind == "smartrecruiters":
        # the employer marks some roles as entry level even when the title doesn't say so
        return [(j["name"], (j.get("location") or {}).get("city", "") + ", India",
                 f"https://jobs.smartrecruiters.com/{slug}/{j['id']}",
                 (j.get("experienceLevel") or {}).get("id") in ("internship", "entry_level")) for j in data["content"]]
    if kind == "greenhouse":
        return [(j["title"], (j.get("location") or {}).get("name", ""), j["absolute_url"]) for j in data["jobs"]]
    if kind == "lever":
        return [(j["text"], (j.get("categories") or {}).get("location", ""), j["hostedUrl"]) for j in data]
    return [(j["title"], j.get("location", ""), j["jobUrl"]) for j in data["jobs"] if j.get("isListed", True)]

def wanted(title, location, entry=False):
    title = title.replace("_", " ")  # "Manager_Siliguri" must still count as a manager role
    return bool(INDIA.search(location or "") and not SENIOR.search(title))

def load(kind, slug):
    rows, offset = [], 0
    while True:
        url = URLS[kind].format(slug)
        if kind == "smartrecruiters":
            url += f"&offset={offset}"
        req = urllib.request.Request(url, headers={"User-Agent": "IntervyxJobs/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
        rows += parse(kind, data, slug)
        remember(kind, data, slug)
        offset += 100
        if kind != "smartrecruiters" or offset >= data.get("totalFound", 0):
            return rows

def unique(jobs):
    seen = {}
    for j in jobs:
        seen.setdefault((j["company"], j["title"].strip().lower(), j["location"].strip().lower()), j)
    return list(seen.values())

# Companies without a public feed, searched through JSearch (name: employer-name pattern)
BIG = {
    "TCS": r"\btcs\b|tata consultancy", "Infosys": r"infosys", "HCLTech": r"\bhcl", "Tech Mahindra": r"tech mahindra",
    "Accenture": r"accenture", "Cognizant": r"cognizant", "Wipro": r"wipro", "LTIMindtree": r"ltimindtree|\bltm\b",
    "Google": r"^google\b", "Microsoft": r"^microsoft\b", "Amazon": r"^amazon\b|\baws\b", "Apple": r"^apple\b",
}
PER_DAY = 6  # 6 searches a day is about 180 a month; the free plan allows 200

def search(company, key):
    q = urllib.parse.urlencode({"query": f"{company} fresher intern jobs in India", "country": "in", "date_posted": "month"})
    # a key works only on the site that issued it, so try OpenWeb Ninja, then RapidAPI
    services = [("https://api.openwebninja.com/jsearch/search-v2?", {"x-api-key": key}),
                ("https://jsearch.p.rapidapi.com/search-v2?",
                 {"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"})]
    errors = []
    for url, headers in services:
        req = urllib.request.Request(url + q, headers={**headers, "User-Agent": "IntervyxJobs/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)["data"]
            break
        except urllib.error.HTTPError as e:
            if e.code not in (401, 403):
                raise
            errors.append(f"{e.code} {e.read(200).decode(errors='replace')}")
    else:
        raise PermissionError(" | ".join(errors))
    return data["jobs"] if isinstance(data, dict) else data

# Only official company sites and major job portals are shown to students
OFFICIAL = ["tcs.com", "tcsapps.com", "infosys.com", "hcltech.com", "techmahindra.com", "accenture.com", "cognizant.com",
            "wipro.com", "ltimindtree.com", "ltm.com", "google.com", "microsoft.com", "amazon.jobs", "apple.com"]
PORTALS = ["linkedin.com", "naukri.com", "indeed.com", "internshala.com", "unstop.com", "foundit.in", "glassdoor.co.in", "glassdoor.com"]

def on(url, domains):
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and any(host == d or host.endswith("." + d) for d in domains)

def safe_link(urls):
    return next((u for domains in (OFFICIAL, PORTALS) for u in urls if on(u, domains)), None)

def pick(company, rows):
    jobs = []
    for r in rows:
        title, place = r.get("job_title") or "", f"{r.get('job_city') or ''}, India"
        url = safe_link([o.get("apply_link") or "" for o in r.get("apply_options") or []]
                        + [r.get("job_apply_link") or ""])
        if re.search(BIG[company], r.get("employer_name") or "", re.I) and wanted(title, place) and url:
            jobs.append({"company": company, "title": title, "location": place.strip(", "), "url": url,
                         "years": min_years(r.get("job_description"))})
    return jobs

def big_companies():
    try:
        with open("big.json", encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {"last": 0, "turn": 0, "jobs": {}}
    key, now = os.environ.get("JSEARCH_KEY"), datetime.now(timezone.utc).timestamp()
    if not key:
        print("JSEARCH_KEY not set: skipping big company search")
    elif now - state["last"] >= 23 * 3600:  # once a day, to stay inside the free limit
        names = list(BIG)
        for i in range(PER_DAY):
            company = names[(state["turn"] + i) % len(names)]
            try:
                rows = search(company, key)
                state["jobs"][company] = pick(company, rows)
                print(f"{company}: {len(rows)} results, {len(state['jobs'][company])} kept")
            except PermissionError as e:
                print(f"JSearch refused the key: {e}")
                break  # don't record this attempt, so the next run tries again
            except Exception as e:
                print(f"FAILED {company}: {e}")
        else:
            state.update(last=now, turn=(state["turn"] + PER_DAY) % len(names))
            with open("big.json", "w", encoding="utf-8") as f:
                json.dump(state, f, indent=1)
    return [j for found in state["jobs"].values() for j in found if safe_link([j["url"]])]

def main():
    try:
        with open("jobs.json", encoding="utf-8") as f:
            old = json.load(f)["jobs"]
    except (OSError, ValueError, KeyError):
        old = []
    jobs, failed = [], []
    for company, kind, slug in SOURCES:
        try:
            rows = load(kind, slug)
            jobs += [{"company": company, "title": t, "location": l, "url": u} for t, l, u, *entry in rows if wanted(t, l, *entry)]
            found = [j for j in jobs if j["company"] == company]
            print(f"{company}: {len(rows)} openings checked, {len(found)} kept")
        except Exception as e:
            print(f"FAILED {company}: {e}")
            failed.append(company)
            jobs += [j for j in old if j["company"] == company]  # keep last good data
    if len(failed) == len(SOURCES):
        raise SystemExit("All feeds failed; jobs.json left unchanged")
    jobs = [tag(j) for j in unique(jobs + big_companies())]
    order = ["Internship", "Fresher", "Not stated", "Experienced"]
    jobs.sort(key=lambda j: order.index(j["level"]))  # interns first
    with open("jobs.json", "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.now(timezone.utc).isoformat(), "jobs": jobs}, f, indent=1)
    print(len(jobs), "jobs saved")

if __name__ == "__main__":
    main()
