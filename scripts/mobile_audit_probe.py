#!/usr/bin/env python3
"""Мобильный аудит production-сборки (390x844, DPR 3, iPhone 14)."""
import json, os, sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://konkinartdental-crm.vercel.app"
ROUTES = ["/", "/orders", "/patients", "/calendar", "/queue", "/finance",
          "/materials", "/settings", "/users", "/theme", "/handoffs"]
OUT = "out"
os.makedirs(OUT, exist_ok=True)

PROBE = r"""
() => {
  const se = document.scrollingElement;
  const W = se.clientWidth;
  const over = [];
  document.querySelectorAll('*').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (r.right > W + 1 || r.left < -1) {
      over.push({tag: el.tagName.toLowerCase(),
        cls: (el.className && el.className.toString().slice(0,60)) || '',
        left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width)});
    }
  });
  const small = [];
  document.querySelectorAll('button,a,input,select,textarea,[role=button]').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return;
    if (r.width < 44 || r.height < 44) {
      small.push({tag: el.tagName.toLowerCase(),
        cls: (el.className && el.className.toString().slice(0,60)) || '',
        text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0,24),
        w: Math.round(r.width), h: Math.round(r.height)});
    }
  });
  const cs = (sel) => {
    const el = document.querySelector(sel);
    if (!el) return null;
    const s = getComputedStyle(el);
    return {color: s.color, bg: s.backgroundColor, fontSize: s.fontSize, lh: s.lineHeight};
  };
  return {
    title: document.title,
    scrollWidth: se.scrollWidth, clientWidth: se.clientWidth,
    hScroll: se.scrollWidth > se.clientWidth,
    overflow: over.slice(0, 25),
    smallTargets: small.slice(0, 40),
    bodyText: (document.body.innerText || '').slice(0, 160).replace(/\s+/g, ' '),
    authCard: !!document.querySelector('.auth-card'),
    css: {btn: cs('.btn'), due: cs('.due-chip'), muted: cs('.muted'),
          input: cs('.field input'), badge: cs('.badge'), link: cs('a.text-link')}
  };
}
"""

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(**p.devices["iPhone 14"])
    page = ctx.new_page()
    report = {}
    for r in ROUTES:
        try:
            page.goto(BASE + r, wait_until="networkidle", timeout=45000)
            page.wait_for_timeout(1200)
            data = page.evaluate(PROBE)
            name = r.strip("/").replace("/", "_") or "root"
            page.screenshot(path=f"{OUT}/{name}-390.png", full_page=False)
            report[r] = data
            print(f"{r:14} hScroll={data['hScroll']}  sw={data['scrollWidth']} "
                  f"cw={data['clientWidth']}  overflow={len(data['overflow'])}  "
                  f"small={len(data['smallTargets'])}  auth={data['authCard']}")
        except Exception as e:
            report[r] = {"error": str(e)[:200]}
            print(f"{r:14} ERROR {str(e)[:120]}")
    b.close()

json.dump(report, open(f"{OUT}/report.json", "w"), ensure_ascii=False, indent=1)
print(f"\nотчёт: {OUT}/report.json")
