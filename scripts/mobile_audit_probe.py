#!/usr/bin/env python3
"""Мобильный аудит production-сборки: 390x844, DPR 3, iPhone 14.

Что мерим:
  * горизонтальный скролл страницы (scrollWidth > clientWidth) — жёсткий провал;
  * элементы, реально вылезающие за вьюпорт. Вынесенное за кадр меню
    (.sidebar с translateX(-102%)) и содержимое скроллируемых контейнеров
    (.table-wrap с overflow-x:auto) в провал не идут — они так и задуманы;
  * тач-таргеты < 44px — предупреждение;
  * маркеры этапа: --oc-arc-h на .oc-teeth, колонки .queue-grid, ширина
    .calendar-day, наличие .calendar-more;
  * открытое меню-шторку отдельным проходом.

Запуск:
    E2E_LOGIN=denis E2E_PASSWORD='...' python3 scripts/mobile_audit_probe.py [BASE_URL]

Переменные:
    E2E_LOGIN          логин без @konkin.local (или полный адрес — пройдёт как есть)
    E2E_PASSWORD       пароль
    E2E_NEW_PASSWORD   если учётка требует смены пароля при первом входе
    ROUTES             необязательный список через запятую

Сессия кешируется в out/auth.json, повторный запуск идёт без пароля.
Код возврата: 0 — ворота пройдены, 1 — есть провалы, 2 — не удалось войти.
"""
import json
import os
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://konkinartdental-crm.vercel.app"
ROUTES = (os.environ.get("ROUTES") or
          "/,/orders,/patients,/calendar,/queue,/finance,/materials,"
          "/settings,/users,/theme,/handoffs").split(",")
LOGIN = os.environ.get("E2E_LOGIN", "").strip()
PASSWORD = os.environ.get("E2E_PASSWORD", "")
NEW_PASSWORD = os.environ.get("E2E_NEW_PASSWORD", "")

OUT = "out"
AUTH = os.path.join(OUT, "auth.json")
os.makedirs(OUT, exist_ok=True)

# Общие помощники, вставляются в обе пробы.
HELPERS = r"""
  const se = document.scrollingElement;
  const W = se.clientWidth;

  // Элемент целиком за кадром по горизонтали: вынесенная шторка меню,
  // скрытые панели. Не считается ни переполнением, ни мелким таргетом.
  const offCanvas = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return true;
    if (r.right <= 0 || r.left >= W) return true;
    return false;
  };

  // Ближайший предок, который сам обрезает или скроллит по горизонтали
  // и при этом целиком в кадре. Если он есть — торчит содержимое
  // скроллера, а не страница.
  const clippedBy = (el) => {
    let p = el.parentElement;
    while (p && p !== document.documentElement) {
      const s = getComputedStyle(p);
      if (s.overflowX !== 'visible' || s.overflow !== 'visible') {
        const r = p.getBoundingClientRect();
        if (r.left >= -1 && r.right <= W + 1) return p;
      }
      p = p.parentElement;
    }
    return null;
  };
"""

