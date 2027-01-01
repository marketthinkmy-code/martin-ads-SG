"""Delete the 11 paused 12月新片C ads that Meta flagged 「Ad Targeting May Be Broken」 (operator 2 Jan 「删掉」).

They were replaced in place by copies (scripts/fix_broken_targeting_0102.py, run 53165728871). Safety: an ad is
deleted only if it is on SG老户, PAUSED, and has RM0 lifetime spend; anything else is skipped and reported.
ADBOT_MODE=check (default) read-only; go deletes (status DELETED) and reads back.
"""
from __future__ import annotations

import os
import sys
import time

from adbot.clients.graph import GraphError, TransientGraphError
from adbot.commands import graph_client
from adbot.logging import final_summary, get_logger
from adbot.settings import load_settings

ACCT_ID = "1024930575770087"
OLD = ["120260251768600093", "120260251768910093", "120260251769920093", "120260251771040093",
       "120260251772300093", "120260251773970093", "120260251775500093",
       "120260251776900093", "120260251777450093", "120260251778240093", "120260251778780093"]


def spend(g, ad):
    rows = g._request("GET", f"{ad}/insights", params={"fields": "spend", "date_preset": "maximum"}).get("data") or []
    return sum(float(r.get("spend") or 0) for r in rows)


def main() -> None:
    log = get_logger()
    g = graph_client(load_settings())
    mode = (os.environ.get("ADBOT_MODE") or "check").strip().lower()
    done, skipped = [], []
    for ad in OLD:
        a = g.get_object(ad, "name,account_id,status,effective_status")
        sp = spend(g, ad)
        ok = str(a.get("account_id")) == ACCT_ID and a.get("status") == "PAUSED" and sp == 0
        log.info("  %s %r · %s/%s · 花费 RM%.2f · %s", ad, a.get("name"), a.get("status"), a.get("effective_status"), sp,
                 "可以删" if ok else "跳过（不是 SG老户 / 没暂停 / 有花费）")
        if not ok:
            skipped.append(ad)
            continue
        if mode == "go":
            g.update_status(ad, "DELETED")
            time.sleep(0.5)
            try:
                b = g.get_object(ad, "status")
                log.info("    → %s", b.get("status"))
            except GraphError:
                log.info("    → 读不到（已删除）")
            done.append(ad)
    final_summary(log, f"{'删除' if mode == 'go' else '检查（只读）'}：{len(done) if mode == 'go' else len(OLD) - len(skipped)} 支 · 跳过 {len(skipped)} 支 {skipped}")


if __name__ == "__main__":
    try:
        main()
    except TransientGraphError as exc:
        get_logger().error("RATE LIMITED: %s", str(exc)[:200])
        sys.exit(75)
