#!/usr/bin/env python3
"""Generate public GitHub impact cards. Python 3.11+, no dependencies."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

OWNER = "barrulus"
ROOT = Path(__file__).resolve().parents[1]
PROJECTS = {
    "Azgaar/Fantasy-Map-Generator": "Fantasy Map Generator",
    "noctalia-dev/umbriel": "Umbriel",
    "ottolink-dev/Hesiod": "Hesiod",
    "noctalia-dev/community-umbriel-shaders": "Community Umbriel Shaders",
}
API = "https://api.github.com"

def api(path, params=None, body=None):
    token = os.environ.get("GH_TOKEN")
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": "barrulus-profile-impact",
               "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = "Bearer " + token
    url = API + path + ("?" + urlencode(params) if params else "")
    payload = json.dumps(body).encode() if body is not None else None
    if payload:
        headers["Content-Type"] = "application/json"
    with urlopen(Request(url, data=payload, headers=headers), timeout=45) as r:
        return json.load(r), r.headers

def repos():
    page = 1
    result = []
    while True:
        rows, headers = api(f"/users/{OWNER}/repos",
                            {"type":"owner","per_page":100,"page":page})
        result.extend(r for r in rows
                      if not r["private"] and r["owner"]["login"].lower() == OWNER)
        if 'rel="next"' not in headers.get("Link", ""):
            return result
        page += 1

def count(query):
    data, _ = api("/search/issues", {"q": query, "per_page": 1})
    if data.get("incomplete_results"):
        raise RuntimeError("GitHub search returned incomplete results")
    return data["total_count"]

def collect():
    profile, _ = api(f"/users/{OWNER}")
    owned = repos()
    # The API exposes the contribution calendar to an authenticated viewer.
    # Do not include restricted/private counts or log the credential.
    data, _ = api("/graphql", body={"query": """
      query($login: String!) {
        user(login: $login) {
          contributionsCollection {
            contributionCalendar { totalContributions }
          }
        }
      }
    """, "variables": {"login": OWNER}})
    if data.get("errors") or not data.get("data", {}).get("user"):
        raise RuntimeError("Contribution calendar unavailable; retaining previous SVGs")
    contributions = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    base = f"is:pr is:merged is:public author:{OWNER}"
    external = count(base + f" -user:{OWNER}")
    top = sorted(owned, key=lambda r: (-r["stargazers_count"], r["name"].lower()))[:5]
    community = []
    for repo, name in PROJECTS.items():
        r, _ = api("/repos/" + repo)
        if r["private"]:
            raise RuntimeError("Configured community repository is no longer public")
        community.append({"name":name, "stars":r["stargazers_count"],
                          "forks":r["forks_count"], "merged":count(base+" repo:"+repo)})
    return {
        "date": dt.datetime.now(dt.timezone.utc).date().isoformat(),
        "snapshot": False,
        "contributions": contributions, "external": external,
        "repos":len(owned), "stars":sum(r["stargazers_count"] for r in owned),
        "forks":sum(r["forks_count"] for r in owned), "followers":profile["followers"],
        "top":[{"name":r["name"],"stars":r["stargazers_count"],
                "forks":r["forks_count"],"kind":"Archived" if r["archived"] else
                ("Fork" if r["fork"] else "Non-fork")} for r in top],
        "community":community
    }

def render(data, dark):
    bg, panel, border, fg, muted, gold, track = (
        ("#161a20","#20262e","#343c47","#f3f0e9","#aeb8c3","#e4b85e","#343c47")
        if dark else ("#faf7ef","#fffdf7","#ded7c8","#211e19","#635f55","#946719","#e6dfd1"))
    w,h=920,610
    els = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-labelledby="title desc">',
           '<title id="title">Barrulus open-source impact</title>',
           '<desc id="desc">GitHub activity, repository adoption, and community project statistics.</desc>']
    def rect(x,y,width,height,color,stroke="none",rx=8):
        els.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx}" fill="{color}" stroke="{stroke}"/>')
    def t(x,y,value,size=16,color=fg,weight=400,anchor="start"):
        els.append(f'<text x="{x}" y="{y}" font-family="system-ui, sans-serif" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')
    def num(n):
        return "—" if n is None else f"{n:,}"
    rect(1,1,w-2,h-2,bg,border,18)
    rect(24,22,5,47,gold,rx=2)
    t(42,44,"Open-source side quests",28,gold,700)
    t(42,66,"Building things. Contributing upstream. Making pixels behave.",15,muted)
    labels=[("Contributions · 12 months","contributions"),
            ("Merged PRs · external","external"),("Public repositories","repos"),
            ("Repo stars","stars"),("Repo forks","forks"),("Followers","followers")]
    for i,(label,key) in enumerate(labels):
        x=24+(i%3)*294; y=84+(i//3)*82
        rect(x,y,284,72,panel,border)
        t(x+14,y+33,num(data[key]),29,gold,700)
        t(x+14,y+56,label,14,muted)
    t(24,277,"My repositories",20,fg,700)
    t(470,277,"Communities I help build",20,fg,700)
    rect(24,291,426,239,panel,border)
    rect(470,291,426,239,panel,border)
    top=data["top"]
    maximum=max([r["stars"] for r in top]+[1])
    for i,r in enumerate(top):
        y=322+i*43
        t(38,y,r["name"],15,fg,600)
        t(436,y,f'{num(r["stars"])} stars  ·  {num(r["forks"])} forks',13,muted,400,"end")
        rect(38,y+8,272,5,track,rx=2)
        rect(38,y+8,max(1,round(272*r["stars"]/maximum)),5,gold,rx=2)
        t(436,y+13,r["kind"],11,muted,400,"end")
    t(484,315,"PROJECT",11,muted,600)
    t(775,315,"STARS",11,muted,600,"end")
    t(882,315,"MY MERGED PRs",11,muted,600,"end")
    for i,r in enumerate(data["community"]):
        y=345+i*40
        t(484,y,r["name"],14,fg,600)
        t(775,y,("~" if r.get("approximate") else "")+num(r["stars"]),15,gold,600,"end")
        t(882,y,num(r.get("merged")),15,fg,600,"end")
    t(484,512,"Project-wide stars, not personal credit or users.",12,muted)
    t(24,555,"Owned repositories include forks and archives; external PRs exclude my account.",13,muted)
    t(24,576,"Contribution count is GitHub-visible; it can differ by viewer. PRs are public and lifetime.",13,muted)
    status="Public profile snapshot · per-project PR counts pending" if data.get("snapshot") else "GitHub API · updated daily"
    t(24,594,status+"  ·  "+data["date"],11,muted)
    els.append("</svg>")
    return "\n".join(els)+"\n"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, help="Use a local fixture instead of APIs")
    args=parser.parse_args()
    data=json.loads(args.snapshot.read_text()) if args.snapshot else collect()
    # Render both before replacing files; failed API calls leave prior dashboard intact.
    rendered={theme:render(data, theme=="dark") for theme in ("dark","light")}
    for theme,svg in rendered.items():
        path=ROOT/"assets"/f"impact-{theme}.svg"
        path.parent.mkdir(exist_ok=True)
        path.write_text(svg,encoding="utf-8")
    print("Generated both impact SVGs")

if __name__=="__main__":
    main()
