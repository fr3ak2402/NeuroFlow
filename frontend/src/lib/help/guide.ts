// The guide: docs/guide/*.md of the repository, built into the app.
import { Marked, type Tokens } from 'marked';

const files = import.meta.glob('../../../../docs/guide/*.md', { query: '?raw', import: 'default', eager: true }) as Record<string, string>;
const images = import.meta.glob('../../../../docs/*.png', { query: '?url', import: 'default', eager: true }) as Record<string, string>;

export interface Section {
  id: string; // anchor of the heading (unique in the topic)
  title: string;
  depth: number;
  text: string; // plain text, for the search
}

export interface Topic {
  id: string; // file name without the number: "live-view"
  title: string;
  summary: string;
  html: string;
  sections: Section[];
}

export const slug = (text: string) =>
  text
    .toLowerCase()
    .replace(/<[^>]+>|[`*_]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');

const topicId = (path: string) => path.split('/').pop()!.replace(/^\d+-/, '').replace(/\.md$/, '');

/** "models.md#quantize" -> "#/help/models/quantize"; "../x.png" -> the built image. */
function rewrite(href: string): string {
  if (/^[a-z]+:/i.test(href) || href.startsWith('#/')) return href;
  const image = Object.entries(images).find(([path]) => path.endsWith('/' + href.replace(/^(\.\.\/)+/, '')));
  if (image) return image[1];
  const match = href.match(/^(?:\.\/)?(?:\d+-)?([\w-]+)\.md(?:#([\w-]+))?$/);
  if (match) return `#/help/${match[1]}${match[2] ? '/' + match[2] : ''}`;
  if (href.startsWith('#')) return href;
  return href;
}

function plain(markdown: string) {
  return markdown
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[`*_>#|]/g, ' ')
    .replace(/-{3,}/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function parse(path: string, source: string): Topic {
  const id = topicId(path);
  const sections: Section[] = [];
  const marked = new Marked({
    gfm: true,
    walkTokens(token) {
      if (token.type === 'link' || token.type === 'image') (token as Tokens.Link).href = rewrite((token as Tokens.Link).href);
    },
    renderer: {
      heading({ tokens, depth, text }) {
        const anchor = depth === 1 ? id : slug(text);
        return `<h${depth} id="h-${id}-${anchor}">${this.parser.parseInline(tokens)}</h${depth}>\n`;
      },
      link({ href, title, tokens }) {
        const external = /^https?:/.test(href);
        return `<a href="${href}"${title ? ` title="${title}"` : ''}${external ? ' target="_blank" rel="noreferrer"' : ''}>${this.parser.parseInline(tokens)}</a>`;
      },
      image({ href, text }) {
        return `<img src="${href}" alt="${text}" loading="lazy" />`;
      },
    },
  });
  // sections: the headings with the text up to the next heading
  let title = id;
  let current: Section | null = null;
  const intro: string[] = [];
  for (const block of source.split(/\n(?=#{1,3} )/)) {
    const heading = block.match(/^(#{1,3}) (.+)/);
    const body = heading ? block.slice(heading[0].length) : block;
    if (heading && heading[1].length === 1) {
      title = heading[2].trim();
      intro.push(body);
      continue;
    }
    if (heading) {
      current = { id: slug(heading[2]), title: heading[2].trim(), depth: heading[1].length, text: plain(body) };
      sections.push(current);
    } else intro.push(body);
  }
  const summary = plain(intro.join('\n')).split(/(?<=\.)\s/)[0] ?? '';
  return { id, title, summary, html: marked.parse(source) as string, sections };
}

export const topics: Topic[] = Object.keys(files)
  .sort()
  .map((path) => parse(path, files[path]));

export interface Hit {
  topic: Topic;
  section: Section | null;
  snippet: string;
}

/** Sections (and topic introductions) that contain all words of the query. */
export function search(query: string, limit = 30): Hit[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const hits: (Hit & { score: number })[] = [];
  for (const topic of topics) {
    const candidates: [Section | null, string, string][] = [[null, topic.title, topic.summary]];
    for (const section of topic.sections) candidates.push([section, section.title, section.text]);
    for (const [section, title, text] of candidates) {
      const haystack = `${title} ${text}`.toLowerCase();
      if (!words.every((w) => haystack.includes(w))) continue;
      const position = text.toLowerCase().indexOf(words[0]);
      const start = Math.max(0, position - 60);
      const snippet = (start ? '…' : '') + text.slice(start, start + 180) + (text.length > start + 180 ? '…' : '');
      const score = words.filter((w) => title.toLowerCase().includes(w)).length * 10 - (section ? section.depth : 0);
      hits.push({ topic, section, snippet, score });
    }
  }
  return hits.sort((a, b) => b.score - a.score).slice(0, limit);
}
