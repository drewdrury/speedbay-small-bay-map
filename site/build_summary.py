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
<style>
@page{{size:Letter;margin:0.45in}}
body{{font:10.3px/1.42 Inter,Arial,sans-serif;color:#17191b;margin:0}}
h1{{font:800 22px/1.1 Archivo,Arial,sans-serif;margin:0 0 3px}}h2{{font:700 12.5px Archivo,Arial,sans-serif;margin:12px 0 4px;text-transform:uppercase;letter-spacing:.04em;border-bottom:2px solid #17191b;padding-bottom:2px}}
.sub{{color:#62666a;margin:0 0 8px}}p{{margin:0 0 5px}}ul{{margin:0;padding-left:15px}}li{{margin:0 0 3px}}
.tiles{{display:grid;grid-template-columns:repeat(4,1fr);gap:7px;margin:8px 0 2px}}
.tile{{border:1px solid #d8d5cd;border-top:5px solid #8a8f95;padding:6px 8px;background:#fbfaf7}}.tile .l{{font-weight:700}}.tile .big{{font:800 20px Archivo,Arial,sans-serif}}.tile .s{{color:#3a3d40}}
.t1{{border-top-color:#17191b}}.t2{{border-top-color:#e0a100}}.t3{{border-top-color:#d9480f}}.t4{{border-top-color:#2f6ea8}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:3px 5px;border-bottom:1px solid #d8d5cd;text-align:left}}th{{font-size:9.5px;color:#62666a}}.n{{text-align:right}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}
.foot{{margin-top:10px;color:#62666a;font-size:8.8px}}
</style></head><body>
<h1>Denver Metro Small Bay Landscape</h1>
<p class=sub>A prospecting tool for small bay industrial owners who could sell or contribute their buildings through a DST or UPREIT structure. Concept prototype by Drew Drury, built from public records, December 2026.</p>
<p>Every industrial, warehouse and flex parcel with at least {n(d["min_sf"])} SF of building across the seven metro counties (Denver, Jefferson, Arapahoe, Adams, Douglas, Broomfield, Boulder). Owner-users, government, institutions and Speed Bay's own buildings are set aside, and each remaining building gets a 100-point Fit Score for how likely its owner is to want a tax-deferred exit.</p>
<div class=tiles>{tile("Private targets", T["targets"], "t1")}{tile("Top tier", T["top"], "t2")}{tile("Call first", T["call"], "t3")}{tile("Hold unknown, worth a look", T["hold"], "t4")}</div>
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
