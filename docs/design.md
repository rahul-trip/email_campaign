---
name: Outbound — Airborne Engine
version: 1.0
colors:
  background: '#0F1117'
  background-tint: '#141726'
  surface: '#171A23'
  surface-2: '#1C202B'
  surface-3: '#232836'
  line: 'rgba(255,255,255,0.07)'
  line-strong: 'rgba(255,255,255,0.13)'
  ink: '#E9EBF0'
  ink-2: '#C9CCD6'
  muted: '#A0A6B4'
  faint: '#8B92A3'
  primary: '#818CF8'
  primary-hover: '#A5B4FC'
  on-primary: '#0F1117'
  primary-soft: 'rgba(129,140,248,0.12)'
  violet: '#A78BFA'
  teal: '#2DD4BF'
  good: '#34D399'
  attention: '#FBBF24'
  error: '#FB7185'
  working: '#38BDF8'
  stopped: '#A0A6B4'
  staff: '#5B21B6'
typography:
  display: {fontFamily: Inter, fontSize: 40px, fontWeight: '600', lineHeight: 1.12, letterSpacing: -0.03em}
  stat: {fontFamily: Inter, fontSize: 32px, fontWeight: '600', lineHeight: 1.25, letterSpacing: -0.025em}
  page: {fontFamily: Inter, fontSize: 28px, fontWeight: '600', lineHeight: 1.3, letterSpacing: -0.025em}
  title: {fontFamily: Inter, fontSize: 22px, fontWeight: '600', lineHeight: 1.3, letterSpacing: -0.015em}
  heading: {fontFamily: Inter, fontSize: 17px, fontWeight: '600', lineHeight: 1.45}
  lead: {fontFamily: Inter, fontSize: 17px, fontWeight: '400', lineHeight: 1.6}
  body-lg: {fontFamily: Inter, fontSize: 16px, fontWeight: '400', lineHeight: 1.6}
  body: {fontFamily: Inter, fontSize: 15px, fontWeight: '400', lineHeight: 1.6}
  small: {fontFamily: Inter, fontSize: 13px, fontWeight: '400', lineHeight: 1.5}
  label: {fontFamily: Inter, fontSize: 12px, fontWeight: '600', lineHeight: 1.33}
  mono: {fontFamily: JetBrains Mono, fontSize: 13px, fontWeight: '400', lineHeight: 1.5}
rounded:
  md: 6px
  lg: 8px
  control: 10px
  xl: 12px
  card: 16px
  full: 9999px
spacing:
  unit: 4px
  sidebar: 264px
  content-max: 1360px
  touch-target: 44px
  reading-max: 75ch
  email-max: 68ch
---

# Outbound design system

The design system of the web app in `web3/`. Its working name is "Airborne Engine", and its Stitch project is `538951827606035367` ("Outbound — Bright Redesign"), with two design systems built from this page: "Outbound Warm Dark" (`assets/2da1bc06547343099115a68e6015a293`, the default look) and "Airborne Engine" (`assets/7e894524ff6145c38495eb09a009b16a`, light). The tokens live in `web3/src/styles.css`. This page explains what each token is for, and the code is the source of the values.

`npm --prefix web3 run check:tokens` (also run in CI) fails on a raw hex colour, a Tailwind palette colour (`bg-blue-500`), Tailwind's own type sizes (`text-sm`) or a hand-written font size (`text-[13px]`) anywhere in `web3/src`. A deliberate exception goes in that script's `ALLOWED` list, with the reason.

The old web app (`web2/`) used an earlier system: Inter, blue `#2F4BFF`, light only. It is frozen and is not described here.

## Brand and style

Outbound is a work tool for someone who reviews AI-written emails and unblocks leads for long stretches. It should feel friendly and calm, as Notion or Attio do, never like a marketing-automation suite. The screens are dense with useful facts, not decoration.

- **Dark by default** (`web3/src/lib/theme.ts`). A warm dark theme and a bright light theme carry the same roles. A person picks light, dark or the system setting, and the choice is kept per browser.
- **Effects are tasteful and optional:** an aurora glow behind hero areas, glass on the header, a spring "rise" as cards arrive, count-ups on numbers, and confetti at milestones only. All motion stops with `prefers-reduced-motion`.
- **Never show invented claims** (certifications, "hours saved", "no credit card") or navigation items the product lacks, even when a Stitch mockup has them.

## Colour

Each colour is a CSS variable on `:root`, redefined for dark. Tailwind reads the variables through `@theme` (`bg-surface`, `text-muted`, `border-line`), so one class works in both themes.

