---
name: Outbound — Airborne Engine
version: 1.0
colors:
  background: '#13110E'
  background-tint: '#171511'
  surface: '#1C1A17'
  surface-2: '#22201D'
  surface-3: '#2A2825'
  line: 'rgba(255,250,240,0.07)'
  line-strong: 'rgba(255,250,240,0.13)'
  ink: '#EDEBE7'
  ink-2: '#D0CDCA'
  muted: '#A8A6A1'
  faint: '#96938F'
  primary: '#AB74C4'
  primary-hover: '#B988D0'
  on-primary: '#13110E'
  primary-soft: 'rgba(171,116,196,0.10)'
  good: '#34D399'
  attention: '#FBBF24'
  error: '#FB7185'
  working: '#7DD3FC'
  stopped: '#A8A6A1'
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
  sidebar: 248px (64px icon rail)
  content-max: 1360px
  touch-target: 44px
  reading-max: 75ch
  email-max: 68ch
---

# Outbound design system

The design system of the web app in `web4/`. Its working name is "Airborne Engine", and its Stitch project is `538951827606035367` ("Outbound — Bright Redesign"), with two design systems built from this page: "Outbound Warm Dark" (`assets/2da1bc06547343099115a68e6015a293`, the default look) and "Airborne Engine" (`assets/7e894524ff6145c38495eb09a009b16a`, light). Every colour is written in one file, `theme/theme.toml` (see [How to change the theme](#how-to-change-the-theme)); the other tokens (type, radius, motion) live in `web4/src/styles.css`. This page explains what each token is for, and those files are the source of the values.

`npm --prefix web4 run check:tokens` (also run in CI) fails on a raw colour (hex, `rgb()`, `hsl()`), a Tailwind palette colour (`bg-blue-500`), Tailwind's own type sizes (`text-sm`) or a hand-written font size (`text-[13px]`) anywhere in `web4/src`. A deliberate exception goes in that script's `ALLOWED` list, with the reason. It also checks the palette itself against the rules in [Choosing colours](#choosing-colours). `uv run python -m scripts.theme --check` (CI's Python lint job) fails on a colour written anywhere else: `outbound/`, `scripts/`, any CSS, SVG or HTML.

The old web app (`web2/`) used an earlier system: Inter, blue `#2F4BFF`, light only. It is frozen and is not described here.

## Brand and style

Outbound is a work tool for someone who reviews AI-written emails and unblocks leads for long stretches. It should feel friendly and calm, as Notion or Attio do, never like a marketing-automation suite. The screens are dense with useful facts, not decoration.

- **The theme follows the computer** (`web4/src/lib/theme.ts`, decision 67). A warm paper light theme and a warm graphite dark theme carry the same roles. A person can pick light, dark or the system setting in the account menu, and the choice is kept per browser.
- **Effects are tasteful and optional:** a faint glow of the accent behind hero areas, glass on the header, a spring "rise" as cards arrive, count-ups on numbers, and confetti at milestones only. All motion stops with `prefers-reduced-motion`.
- **Never show invented claims** (certifications, "hours saved", "no credit card") or navigation items the product lacks, even when a Stitch mockup has them.

## Colour

Each colour is a CSS variable on `:root`, redefined for dark, written into `web4/src/theme.generated.css` from `theme/theme.toml`. Tailwind reads the variables through `@theme` (in `styles.css`) (`bg-surface`, `text-muted`, `border-line`), so one class works in both themes.

The light theme is warm paper taken from the public site (paper `#f7f4ee`, paper-2 `#efeae0`, ink `#1b1915`, ink-soft `#5c564c`, line `#ddd5c6`). No light surface is pure white; cards are a lighter warm tone than the page. The dark theme is warm graphite: the paper's hue (about 80°) at OKLCH chroma 0.007, one step lighter per layer. The one accent is aubergine.

| Role | Token | Light | Dark | Use |
|---|---|---|---|---|
| Canvas | `bg` | `#f7f4ee` (paper) | `#13110e` | page background |
| Canvas tint | `bg-tint` | `#f1ede4` | `#171511` | hero and public pages |
| Surface | `surface` | `#fbf9f4` (never white) | `#1c1a17` | cards, sidebar, dialogs |
| Raised 2 / 3 | `surface-2`, `surface-3` | `#efeae0` (paper-2), `#e7e0d2` | `#22201d`, `#2a2825` | hover, wells, tracks, neutral chips |
| Hairline | `line`, `line-strong` | `#ddd5c6`, `#c8bea9` | warm white (`rgb(255 250 240)`) at 7% / 13% | borders; strong on inputs and hover |
| Text | `ink`, `ink-2` | `#1b1915`, `#3a362f` | `#edebe7`, `#d0cdca` | headings and body; secondary body |
| Quiet text | `muted`, `faint` | `#5c564c` (ink-soft), `#686256` | `#a8a6a1`, `#96938f` | subtitles; placeholders and hints (both AA on `surface`) |
| Accent | `primary` | `#4e1e61` (aubergine) | `#ab74c4` | primary action, focus, links, the selected thing |
| | `primary-hover`, `primary-ink` | `#421653`, `#fbf9f4` | `#b988d0`, `#13110e` | hover; text on a primary fill (dark text in dark mode) |
| | `primary-soft`, `primary-line` | aubergine at 8% / 30% | at 10% / 40% | soft buttons, selected rows, focus ring |
| | `primary-on-soft` | `primary` | `ink` | text on `primary-soft`: the selected nav item, a picked filter, a primary chip |
| Logo only | `teal` | `#0d9488` | `#2dd4bf` | the logo's arrow; no utility, never a page accent. One exception (owner, 2026-12-11): small marks (an icon, a dot) may carry the Job Search mode colour; text, buttons and fills never do (see [Logo](#logo)) |
| Staff | `staff`, `staff-deep` | `#5b21b6`, `#3b0764` | same | admin console banner only, white text |
| On a fill | `on-fill` | `#ffffff` | same | text and marks on a saturated fill: the staff banner, a status dot with an icon, the bell's count, a switch's thumb |
| Overlay | `scrim`, `glass` | ink at 32%; paper at 90% | near-black at 60%; surface at 82% | behind dialogs; the blurred header |
| | `spotlight` | near-black at 55% | same | the guided tour dims the page around a step |
| | `shadow-inset` | black at 3% | same | a text box sunk into its card (Review) |
| Glow | `aurora-a/b/c` | aubergine at 8% / 5%, ink at 4% | aubergine at 14% / 8%, ink at 4% | the hero glow (`.aurora`) |

**Status families.** Each has a text colour, a `-dot` and a `-soft` fill. A status always shows a word, never colour alone.

| Family | Light text | Dark | Meaning |
|---|---|---|---|
| `working` | `#0369a1` | `#7dd3fc` | the engine is busy |
| `attention` | `#a16207` (dot `#f59e0b`) | `#fbbf24` | waits on a person; the most visible family; also "hot" |
| `good` | `#047857` | `#34d399` | done, safe, verified |
| `stopped` | `#57534e` (dot `#a8a29e`) | `#a8a6a1` (dot `#78756f`) | ended by a choice or a rule; a warm grey |
| `error` | `#be123c` | `#fb7185` | broken; used sparingly |

`neutral` (`surface-3` with `ink-2`) and `primary` (`primary-soft` with `primary-on-soft`) complete the chip tones.

**Selected things** never rely on the tint alone (it is about 1.2:1 against the surface): the selected nav item adds a 3px accent bar, a picked filter an accent border, a selected tab an accent underline.

## Choosing colours

The rules behind the palette (decision 67), from a colour review on 2026-12-04. "ΔE" is the OKLab distance × 100; about 2 is just noticeable. `npm run check:tokens` checks the starred ones on every change.

**Hard fails.** A palette that breaks one of these does not ship.

- ★ **The accent is never confusable with a status colour:** ΔE at least 14 from good, attention, error, working and stopped with normal vision, 10 under a 3400 K Night Shift tint, and 6 under deuteranopia, protanopia and the tint plus deuteranopia. ([Atlassian](https://atlassian.design/foundations/color), [Apple HIG](https://developer.apple.com/design/human-interface-guidelines/color))
- **The same hue in both modes;** only the tone changes, as Material sets primary at tone 40 in light and 80 in dark. ([Material Color Utilities](https://github.com/material-foundation/material-color-utilities/blob/main/typescript/dynamiccolor/color_spec_2021.ts), [Apple HIG](https://developer.apple.com/design/human-interface-guidelines/color))
- ★ **AA contrast, never rounded:** 4.5:1 for text on the primary fill and its hover, the accent as text on `bg`, `surface` and `surface-2`, `ink`, `ink-2` and `muted` on `bg` and `surface`, and `primary-on-soft` on the tint. ([WCAG 1.4.3](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html))
- **The neutrals match:** they take the light theme's temperature at very low chroma (dark ground chroma at most 0.01), never a hue that competes with a status. ([Radix](https://www.radix-ui.com/colors/docs/palette-composition/composing-a-palette))
- ★ **Both dark blocks hold the same values** (`@media (prefers-color-scheme: dark)` and `:root[data-theme="dark"]`).

**Rules, one line each.**

1. Under red-green colour blindness only lightness and the blue-yellow axis survive, so an accent must differ from the statuses in lightness, not only hue. ([WebAIM](https://webaim.org/articles/visual/colorblind))
2. Test under a warm tint: Night Shift turns sky towards teal and indigo towards violet, and dims blues most. ([Apple, Night Shift](https://support.apple.com/en-us/102191))
3. 3:1 for every non-text cue (focus ring, selection bar, switch track); a selection tint is never the only cue. ([WCAG 1.4.11](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html))
4. Keep headroom in dark mode: long text in ink, not the accent; WCAG 2 overstates dark contrast. ([APCA](https://git.apcacontrast.com/documentation/APCA_in_a_Nutshell))
5. One accent role; selection and focus may share it, but status colours never double as it. ([Refactoring UI](https://www.refactoringui.com/previews/building-your-color-palette), [Primer](https://primer.style/foundations/color/overview))
6. Dark elevation goes one step lighter per layer, never darker. ([Carbon](https://carbondesignsystem.com/elements/color/overview/))
7. Accent fills are for primary actions; chrome stays neutral. ([Linear](https://linear.app/now/how-we-redesigned-the-linear-ui), [Android](https://developer.android.com/design/ui/mobile/guides/styles/color))
8. Status hues are reserved: never decoration, never the brand. ([Carbon](https://carbondesignsystem.com/elements/color/overview/))
9. A bright fill takes dark text: in dark mode, text on the accent is `#13110e`, not white (white would be 3.5:1). ([Radix scale](https://www.radix-ui.com/colors/docs/palette-composition/understanding-the-scale))
10. Prefer hue spacing proven under colour blindness (Okabe-Ito keeps reddish purple apart from vermillion by lightness). ([ggokabeito](https://cran.r-project.org/web/packages/ggokabeito/readme/README.html))

**Why aubergine.** The five statuses sit at green, amber, red, sky and grey, all at one band of lightness (OKLCH L 0.72–0.84 in dark). Every other hue collides with one of them: indigo and violet with *working* at night, teal with *good*, clay and rose with *error*, saffron with *attention*. The only colourful corridor that clears every test is purple at about 300–320°, below that band, with *working* lifted above it (`#7dd3fc`). Aubergine is red-based, so Night Shift cannot wash it out as it does blue, and in light mode it sits on the paper like ink with a hint of colour. Its weakest margins are against *stopped* (12 under the tint in light, 11 in dark).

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
- **Space:** a 4px grid. Cards pad 16px on a phone and 20px from `sm`. The sidebar is 248px, or a 64px icon rail the person chooses (`[` key, the button at its top; rail items show a tooltip with their name), fixed from `lg`; its width change is one 200ms grid transition (none under reduced motion). Below `lg` there is a bottom bar and a More sheet. Content is centred up to 1360px.
- **Touch:** on a coarse pointer every control is at least 44 × 44px (`styles.css`). A deliberate exception carries `data-bare`.

## Patterns

- **Phone list:** below 640px a list page shows one search row with **Filters** (count badge) and **Sort**, each opening a bottom sheet; one scrollable tab row with empty tabs hidden; active filters as removable chips; the empty and no-result states right under the controls (`ui/phone.tsx`).
- **Tooltips:** only where a label is cryptic; one sentence of 12 words at most (`lib/hints.ts`); on hover, focus and a touch hold; Escape closes; the control keeps its own name.
- **Pulse:** a calm dot for a state worth a glance (the engine idle, a mailbox to connect); slow, never a modal or a red banner, off under `prefers-reduced-motion`.
- **Rhythm:** spacing steps of 8, 12, 16 and 24px; pills and chips 32px tall; touch targets 44px; one 16px side gutter on a phone.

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

They live in `web4/src/ui/` (`core`, `badges`, `form`, `nav`, `overlay`, `DecisionCard`, `Stepper`, `Meter`, `Notice`, `Criteria`). Use these before writing new markup. The rules that hold for any of them:

- **Status** is an icon and a word. **One primary button** per view.
- **Empty states** always say what to do next. **Overlays** trap focus and close on Escape.
- **The legal footer in an email** is a shaded block with a lock icon, and it cannot be edited.

## Logo

The mark is **The Infinite Vector** (Stitch project `538951827606035367`, board "'O' Monogram Exploration Board", variation 3D). It is a loop in the accent colour that closes into the letter O, with a teal arrow leaving it to the top right, set beside the Inter wordmark "Outbound" in bold with tight tracking.

- **In code** it is `web4/src/pages/public/shared.tsx::LogoMark`. The loop is `--primary` (so it is aubergine now) and the arrow is `--teal`, a token kept for the logo alone. Whether the arrow moves to the aubergine palette is the owner's call.
- **Detail by size:** from 56px the loop carries a faint inner swirl; from 40px it curls round to meet the arrow; below 40px it is the plain open loop with a heavier stroke, which stays clear at 16px.
- **Favicon:** `web4/public/favicon.svg` is the small version, written by `scripts/theme.py` from `theme/theme.toml` `[favicon]` (loop `primary`, arrow `teal`), switching for a dark browser. The owner chose to keep the teal arrow. `favicon-32.png` and `apple-touch-icon.png` (on the `surface` tile, for a phone's home screen) are fallbacks for browsers that cannot use the SVG; the same command renders them with web4's Playwright and the machine's Chrome and stamps each with what it was made from, so `--check` knows a stale one.
- Use it bare, not in a coloured square.
- **In the app:** `web4/src/app/Shell.tsx::HomeMark` shows it (28px, no wordmark) at the top left of the signed-in app, left of the workspace switcher on desktop and on the phone top bar; it links to Today.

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
2. Change a colour in `theme/theme.toml` (light, and dark when it differs) and run `uv run python -m scripts.theme`, keeping to [Choosing colours](#choosing-colours). Other tokens (type, radius, motion) are in `web4/src/styles.css`.
3. Update this page in the same PR, and run `npm run check:tokens`, `npm run build` and the browser pass (`web4/scripts/browser-pass.mjs`; look at its screenshots).

## How to change the theme

Every colour in the product is written once, in `theme/theme.toml`: the web app's light and dark palettes (`[light]`, and `[dark]` for what differs), and the roles of the public proof page (`[proof]`), Outbound's own emails (`[email]`, light only), the chat-app card's fallbacks and its own accent, which no chat app overrides (`[mcp_app]`, decision 118) and the favicon (`[favicon]`). A role names a palette token (`"{primary}"`) rather than a new value wherever it can, so one change reaches every place that uses it. No other file may write a colour; a component uses a token (`bg-surface`, `var(--primary)`).

1. **Edit** a value in `theme/theme.toml`. For a new token, add it to `[light]` (and `[dark]` if it differs), and map it in `web4/src/styles.css` `@theme` if a Tailwind utility should use it.
2. **Generate:** `uv run python -m scripts.theme`. It rewrites `web4/src/theme.generated.css`, `outbound/domain/theme_tokens.py` (read by `outbound/api/proof_html.py` and `outbound/services/email_layout.py`), the marked block in `outbound/api/mcp/app.html`, `web4/public/favicon.svg` and its two PNGs (which need `npm ci` in `web4/` once, and Chrome). It refuses a theme whose proof page or email text is under 4.5:1, or whose email colours are not plain `#rrggbb`.
3. **Check:** `npm --prefix web4 run check:tokens` (contrast and the accent-against-status rules in [Choosing colours](#choosing-colours)) and look at the app in both themes.
4. **Push.** CI runs `uv run python -m scripts.theme --check` (every output current, no colour written anywhere else) and `npm run check:tokens`, so a stale output or a palette that breaks the rules cannot merge.
