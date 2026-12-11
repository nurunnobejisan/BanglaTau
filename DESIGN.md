# BanglaTau Observatory — Design System

Source of truth for the Next.js dashboard in `dashboard/`. Tokens below are
extracted from `dashboard/src/app/globals.css` and
`dashboard/src/app/layout.tsx`; keep this file in sync when they change.
For brand-system references see Awesome DESIGN.md
(https://github.com/voltagent/awesome-design-md) — this document records
*our* tokens, which take precedence over any copied brand file.

Read this file before creating or modifying any UI component.

## Color

| Token | Value | Use |
|---|---|---|
| `--bg-muslin` | `#faf8f4` | Page background (warm off-white) |
| `--bg-card` | `rgba(255,255,255,0.9)` | Glass card surface |
| `--border-cotton` | `rgba(15,30,26,0.11)` | Hairline borders |
| `--bengal-green` | `#006a4e` | Primary brand green |
| `--bengal-emerald` | `#059669` | Secondary green / success |
| `--shapla-crimson` | `#d92b3a` | Accent / alert |
| `--terracotta-gold` | `#c26d2d` | Warm accent |
| `--ink-primary` | `#0f1e1a` | Primary text |
| `--ink-muted` | `#4b5d57` | Secondary text |

## Typography

Loaded in `layout.tsx` (Google Fonts, `display: swap`):

| Role | Font | Token |
|---|---|---|
| Display/headings | Space Grotesk | `--font-display` |
| Sans/body | Inter, then Hind Siliguri | `--font-sans` |
| Bangla text | Hind Siliguri | `--font-bn` |
| Mono/data | JetBrains Mono | `--font-mono` |

Bangla copy must use Hind Siliguri (never Latin-only fonts for Bengali
glyphs). Body uses `font-feature-settings: "cv02","cv03","cv04","cv11"`.

## Surfaces, radius, shadow

- Page: muslin background with three soft radial Bengal-tinted glows.
- `.glass-card`: translucent white, 14px backdrop blur, 1px cotton border,
  soft green-tinted shadow (`0 10px 30px -12px rgba(0,106,78,0.08)`).
- `.nakshi-card`: near-opaque white, double inset ring
  (`inset 0 0 0 3px #faf8f4` + terracotta hairline), for featured panels.
- `.jamdani-bg`: 28px dotted weave pattern (green/crimson dots) for hero bands.
- Radius: pills `rounded-full` for chips/badges; `rounded-2xl`/`rounded-xl`
  for cards; `rounded-lg`/`rounded-md` for controls.
- Shadows: `shadow-sm` default; colored glows only for status (emerald/
  rose) sparingly.

## Motion & brand effects

- `.shimmer-text` (Bengal-palette animated gradient) is reserved for the
  wordmark/brand moments only — never body headings.
- `border-beam-spin`, `marquee-left/right`, `shimmer-sweep` keyframes live
  in `globals.css`; respect `prefers-reduced-motion` for animated sections.

## Iconography & components

- Icons: Lucide (`lucide-react`) SVG components only. No emoji icon tiles
  above headings.
- Motion: `framer-motion` via `dashboard/src/components/motion/`.
- Interactive targets: minimum 24×24px (44×44px touch), visible focus,
  never disable zoom. Async actions show explicit loading states.
- QA: verify rendered pages in a real browser (Playwright MCP) at desktop
  and mobile widths before calling UI work done — check for overflow,
  overlapping close/CTA buttons, and clipped Bangla text.

## Skills

Installed design skills (see `skills-lock.json`; restore with
`npx skills experimental_install`):

- `impeccable` — design audit/polish (`pbakaus/impeccable`)
- `design-taste-frontend` — anti-slop frontend (`Leonxlnx/taste-skill`)
- `web-design-guidelines` — UX/accessibility review (`vercel-labs/agent-skills`)
