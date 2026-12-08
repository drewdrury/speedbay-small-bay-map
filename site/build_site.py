"""Build the Speed Bay hub from one pipeline run so every number ties to the run outputs.

usage: python build_site.py <outputs/DATE dir> <out dir>
"""
from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
SRC, DEST = Path(sys.argv[1]), Path(sys.argv[2])
DEST.mkdir(parents=True, exist_ok=True)
subprocess.run([sys.executable, str(HERE / "build_data.py"), str(SRC), str(DEST)], check=True)
for f in ["site.css", "map.html", "contribution.html"]:
    shutil.copy(HERE / f, DEST / f)
for f in ["basemap.json", "counties.geojson", "streets_index.json", "landmarks.json"]:
    shutil.copy(HERE / "assets" / f, DEST / f)
shutil.copytree(HERE / "assets" / "streets", DEST / "streets", dirs_exist_ok=True)

D = json.loads((DEST / "data.json").read_text())
T, E = D["totals"], html.escape


def n(v):
    return f"{int(round(float(v or 0))):,}"


def msf(v):
    v = float(v or 0)
    return f"{v / 1e6:.1f}M SF" if v >= 1e6 else f"{v / 1e3:,.0f}K SF"


def money(v):
    v = float(v or 0)
    return f"${v / 1e6:.1f}M" if v >= 1e6 else f"${v / 1e3:,.0f}K"


def yrs(v):
    return "Unknown" if v is None else f"{v:.0f}"


