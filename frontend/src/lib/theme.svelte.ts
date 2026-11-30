// Light / dark theme: "system" follows the operating system. Stored in the settings of the user
// (server) and cached in localStorage, so that the page starts in the right theme (index.html).

import { api } from './api';

export type ThemeChoice = 'system' | 'light' | 'dark';
const CACHE = 'neuroflow.theme';

const media = typeof matchMedia === 'function' ? matchMedia('(prefers-color-scheme: dark)') : null;

export const theme = $state({ choice: readCache(), resolved: 'dark' as 'light' | 'dark' });

function readCache(): ThemeChoice {
  try {
    const value = localStorage.getItem(CACHE);
    if (value === 'light' || value === 'dark' || value === 'system') return value;
  } catch {
    /* no storage */
  }
  return 'system';
}

export function applyTheme(choice: ThemeChoice) {
  theme.choice = choice;
  theme.resolved = choice === 'system' ? (media?.matches === false ? 'light' : 'dark') : choice;
  const root = document.documentElement;
  root.classList.toggle('dark', theme.resolved === 'dark');
  root.classList.toggle('light', theme.resolved === 'light');
  try {
    localStorage.setItem(CACHE, choice);
  } catch {
    /* no storage */
  }
}

/** Loads the stored theme and follows the operating system for "system". */
export async function initTheme() {
  applyTheme(theme.choice);
  media?.addEventListener('change', () => {
    if (theme.choice === 'system') applyTheme('system');
  });
  try {
    const { settings } = await api.settings();
    if (settings.theme !== theme.choice) applyTheme(settings.theme);
  } catch {
    /* the cached choice stays */
  }
}

export async function setTheme(choice: ThemeChoice) {
  applyTheme(choice);
  await api.saveSettings({ theme: choice });
}