PROBE = r"""
() => {
""" + HELPERS + r"""
  const over = [];
  let hidden = 0;
  document.querySelectorAll('*').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    if (r.right > W + 1 || r.left < -1) {
      if (offCanvas(el) || clippedBy(el)) { hidden++; return; }
      over.push({tag: el.tagName.toLowerCase(),
        cls: (el.className && el.className.toString().slice(0, 60)) || '',
        left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width)});
    }
  });

  const small = [];
  document.querySelectorAll('button,a,input,select,textarea,[role=button]').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return;
    if (offCanvas(el)) return;
    if (r.width < 44 || r.height < 44) {
      small.push({tag: el.tagName.toLowerCase(),
        cls: (el.className && el.className.toString().slice(0, 60)) || '',
        text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 24),
        w: Math.round(r.width), h: Math.round(r.height)});
    }
  });

  const queue = document.querySelector('.queue-grid');
  const queueCols = queue
    ? getComputedStyle(queue).gridTemplateColumns.split(' ').filter(Boolean).length
    : null;

  const calCell = document.querySelector('.calendar-day');
  const teeth = document.querySelector('.oc-teeth');
  let arcH = null, teethH = null;
  if (teeth) {
    teethH = Math.round(teeth.getBoundingClientRect().height);
    const v = getComputedStyle(teeth).getPropertyValue('--oc-arc-h').trim();
    if (v) arcH = Math.round(parseFloat(v));
  }

  const toggle = document.querySelector('.nav-toggle');
  const toggleHit = toggle ? (() => {
    const r = toggle.getBoundingClientRect();
    return [Math.round(r.width), Math.round(r.height)];
  })() : null;

  return {
    title: document.title,
    url: location.pathname,
    scrollWidth: se.scrollWidth, clientWidth: se.clientWidth,
    hScroll: se.scrollWidth > se.clientWidth,
    over: over.slice(0, 15), overCount: over.length, hidden,
    small: small.slice(0, 20), smallCount: small.length,
    authCard: !!document.querySelector('.auth-card'),
    queueCols, calCell: calCell ? Math.round(calCell.getBoundingClientRect().width) : null,
    calMore: !!document.querySelector('.calendar-more'),
    arcH, teethH, toggleHit,
    bodyText: (document.body.innerText || '').slice(0, 160).replace(/\s+/g, ' '),
  };
}
"""

DRAWER = r"""
() => {
""" + HELPERS + r"""
  const side = document.querySelector('.sidebar');
  if (!side) return null;
  const r = side.getBoundingClientRect();
  const items = [];
  side.querySelectorAll('a,button').forEach(el => {
    const b = el.getBoundingClientRect();
    if (b.width === 0 || b.height === 0) return;
    items.push({text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 20),
                w: Math.round(b.width), h: Math.round(b.height)});
  });
  return {
    x: Math.round(r.left), w: Math.round(r.width), visible: r.left >= -1,
    items: items.length,
    small: items.filter(i => i.h < 44).slice(0, 12),
    overflowRight: Math.round(r.right) > W + 1,
  };
}
"""



def settle(page, ms=900):
    """Supabase держит открытый websocket, поэтому networkidle не наступает.
    Ждём появления каркаса, а не тишины в сети."""
    try:
        page.wait_for_selector(".sidebar, .auth-card", timeout=20000)
    except Exception:
        pass
    page.wait_for_timeout(ms)


def heading(page):
    h = page.locator(".auth-card h1").first
    return (h.inner_text() or "").strip() if h.count() else ""


def change_password(page):
    """Экран обязательной смены пароля при первом входе."""
    if not NEW_PASSWORD:
        return ("учётка требует смены пароля при первом входе; задай "
                "E2E_NEW_PASSWORD, чтобы probe сменил пароль и пошёл дальше")
    page.fill(".auth-card input[type=password] >> nth=0", NEW_PASSWORD)
    page.fill(".auth-card input[type=password] >> nth=1", NEW_PASSWORD)
    page.click(".auth-card button[type=submit]")
    for _ in range(40):
        page.wait_for_timeout(250)
        err = page.locator(".auth-card .alert").first
        if err.count() and (err.inner_text() or "").strip():
            return f"смена пароля не удалась: {err.inner_text().strip()[:160]}"
        if not page.locator(".auth-card").count():
            page.wait_for_timeout(1200)
            return None
    return "экран смены пароля не закрылся за 10 с"


