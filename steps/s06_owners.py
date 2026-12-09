"""Step 06: owners. Normalize, group, classify, flag Speed Bay, find owner-users.

Group key
  - entities (LLC, Inc, LP...): normalized name; Colorado entity names are unique statewide
  - individuals and trusts: normalized name + mailing street + mailing ZIP
  - Secretary of State link: entities sharing a principal office address or an individual registered
    agent are joined (commercial agents and busy addresses never link; config owners.entity_linking)
Owner class: excluded (government, utility, railroad, church, school...), institution (institutional
list or REIT and fund words), trust_estate, individual, private_entity.
Owner-user (excluded from targets, kept in a separate list): mailing street equals situs street, the owner name
shares a distinctive token with an Overture place inside the parcel, a confirmed corporate user, or self-storage.
Institutional owners get status "institutional owner": not targets, kept in every export and on the map.
"""
from __future__ import annotations

import re

import pandas as pd

from lib.common import ROOT, arcgis_query, interim_dir, load_config, log, raw_dir, sql_in
from lib.normalize import TRUST_RE, norm_addr, norm_name, owner_type, street_core, zip5

STEP = "06_owners"
ADAMS_SALES = "https://services3.arcgis.com/4PNQOtAivErR7nbT/ArcGIS/rest/services/Property_Sales/FeatureServer/0"
SOS_COLS = {"name": "entityname", "p_addr": "principaladdress1", "p_zip": "principalzipcode",
            "a_first": "agentfirstname", "a_last": "agentlastname", "a_org": "agentorganizationname",
            "a_zip": "agentprincipalzipcode"}
_TOK = re.compile(r"[A-Z0-9]+")


class UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def entity_word(norm: str, ent_re) -> bool:
    """Entity words (CENTER, SQUARE, VENTURE...). PARK alone in a short name is a surname, not a park."""
    hits = {m.group(1) for m in ent_re.finditer(norm)}
    if hits == {"PARK"}:
        return len(norm.split()) > 3
    return bool(hits)


def classify(norm: str, inst_re, word_re, excl_re, ent_re) -> str:
    if not norm:
        return "unknown"
    if excl_re.search(norm):
        return "excluded"
    if inst_re.search(norm) or word_re.search(norm):
        return "institution"
    t = owner_type(norm)
    if t == "entity" or entity_word(norm, ent_re):
        return "private_entity"
    if t == "trust" or TRUST_RE.search(norm):
        return "trust_estate"
    return "individual"


def tokens(s: str, stop: set, minlen: int) -> set:
    return {t for t in _TOK.findall(str(s).upper()) if len(t) >= minlen and t not in stop and not t.isdigit()}


def sos_links(cfg: dict, entity_names: set) -> tuple[UF, dict]:
    uf, reason = UF(), {}
    el = cfg["owners"]["entity_linking"]
    sos = pd.read_csv(cfg["sos_entities_file"], dtype=str, usecols=lambda c: c in SOS_COLS.values())
    sos = sos.rename(columns={v: k for k, v in SOS_COLS.items()})
    sos["name_norm"] = sos["name"].map(norm_name)
    sos["p_key"] = sos.p_addr.map(norm_addr).map(street_core) + "|" + sos.p_zip.map(zip5)
    indiv = sos.a_org.fillna("") == ""
    an = (sos.a_first.fillna("") + " " + sos.a_last.fillna("")).str.upper().str.strip()
    sos["a_key"] = (an + "|" + sos.a_zip.map(zip5)).where(indiv & (an != ""))
    comm = re.compile("|".join(el["commercial_agent_patterns"]))
    ac, pc = sos.a_key.value_counts(), sos.p_key.value_counts()
    bad_a = set(ac[ac > el["max_entities_per_agent"]].index) | {k for k in ac.index if comm.search(k)}
    bad_p = set(pc[pc > el["max_entities_per_principal_address"]].index) | {
        k for k in pc.index if k.startswith("|") or k.endswith("|")}
    m = sos[sos.name_norm.isin(entity_names)].drop_duplicates("name_norm")
    log(STEP, "entities_matched_to_sos", len(m), f"of {len(entity_names)}")
    for col, bad, why in [("p_key", bad_p, "shared principal address"), ("a_key", bad_a, "shared registered agent")]:
        ok = m[m[col].notna() & ~m[col].isin(bad)]
        for _, g in ok.groupby(col):
            names = list(g.name_norm)
            if len(names) > 1:
                for n in names[1:]:
                    uf.union(names[0], n)
                for n in names:
                    reason.setdefault(n, set()).add(why)
    return uf, reason


