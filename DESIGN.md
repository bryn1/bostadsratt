# DESIGN.md — BRF Syrsan admin

## DIRECTION
Linear-like: dense, high-contrast, quiet chrome. One accent (indigo) for primary actions,
links and active nav only — never decoration. Dark mode first thinking (lighter surfaces
over darker bg, no heavy shadows for elevation). Swedish UI copy. Numbers are the product:
KPIs at --font-bold, tabular data in tables with row hover, money right-aligned.
Density defaults: 16px body, 24px card padding, 16px stack gap. No carousels, no heroes.

## TOKENS (verbatim from design-baseline.md — copy into web/css/tokens.css)

```css
:root {
  /* Light mode (default) */
  --bg-primary:#ffffff; --bg-secondary:#f9fafb; --bg-tertiary:#f3f4f7;
  --surface:#ffffff; --surface-hover:#f9fafb; --surface-active:#f3f4f7;
  --border-subtle:#e9ebef; --border-default:#dfe1e6; --border-strong:#c6c9d0;
  --text-primary:#16171a; --text-secondary:#6e737c; --text-tertiary:#9b9fa8;
  --accent:#564ef3; --accent-hover:#4332d5; --accent-active:#3425a8; --accent-surface:rgba(86,78,243,0.08);
  --success:#0e8127; --success-hover:#045c1c; --success-surface:#dcfce7;
  --warning:#af6300; --warning-hover:#8a4e00; --warning-surface:#fef3c7;
  --danger:#e7000b;  --danger-hover:#c10007;  --danger-surface:#fee2e2;
  --info:#008697;    --info-hover:#005f6b;    --info-surface:#cffafe;
  --focus-ring:#564ef3;
  --shadow-xs:0 1px 1px rgba(0,0,0,0.03); --shadow-sm:0 1px 2px rgba(0,0,0,0.04);
  --shadow-md:0 2px 6px rgba(0,0,0,0.06); --shadow-lg:0 4px 12px rgba(0,0,0,0.08);
  --shadow-xl:0 8px 24px rgba(0,0,0,0.10);
  --font-sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  --font-mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
  /* Major Third scale, ratio 1.25, base 16px */
  --text-xs:12.8px; --text-sm:16.0px; --text-md:20.0px; --text-lg:25.0px; --text-xl:31.2px; --text-2xl:39.1px;
  --lh-tight:1.2; --lh-normal:1.45; --lh-relaxed:1.5; --lh-cozy:1.55;
  --font-normal:400; --font-medium:500; --font-semibold:600; --font-bold:700;
  /* Spacing, 4px base */
  --space-1:0.25rem; --space-2:0.5rem; --space-3:0.75rem; --space-4:1rem; --space-5:1.25rem;
  --space-6:1.5rem; --space-8:2rem; --space-10:2.5rem; --space-12:3rem; --space-16:4rem;
  --space-20:5rem; --space-24:6rem;
  --radius-sm:0.25rem; --radius-md:0.375rem; --radius-lg:0.5rem; --radius-xl:0.75rem;
  --radius-2xl:1rem; --radius-full:9999px;
  --stack-gap:var(--space-4); --card-padding:var(--space-6);
  --btn-padding-y:var(--space-2); --btn-padding-x:var(--space-4);
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg-primary:#060708; --bg-secondary:#16171a; --bg-tertiary:#25272b;
    --surface:#16171a; --surface-hover:#25272b; --surface-active:#303238;
    --border-subtle:#25272b; --border-default:#303238; --border-strong:#50545c;
    --text-primary:#f3f4f7; --text-secondary:#c6c9d0; --text-tertiary:#9b9fa8;
    --accent:#7682ff; --accent-hover:#939eff; --accent-active:#a5adff; --accent-surface:rgba(86,78,243,0.15);
    --success:#22c55e; --success-hover:#86efac; --success-surface:rgba(34,197,94,0.15);
    --warning:#fbbf24; --warning-hover:#fcd34d; --warning-surface:rgba(251,191,36,0.15);
    --danger:#ef4444;  --danger-hover:#f87171;  --danger-surface:rgba(239,68,68,0.15);
    --info:#22d3ee;    --info-hover:#67e8f9;    --info-surface:rgba(34,211,238,0.15);
    --focus-ring:#7682ff;
    --shadow-xs:0 1px 1px rgba(0,0,0,0.2); --shadow-sm:0 1px 2px rgba(0,0,0,0.3);
    --shadow-md:0 2px 6px rgba(0,0,0,0.4); --shadow-lg:0 4px 12px rgba(0,0,0,0.5);
    --shadow-xl:0 8px 24px rgba(0,0,0,0.6);
  }
}
```

