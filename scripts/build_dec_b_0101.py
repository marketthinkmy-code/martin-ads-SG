"""12月新片B: 4 MY posts (Hook 13–16) on SG老户, one ABO campaign 1-4-4, RM80 per ad set, start now (operator 1 Jan 「可以 马上开」).

Operator 1 Jan chose A (MY builds first, SG reuses the existing posts, ad names identical to MY); structure confirmed
the same day. Posts checked on MY act_1011719073600566 creatives (same post id, link = SG landing, same url_tags).
  · Account SG老户 act_1024930575770087 (rule 1). One campaign, one ad set per ad, RM80/day each, no start_time
    (runs as soon as Meta approves).
  · Audience per ad set by topic vs lifetime SG sales (scripts/adset_sales_rank_1010.py run 52254536013):
      H13 Health & Wellness                ← SG老户 120259629197710093
      H14 Interest: Food and Drink + Milk  ← SG老户 120242606093210093
      H15 Health & Wellness                ← SG老户 120259629197710093
      H16 Interest: Family and Relationships ← SG老户 120259645485250093
    then apply_sg_build_defaults().
  · Campaign name carries 「12月新片」 → config kpi.cpl_min_spend_overrides (rule 9).
ADBOT_MODE=check (default) read-only; go builds (creatives first), reads back. State: state/entities_dec_b_0101.json.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import time
from pathlib import Path

from adbot.clients.graph import TransientGraphError
from adbot.commands import graph_client
from adbot.logging import final_summary, get_logger
from adbot.settings import load_settings
from adbot.sg_build_defaults import apply_sg_build_defaults

ACCT = "act_1024930575770087"
START = None                           # start now
DAILY_MINOR = 8000                     # RM80 per ad set
REF_ADSET = "120259458981350093"       # Food and Drink + Milk | 11月新片7支 (SG老户): bid strategy to match
STATE = Path("state") / "entities_dec_b_0101.json"
P = "341825319024143_"
ADS = {  # key → (ad name exactly as MY, existing post id from the MY team, ad set key)
    "H13": ("Hook 13：成长曲线突然变平", P + "122207659394485585", "HW"),
    "H14": ("Hook 14：晚上11點的兒童房", P + "122207659412485585", "FD"),
    "H15": ("Hook 15：家長的購物車", P + "122207659430485585", "HW"),
    "H16": ("Hook 16：為什麼現在的孩子更難顧？", P + "122207659496485585", "FR"),
}
CAMPAIGN = "[SG] 儿童长高方程式 | 12月新片B | 1-4-4"
CAMPS = {
    "FD": {"template": "120242606093210093", "adset": "Interest: Food and Drink + Milk"},
    "FR": {"template": "120259645485250093", "adset": "Interest: Family and Relationships"},
    "HW": {"template": "120259629197710093", "adset": "Health & Wellness"},
}


def main() -> None:
    log = get_logger()
    s = load_settings()
    m = s.meta
    g = graph_client(s)
    mode = (os.environ.get("ADBOT_MODE") or "check").strip().lower()
    log.info("SG老户 %s · 模式 %s · 开始 %s · 每个 ad set RM%d", ACCT, mode, "马上" if START is None else START, DAILY_MINOR // 100)
    want_link = (m.lead_destination.link_url or "").split("?")[0].rstrip("/")

    # ── posts: copy + link (read-only) ──
    bad = []
    for k, (name, pid, ck) in ADS.items():
        try:
            p = g.get_object(pid, "message,call_to_action,created_time")
        except Exception as exc:  # noqa: BLE001 — reported, decided below
            log.warning("  %s %r · post %s 读不到（%s）— go 时先建 creative 验证", k, name, pid, str(exc)[:160])
            continue
        link = (((p.get("call_to_action") or {}).get("value") or {}).get("link") or "").split("?")[0].rstrip("/")
        ok = (not link) or link == want_link
        log.info("  %s → %s · %r · post %s · 链接 %s %s · 文案开头 %r", k, ck, name, pid, link or "（读不到）",
                 "✓" if ok else "✗ 不是 SG 的报名链接", (p.get("message") or "")[:60])
        if not ok:
            bad.append(f"{k} 链接 {link}")
    if bad:
        log.error("❌ 链接对不上 %s：%s。停止，什么都没建。", want_link, " · ".join(bad))
        sys.exit(1)

    # ── templates ──
    tpls = {}
    for ck, cfg in CAMPS.items():
        tpl = g.get_object(cfg["template"], "name,account_id,targeting,promoted_object,optimization_goal,billing_event")
        if str(tpl.get("account_id")) != ACCT.replace("act_", ""):
            log.error("❌ 模板 %s 不在 SG老户，停止。", cfg["template"])
            sys.exit(1)
        t = apply_sg_build_defaults(copy.deepcopy(tpl.get("targeting") or {}))
        ints = [x.get("name") for fs in t.get("flexible_spec") or [] for x in fs.get("interests") or []]
        log.info("  %s 模板 %s %r · %s-%s 岁 · Adv+ 受众 %s · 地区 %s · 兴趣 %d 个 · 版位 %s", ck, cfg["template"],
                 tpl.get("name"), t.get("age_min"), t.get("age_max"),
                 (t.get("targeting_automation") or {}).get("advantage_audience"),
                 (t.get("geo_locations") or {}).get("location_types"), len(ints),
                 "自动" if not t.get("publisher_platforms") else t.get("publisher_platforms"))
        tpls[ck] = t
    ref = g.get_object(REF_ADSET, "bid_strategy,optimization_goal,billing_event,promoted_object")
    log.info("  出价照抄 ad set %s：bid_strategy %s · optimization %s · billing %s", REF_ADSET,
             ref.get("bid_strategy"), ref.get("optimization_goal"), ref.get("billing_event"))
    if mode != "go":
        final_summary(log, "预检（只读）：12 个 post、3 个模板受众都读过。没有建任何东西。")
        return

    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    for d in ("creatives", "campaigns", "adsets", "ads"):
        st.setdefault(d, {})

    def persist():
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2))

    # 1. all creatives first — a post SG cannot use stops here, before any campaign
    for k, (name, pid, _ck) in ADS.items():
        if not st["creatives"].get(k):
            f = {"name": f"{name} · post", "object_story_id": pid}
            if m.url_tags:
                f["url_tags"] = m.url_tags
            st["creatives"][k] = g.create_adcreative(ACCT, **f)["id"]
            persist()
            time.sleep(0.8)
        cr = g.get_object(st["creatives"][k], "effective_object_story_id")
        if cr.get("effective_object_story_id") != pid:
            log.error("❌ %s creative %s 的 post 是 %s，不是 %s。停止。", k, st["creatives"][k],
                      cr.get("effective_object_story_id"), pid)
            sys.exit(1)
    log.info("12 个 creative 都建好，post 都对得上。")

    conv = m.conversion_domain_bare or None
    for ck, cfg in CAMPS.items():
        if not st["campaigns"].get("C"):         # a failed earlier run may have created it: reuse by exact name
            for c in g._get_all(f"{ACCT}/campaigns", {"fields": "id,name,effective_status", "limit": 200}):
                if c.get("name") == CAMPAIGN and c.get("effective_status") not in ("DELETED", "ARCHIVED"):
                    st["campaigns"]["C"] = c["id"]
                    log.info("  沿用上次建了一半的 campaign %s %r", c["id"], CAMPAIGN)
                    persist()
                    break
        if not st["campaigns"].get("C"):
            f = {"name": CAMPAIGN, "objective": m.objective, "buying_type": "AUCTION", "status": "ACTIVE",
                 "special_ad_categories": m.special_ad_categories, "is_adset_budget_sharing_enabled": False}
            if m.regional_regulated_categories:
                f["regional_regulated_categories"] = m.regional_regulated_categories
            st["campaigns"]["C"] = g.create_campaign(ACCT, **f)["id"]
            persist()
            log.info("+ campaign %s %r ABO", st["campaigns"]["C"], CAMPAIGN)
            time.sleep(1.0)
        for k, (name, pid, c2) in ADS.items():
            if c2 != ck:
                continue
            if not st["adsets"].get(k):
                f = {"name": cfg["adset"], "campaign_id": st["campaigns"]["C"], "daily_budget": DAILY_MINOR,
                     "status": "ACTIVE",
                     "optimization_goal": ref.get("optimization_goal"),
                     "billing_event": ref.get("billing_event") or "IMPRESSIONS",
                     "promoted_object": ref.get("promoted_object") or {}, "targeting": tpls[ck],
                     "bid_strategy": ref.get("bid_strategy") or "LOWEST_COST_WITHOUT_CAP"}
                if m.regional_regulated_categories:
                    f["regional_regulated_categories"] = m.regional_regulated_categories
                if m.regional_regulation_identities:
                    f["regional_regulation_identities"] = m.regional_regulation_identities
                st["adsets"][k] = g.create_adset(ACCT, **f)["id"]
                persist()
                time.sleep(1.0)
            if not st["ads"].get(k):
                st["ads"][k] = g.create_ad(ACCT, name=name, adset_id=st["adsets"][k],
                                           creative={"creative_id": st["creatives"][k]}, status="ACTIVE",
                                           conversion_domain=conv)["id"]
                persist()
                time.sleep(0.8)

    # read back
    log.info("═" * 100)
    for ck, cfg in CAMPS.items():
        c = g.get_object(st["campaigns"]["C"], "name,status,effective_status")
        log.info("campaign %s %r · %s / %s", st["campaigns"]["C"], c.get("name"), c.get("status"), c.get("effective_status"))
        for k, (name, pid, c2) in ADS.items():
            if c2 != ck:
                continue
            a_s = g.get_object(st["adsets"][k], "name,status,effective_status,daily_budget,start_time,targeting")
            ad = g.get_object(st["ads"][k], "name,status,effective_status,creative{effective_object_story_id}")
            tt = a_s.get("targeting") or {}
            same = (ad.get("creative") or {}).get("effective_object_story_id") == pid
            log.info("  %s · ad set %s %r RM%d %s/%s 开始 %s · 地区 %s · 版位 %s · ad %s %r %s/%s · post %s",
                     k, st["adsets"][k], a_s.get("name"), int(a_s.get("daily_budget") or 0) // 100, a_s.get("status"),
                     a_s.get("effective_status"), a_s.get("start_time"),
                     (tt.get("geo_locations") or {}).get("location_types"),
                     "自动" if not tt.get("publisher_platforms") else tt.get("publisher_platforms"),
                     st["ads"][k], ad.get("name"), ad.get("status"), ad.get("effective_status"),
                     "✓ 同一个" if same else "✗ 不一样")
    final_summary(log, f"建好（SG老户，马上开始）：campaign {st['campaigns']['C']} · " + " · ".join(
        f"{k} ad {v}" for k, v in st["ads"].items()))


if __name__ == "__main__":
    try:
        main()
    except TransientGraphError as exc:
        get_logger().error("RATE LIMITED: %s — state saved, re-dispatch in ~30 min.", str(exc)[:200])
        sys.exit(75)
