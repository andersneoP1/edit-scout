import { lazy, Suspense } from 'react'

const Panel = lazy(() => import('./LocalPanel'))
export function LocalAI() {
  return (
    <Suspense fallback={<p role="status">Загрузка настроек ИИ…</p>}>
      <Panel />
    </Suspense>
  )
}
