"""One-page PDF-ready summary of the hub, numbers from out/data.json."""
import json, sys
from pathlib import Path
from html import escape as E
d = json.loads(Path(sys.argv[1]).read_text()); dest = Path(sys.argv[2])
T = d["totals"]
n = lambda v: f"{v:,.0f}"
msf = lambda v: f"{v/1e6:.1f}M SF"
usd = lambda v: f"${v/1e9:.2f}B" if v >= 1e9 else f"${v/1e6:.0f}M"
TIER = {"call": "Call first", "top": "Top tier", "hold": "Hold unknown"}
seen = {}
for o in d["private_top"] + d["call_owners"] + d["hold_owners"]:
    if o["tier"] in TIER and o["owner"] not in seen: seen[o["owner"]] = o
own = sorted(seen.values(), key=lambda o: -o["sf"])[:8]
rows = "".join(f"<tr><td><b>{E(o['owner'])}</b></td><td class=n>{o['b']}</td><td class=n>{msf(o['sf'])}</td><td class=n>{usd(o['val'])}</td><td class=n>{'' if o['yrs'] is None else round(o['yrs'])}</td><td>{o['state']}</td><td>{TIER[o['tier']]}</td></tr>" for o in own)
def tile(label, t, cls):
    return f'<div class="tile {cls}"><div class=l>{label}</div><div class=big>{n(t["parcels"])}</div><div class=s>parcels, {n(t["owners"])} owners<br>{msf(t["sf"])}, {usd(t["val"])}</div></div>'
html = f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8><title>Denver Metro Small Bay Landscape: summary</title>
<link href="https://fonts.googleapis.com/css2?family=Source+Serif+4:opsz,wght@8..60,400&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet"><style>
@page{{size:Letter;margin:0.45in}}
body{{font:10.2px/1.45 Inter,Helvetica,Arial,sans-serif;color:#14263b;margin:0}}
.eyebrow{{font:600 8.5px Inter,sans-serif;text-transform:uppercase;letter-spacing:.2em;color:#2958a1;margin:0 0 5px}}
h1{{font:400 28px/1.08 "Source Serif 4",Georgia,serif;letter-spacing:-.012em;color:#082442;margin:0 0 6px}}
h2{{font:600 8.5px Inter,sans-serif;margin:14px 0 6px;text-transform:uppercase;letter-spacing:.2em;color:#082442;border-bottom:1px solid #082442;padding-bottom:4px}}
.sub{{color:#6a7a8c;margin:0 0 8px}}p{{margin:0 0 5px}}ul{{margin:0;padding-left:14px}}li{{margin:0 0 3px}}b{{color:#082442}}
.tiles{{display:grid;grid-template-columns:repeat(4,1fr);gap:0;margin:10px 0 2px;background:#082442;color:rgb(255 255 255/.78)}}
.tile{{padding:10px 12px;border-left:1px solid rgb(255 255 255/.14)}}.tile:first-child{{border-left:0}}
.tile .l{{font:600 7.5px Inter,sans-serif;text-transform:uppercase;letter-spacing:.16em;color:#70a6d9}}.tile .big{{font:400 26px/1.1 "Source Serif 4",Georgia,serif;color:#fff;margin:3px 0}}.tile .s{{font-size:9.3px}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:3.5px 5px;border-bottom:1px solid #d3d7dd;text-align:left}}th{{font:600 7.5px Inter,sans-serif;text-transform:uppercase;letter-spacing:.12em;color:#6a7a8c}}.n{{text-align:right}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}
.foot{{margin-top:12px;color:#6a7a8c;font-size:8.6px;border-top:1px solid #d3d7dd;padding-top:6px}}
</style></head><body>
<p class=eyebrow>Small bay industrial prospects</p>\n<h1>Denver Metro Small Bay Landscape</h1>
<p class=sub>A prospecting tool for small bay industrial owners who could sell or contribute their buildings through a DST or UPREIT structure. Concept prototype by Drew Drury, built from public records, December 2026.</p>
<p>Every industrial, warehouse and flex parcel with at least {n(d["min_sf"])} SF of building across the seven metro counties (Denver, Jefferson, Arapahoe, Adams, Douglas, Broomfield, Boulder). Owner-users, government, institutions and Speed Bay's own buildings are set aside, and each remaining building gets a 100-point Fit Score for how likely its owner is to want a tax-deferred exit.</p>
<div class=tiles>{tile("Private targets", T["targets"], "t1")}{tile("Top tier", T["top"], "t2")}{tile("Call first", T["call"], "t3")}{tile("Hold unknown", T["hold"], "t4")}</div>
<p class=sub style="margin-top:4px">From {n(T["sized"])} parcels of {n(d["min_sf"])}+ SF. Values are assessor actual (market) value for tax year 2026. Top tier includes call first.</p>
<h2>Largest private owners in the top groups</h2>
<table><thead><tr><th>Owner</th><th class=n>Bldgs</th><th class=n>Building SF</th><th class=n>Actual value</th><th class=n>Yrs held</th><th>Mailing</th><th>Group</th></tr></thead><tbody>{rows}</tbody></table>
<div class=cols><div>
<h2>Methodology</h2>
<ul>
<li><b>Sources:</b> county assessor files for all seven counties, the Colorado statewide parcel layer, Colorado Secretary of State entity records, and Overture Maps buildings, addresses and places.</li>
<li><b>Prospects:</b> private owners only. Owner-users are removed when the mailing address matches the site, the owner name matches a business on site, or the owner is a known corporate user. REITs, funds and national developers are shown as their own layer.</li>
<li><b>Fit Score (100):</b> years held 30, building size 20, individual, family or trust owner 20, older building 10, out-of-state owner 10, owns two or more qualifying buildings 10.</li>
<li><b>Groups:</b> top tier is 60+ points and held 15+ years; call first is 75+. Owners with no usable sale date who would otherwise qualify go in "Hold unknown, worth a look".</li>
<li><b>Multi-tenant:</b> estimated from county unit counts and suite addresses, otherwise marked "not verified".</li>
</ul></div><div>
<h2>How it can be used</h2>
<ul>
<li><b>Work the call list:</b> start with the {T["call"]["owners"]} call-first owners, long holders of older buildings with large embedded gains.</li>
<li><b>Filter the map:</b> by group, county, size, owner type, out-of-state, multi-tenant and hold length, with owner portfolios rolled up across LLCs.</li>
<li><b>Lead with the tax math:</b> the contribution page compares a cash sale with a 721 contribution or a 1031 into a DST, using each owner's own purchase year and value.</li>
<li><b>Keep it current:</b> one Python pipeline rebuilds every number from public data, and can extend to other metros or join with in-house deal and lease data.</li>
</ul></div></div>
<p class=foot>Owner names are as recorded in public records; no contact details are included. Sale dates are missing in Jefferson, Arapahoe and Broomfield, which publish no deed history. The DST and UPREIT structure is illustrative, based on market structures today. Not tax, legal or investment advice. Not affiliated with or endorsed by Speed Bay Warehouse Solutions.</p>
</body></html>"""
dest.write_text(html)
