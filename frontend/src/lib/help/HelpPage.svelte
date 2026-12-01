<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { ArrowLeft, ArrowRight, BookOpen, Search, X } from '@lucide/svelte';
  import { search, topics } from './guide';

  // #/help/<topic>/<section>
  function route() {
    const [, , topic, section] = location.hash.split('?')[0].split('/');
    return { topic: topics.some((t) => t.id === topic) ? topic : (topics[0]?.id ?? ''), section: section ?? '' };
  }

  let current = $state(route());
  let query = $state('');
  let active = $state('');
  let article: HTMLElement | undefined = $state();
  let searchField: HTMLInputElement | undefined = $state();

  const topic = $derived(topics.find((t) => t.id === current.topic));
  const index = $derived(topic ? topics.indexOf(topic) : -1);
  const hits = $derived(search(query));

  async function show() {
    current = route();
    query = '';
    await tick();
    const target = current.section ? article?.querySelector(`#h-${current.topic}-${current.section}`) : null;
    if (target) target.scrollIntoView({ block: 'start' });
    else article?.scrollTo({ top: 0 });
    active = current.section;
  }

  // the section at the top of the article, for the contents
  function onscroll() {
    if (!article) return;
    const top = article.getBoundingClientRect().top + 24;
    let found = '';
    for (const heading of article.querySelectorAll('h2, h3')) {
      if (heading.getBoundingClientRect().top <= top) found = heading.id.replace(`h-${current.topic}-`, '');
    }
    active = found;
  }

  function onkeydown(event: KeyboardEvent) {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      searchField?.focus();
    }
    if (event.key === 'Escape' && query) query = '';
  }

  function mark(text: string) {
    const words = query.split(/\s+/).filter(Boolean).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
    const escaped = text.replace(/&/g, '&amp;').replace(/</g, '&lt;');
    if (!words.length) return escaped;
    return escaped.replace(new RegExp(`(${words.join('|')})`, 'gi'), '<mark>$1</mark>');
  }

  onMount(() => {
    show();
    window.addEventListener('hashchange', show);
    return () => window.removeEventListener('hashchange', show);
  });
</script>

<svelte:window {onkeydown} />

<div class="flex h-full flex-col">
  <header class="flex items-center gap-4 border-b border-ink-800 px-6 py-4">
    <div>
      <h1 class="text-lg font-semibold tracking-tight">Help</h1>
      <p class="text-sm text-ink-400">How to use NeuroFlow: every page, field and tool.</p>
    </div>
    <label class="relative ml-auto w-80">
      <Search class="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-500" />
      <input
        bind:this={searchField}
        bind:value={query}
        class="field w-full pr-16 pl-9"
        placeholder="Search the guide"
        aria-label="Search the guide"
      />
      {#if query}
        <button class="absolute top-1/2 right-2 -translate-y-1/2 rounded p-1 text-ink-500 hover:text-ink-200" title="Clear" onclick={() => (query = '')}>
          <X class="size-3.5" />
        </button>
      {:else}
        <kbd class="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 rounded border border-ink-700 px-1.5 font-mono text-[10px] text-ink-500">Ctrl K</kbd>
      {/if}
    </label>
  </header>

  <div class="flex min-h-0 flex-1">
    <!-- contents -->
    <nav class="w-64 shrink-0 overflow-y-auto border-r border-ink-800 px-3 py-4">
      {#each topics as item (item.id)}
        {@const open = item.id === current.topic && !query}
        <a
          href={`#/help/${item.id}`}
          class={[
            'flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm transition',
            open ? 'bg-ink-800 font-medium text-ink-50' : 'text-ink-300 hover:bg-ink-800/50 hover:text-ink-100',
          ]}
        >
          {item.title}
        </a>
        {#if open}
          <div class="my-1 ml-3 flex flex-col border-l border-ink-800">
            {#each item.sections.filter((s) => s.depth === 2) as section (section.id)}
              <a
                href={`#/help/${item.id}/${section.id}`}
                class={[
                  '-ml-px border-l py-1 pr-2 pl-3 text-[13px] transition',
                  active === section.id ? 'border-accent-400 text-accent-400' : 'border-transparent text-ink-400 hover:text-ink-200',
                ]}>{section.title}</a
              >
            {/each}
          </div>
        {/if}
      {/each}
    </nav>

    <!-- article or search results -->
    <div class="min-w-0 flex-1 overflow-y-auto" bind:this={article} {onscroll}>
      {#if query}
        <div class="mx-auto max-w-3xl px-8 py-8">
          <p class="mb-4 text-sm text-ink-400">{hits.length ? `${hits.length} result${hits.length === 1 ? '' : 's'} for “${query}”` : `Nothing found for “${query}”.`}</p>
          <div class="flex flex-col gap-2">
            {#each hits as hit (hit.topic.id + (hit.section?.id ?? ''))}
              <a
                href={`#/help/${hit.topic.id}${hit.section ? '/' + hit.section.id : ''}`}
                class="rounded-xl border border-ink-800 bg-ink-900/50 px-4 py-3 transition hover:border-ink-600 hover:bg-ink-800/60"
              >
                <div class="flex items-center gap-1.5 text-xs text-ink-500">
                  <BookOpen class="size-3.5" />{hit.topic.title}{#if hit.section}<span>›</span>{/if}
                </div>
                <div class="mt-0.5 font-medium text-ink-100">{@html mark(hit.section?.title ?? hit.topic.title)}</div>
                <p class="mt-1 text-sm leading-relaxed text-ink-400">{@html mark(hit.snippet)}</p>
              </a>
            {/each}
          </div>
        </div>
      {:else if !topic}
        <div class="mx-auto max-w-xl px-8 py-16 text-center text-ink-400">
          <BookOpen class="mx-auto mb-3 size-10 text-ink-600" strokeWidth={1.5} />
          <p class="font-medium text-ink-200">The guide is missing in this build of NeuroFlow.</p>
          <p class="mt-2 text-sm">It is built from <code>docs/guide/</code> of the repository. Reinstall NeuroFlow from git or from a CI wheel; it is also on GitHub: <a class="text-accent-400 hover:underline" href="https://github.com/fr3ak2402/NeuroFlow/tree/main/docs/guide" target="_blank" rel="noreferrer">docs/guide</a>.</p>
        </div>
      {:else}
        <article class="guide mx-auto max-w-3xl px-8 pt-8 pb-16">
          <!-- the guide is part of the app (docs/guide), not user input -->
          {@html topic.html}
          <div class="mt-12 flex gap-3 border-t border-ink-800 pt-6">
            {#if index > 0}
              <a href={`#/help/${topics[index - 1].id}`} class="flex flex-1 flex-col rounded-xl border border-ink-800 px-4 py-3 transition hover:border-ink-600">
                <span class="flex items-center gap-1 text-xs text-ink-500"><ArrowLeft class="size-3.5" />Previous</span>
                <span class="text-sm font-medium text-ink-100">{topics[index - 1].title}</span>
              </a>
            {:else}<div class="flex-1"></div>{/if}
            {#if index < topics.length - 1}
              <a href={`#/help/${topics[index + 1].id}`} class="flex flex-1 flex-col items-end rounded-xl border border-ink-800 px-4 py-3 text-right transition hover:border-ink-600">
                <span class="flex items-center gap-1 text-xs text-ink-500">Next<ArrowRight class="size-3.5" /></span>
                <span class="text-sm font-medium text-ink-100">{topics[index + 1].title}</span>
              </a>
            {/if}
          </div>
        </article>
      {/if}
    </div>
  </div>
</div>