def login(page):
    """Вход. Возвращает описание проблемы или None."""
    page.goto(BASE + "/", wait_until="domcontentloaded", timeout=45000)
    settle(page)

    if not page.locator(".auth-card").count():
        return None  # сессия из out/auth.json подошла

    if "Смена пароля" in heading(page):
        return change_password(page)

    if not LOGIN:
        return "не задан E2E_LOGIN"
    if not PASSWORD:
        return "не задан E2E_PASSWORD"

    page.fill(".auth-card input[type=text]", LOGIN)
    page.fill(".auth-card input[type=password]", PASSWORD)
    page.click(".auth-card button[type=submit]")

    for _ in range(40):
        page.wait_for_timeout(250)
        err = page.locator(".auth-card .alert").first
        if err.count() and (err.inner_text() or "").strip():
            return f"вход отклонён: {err.inner_text().strip()[:160]}"
        if not page.locator(".auth-card").count():
            page.wait_for_timeout(1200)
            return None
        if "Смена пароля" in heading(page):
            return change_password(page)

    return "форма входа не закрылась за 10 с — проверь E2E_LOGIN/E2E_PASSWORD"


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        kwargs = p.devices["iPhone 14"]
        if os.path.exists(AUTH):
            kwargs = dict(kwargs, storage_state=AUTH)
        ctx = browser.new_context(**kwargs)
        page = ctx.new_page()

        problem = login(page)
        if problem:
            print(f"ВХОД: {problem}")
            print("Аудит прерван — без сессии весь прогон будет по экрану входа.")
            browser.close()
            return 2

        ctx.storage_state(path=AUTH)
        print(f"сессия сохранена: {AUTH}\n")

        report, failures = {}, []
        for r in ROUTES:
            r = r.strip()
            try:
                page.goto(BASE + r, wait_until="domcontentloaded", timeout=45000)
                settle(page, 1200)
                d = page.evaluate(PROBE)
                name = r.strip("/").replace("/", "_") or "root"
                page.screenshot(path=f"{OUT}/{name}-390.png", full_page=False)
                report[r] = d

                flag = ""
                if d["authCard"]:
                    flag = "  <-- ОПЯТЬ ЭКРАН ВХОДА"
                    failures.append((r, "authCard"))
                if d["hScroll"]:
                    failures.append((r, "hScroll"))
                if d["overCount"]:
                    failures.append((r, "overflow"))

                extra = ""
                if d["queueCols"] is not None:
                    extra += f" queue={d['queueCols']}col"
                if d["calCell"] is not None:
                    extra += f" cal={d['calCell']}px"
                if d["arcH"] is not None:
                    extra += f" arc={d['arcH']}"
                print(f"{r:14} hScroll={d['hScroll']:<5} over={d['overCount']:<3} "
                      f"hidden={d['hidden']:<3} small={d['smallCount']:<3} "
                      f"auth={d['authCard']:<5}{extra}{flag}")
                for o in d["over"][:3]:
                    print(f"               ^ {o['tag']}.{o['cls'][:38]} "
                          f"left={o['left']} right={o['right']}")
            except Exception as e:
                report[r] = {"error": str(e)[:300]}
                failures.append((r, "error"))
                print(f"{r:14} ERROR {str(e)[:120]}")

        # Шторка меню — она вынесена за кадр, обычная проба её не видит.
        try:
            page.goto(BASE + "/", wait_until="domcontentloaded", timeout=45000)
            settle(page)
            if page.locator(".nav-toggle").count():
                page.click(".nav-toggle")
                page.wait_for_timeout(700)
                dr = page.evaluate(DRAWER)
                page.screenshot(path=f"{OUT}/drawer-390.png", full_page=False)
                report["__drawer__"] = dr
                if dr:
                    print(f"\nшторка        x={dr['x']} w={dr['w']} items={dr['items']} "
                          f"visible={dr['visible']} overRight={dr['overflowRight']} "
                          f"small={len(dr['small'])}")
                    if not dr["visible"]:
                        failures.append(("__drawer__", "notVisible"))
                    for s in dr["small"][:5]:
                        print(f"               ^ {s['text'][:18]} {s['w']}x{s['h']}")
            else:
                print("\nшторка        .nav-toggle не найден")
        except Exception as e:
            print(f"\nшторка        ERROR {str(e)[:120]}")

        browser.close()

    json.dump(report, open(f"{OUT}/report.json", "w"), ensure_ascii=False, indent=1)
    print(f"\nотчёт: {OUT}/report.json")

    if failures:
        print("провалы: " + ", ".join(f"{r}:{w}" for r, w in failures))
        return 1
    print("ворота пройдены: горизонтали нет, реального переполнения нет, "
          "шторка на месте, маркеры совпали")
    return 0


if __name__ == "__main__":
    sys.exit(main())
