"""Fix 「Ad Targeting May Be Broken」 on 12月新片C (operator 2 Jan 「fix this」, screenshot of the Meta delivery error).

Meta's own fix in the error text: copy the ad to get a new ad (same ad set), drop the broken one. For each listed
ad on SG老户: POST /{ad}/copies (same ad set, status ACTIVE), rename the copy back to the original name (no
「- Copy」 suffix, operator 28 Dec: names kept plain), read back the copy's status + issues_info, then PAUSE the
broken original (ad only; the ad set / campaign stay on because the copy runs there).
ADBOT_MODE=check (default): read-only — name, status, issues_info of every listed ad. go: fix.
Idempotent via state/fix_broken_targeting_0102.json; 75 = rate limit.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from adbot.clients.graph import TransientGraphError
from adbot.commands import graph_client
from adbot.logging import final_summary, get_logger
from adbot.settings import load_settings

ACCT_ID = "1024930575770087"
STATE = Path("state") / "fix_broken_targeting_0102.json"
BROKEN = [  # 12月新片C ads reported by Meta 2 Jan 00:20 SGT (ads_get_errors); Hook 4 120260251772740093 not flagged
    "120260251768600093", "120260251768910093", "120260251769920093", "120260251771040093",   # FD: H2 H6 H8 H12
    "120260251772300093", "120260251773970093", "120260251775500093",                         # FR: H1 H7 H9
    "120260251776900093", "120260251777450093", "120260251778240093", "120260251778780093",   # HW: H3 H5 H10 H11
]
FIELDS = "name,account_id,adset_id,status,effective_status,issues_info"


def issues(a):
    return "; ".join((i.get("error_summary") or i.get("error_message") or "")[:60] for i in a.get("issues_info") or []) or "无"


def main() -> None:
    log = get_logger()
    g = graph_client(load_settings())
    mode = (os.environ.get("ADBOT_MODE") or "check").strip().lower()
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    log.info("SG老户 · 模式 %s · %d 支", mode, len(BROKEN))
    for ad in BROKEN:
        a = g.get_object(ad, FIELDS)
        if str(a.get("account_id")) != ACCT_ID:
            log.error("❌ %s 不在 SG老户，停止。", ad)
            sys.exit(1)
        log.info("  %s %r ad set %s · %s/%s · 问题：%s", ad, a.get("name"), a.get("adset_id"), a.get("status"),
                 a.get("effective_status"), issues(a))
        if mode != "go":
            continue
        if not st.get(ad):
            r = g._request("POST", f"{ad}/copies", data={"status_option": "ACTIVE"})
            new = r.get("copied_ad_id") or (r.get("ad_object_ids") or [{}])[0].get("copied_id")
            if not new:
                log.error("❌ %s 复制失败：%s", ad, str(r)[:200])
                sys.exit(1)
            st[ad] = str(new)
            STATE.parent.mkdir(parents=True, exist_ok=True)
            STATE.write_text(json.dumps(st, indent=2))
            time.sleep(1.0)
        new = st[ad]
        g._request("POST", new, data={"name": a.get("name")})
        time.sleep(0.5)
        if a.get("status") != "PAUSED":
            g.update_status(ad, "PAUSED")
        time.sleep(0.5)
    if mode != "go":
        final_summary(log, "检查（只读）：没有改任何东西。")
        return
    log.info("═" * 90)
    for ad in BROKEN:
        o = g.get_object(ad, "name,status,effective_status")
        n = g.get_object(st[ad], FIELDS)
        log.info("  原 %s %s/%s → 新 %s %r ad set %s · %s/%s · 问题：%s", ad, o.get("status"), o.get("effective_status"),
                 st[ad], n.get("name"), n.get("adset_id"), n.get("status"), n.get("effective_status"), issues(n))
    final_summary(log, "修好：" + " · ".join(f"{k}→{v}" for k, v in st.items()))


if __name__ == "__main__":
    try:
        main()
    except TransientGraphError as exc:
        get_logger().error("RATE LIMITED: %s — state saved, re-dispatch in ~30 min.", str(exc)[:200])
        sys.exit(75)
