import React from 'react';

/**
 * Minimal Markdown renderer for AI study notes. It builds React elements (never raw HTML),
 * so model output cannot inject markup or scripts. Supports headings, paragraphs, bullet
 * and numbered lists (nested by indentation), block quotes, fenced code, tables,
 * horizontal rules, **bold**, *italic*, `code`, $math$ and http(s) links.
 */

type Block =
  | { kind: 'heading'; level: number; text: string }
  | { kind: 'paragraph'; text: string }
  | { kind: 'code'; lang: string; text: string }
  | { kind: 'math'; text: string }
  | { kind: 'quote'; lines: string[] }
  | { kind: 'hr' }
  | { kind: 'table'; header: string[]; rows: string[][] }
  | { kind: 'list'; items: ListItem[]; ordered: boolean };

interface ListItem {
  text: string;
  children: ListItem[];
  ordered: boolean;
}

const LIST_RE = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;

function splitRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((c) => c.trim());
}

function parseList(lines: string[], start: number): { block: Block; next: number } {
  // Indentation of each item decides its depth relative to the first item.
  const root: ListItem[] = [];
  const stack: { indent: number; items: ListItem[] }[] = [{ indent: -1, items: root }];
  let i = start;
  let firstOrdered = false;
  while (i < lines.length) {
    const line = lines[i];
    const m = LIST_RE.exec(line);
    if (m) {
      const indent = m[1].replace(/\t/g, '    ').length;
      const ordered = /\d/.test(m[2]);
      if (i === start) firstOrdered = ordered;
      while (stack.length > 1 && indent <= stack[stack.length - 1].indent) stack.pop();
      const item: ListItem = { text: m[3], children: [], ordered };
      const parentItems = stack[stack.length - 1].items;
      parentItems.push(item);
      stack.push({ indent, items: item.children });
      i += 1;
      continue;
    }
    // Continuation line of the last item (indented, not blank).
    if (line.trim() && /^\s{2,}/.test(line) && stack.length > 1) {
      const lastItems = stack[stack.length - 2].items;
      const last = lastItems[lastItems.length - 1];
      if (last) last.text += ' ' + line.trim();
      i += 1;
      continue;
    }
    break;
  }
  return { block: { kind: 'list', items: root, ordered: firstOrdered }, next: i };
}

function parseBlocks(markdown: string): Block[] {
  const lines = markdown.replace(/\r\n?/g, '\n').split('\n');
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    const fence = /^```(\w*)/.exec(trimmed);
    if (fence) {
      const body: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        body.push(lines[i]);
        i += 1;
      }
      blocks.push({ kind: 'code', lang: fence[1], text: body.join('\n') });
      i += 1;
      continue;
    }

    if (trimmed.startsWith('$$')) {
      const body: string[] = [trimmed.slice(2)];
      if (trimmed.length > 2 && trimmed.endsWith('$$')) {
        blocks.push({ kind: 'math', text: trimmed.slice(2, -2).trim() });
        i += 1;
        continue;
      }
      i += 1;
      while (i < lines.length && !lines[i].includes('$$')) {
        body.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) body.push(lines[i].replace('$$', ''));
      blocks.push({ kind: 'math', text: body.join('\n').trim() });
      i += 1;
      continue;
    }

    const heading = /^(#{1,6})\s+(.*)$/.exec(trimmed);
    if (heading) {
      blocks.push({ kind: 'heading', level: heading[1].length, text: heading[2].replace(/\s+#+\s*$/, '') });
      i += 1;
      continue;
    }

    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      blocks.push({ kind: 'hr' });
      i += 1;
      continue;
    }

    if (trimmed.startsWith('>')) {
      const quote: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quote.push(lines[i].trim().replace(/^>\s?/, ''));
        i += 1;
      }
      blocks.push({ kind: 'quote', lines: quote });
      continue;
    }

    if (
      trimmed.startsWith('|') &&
      i + 1 < lines.length &&
      /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(lines[i + 1])
    ) {
      const header = splitRow(trimmed);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        rows.push(splitRow(lines[i]));
        i += 1;
      }
      blocks.push({ kind: 'table', header, rows });
      continue;
    }

    if (LIST_RE.test(line)) {
      const { block, next } = parseList(lines, i);
      blocks.push(block);
      i = next;
      continue;
    }

    const para: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,6}\s|```|>|\$\$)/.test(lines[i].trim()) &&
      !LIST_RE.test(lines[i])
    ) {
      para.push(lines[i].trim());
      i += 1;
    }
    blocks.push({ kind: 'paragraph', text: para.join(' ') });
  }
  return blocks;
}

