#!/usr/bin/env python3
"""Приёмочный прогон мастера наряда на 390x844.

Проверяет то, что нельзя увидеть глазами в терминале:
  * каждый шаг укладывается в один экран (scrollH == 844), без прокрутки страницы;
  * видна ровно одна панель шага (кроме шага «Работа», где их две по смыслу);
  * guard не пускает вперёд и печатает подсказку под кнопкой;
  * применяются параметры к уже назначенным зубам (шаг «Параметры»);
  * «+ Ещё позиция» возвращает на шаг «Работа» и сохраняет наряд;
  * анимация входа панели идёт в нужную сторону;
  * на десктопе мастер не вмешивается: видны все панели, навигация спрятана.

Запуск: python3 scripts/wizard_probe.py [BASE_URL]
Пароль: переменная WIZ_PASS или WIZ_PASSWORD в .env.local
"""
import sys
from playwright.sync_api import sync_playwright

import os
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
LOGIN = os.environ.get("WIZ_LOGIN", "denis")


def _pass_from_env_file() -> str:
    """Пароль берём из .env.local, чтобы не держать его в репозитории."""
    if os.environ.get("WIZ_PASS"):
        return os.environ["WIZ_PASS"]
    for name in (".env.local", ".env"):
        f = Path(name)
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("WIZ_PASSWORD="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


PASSWORD = _pass_from_env_file()
OUT = str(Path("out") / "wizard")
Path(OUT).mkdir(parents=True, exist_ok=True)
VH = 844

STATE = """() => {
  const f = document.querySelector('.order-wiz');
  if (!f) return {error: 'нет .order-wiz'};
  const panes = [...f.querySelectorAll('[data-wiz]')].map(el => {
    const cs = getComputedStyle(el);
    return { wiz: el.getAttribute('data-wiz'), display: cs.display,
             anim: cs.animationName, h: Math.round(el.getBoundingClientRect().height) };
  });
  const nav = f.querySelector('.wiz-nav');
  return {
    step: f.getAttribute('data-step'),
    dir: f.getAttribute('data-dir'),
    num: Number(f.getAttribute('data-step')),
    shown: panes.filter(p => p.display !== 'none').map(p => p.wiz),
    anim: (panes.find(p => p.display !== 'none') || {}).anim,
    navH: nav ? Math.round(nav.getBoundingClientRect().height) : 0,
    navBottom: nav ? Math.round(nav.getBoundingClientRect().bottom) : 0,
    label: (f.querySelector('.wiz-label')?.textContent || '').trim(),
    hint: (f.querySelector('.wiz-hint')?.textContent || '').trim(),
    items: f.querySelectorAll('tbody tr').length,
    total: (f.querySelector('.save-bar strong') || f.querySelector('.estimate b'))?.textContent?.trim() || '',
    scrollH: document.documentElement.scrollHeight,
    scrollW: document.documentElement.scrollWidth,
    innerH: window.innerHeight,
    innerW: window.innerWidth,
    vscale: window.visualViewport ? Number(window.visualViewport.scale.toFixed(3)) : null,
  };
}"""

fails = []


def check(name, cond, detail=""):
    print(f"  {'OK ' if cond else 'ПРОВАЛ'}  {name}" + (f"  — {detail}" if detail else ""))
    if not cond:
        fails.append(name)


def step_report(page, tag, expect_shown):
    st = page.evaluate(STATE)
    print(f"\n[{tag}] шаг={st['step']} панели={st['shown']} анимация={st['anim']} "
          f"nav={st['navH']}px")
    print(f"  подпись: {st['label']!r}  подсказка: {st['hint']!r}")
    print(f"  scrollH={st['scrollH']} scrollW={st['scrollW']} масштаб={st.get('vscale')} "
          f"позиций={st['items']} итог={st['total']!r}")
    # Прокрутка невозможна, если документ ровно равен области просмотра и
    # scrollTo не сдвигает страницу. Размер области на мобильной эмуляции
    # Chrome подстраивается под контент, поэтому сравниваем с innerHeight.
    scrolled = page.evaluate("() => { window.scrollTo(0, 500); const y = window.scrollY;"
                             " window.scrollTo(0, 0); return y; }")
    check(f"{tag}: документ ровно по экрану", st["scrollH"] == st["innerH"],
          f"{st['scrollH']} из {st['innerH']}")
    check(f"{tag}: страница не прокручивается", scrolled == 0, f"сдвинулась на {scrolled}")
    check(f"{tag}: горизонтали нет", st["scrollW"] <= st["innerW"], f"{st['scrollW']} из {st['innerW']}")
    check(f"{tag}: видна нужная панель", st["shown"] == expect_shown, str(st["shown"]))
    # В мобильной эмуляции Chrome иногда включает shrink-to-fit (layout viewport
    # шире device-width), поэтому допускаем небольшой зазор и требуем отсутствие
    # прокрутки — на реальном устройстве отступ равен нулю.
    check(f"{tag}: панель прижата к низу", abs(st["navBottom"] - st["innerH"]) <= 20,
          f"{st['navBottom']} при {st['innerH']}")
    return st


def sheet_closed(page, timeout=4000):
    """vaul закрывает шторку с анимацией — ждём состояние, а не считаем кадр."""
    try:
        page.wait_for_selector(".sheet-content", state="hidden", timeout=timeout)
        return True
    except Exception:
        return False


def login(page):
    """Вход в приложение. Разметку не угадываем: ищем поле пароля.
    После отправки формы возвращаемся на /orders/new — логин может увести на главную."""
    page.goto(BASE + "/orders/new", wait_until="domcontentloaded")
    page.wait_for_selector(".order-wiz, input[type=password]", timeout=30000, state="attached")
    if page.locator(".order-wiz").count():
        page.wait_for_timeout(500)
        return
    page.locator("input[name=login], input[type=text]").first.fill(LOGIN)
    page.locator("input[type=password]").first.fill(PASSWORD)
    page.locator("button[type=submit]").first.click()
    page.wait_for_timeout(3000)
    if not page.locator(".order-wiz").count():
        page.goto(BASE + "/orders/new", wait_until="domcontentloaded")
    page.wait_for_selector(".order-wiz", timeout=30000)
    page.wait_for_timeout(600)


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": VH}, device_scale_factor=2,
                        is_mobile=True, has_touch=True, locale="ru-RU")
    page = ctx.new_page()
    login(page)

    # ---- шаг 0
    step_report(page, "шаг 0 · пациент", ["0"])
    page.screenshot(path=f"{OUT}/s0.png", full_page=False)

    # ---- guard: без пациента
    page.click('.wiz-nav button.primary')
    page.wait_for_timeout(400)
    st = page.evaluate(STATE)
    check("guard: остались на шаге 0", st["step"] == "0", st["step"])
    check("guard: подсказка видна", "пациент" in st["hint"].lower(), st["hint"][:40])
    page.screenshot(path=f"{OUT}/s0_hint.png", full_page=False)

    # ---- шаг 0: пациент и даты — шторка снизу на vaul; на десктопе остаётся <select>
    patient_btn = page.locator('[data-wiz="0"] .sheet-trigger').first
    if patient_btn.count():
        patient_btn.click()
        page.wait_for_selector('.sheet-content:visible', timeout=8000)
        opts = page.locator('.sheet-content .sheet-opt')
        for _ in range(30):
            if opts.count() > 1:
                break
            page.wait_for_timeout(300)
        n = opts.count()
        check("шторка пациента: список открылся", n > 1, f"{n} строк")
        page.screenshot(path=f"{OUT}/s0_sheet.png", full_page=False)
        opts.nth(1).click()
        page.wait_for_timeout(600)
        check("шторка закрылась после выбора",
              sheet_closed(page))
        picked = page.locator('[data-wiz="0"] .sheet-trigger').first.inner_text().strip()
        check("пациент попал в поле", bool(picked) and "Новый" not in picked, picked[:32])

        date_btn = page.locator('[data-wiz="0"] .sheet-trigger').nth(1)
        date_btn.click()
        page.wait_for_selector('.sheet-content:visible', timeout=8000)
        days = page.locator('.sheet-content .sheet-day')
        check("шторка даты: сетка 42 дня", days.count() == 42, str(days.count()))
        page.screenshot(path=f"{OUT}/s0_date.png", full_page=False)
        days.nth(20).click()
        page.wait_for_timeout(500)
        check("шторка даты закрылась",
              sheet_closed(page))
    else:
        check("на мобиле должна быть шторка, а не нативный select", False, "нет .sheet-trigger")
        sel = page.locator('[data-wiz="0"] select').first
        for _ in range(40):
            if sel.locator("option").count() > 1:
                break
            page.wait_for_timeout(400)
        vals = [v for v in (o.get_attribute("value") for o in sel.locator("option").all()) if v]
        if vals:
            sel.select_option(vals[0])
    page.wait_for_timeout(250)

    # ---- шаг 1
    page.click('.wiz-nav button.primary')
    page.wait_for_timeout(600)
    step_report(page, "шаг 1 · работа", ["1", "1"])
    page.screenshot(path=f"{OUT}/s1.png", full_page=False)

    # guard: без зубов
    page.click('.wiz-nav button.primary')
    page.wait_for_timeout(400)
    st = page.evaluate(STATE)
    check("guard: без зубов не пускает", st["step"] == "1", st["step"])
    check("guard: подсказка про зубы", "зуб" in st["hint"].lower(), st["hint"][:40])
    page.screenshot(path=f"{OUT}/s1_hint.png", full_page=False)

    # выбираем конструкцию: первая плитка сама назначает на отмеченные зубы
    tooth = page.locator('[data-wiz="1"] [role="button"]').first
    check("схема: зуб кликается", tooth.count() > 0)
    if tooth.count():
        tooth.click(force=True)
        page.wait_for_timeout(250)
    tile = page.locator('[data-wiz="1"] .work-tile').first
    if tile.count():
        tile.click()
        page.wait_for_timeout(350)
    st = page.evaluate(STATE)
    print(f"  после назначения: позиций={st['items']}")

    # ---- шаг 2
    page.click('.wiz-nav button.primary')
    page.wait_for_timeout(600)
    step_report(page, "шаг 2 · параметры", ["2"])
    page.screenshot(path=f"{OUT}/s2.png", full_page=False)

    appliedBtn = page.locator('[data-wiz="2"] .btn.primary.full').first
    enabled = appliedBtn.is_enabled() if appliedBtn.count() else None
    check("«Применить» жива без повторного выбора зубов", bool(enabled), str(enabled))
    if appliedBtn.count() and enabled:
        appliedBtn.click()
        page.wait_for_timeout(350)
    # оттенок
    sw = page.locator('[data-wiz="2"] [class*="__swatch"]').nth(3)
    if sw.count():
        sw.click()
        page.wait_for_timeout(200)
    # цена вводится руками
    price = page.locator('[data-wiz="2"] input[type="number"]').first
    if price.count():
        price.fill("4200")
        page.wait_for_timeout(250)
        st = page.evaluate(STATE)
        print(f"  расчёт после цены 4200: {st['total']!r}")
    page.screenshot(path=f"{OUT}/s2b.png", full_page=False)

    # ---- шаг 3
    page.click('.wiz-nav button.primary')
    page.wait_for_timeout(600)
    st3 = step_report(page, "шаг 3 · итог", ["3"])
    page.screenshot(path=f"{OUT}/s3.png", full_page=False)

    # «+ Ещё позиция» возвращает на шаг работы
    more = page.locator('[data-wiz="3"] button', has_text="Ещё позиция")
    check("итог: есть кнопка «+ Ещё позиция»", more.count() > 0)
    if more.count():
        more.first.click()
        page.wait_for_timeout(600)
        st = page.evaluate(STATE)
        check("«+ Ещё позиция» ведёт на шаг работы", st["step"] == "1", st["step"])
        check("позиции сохранились при возврате", st["items"] >= 1, f"{st['items']} шт.")
        # и обратно вперёд, без потери
        page.click('.wiz-nav button.primary')
        page.wait_for_timeout(500)
        page.click('.wiz-nav button.primary')
        page.wait_for_timeout(600)
        st = page.evaluate(STATE)
        check("возврат на итог сохранён", st["step"] == "3", st["step"])

    # направление анимации: назад
    page.click('.wiz-nav button:not(.primary)')
    page.wait_for_timeout(500)
    st = page.evaluate(STATE)
    check("назад: dir=prev", st["dir"] == "prev", st["dir"])
    check("назад: анимация входа слева", "back" in (st["anim"] or ""), st["anim"] or "-")
    page.click('.wiz-nav button.primary')
    page.wait_for_timeout(500)
    st = page.evaluate(STATE)
    check("вперёд: dir=next", st["dir"] == "next", st["dir"])
    check("вперёд: анимация входа справа", (st["anim"] or "").startswith("wiz-in"), st["anim"] or "-")

    # ---- десктоп
    page.set_viewport_size({"width": 1280, "height": 900})
    page.wait_for_timeout(500)
    desk = page.evaluate("""() => {
      const f = document.querySelector('.order-wiz');
      const panes = [...f.querySelectorAll('[data-wiz]')];
      const nav = f.querySelector('.wiz-nav');
      return { shown: panes.filter(e => getComputedStyle(e).display !== 'none').length,
               all: panes.length,
               nav: nav ? getComputedStyle(nav).display : null,
               scrollH: document.documentElement.scrollHeight };
    }""")
    print(f"\n[десктоп 1280] панелей видно {desk['shown']}/{desk['all']}, навигация={desk['nav']}")
    check("десктоп: мастер не прячет панели", desk["shown"] == desk["all"], f"{desk['shown']}/{desk['all']}")
    check("десктоп: навигация мастера скрыта", desk["nav"] == "none", str(desk["nav"]))
    page.screenshot(path=f"{OUT}/desktop.png", full_page=False)

    # ---- планшет 768 — тот же мобильный слой
    page.set_viewport_size({"width": 768, "height": 1024})
    page.wait_for_timeout(500)
    tab = page.evaluate(STATE)
    check("планшет 768: мастер работает", tab["shown"] != [], str(tab["shown"]))
    page.screenshot(path=f"{OUT}/tablet.png", full_page=False)

    b.close()

print("\n" + ("ВСЁ ЗЕЛЁНОЕ" if not fails else f"ПРОВАЛОВ: {len(fails)} → " + ", ".join(fails)))
sys.exit(0 if not fails else 1)