The light theme is warm paper taken from the public site (paper `#f7f4ee`, paper-2 `#efeae0`, ink `#1b1915`, ink-soft `#5c564c`, line `#ddd5c6`, accent `#4f46e5`, teal `#0d9488`). No light surface is pure white; cards are a lighter warm tone than the page.

| Role | Token | Light | Dark | Use |
|---|---|---|---|---|
| Canvas | `bg` | `#f7f4ee` (paper) | `#0f1117` | page background |
| Canvas tint | `bg-tint` | `#f1ede4` | `#141726` | hero and public pages |
| Surface | `surface` | `#fbf9f4` (never white) | `#171a23` | cards, sidebar, dialogs |
| Raised 2 / 3 | `surface-2`, `surface-3` | `#efeae0` (paper-2), `#e7e0d2` | `#1c202b`, `#232836` | hover, wells, tracks, neutral chips |
| Hairline | `line`, `line-strong` | `#ddd5c6`, `#c8bea9` | white at 7% / 13% | borders; strong on inputs and hover |
| Text | `ink`, `ink-2` | `#1b1915`, `#3a362f` | `#e9ebf0`, `#c9ccd6` | headings and body; secondary body |
| Quiet text | `muted`, `faint` | `#5c564c` (ink-soft), `#686256` | `#a0a6b4`, `#8b92a3` | subtitles; placeholders and hints (both AA on `surface`) |
| Brand | `primary` | `#4f46e5` | `#818cf8` | primary action, focus, selected nav, links |
| | `primary-hover`, `primary-ink` | `#4338ca`, white | `#a5b4fc`, `#0f1117` | hover; text on a primary fill |
| | `primary-soft`, `primary-line` | indigo at 8% / 24% | at 12% / 32% | soft buttons, selected rows, focus ring |
| Accents | `violet`, `teal` | `#7c3aed`, `#0d9488` | `#a78bfa`, `#2dd4bf` | gradients with primary; the logo's arrow |
| Staff | `staff`, `staff-deep` | `#5b21b6`, `#3b0764` | same | admin console banner only, white text |
| Overlay | `scrim`, `glass` | ink at 32%; paper at 90% | black at 55%; surface at 82% | behind dialogs; the blurred header |

**Status families.** Each has a text colour, a `-dot` and a `-soft` fill. A status always shows a word, never colour alone.

| Family | Light text | Dark | Meaning |
|---|---|---|---|
| `working` | `#0369a1` | `#38bdf8` | the engine is busy |
| `attention` | `#b45309` | `#fbbf24` | waits on a person; the most visible family; also "hot" |
| `good` | `#047857` | `#34d399` | done, safe, verified |
| `stopped` | `#475569` | `#a0a6b4` | ended by a choice or a rule |
| `error` | `#be123c` | `#fb7185` | broken; used sparingly |

`neutral` (`surface-3` with `ink-2`) and `primary` (`primary-soft` with `primary`) complete the chip tones (`web3/src/ui/core.tsx::Chip`).

## Typography

Inter Variable throughout, and JetBrains Mono Variable for domains, email addresses, ids and codes (`Mono`). Every number and amount of money uses tabular figures (`.tnum`). The readability rule is body text at 15px with a 1.6 line height, nothing smaller than 12px, and lines no longer than 75ch.

| Class | Size / line height | Use |
|---|---|---|
| `text-display` | 40px / 1.12 | public and onboarding heroes |
| `text-stat` | 32px / 1.25 | the big number on a stat card |
| `text-page` | 28px / 1.3 | one page title (`PageHeader`) |
| `text-title` | 22px / 1.3 | dialog and panel titles, smaller stats |
| `text-heading` | 17px / 1.45 | card and section titles |
| `text-lead` | 17px / 1.6 | the intro paragraph under a hero title |
| `text-body-lg` | 16px / 1.6 | large buttons, the command palette input |
| `text-body` | 15px / 1.6 | default text, buttons, inputs |
| `text-small` | 13px / 1.5 | secondary text, small buttons, table meta |
| `text-label` | 12px / 1.33, semibold | chips, eyebrows, keyboard keys |

An email body is shown as paper (`.email-paper`): 16px with a 1.7 line height and at most 68ch, so it reads like the sent email.

## Shape, elevation and space

- **Radius by role:** `rounded-card` (16px) for cards, dialogs, drawers and panels; `rounded-control` (10px) for buttons and inputs; `rounded-xl` (12px) for banners, callouts and icon tiles; `rounded-lg` (8px) for small buttons and segments; `rounded-full` for chips, dots, switches and avatars.
- **Hairlines, not shadows.** Cards are `surface` with a `line` border (`.card`), and on hover they take `line-strong` with `surface-2`. Shadows are kept for things that float: `shadow-1` on a switch knob and the selected segment, `shadow-2` on menus and popovers, and `shadow-3` on dialogs, drawers, the palette and toasts.
- **Space:** a 4px grid. Cards pad 16px on a phone and 20px from `sm`. The sidebar is 264px and fixed from `lg`, and slides over a scrim below that. Content is centred up to 1360px.
- **Touch:** on a coarse pointer every control is at least 44 × 44px (`styles.css`). A deliberate exception carries `data-bare`.