### Interaction states (mandatory, all interactive elements)
- Button: bg --accent, hover --accent-hover, active `transform:scale(0.98)`, disabled opacity .5.
- `:focus-visible { outline:2px solid var(--focus-ring); outline-offset:2px; }` (keyboard only).
- Input: 1px --border-default, radius --radius-md; focus: border --accent + `box-shadow:0 0 0 3px var(--accent-surface)`.
- Links: color --accent, hover --accent-hover + underline.

### Empty / loading states (every list & table MUST handle these)
- Empty: `.empty-state` centered, padding `var(--space-16) var(--space-6)`, title --text-md semibold,
  description max-width 320px --text-secondary, one primary CTA button.
- Loading: `.skeleton { background:var(--bg-tertiary); border-radius:var(--radius-sm); animation:skeleton-pulse 1.5s ease-in-out infinite; }`
  (`@keyframes skeleton-pulse {0%,100%{opacity:1}50%{opacity:.5}}`); inline `.spinner` 20px, border-top --text-tertiary, spin 0.6s linear.

### 375px rule (every layout works at 375px)
- `.container { width:100%; max-width:1200px; margin-inline:auto; padding-inline:var(--space-4); }` → `--space-8` at ≥768px.
- Tables: `.table-wrapper { overflow-x:auto; -webkit-overflow-scrolling:touch; }`.
- Cards: `.card-grid` 1-col → 2-col ≥768px → 3-col ≥1024px. Decorative-only: `.desktop-only` hidden <640px.
- Vertical rhythm: stacks use `gap:var(--stack-gap)` (16px) — never arbitrary margins.

## LAYOUT — SPA skeleton

- Top bar (sticky, 48px, bg --surface, border-bottom --border-subtle): left = "BRF Syrsan" wordmark
  + org.nr 743000-2076 meta (--text-xs --text-secondary); right = år-select (global filter) + export actions.
- Nav: horizontal tab row under top bar, 6 views: **Översicht | Lägenheter | Medlemmar | Ekonomi | Kalkyl | Årsredovisning**.
  Hash router (`#/oversikt` …). Active tab = --accent underline/text; inactive --text-secondary, hover --text-primary.
- Content: one card per view (bg --surface, border --border-subtle, radius --radius-lg, shadow --shadow-sm, padding --card-padding),
  inside `.container`. Card header: h1 --text-lg + view-specific actions right-aligned.
- Översikt: KPI card-grid (år resultat, kostnad/m²/mån, rek avgift/m², reserver) + cost breakdown bars (categories, --accent shades).
- List views (Lägenheter/Medlemmar/Ekonomi): filter row → table (dense rows, 40px, hover --surface-hover, money right-aligned,
  tabular nums via --font-mono) → row click = inline detail/edit drawer on the right ≥1024px, full-screen sheet below.
- Kalkyl: assumptions form left, result panel right: kostnad/m²/mån breakdown table, rek avgift KPI (--text-2xl bold),
  ränta ±1pp sensitivity rows, 5-year projection table.
- Årsredovisning: document preview (A4-width column, white --surface) + section tabs RR/BR/Nyckeltal/Berättelse;
  print CSS `@media print { @page { size:A4 } }` hides chrome, keeps document.
- Mobile 375px: nav becomes horizontally scrollable tab strip; card padding drops to --space-4; drawer full-screen.
