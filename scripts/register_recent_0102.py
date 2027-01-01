"""Read-only (operator 2 Jan 「去查」): which Register rows came in since 31 Dec, and from which UTM.

Prints for every Register row dated 31/12/2026, 1/1/2027 or 2/1/2027 (column G): row number, G date, H source,
J/K/L UTM campaign / ad set / ad. No personal columns are printed. Also prints the last 5 row numbers with any
date, to show where new rows land in the tab. No writes.
"""
from __future__ import annotations

from adbot.clients.sheets import SheetsClient
from adbot.logging import final_summary, get_logger
from adbot.settings import load_settings

DATES = {"31/12/2026", "1/1/2027", "01/01/2027", "2/1/2027", "02/01/2027", "2026-12-31", "2027-01-01", "2027-01-02"}


def main() -> None:
    log = get_logger()
    s = load_settings()
    rows = SheetsClient(s.secrets.google_sa_json).read_tab(s.cpa.spreadsheet_id, s.cpa.register_tab)
    log.info("Register 共 %d 行", len(rows))
    hits = 0
    for i, r in enumerate(rows, start=1):
        r = list(r) + [""] * 12
        g = (r[6] or "").strip()
        if g.split(" ")[0] in DATES:
            hits += 1
            log.info("  第 %d 行 · %s · 来源 %s · campaign %r · ad set %r · ad %r", i, g, (r[7] or "")[:30],
                     (r[9] or "")[:60], (r[10] or "")[:40], (r[11] or "")[:50])
    dated = [(i, (list(r) + [""] * 8)[6]) for i, r in enumerate(rows, start=1) if len(r) > 6 and (r[6] or "").strip()]
    log.info("最后 5 行有日期的：%s", dated[-5:])
    final_summary(log, f"12/31–1/2 的报名 {hits} 行（只读）")


if __name__ == "__main__":
    main()
