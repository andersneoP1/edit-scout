import { useLayoutEffect, useId, useRef, type ReactNode } from 'react'
import { X, ChevronDown, CircleCheck, TriangleAlert } from 'lucide-react'
import { motion } from 'motion/react'
import type { Person, State } from './types'

export type Notice = { message: string; error?: boolean; undo?: () => void }
export type Update = (
  ids: string[],
  patch: Partial<State>,
  message?: string,
  undo?: () => void,
) => Promise<boolean>
export function IconButton({
  label,
  onClick,
  children,
  active = false,
  className = '',
}: {
  label: string
  onClick: () => void
  children: ReactNode
  active?: boolean
  className?: string
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      onClick={onClick}
      className={'icon ' + (active ? 'active ' : '') + className}
    >
      {children}
    </button>
  )
}
export function Modal({
  title,
  children,
  close,
  side = false,
  className = '',
}: {
  title: string
  children: ReactNode
  close: () => void
  side?: boolean
  className?: string
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const label = useId()
  useLayoutEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      ref={ref}
      aria-labelledby={label}
      className={side ? 'sheet' : className}
      onCancel={(e) => {
        e.stopPropagation()
        e.preventDefault()
        close()
      }}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <motion.div
        initial={{ opacity: 0, x: side ? 18 : 0, y: side ? 0 : 5 }}
        animate={{ opacity: 1, x: 0, y: 0 }}
        transition={{ duration: 0.17 }}
        className="modal-inner"
      >
        <header className="modal-top">
          <h2 id={label}>{title}</h2>
          <IconButton label="Закрыть" onClick={close}>
            <X />
          </IconButton>
        </header>
        {children}
      </motion.div>
    </dialog>
  )
}

export function Toast({ notice, close }: { notice: Notice; close: () => void }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      className={'toast ' + (notice.error ? 'error' : '')}
      role="status"
    >
      {notice.error ? <TriangleAlert /> : <CircleCheck />}
      <span>{notice.message}</span>
      {notice.undo && (
        <button
          className="link"
          onClick={() => {
            close()
            notice.undo?.()
          }}
        >
          Отменить
        </button>
      )}
      <IconButton label="Закрыть уведомление" onClick={close}>
        <X />
      </IconButton>
    </motion.div>
  )
}
export function Select({
  label,
  value,
  options,
  onChange,
  icon,
}: {
  label: string
  value: string
  options: Record<string, string>
  onChange: (s: string) => void
  icon?: ReactNode
}) {
  return (
    <span className="select">
      {icon}
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
        {Object.entries(options).map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
      <ChevronDown size={14} />
    </span>
  )
}
export function Score({ person: p }: { person: Person }) {
  const n = p.match.score
  if (n === null)
    return (
      <span className="score" title="Требуется проверка">
        —
      </span>
    )
  return (
    <span
      className="score"
      style={{ color: n >= 85 ? '#50dba6' : n >= 70 ? '#aa94ff' : n >= 50 ? '#ffc774' : '#aaaab6' }}
      aria-label={'Соответствие ' + n + ' из 100'}
      title={p.match.priority + ' · Соответствие ' + n + ' из 100'}
    >
      <svg viewBox="0 0 48 48" aria-hidden="true">
        <circle
          cx="24"
          cy="24"
          r="21"
          fill="none"
          stroke="currentColor"
          strokeWidth="3.4"
          opacity=".14"
        />
        <circle
          cx="24"
          cy="24"
          r="21"
          fill="none"
          stroke="currentColor"
          strokeWidth="3.4"
          strokeLinecap="round"
          pathLength="100"
          strokeDasharray={n + ' 100'}
          transform="rotate(-90 24 24)"
        />
      </svg>
      <strong>{n}</strong>
    </span>
  )
}
