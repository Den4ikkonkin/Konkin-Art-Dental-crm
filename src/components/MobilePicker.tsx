'use client'

// Шторка снизу для мобильного мастера наряда: выбор пациента и выбор даты.
// Сделана на vaul — та же физика, что у нативных шитов iOS: тянешь вниз, отпускаешь,
// закрывается по инерции. Нативная <select> и <input type="date"> остаются на десктопе
// и как запасной путь, если шторка почему-то не открылась.

import { useEffect, useMemo, useState } from 'react'
import { Drawer } from 'vaul'
import { Check, ChevronDown, ChevronLeft, ChevronRight, Search } from 'lucide-react'

/** Тот же брейкпоинт, что в mobile.css: 900px. */
export function useIsMobile(bp = 900) {
  const [mobile, setMobile] = useState(false)
  useEffect(() => {
    const mq = window.matchMedia(`(max-width: ${bp}px)`)
    const apply = () => setMobile(mq.matches)
    apply()
    mq.addEventListener('change', apply)
    return () => mq.removeEventListener('change', apply)
  }, [bp])
  return mobile
}

const toIso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

const fromIso = (s: string) => {
  const [y, m, d] = s.split('-').map(Number)
  return new Date(y, (m || 1) - 1, d || 1)
}

const humanDate = (s: string) =>
  s ? fromIso(s).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' }) : ''

function Sheet({ open, onOpenChange, title, children }: {
  open: boolean
  onOpenChange: (v: boolean) => void
  title: string
  children: React.ReactNode
}) {
  return (
    <Drawer.Root open={open} onOpenChange={onOpenChange} shouldScaleBackground={false}>
      <Drawer.Portal>
        <Drawer.Overlay className="sheet-overlay" />
        <Drawer.Content className="sheet-content" aria-describedby={undefined}>
          <div className="sheet-grab" aria-hidden="true" />
          <Drawer.Title className="sheet-title">{title}</Drawer.Title>
          {children}
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  )
}

/** Выбор из списка: поиск, текущее значение с галочкой, тап по строке. */
export function PickerSheet({ title, value, placeholder, options, onChange }: {
  title: string
  value: string
  placeholder: string
  options: { id: string; name: string }[]
  onChange: (v: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')

  const current = options.find((o) => o.id === value)
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return options
    return options.filter((o) => o.name.toLowerCase().includes(q))
  }, [options, query])

  function pick(id: string) {
    onChange(id)
    setOpen(false)
    setQuery('')
  }

  return (
    <>
      <button type="button" className="sheet-trigger" aria-haspopup="dialog"
        aria-expanded={open} onClick={() => setOpen(true)}>
        <span className={current ? '' : 'sheet-ph'}>{current ? current.name : placeholder}</span>
        <ChevronDown size={15} />
      </button>

      <Sheet open={open} onOpenChange={setOpen} title={title}>
        <div className="sheet-search">
          <Search size={14} />
          <input value={query} onChange={(e) => setQuery(e.target.value)}
            placeholder="Имя или фамилия" inputMode="search" autoComplete="off" />
        </div>
        <div className="sheet-list" role="listbox" aria-label={title}>
          <button type="button" role="option" aria-selected={!value}
            className={'sheet-opt' + (!value ? ' on' : '')} onClick={() => pick('')}>
            <span>{placeholder}</span>
            {!value && <Check size={15} />}
          </button>
          {filtered.map((o) => (
            <button key={o.id} type="button" role="option" aria-selected={o.id === value}
              className={'sheet-opt' + (o.id === value ? ' on' : '')} onClick={() => pick(o.id)}>
              <span>{o.name}</span>
              {o.id === value && <Check size={15} />}
            </button>
          ))}
          {!filtered.length && <p className="sheet-empty">Ничего не найдено</p>}
        </div>
      </Sheet>
    </>
  )
}

/** Календарь месяца в шторке: сетка 7×6, без внешних зависимостей от стилей. */
export function DateSheet({ title, value, min, onChange }: {
  title: string
  value: string
  min?: string
  onChange: (v: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [month, setMonth] = useState(() => (value ? fromIso(value) : new Date()))

  useEffect(() => {
    if (open && value) setMonth(fromIso(value))
  }, [open, value])

  const grid = useMemo(() => {
    const first = new Date(month.getFullYear(), month.getMonth(), 1)
    const offset = (first.getDay() + 6) % 7 // неделя с понедельника
    const start = new Date(first)
    start.setDate(1 - offset)
    return Array.from({ length: 42 }, (_, i) => {
      const d = new Date(start)
      d.setDate(start.getDate() + i)
      return d
    })
  }, [month])

  const minIso = min || ''
  const todayIso = toIso(new Date())

  function pick(d: Date) {
    const v = toIso(d)
    if (minIso && v < minIso) return
    onChange(v)
    setOpen(false)
  }

  return (
    <>
      <button type="button" className="sheet-trigger" aria-haspopup="dialog"
        aria-expanded={open} onClick={() => setOpen(true)}>
        <span className={value ? '' : 'sheet-ph'}>{value ? humanDate(value) : 'Выбрать дату'}</span>
        <ChevronDown size={15} />
      </button>

      <Sheet open={open} onOpenChange={setOpen} title={title}>
        <div className="sheet-cal-head">
          <button type="button" className="sheet-nav" aria-label="Предыдущий месяц"
            onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}>
            <ChevronLeft size={17} />
          </button>
          <strong>
            {month.toLocaleDateString('ru-RU', { month: 'long', year: 'numeric' })}
          </strong>
          <button type="button" className="sheet-nav" aria-label="Следующий месяц"
            onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}>
            <ChevronRight size={17} />
          </button>
        </div>

        <div className="sheet-grid sheet-week" aria-hidden="true">
          {['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'].map((w) => <span key={w}>{w}</span>)}
        </div>

        <div className="sheet-grid" role="grid">
          {grid.map((d) => {
            const iso = toIso(d)
            const outside = d.getMonth() !== month.getMonth()
            const disabled = Boolean(minIso) && iso < minIso
            return (
              <button key={iso} type="button" role="gridcell"
                className={'sheet-day'
                  + (outside ? ' out' : '')
                  + (iso === value ? ' on' : '')
                  + (iso === todayIso ? ' today' : '')}
                disabled={disabled}
                aria-selected={iso === value}
                aria-label={d.toLocaleDateString('ru-RU')}
                onClick={() => pick(d)}>
                {d.getDate()}
              </button>
            )
          })}
        </div>

        <div className="sheet-cal-foot">
          <button type="button" className="btn small" onClick={() => pick(new Date())}>Сегодня</button>
          <button type="button" className="btn small" onClick={() => {
            const d = new Date(); d.setDate(d.getDate() + 7); pick(d)
          }}>Через неделю</button>
        </div>
      </Sheet>
    </>
  )
}