HEAD = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="claude:search" content="{search}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Archivo:wght@700;800&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="site.css"></head><body>
<nav class="nav"><span class="brand">Small bay prospects, Denver metro</span>{nav}</nav><div class="stripe"></div><main>
"""
PAGES = [("index.html", "Overview"), ("map.html", "Map"), ("contribution.html", "DST and contribution path"), ("methodology.html", "Methodology")]
FOOT = """</main><footer class="band"><div class="inner">
<p>Parcel and assessor data: State of Colorado OIT and the Assessors of Adams, Arapahoe, Boulder, Broomfield, Denver, Douglas and Jefferson counties. Building and address data: Overture Maps Foundation (ODbL, CDLA). Public records as of {asof}; owners can change after a county's last load.</p>
<p>Concept prototype by Drew Drury, built only from public information and meant to be illustrative. Not a valuation, offer, or tax or investment advice. Not affiliated with or endorsed by Speed Bay Warehouse Solutions.</p>
</div></footer>
<script>new MutationObserver(()=>{{for(const c of document.querySelectorAll('.stack td:not([data-l])')){{let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}}}).observe(document,{{childList:true,subtree:true}})</script>
</body></html>"""


def head(title, search, cur):
    nav = "".join(f'<a href="{h}"{" aria-current=\"page\"" if h == cur else ""}>{l}</a>' for h, l in PAGES)
    return HEAD.format(title=title, search=E(search), nav=nav)


def bays(rows, maxv, fmt=n):
    out = ['<div class="bays">']
    for label, v, color, note in rows:
        w = max(1.2, 100 * float(v) / maxv) if maxv else 0
        out.append(f'<div class="bay"><span>{label}</span><span class="bar"><i style="width:{w:.1f}%;background:{color}"></i></span>'
                   f'<span class="val"><b>{fmt(v)}</b>{(" " + note) if note else ""}</span></div>')
    return "".join(out) + "</div>"


TL = {"call": "Call first", "top": "Top tier", "hold": "Hold unknown", "other": "Other"}


def owner_table(rows, cols):
    cols = [c for c in cols if c[0] != "Actual value" or any(r.get("val") for r in rows)]
    th = "".join(f'<th{" class=n" if c[2] else ""}>{c[0]}</th>' for c in cols)
    body = "".join("<tr>" + "".join(f'<td{" class=n" if c[2] else ""}>{c[1](r)}</td>' for c in cols) + "</tr>" for r in rows)
    return f'<div class="scroll"><table class="stack"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


OWN = ("Owner", lambda r: f'<span class="dot d-{r["tier"]}"></span><b>{E(r["owner"])}</b>', False)
BLD = ("Buildings", lambda r: n(r["b"]), True)
SF = ("Building SF", lambda r: n(r["sf"]), True)
VAL = ("Actual value", lambda r: money(r["val"]) if r.get("val") else "", True)
YRS = ("Years held", lambda r: yrs(r["yrs"]), True)
OLD = ("Oldest built", lambda r: str(r["oldest"] or ""), True)
SC = ("Best score", lambda r: str(r["score"] or ""), True)
MAIL = ("Mailing", lambda r: E(f'{r["city"]}, {r["state"]}'), False)
TIER = ("Best tier", lambda r: TL[r["tier"]], False)

tg, top, call, hold, inst = T["targets"], T["top"], T["call"], T["hold"], T["inst"]
L = D["landscape"]
cls = L["by_class"]
priv_sf = cls.get("Private LLC or partnership", {}).get("sf", 0)
fam_sf = cls.get("Individual", {}).get("sf", 0) + cls.get("Trust or estate", {}).get("sf", 0)

# ------------------------------------------------------------------ overview / one-pager
idx = head("Small bay prospects overview",
           "One-page overview of small bay industrial ownership in the seven-county Denver metro: how many buildings of 20,000 SF or more there are, who owns them, the largest private portfolios and the long-hold owners most likely to contribute property or sell into a DST. A prospecting brief like a broker's market overview.",
           "index.html")
maxc = max(c["sf"] for c in D["by_county"])
vint_order = ["Before 1970", "1970s", "1980s", "1990 to 2004", "2005 or later", "Unknown"]
idx += f"""
<section class="band"><div class="inner">
<h1>Denver Metro Small Bay Landscape</h1>
<p class="lede">I screened every industrial, warehouse and flex building of {n(D["min_sf"])} SF or more in the seven metro counties, took out owner-users, public owners and institutions, and scored what was left on how likely each owner is to sell or contribute the building into a Speed Bay vehicle. {n(top["parcels"])} parcels make the top tier, and {n(call["parcels"])} of those are call first.</p>
<div class="figs">
 <div class="fig"><b>{n(tg["parcels"])}</b><span>target parcels, {msf(tg["sf"])} held by {n(tg["owners"])} private owners</span></div>
 <div class="fig top"><b>{n(top["parcels"])}</b><span>top tier parcels, {msf(top["sf"])} across {n(top["owners"])} owners</span></div>
 <div class="fig call"><b>{n(call["parcels"])}</b><span>call first parcels, {msf(call["sf"])} across {n(call["owners"])} owners</span></div>
 <div class="fig hold"><b>{n(hold["parcels"])}</b><span>parcels with no hold date that are still worth a look, {msf(hold["sf"])}</span></div>
</div>
<p><a class="btn" href="map.html">Open the map</a> <a class="btn sec" href="contribution.html">See the DST and contribution path</a></p>
</div></section>

<section class="band" style="background:var(--card);border-block:1px solid var(--line)"><div class="inner">
<h2>From {n(T["industrial"])} industrial parcels to {n(call["parcels"])} calls</h2>
{bays([("Industrial, warehouse or flex parcels", T["industrial"], "var(--other)", ""),
       (f'With at least {n(D["min_sf"])} SF', T["sized"], "var(--ink2)", ""),
       ("Private ownership, removed owner-users", tg["parcels"], "var(--ink)", ""),
       ("Top tier: score 60+, held 15+ years", top["parcels"], "var(--top)", ""),
       ("Call first: score 75+", call["parcels"], "var(--call)", "")], T["industrial"])}
<p class="small muted">Taken out between the second and third rows: {n(T["owner_users"])} parcels whose owner uses the building ({n(T["corporate"])} of them large corporate users), {n(inst["parcels"])} owned by REITs, funds and other institutions ({msf(inst["sf"])}, still shown on the map), {n(T["gov"])} public, utility, rail, church or school owners, and {n(T["speedbay"])} Speed Bay already owns in Commerce City.</p>
</div></section>

<section class="band"><div class="inner">
<h2>The landscape</h2>
<div class="grid">
 <div class="card"><h3 style="margin-top:0">Target SF by owner type</h3>
 {bays([(k, v["sf"], "var(--top)" if k != "Private LLC or partnership" else "var(--ink)", "") for k, v in sorted(cls.items(), key=lambda x: -x[1]["sf"])], max(v["sf"] for v in cls.values()), msf)}
 <p class="small muted">Most family holdings sit in an LLC or partnership. Individuals and trusts hold {msf(fam_sf)} directly.</p></div>
 <div class="card"><h3 style="margin-top:0">Target SF by year the oldest building was built</h3>
 {bays([(k, L["by_vintage"][k]["sf"], "var(--ink)", "") for k in vint_order if k in L["by_vintage"]], max(v["sf"] for v in L["by_vintage"].values()), msf)}
 <p class="small muted">Older buildings carry the lowest tax basis, which is what makes a contribution worth more than a sale.</p></div>
</div>
<div class="figs">
 <div class="fig"><b>{msf(L["hold20"]["sf"]).replace(" SF", "")}</b><span>SF held 20 years or more ({n(L["hold20"]["parcels"])} parcels)</span></div>
 <div class="fig"><b>{msf(L["oos"]["sf"]).replace(" SF", "")}</b><span>SF with an out-of-state owner ({n(L["oos"]["parcels"])} parcels)</span></div>
 <div class="fig"><b>{n(T["mt_likely"])}</b><span>targets likely multi-tenant from suite addresses or unit counts; the rest are not verified</span></div>
</div>
<div class="scroll"><table class="stack"><thead><tr><th>County</th><th class="n">20K+ SF parcels</th><th class="n">Targets</th><th class="n">Target SF</th><th class="n">Call first</th><th class="n">Top tier</th><th class="n">Hold unknown</th><th class="n">Institutional</th></tr></thead><tbody>
{"".join(f'<tr><td><b>{c["c"]}</b></td><td class="n">{n(c["sized"])}</td><td class="n">{n(c["targets"])}</td><td class="n">{msf(c["sf"])}</td><td class="n">{n(c["call"])}</td><td class="n">{n(c["top"] + c["call"])}</td><td class="n">{n(c["hold"])}</td><td class="n">{n(c["inst"])}</td></tr>' for c in D["by_county"])}
</tbody></table></div>
</div></section>

<section class="band" style="background:var(--card);border-block:1px solid var(--line)"><div class="inner">
<h2>Largest private LLC and partnership portfolios</h2>
<p>Ranked by qualifying building SF in the seven counties, with related LLCs combined where they share an owner. These are the portfolios big enough to move the needle in one transaction.</p>
{owner_table(D["private_top"], [OWN, BLD, SF, VAL, YRS, OLD, MAIL, TIER])}
</div></section>

<section class="band"><div class="inner">
<h2>DST and contribution prospects</h2>
<p>Call first owners: Fit Score 75 or more and held at least 15 years. Long holds mean low basis, which is where deferring the tax is worth the most. <a href="contribution.html">How the two routes work</a>.</p>
{owner_table(D["call_owners"], [OWN, BLD, SF, VAL, SC, YRS, OLD, MAIL])}
<h3>Worth a look: no usable sale on record</h3>
<p class="small">These would be top tier if they have owned the building 15 years or more. Some counties publish no deed history, so the hold date is missing. The building is old enough, and a quick title check settles it.</p>
{owner_table(D["hold_owners"], [OWN, BLD, SF, VAL, OLD, MAIL])}
</div></section>
"""
idx += FOOT.format(asof=D["asof"])
(DEST / "index.html").write_text(idx)

# ------------------------------------------------------------------ methodology
sd = D.get("score_dist") or {}
meth = head("Small bay methodology",
            "Methodology for the Denver small bay industrial prospect map: the public sources for each county, the 20,000 SF filter, how owner-users, institutions and public owners are removed, how related LLCs are combined, the Fit Score weights and tier cutoffs, and known limits of the data.",
            "methodology.html")
meth += f"""
<section class="band"><div class="inner narrow">
<h1>How the list was built</h1>
<p class="lede">Public records only, run as one Python script that anyone can rerun. Every threshold and weight below sits in one configuration file.</p>

<h2>1. Find the buildings</h2>
<p>The statewide parcel layer has owners and sales but no building size, so each county's assessor data supplies building square feet, year built and use type. A parcel counts when its industrial, warehouse or flex buildings total {n(D["min_sf"])} SF or more. There is no upper limit. Self-storage and auto service buildings are left out.</p>
<div class="scroll"><table class="stack"><thead><tr><th>County</th><th>Building data</th><th class="n">20K+ SF parcels</th></tr></thead><tbody>
<tr><td>Denver</td><td>City open data parcels (CC BY 3.0) and deed history</td><td class="n">{n(D["by_county"][0]["sized"])}</td></tr>
<tr><td>Adams</td><td>Assessor improvements, one row per building, and sales table</td><td class="n">{n(D["by_county"][1]["sized"])}</td></tr>
<tr><td>Arapahoe</td><td>Assessor map service; main building per parcel only</td><td class="n">{n(D["by_county"][2]["sized"])}</td></tr>
<tr><td>Jefferson</td><td>Assessor 2025 commercial reappraisal spreadsheet</td><td class="n">{n(D["by_county"][3]["sized"])}</td></tr>
<tr><td>Boulder</td><td>Assessor public data files, per building, with sales</td><td class="n">{n(D["by_county"][4]["sized"])}</td></tr>
<tr><td>Douglas</td><td>County open data, per building, with sales</td><td class="n">{n(D["by_county"][5]["sized"])}</td></tr>
<tr><td>Broomfield</td><td>Assessor commercial extract, which also marks multi-tenant buildings</td><td class="n">{n(D["by_county"][6]["sized"])}</td></tr>
</tbody></table></div>
<p class="small muted">Building outlines from Overture Maps were used as a cross-check: the outline area agrees with the county figure within 25% on most parcels, from about 73% of parcels in Boulder (finished SF) to 90% in the best-matched county.</p>

<h2>2. Decide who is a prospect</h2>
<ul>
<li><b>Owner-users are out</b> ({n(T["owner_users"])} parcels): the owner's mailing street matches the property, a business at the address shares the owner's name, or the owner is a known corporate user such as a grocer, brewer or distributor ({n(T["corporate"])} parcels, each with an evidence note). Drew's rule: keep them out unless public information shows the business is for sale.</li>
<li><b>Institutions are set aside</b> ({n(inst["parcels"])} parcels, {msf(inst["sf"])}): REITs, funds, insurers and national developers, matched by name and checked against public sources. They appear on the map as outlines, not as targets.</li>
<li><b>Public and nonprofit owners are out</b> ({n(T["gov"])} parcels): government, utilities, railroads, churches and schools.</li>
<li><b>Speed Bay's own buildings are out</b> ({n(T["speedbay"])} parcels): the Park Industrial parcels in Commerce City, found by the May 2026 deed to SB Commerce City EAT LLC.</li>
<li><b>Related owners are combined</b>: LLCs that share a principal address or registered agent with the Colorado Secretary of State, plus a reviewed alias list for family groups that file under several names.</li>
</ul>

<h2>3. Score each building</h2>
<div class="scroll"><table class="stack"><thead><tr><th>Trait</th><th class="n">Points</th><th>How it is measured</th></tr></thead><tbody>
<tr><td>Years held</td><td class="n">30</td><td>Since the last sale of $10,000 or more: 10 to 15 years 10, 15 to 20 years 18, 20 to 30 years 24, 30+ years 30</td></tr>
<tr><td>Building size</td><td class="n">20</td><td>20K to 35K SF 5, 35K to 60K 10, 60K to 100K 15, 100K+ 20</td></tr>
<tr><td>Owner type</td><td class="n">20</td><td>Individual or trust 20, private LLC or partnership 10, institution 0</td></tr>
<tr><td>Older building</td><td class="n">10</td><td>Built before 1990 10, 1990 to 2004 5</td></tr>
<tr><td>Out-of-state owner</td><td class="n">10</td><td>Mailing address outside Colorado</td></tr>
<tr><td>Owns 2+ qualifying buildings</td><td class="n">10</td><td>Across the seven counties, after combining related owners</td></tr>
</tbody></table></div>
<p><b>Top tier</b>: score 60 or more and held at least 15 years. <b>Call first</b>: top tier with a score of 75 or more. <b>Hold unknown, worth a look</b>: no usable sale on record, but the parcel would be top tier with a 15-year hold and the building is at least 15 years old.</p>
<p class="small muted">Score spread across targets: {", ".join(f"{k}: {v:,}" for k, v in sd.items())}.</p>

<h2>4. Estimate multi-tenant buildings</h2>
<p>A building is marked likely multi-tenant when the county records two or more units, Broomfield marks it "Industrial Multi", or the state address points list three or more suite addresses inside the parcel. Everything else says "not verified". Suite addresses are sparse in Adams and Douglas, so "not verified" there usually means no data, not a single tenant.</p>

<h2>Known limits</h2>
<ul>
<li>{n(T["no_hold"])} targets have no usable sale date. Jefferson, Arapahoe and Broomfield publish no deed history, so a quitclaim or a transfer into an LLC hides the original purchase.</li>
<li>The statewide parcel layer was loaded in April 2026, so recent sales may show the prior owner. Speed Bay's own purchase is one example.</li>
<li>Building SF is measured differently by county: Arapahoe is heated area of the main building, Jefferson is total gross area from 2025, Boulder is finished area.</li>
<li>Owner-user and institution screens use names, addresses and business listings. A name can slip through either way, so the review flag marks owners that look like operating companies for a manual check before outreach.</li>
<li>Values are the assessor's actual (market) value for tax year 2026: county files for Denver, Adams, Douglas and Boulder, and the statewide parcel layer for Arapahoe, Jefferson and Broomfield. Actual value is set by mass appraisal, so it can sit well below a sale price. Assessed value (about 25% of actual for commercial property) is shown on the map only where the county publishes it.</li>
<li>Owner names are shown as recorded in public records. Contact details are not included.</li>
</ul>
<p class="small muted">Code: <a href="https://github.com/drewdrury/speedbay-small-bay-map">github.com/drewdrury/speedbay-small-bay-map</a>.</p>
</div></section>
"""
meth += FOOT.format(asof=D["asof"])
(DEST / "methodology.html").write_text(meth)
print("built", DEST)