## Motion

| Token | Use |
|---|---|
| `animate-rise` (0.42s spring) | cards and list rows as they arrive |
| `animate-fade`, `animate-pop` | overlays; celebratory icons |
| `animate-pulse-dot` | a live status dot (`Dot pulse`) |
| `animate-shimmer` | skeletons shaped like the content they stand in for |
| `animate-aurora`, `animate-sweep` | hero glow; progress sweep |
| `.press` | buttons shrink to 97% when pressed |

Animations end with `backwards` fill, never `both` or `forwards`. An element that keeps a transform after its animation becomes its own layer and buries the menus opened inside it. Keyframes live in `styles.css`, because the Content-Security-Policy forbids inline `<style>`.

## Components

They live in `web3/src/ui/`. Use these before writing new markup.

- **core.tsx:** `Button` (variants primary, secondary, ghost, soft and danger; sizes sm 32px, md 40px and lg 48px), `Chip` and `Dot` (status families), `PageHeader`, `Card`, `Callout`, `Skeleton` (lines, cards, table, stat), `Problem` (an error in the web app's words), `QueryState`, `Empty` (always says what to do next), `Field` with `Input`, `Textarea` and `Select`, `Toggle`, `Checkbox`, `Segmented`, `Kbd`, `Avatar`, `Mono`.
- **sections.tsx:** `SectionGroup` and `Section`. Every page section folds, and the first one starts open (see "Collapsible cards").
- **overlay.tsx:** `Dialog`, `Drawer` (record details from the right), `Confirm`, `Menu`, `Tabs`, toasts. Each traps focus and closes on Escape.
- **viz.tsx:** `CountUp`, `Ring`, `Sparkline`, `Delta`, `FitRing`.
- **lead.tsx, filters.tsx:** lead rows, status and fit badges, filters behind a disclosure on a phone.
- **compat.tsx:** web2's component API drawn in web3's look, so pages ported from web2 keep their code.
- **Banners:** `Callout` in a status family, full width under the header. The admin console has a fixed staff banner (`staff-deep` → `staff` → `staff-deep`).
- **The legal footer in an email** is a shaded block with a lock icon, and it cannot be edited.

## Logo

The mark is **The Infinite Vector** (Stitch project `538951827606035367`, board "'O' Monogram Exploration Board", variation 3D). It is an indigo loop that closes into the letter O, with a teal arrow leaving it to the top right, set beside the Inter wordmark "Outbound" in bold with tight tracking.

- **In code** it is `web3/src/ui/Logo.tsx::LogoMark`. The indigo is `--primary` and the teal is `--teal`, so it follows both themes.
- **Detail by size:** from 56px the loop carries a faint inner swirl; from 40px it curls round to meet the arrow; below 40px it is the plain open loop with a heavier stroke, which stays clear at 16px.
- **Favicon:** `web3/public/favicon.svg` is the small version, with fixed colours that switch for a dark browser. `favicon-32.png` and `apple-touch-icon.png` (on white, for a phone's home screen) are fallbacks for browsers that cannot use the SVG.
- Use it bare, not in a coloured square.

## Collapsible cards

A long page keeps its detail behind collapsible cards (`Card collapsible`, `Section`).

- **Title row:** one button with a chevron (down when open, right when closed) and `aria-expanded`.
- **Subtitle:** stays visible when the card is closed and gives a one-line summary (a count, a cost, the latest event).
- **Open or closed:** cards the reader acts in stay open; reference cards (tables, history, research, danger actions) start closed.
- **Opening itself:** a card opens on its own when the page expects the reader to act there (`forceOpen`), and the reader can still close it.
- **Page toolbar:** Expand all and Collapse all.

## Hot and cold

A fit score above 75 is shown with the flame icon and the attention colours (`FitBadge`); any other score is muted. Never use an emoji for it.

## Changing the system

1. Mock the change in the Stitch project first, and update its design system from this page (`mcp__stitch__update_design_system`, or upload this file).
2. Change the token in `web3/src/styles.css` for both themes, and keep light and dark text at AA contrast or better on `surface`.
3. Update this page in the same PR, and run `npm run check:tokens`, `npm run build` and the browser tests (`e2e/brand.spec.ts`, `layout.spec.ts`, `mobile.spec.ts` and `overlays.spec.ts` cover the look).