def main() -> None:
    cfg = load_config()
    oc = cfg["owners"]
    df = pd.read_parquet(interim_dir() / "parcels_spatial.parquet")

    df["owner_name"] = df.owner.fillna("").str.strip()
    df["owner_name2"] = df.owner2.fillna("").str.strip()
    df["owner_norm"] = df.owner_name.map(norm_name)
    df["mail_street"] = df.ownerAdd.fillna("").str.strip()
    df["mail_city"] = df.ownAddCty.fillna("").str.strip()
    df["mail_state"] = df.ownAddStt.fillna("").str.strip().str.upper()
    df["mail_zip"] = df.ownAddZip.fillna("").map(zip5)
    df["mail_norm"] = df.mail_street.map(norm_addr)
    df["situs"] = df.situsAdd.fillna("").str.strip()
    df["situs_city"] = df.sitAddCty.fillna("").str.strip()

    inst = pd.read_csv(ROOT / oc["institutions_file"])
    inst_re = re.compile("|".join(inst.pattern))
    word_re, excl_re = re.compile(oc["institution_word_regex"]), re.compile(oc["excluded_regex"])
    ent_re = re.compile(oc["entity_words_regex"])
    df["owner_class"] = df.owner_norm.map(lambda n: classify(n, inst_re, word_re, excl_re, ent_re))
    df["institution_name"] = df.owner_norm.map(
        lambda n: next((o for p, o in zip(inst.pattern, inst.owner) if re.search(p, n)), ""))

    # ---- grouping
    ent = df.owner_class.isin(["private_entity", "institution", "excluded"])
    mkey = df.mail_norm.map(street_core) + "|" + df.mail_zip
    df["owner_key"] = df.owner_norm.where(ent, df.owner_norm + "|" + mkey)
    df.loc[df.owner_norm == "", "owner_key"] = None
    uf, reason = sos_links(cfg, set(df.loc[ent, "owner_norm"]))
    df["group_key"] = df.owner_key.map(lambda k: uf.find(k) if isinstance(k, str) else None)
    df["sos_link_reason"] = df.owner_norm.map(lambda n: "; ".join(sorted(reason.get(n, []))))
    # owner aliases (inputs/owner_aliases.csv): same family or company split across names and mailings
    al = pd.read_csv(ROOT / oc["owner_aliases_file"])
    hit = df.owner_norm.map(lambda n: next(((g, e) for p, g, e in zip(al.pattern, al.group_name, al.evidence)
                                            if re.search(p, n)), ("", "")))
    df["alias_group"], df["alias_evidence"] = hit.str[0], hit.str[1]
    remap = df[df.alias_group != ""].drop_duplicates("group_key").set_index("group_key").alias_group
    m = df.group_key.isin(remap.index) & (df.alias_group == "")
    df.loc[m, "alias_evidence"] = df.loc[m, "group_key"].map(
        df[df.alias_group != ""].drop_duplicates("group_key").set_index("group_key").alias_evidence)
    df.loc[m, "alias_group"] = df.loc[m, "group_key"].map(remap)
    df.loc[df.alias_group != "", "group_key"] = "ALIAS: " + df.alias_group
    log(STEP, "alias_parcels", int((df.alias_group != "").sum()), df.alias_group[df.alias_group != ""].value_counts().to_dict())
    # institution or exclusion flags spread across a linked group
    for flag in ["institution", "excluded"]:
        g = df.groupby("group_key").owner_class.agg(lambda s, f=flag: (s == f).any())
        hit = df.group_key.map(g).fillna(False).astype(bool) & ~df.owner_class.isin(["excluded"])
        df.loc[hit & (df.owner_class != flag), "owner_class"] = flag if flag == "institution" else df.owner_class
    log(STEP, "owner_groups", int(df.group_key.nunique()))

    # ---- corporate users (inputs/corporate_users.csv): operating companies confirmed at their property
    cu = pd.read_csv(ROOT / oc["corporate_users_file"])
    def cu_match(n):
        return next(((c, e) for p, c, e in zip(cu.pattern, cu.company, cu.evidence) if re.search(p, n)), ("", ""))
    m = df.owner_norm.map(cu_match)
    df["corporate_user"], df["corporate_user_evidence"] = m.str[0], m.str[1]
    # spread across a linked owner group (e.g. Dillon Companies and Dillon Real Estate)
    gcu = df[df.corporate_user != ""].groupby("group_key")[["corporate_user", "corporate_user_evidence"]].first()
    miss = (df.corporate_user == "") & df.group_key.isin(gcu.index) & (df.owner_class != "excluded")
    df.loc[miss, "corporate_user"] = df.loc[miss, "group_key"].map(gcu.corporate_user)
    df.loc[miss, "corporate_user_evidence"] = df.loc[miss, "group_key"].map(gcu.corporate_user_evidence)
    log(STEP, "corporate_user_parcels", int((df.corporate_user != "").sum()),
        df.loc[df.corporate_user != "", "corporate_user"].value_counts().to_dict())

    # ---- Speed Bay
    sb_re = re.compile(oc["speed_bay_regex"])
    df["speed_bay_by_name"] = df.owner_norm.str.contains(sb_re)
    known = pd.Series(False, index=df.index)
    sit = df.situs.str.upper()
    num = pd.to_numeric(sit.str.extract(r"^(\d+)")[0], errors="coerce")
    city_ok = df.situs_city.str.upper().str.contains(oc["speed_bay_known_city"]) | (df.county == "Adams")
    for k in oc["speed_bay_known_addresses"]:
        known |= city_ok & sit.str.contains(k["street"], regex=False) & num.between(k["from"], k["to"])
    df["speed_bay_known_address"] = known
    sb_names = sorted(df.loc[known, "owner_name"].unique())
    log(STEP, "speed_bay_known_address_parcels", int(known.sum()), f"composite owners: {sb_names}")
    # The composite owner can predate the June 2026 purchase: read the latest deed grantee too.
    sb = df.loc[known & (df.county == "Adams"), ["parcel_id", "situs", "owner_name"]].copy()
    if len(sb):
        recs = arcgis_query(ADAMS_SALES, f"parcelnb IN ({sql_in(sb.parcel_id)})",
                            "parcelnb,saledt,salep,deedtype,grantor,grantee", page=2000)
        s = pd.DataFrame(recs)
        if len(s):
            s = s.sort_values("saledt").groupby("parcelnb").tail(1)
            s["latest_deed_date"] = pd.to_datetime(s.saledt, unit="ms").dt.date
            sb = sb.merge(s.rename(columns={"parcelnb": "parcel_id"})[
                ["parcel_id", "latest_deed_date", "salep", "deedtype", "grantor", "grantee"]], on="parcel_id", how="left")
        sb["speed_bay_deed"] = sb.get("grantee", pd.Series("", index=sb.index)).fillna("").map(norm_name).str.contains(sb_re)
        sb.to_csv(interim_dir() / "speed_bay_known_parcels.csv", index=False)
        # flag a known-address parcel only when the latest deed went to a Speed Bay entity
        confirmed = set(sb.loc[sb.speed_bay_deed, "parcel_id"])
        df["speed_bay_known_address"] = known & ((df.county != "Adams") | df.parcel_id.isin(confirmed))
        df["speed_bay_latest_grantee"] = df.parcel_id.map(sb.set_index("parcel_id").get("grantee", pd.Series(dtype=str)))
        log(STEP, "speed_bay_latest_grantees", sb.get("grantee", pd.Series(dtype=str)).value_counts().to_dict())
    log(STEP, "speed_bay_name_parcels", int(df.speed_bay_by_name.sum()))

    df["speed_bay"] = df.speed_bay_by_name | df.speed_bay_known_address
    log(STEP, "speed_bay_parcels", int(df.speed_bay.sum()))

    # ---- owner-users
    stop = set(oc["owner_user_stopwords"])
    minlen = oc["owner_user_min_token_len"]
    same_street = (df.mail_norm.map(street_core) != "") & (
        df.mail_norm.map(street_core) == df.situs.map(norm_addr).map(street_core))
    # A token is distinctive only if it is rare across all metro place names, and places that are
    # really the property's own name (business park, commerce center...) never count.
    allp = pd.read_parquet(raw_dir() / "overture_places.parquet", columns=["name"])
    freq: dict[str, int] = {}
    for nm in allp.name.dropna():
        for t in tokens(nm, stop, minlen):
            freq[t] = freq.get(t, 0) + 1
    maxf = oc["owner_user_max_token_places"]
    prop_re = re.compile(oc["owner_user_ignore_place_regex"])
    place_hit = []
    for n, places in zip(df.owner_norm, df.places_inside.fillna("")):
        if not places:
            place_hit.append("")
            continue
        ot = {t for t in tokens(n, stop, minlen) if freq.get(t, 0) <= maxf}
        hits = [p for p in places.split(" | ") if not prop_re.search(p) and ot & tokens(p, stop, minlen)]
        place_hit.append(hits[0] if hits else "")
    df["owner_user_place"] = place_hit
    # self-storage is not small bay: by name, or a STORAGE-named owner with a self-storage business on site
    ss_name, ss_place = re.compile(oc["self_storage_name_regex"]), re.compile(oc["self_storage_place_regex"])
    df["self_storage"] = df.owner_norm.str.contains(ss_name) | (
        df.owner_norm.str.contains(r"STORAGE") & df.places_inside.fillna("").str.contains(ss_place))
    log(STEP, "self_storage_parcels", int(df.self_storage.sum()), f"SF {int(df.loc[df.self_storage, 'bldg_sf'].sum())}")
    reasons = []
    for s, p, c, ss in zip(same_street, df.owner_user_place, df.corporate_user, df.self_storage):
        r = []
        if ss:
            r.append("self-storage")
        if c:
            r.append(f"corporate user: {c}")
        if s:
            r.append("owner mailing street = property street")
        if p:
            r.append(f"owner name matches business on site: {p}")
        reasons.append("; ".join(r))
    df["owner_user_reason"] = reasons
    df["owner_user"] = df.owner_user_reason != ""
    log(STEP, "owner_user_parcels", int(df.owner_user.sum()),
        f"street match {int(same_street.sum())}, place match {int((df.owner_user_place != '').sum())}")

    # ---- out of state, portfolio
    df["out_of_state"] = (df.mail_state != "") & (df.mail_state != "CO")

    # ---- review flag (never excludes): name looks like an operating company, not a landlord
    op_re, re_re = re.compile(oc["operating_company_regex"]), re.compile(oc["real_estate_word_regex"])
    looks_op = df.owner_norm.map(lambda n: bool(op_re.search(n)) and not re_re.search(n))
    corp_end = df.owner_norm.str.contains(r"\b(INC|CORP|CO)$") & ~df.owner_norm.map(lambda n: bool(re_re.search(n)))
    df["review_flag"] = ""
    flag = (looks_op | corp_end) & (df.owner_class == "private_entity") & (df.corporate_user == "") & ~df.owner_user
    df.loc[flag, "review_flag"] = "check: name looks like an operating company (possible owner-user)"
    log(STEP, "review_flag_parcels", int(flag.sum()))

    # ---- SOS formation date (rough hint for hold-unknown parcels, never scored)
    sos = pd.read_csv(cfg["sos_entities_file"], dtype=str, usecols=["entityname", "entityformdate"])
    sos["n"] = sos.entityname.map(norm_name)
    form = sos.dropna(subset=["entityformdate"]).sort_values("entityformdate").drop_duplicates("n").set_index("n").entityformdate
    df["sos_formed_date"] = pd.to_datetime(df.owner_norm.map(form), errors="coerce").dt.date.astype("string")
    held = df[df.owner_class != "excluded"].groupby("group_key").agg(
        owner_qualifying_buildings=("bldg_count", "sum"), owner_qualifying_parcels=("parcel_id", "size"),
        owner_qualifying_sf=("bldg_sf", "sum"))
    df = df.merge(held, left_on="group_key", right_index=True, how="left")
    top = (df.groupby(["group_key", "owner_name"]).bldg_sf.sum().reset_index()
           .sort_values(["group_key", "bldg_sf"], ascending=[True, False]).drop_duplicates("group_key"))
    df = df.merge(top[["group_key", "owner_name"]].rename(columns={"owner_name": "group_name"}), on="group_key", how="left")
    df.loc[df.alias_group != "", "group_name"] = df.alias_group
    names = df.groupby("group_key").owner_name.agg(lambda s: " | ".join(sorted(set(s))))
    df["group_member_names"] = df.group_key.map(names)

    # ---- exclusion status
    df["status"] = "target"
    # institutions leave the target list but stay in every export and on the map as their own layer
    df.loc[df.owner_class == "institution", "status"] = "institutional owner"
    df.loc[df.owner_user, "status"] = "excluded: owner-user"
    df.loc[df.speed_bay, "status"] = "excluded: Speed Bay owned"
    df.loc[df.owner_class == "excluded", "status"] = "excluded: government/utility/rail/church/school"
    df.loc[df.owner_norm == "", "status"] = "excluded: no owner name"
    for c, g in df.groupby("county"):
        log(STEP, f"{c}_status", g.status.value_counts().to_dict())
    df.to_parquet(interim_dir() / "parcels_owners.parquet", index=False)


if __name__ == "__main__":
    main()
