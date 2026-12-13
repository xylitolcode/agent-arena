import type { ReactNode } from 'react'

export function PagePlaceholder({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children?: ReactNode
}) {
  return (
    <section className="mx-auto flex max-w-5xl flex-col gap-3 p-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="text-sm text-muted-foreground">{description}</p>
      </header>
      <div className="grid min-h-64 place-items-center rounded-lg border border-dashed border-border bg-card/40 text-sm text-muted-foreground">
        {children ?? '页面待建设 · 等待后端接口与 mock 数据'}
      </div>
    </section>
  )
}