const INLINE_RE =
  /(`[^`]+`)|(\$[^$\n]+\$)|(\*\*[^*]+\*\*|__[^_]+__)|(\*[^*\s][^*]*\*|_[^_\s][^_]*_)|(\[[^\]]+\]\([^)\s]+\))/;

function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  let rest = text;
  let n = 0;
  while (rest) {
    const m = INLINE_RE.exec(rest);
    if (!m) {
      out.push(rest);
      break;
    }
    if (m.index > 0) out.push(rest.slice(0, m.index));
    const token = m[0];
    const key = `${keyPrefix}-${n++}`;
    if (m[1]) {
      out.push(<code key={key}>{token.slice(1, -1)}</code>);
    } else if (m[2]) {
      out.push(
        <code key={key} className="md-math">
          {token.slice(1, -1)}
        </code>
      );
    } else if (m[3]) {
      out.push(<strong key={key}>{renderInline(token.slice(2, -2), key)}</strong>);
    } else if (m[4]) {
      out.push(<em key={key}>{renderInline(token.slice(1, -1), key)}</em>);
    } else if (m[5]) {
      const link = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(token);
      const href = link?.[2] ?? '';
      if (link && /^https?:\/\//i.test(href)) {
        out.push(
          <a key={key} href={href} target="_blank" rel="noopener noreferrer">
            {renderInline(link[1], key)}
          </a>
        );
      } else {
        out.push(link ? link[1] : token); // non-http links are shown as plain text
      }
    }
    rest = rest.slice(m.index + token.length);
  }
  return out;
}

function renderList(items: ListItem[], ordered: boolean, key: string): React.ReactNode {
  const children = items.map((item, idx) => (
    <li key={`${key}-${idx}`}>
      {renderInline(item.text, `${key}-${idx}`)}
      {item.children.length > 0 && renderList(item.children, item.children[0].ordered, `${key}-${idx}-c`)}
    </li>
  ));
  return ordered ? <ol key={key}>{children}</ol> : <ul key={key}>{children}</ul>;
}

export const MarkdownView: React.FC<{ markdown: string; className?: string }> = ({ markdown, className }) => {
  const blocks = React.useMemo(() => parseBlocks(markdown), [markdown]);
  return (
    <div className={`markdown-view ${className ?? ''}`}>
      {blocks.map((b, idx) => {
        const key = `b${idx}`;
        switch (b.kind) {
          case 'heading': {
            const Tag = `h${Math.min(b.level, 6)}` as 'h1';
            return <Tag key={key}>{renderInline(b.text, key)}</Tag>;
          }
          case 'paragraph':
            return <p key={key}>{renderInline(b.text, key)}</p>;
          case 'code':
            return (
              <pre key={key}>
                <code>{b.text}</code>
              </pre>
            );
          case 'math':
            return (
              <pre key={key} className="md-math-block">
                <code>{b.text}</code>
              </pre>
            );
          case 'quote':
            return (
              <blockquote key={key}>
                {b.lines.map((l, j) => (
                  <p key={`${key}-${j}`}>{renderInline(l, `${key}-${j}`)}</p>
                ))}
              </blockquote>
            );
          case 'hr':
            return <hr key={key} />;
          case 'table':
            return (
              <div key={key} className="md-table-wrap">
                <table>
                  <thead>
                    <tr>
                      {b.header.map((h, j) => (
                        <th key={j}>{renderInline(h, `${key}-h${j}`)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {b.rows.map((row, r) => (
                      <tr key={r}>
                        {row.map((cell, c) => (
                          <td key={c}>{renderInline(cell, `${key}-${r}-${c}`)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          case 'list':
            return renderList(b.items, b.ordered, key);
          default:
            return null;
        }
      })}
    </div>
  );
};
