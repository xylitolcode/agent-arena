import { Fragment } from 'react'
import type { ReactNode } from 'react'

/**
 * 极简 Markdown 渲染（题面专用）：标题 / 段落 / 代码块 / 列表 / 行内代码 / 加粗。
 * 只生成 React 节点，不用 dangerouslySetInnerHTML，题面里的 HTML 一律按纯文本处理。
 */

function inline(text: string, keyPrefix: string): ReactNode[] {
  const out: ReactNode[] = []
  const pattern = /(`[^`]+`|\*\*[^*]+\*\*)/g
  let last = 0
  let match: RegExpExecArray | null
  let i = 0
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > last) out.push(text.slice(last, match.index))
    const token = match[0]
    const key = `${keyPrefix}-${i++}`
    if (token.startsWith('`')) {
      out.push(
        <code key={key} className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">
          {token.slice(1, -1)}
        </code>,
      )
    } else {
      out.push(
        <strong key={key} className="font-semibold text-foreground">
          {token.slice(2, -2)}
        </strong>,
      )
    }
    last = match.index + token.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r\n/g, '\n').split('\n')
  const blocks: ReactNode[] = []
  let i = 0
  let key = 0

  while (i < lines.length) {
    const line = lines[i]

    if (line.startsWith('```')) {
      const body: string[] = []
      i += 1
      while (i < lines.length && !lines[i].startsWith('```')) {
        body.push(lines[i])
        i += 1
      }
      i += 1
      blocks.push(
        <pre
          key={key++}
          className="overflow-x-auto rounded-md border border-border/70 bg-background/70 p-3 font-mono text-xs leading-relaxed text-foreground/90"
        >
          <code>{body.join('\n')}</code>
        </pre>,
      )
      continue
    }

    const heading = /^(#{1,4})\s+(.*)$/.exec(line)
    if (heading) {
      const level = heading[1].length
      const content = inline(heading[2], `h${key}`)
      const cls =
        level === 1
          ? 'mt-1 text-xl font-semibold tracking-tight'
          : level === 2
            ? 'mt-5 text-base font-semibold'
            : 'mt-4 text-sm font-semibold'
      blocks.push(
        <div key={key++} className={cls}>
          {content}
        </div>,
      )
      i += 1
      continue
    }

    if (/^\s*[-*]\s+/.test(line) || /^\s*\d+\.\s+/.test(line)) {
      const ordered = /^\s*\d+\.\s+/.test(line)
      const items: string[] = []
      const itemPattern = ordered ? /^\s*\d+\.\s+(.*)$/ : /^\s*[-*]\s+(.*)$/
      while (i < lines.length && itemPattern.test(lines[i])) {
        items.push(itemPattern.exec(lines[i])![1])
        i += 1
      }
      const ListTag = ordered ? 'ol' : 'ul'
      blocks.push(
        <ListTag
          key={key++}
          className={`ml-5 flex flex-col gap-1 text-sm leading-relaxed ${ordered ? 'list-decimal' : 'list-disc'}`}
        >
          {items.map((item, idx) => (
            <li key={idx}>{inline(item, `li${key}-${idx}`)}</li>
          ))}
        </ListTag>,
      )
      continue
    }

    if (!line.trim()) {
      i += 1
      continue
    }

    const paragraph: string[] = []
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].startsWith('```') &&
      !/^#{1,4}\s+/.test(lines[i]) &&
      !/^\s*[-*]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      paragraph.push(lines[i])
      i += 1
    }
    blocks.push(
      <p key={key++} className="text-sm leading-relaxed text-muted-foreground">
        {paragraph.map((p, idx) => (
          <Fragment key={idx}>
            {idx > 0 && <br />}
            {inline(p, `p${key}-${idx}`)}
          </Fragment>
        ))}
      </p>,
    )
  }

  return <div className="flex flex-col gap-2.5">{blocks}</div>
}
