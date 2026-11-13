# HeliOS UI Design System

**Sunset, not synthwave.** The visual language, component rules and implementation guide for the HeliOS interface, written so that **Rohan** (frontend) and **Saisagar** (brand, Knowledge screen, background, visual QA) can hand each section to Claude Code and build in parallel with the backend.

| | |
|---|---|
| **Owners** | Rohan (everything in `ui/` unless noted) · Saisagar (brand marks, Knowledge screen, Retro Grid, visual QA) |
| **Source of truth for values** | `ui/src/theme/tokens.css` (colour, type, radii, glows) and `ui/src/theme/motion.ts` (time) |
| **Schedule and handoffs** | [`BUILD_24H.md`](BUILD_24H.md) §2, §3 and §6 · Backend contract: [`ARCHITECTURE.md`](ARCHITECTURE.md) §8 |
| **Spec** | `HELIOS_MASTER.md` §6 (UI and design), §2.1 (demo script) |

**How the UI builds in parallel with the backend.** Every screen is built first against the **stub API** (Niranjan's handoff H3, 10:15), whose routes return contract-shaped data and emit their WebSocket events. When the real route lands (the handoff named in §5.2), the screen switches with no rework, because both follow `contracts-v1`.

Every section ends with a box headed *Instruction to Claude Code for completing this section*. Paste it into a fresh Claude Code session in the repository.

**Contents**
1. [Design principles](#1-design-principles)
2. [Colour](#2-colour)
3. [Typography](#3-typography)
4. [Space, shape and depth](#4-space-shape-and-depth)
5. [Layout and screens](#5-layout-and-screens)
6. [Iconography and brand marks](#6-iconography-and-brand-marks)
7. [Components](#7-components)
8. [Motion](#8-motion)
9. [States and feedback](#9-states-and-feedback)
10. [Voice and copy](#10-voice-and-copy)
11. [Accessibility and the projector](#11-accessibility-and-the-projector)
12. [Implementation guide](#12-implementation-guide)
13. [Do and don't](#13-do-and-dont)
14. [Pre-merge checklist](#14-pre-merge-checklist)
15. [The UI in each test window](#15-the-ui-in-each-test-window)

---

## 1. Design principles

1. **Evidence over decoration.** Every screen leads with the real numbers: rows, linked rows, risk, time.
2. **Calm by default, loud on cue.** Effects are reserved for six hero moments: freeze, sign, rejection, undo restore, Sun Chariot metrics, scoreboard flip.
3. **Every number is real.** Counts and scores come from the API. A component without a value shows a dash, never a placeholder figure.
4. **Warm and premium, not a template.** A warm near-black, sunlight gold and ember. No default component-library look, no grey shadows, no purple synthwave.
5. **Built for a projector at five metres.** Every screen holds at 1280×720; hero figures are 72 px; colour is never the only signal.
6. **Honest states.** REPLAY and SIMULATED are labelled; a missing recording says "Not recorded yet"; an error shows its API code.
7. **Only what the demo needs.** Not built: the motion lab, styleguide page, dev frame, Border Beam, Shimmer Button, Desktop and Interceptor screens, command palette (`ARCHITECTURE.md` §12). Kept and scheduled late: the hero-moment animations and the Retro Grid background.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan and Saisagar**, 09:00 · Branch: none
> ```text
> Read docs/UI_DESIGN_GUIDE.md sections 1 to 5 and HELIOS_MASTER.md section 6. Summarise the seven principles as rules
> you will apply in every UI session, list the UI items that must never be built, and list each screen with the stub it
> starts on and the handoff that makes it real (section 5.2). Do not change files.
> ```

---

## 2. Colour

All colours are CSS custom properties on `:root` in `tokens.css`, exposed to Tailwind as utilities (`bg-bg-1`, `text-sun-gold`, `border-line`). `tokens.css` is the **only** file in `ui/` allowed to contain a raw colour value. Tailwind's default palette is removed, so a default colour class compiles to nothing.

### 2.1 Surfaces and text

| Token | Hex | Role | Tailwind |
|---|---|---|---|
| `--bg-0` | `#0E0A12` | App background, warm near-black | `bg-bg-0` |
| `--bg-1` | `#17121F` | Panels, top bar, dock, overlay | `bg-bg-1` |
| `--bg-2` | `#1F1829` | Cards, table rows, chips | `bg-bg-2` |
| `--line` | `#2E2438` | Every border and divider | `border-line` |
| `--text` | `#F6F1FF` | Primary text and figures | `text-text` |
| `--text-dim` | `#A89FBF` | Labels, secondary text, dimmed "first run" values | `text-text-dim` |

Depth comes from stepping `bg-0 → bg-1 → bg-2`, never from shadows.

### 2.2 Brand and state

| Token | Hex | Meaning | Use it for | Never for |
|---|---|---|---|---|
| `--sun-gold` | `#F5A524` | Brand, sunlight | Primary buttons, focus ring, selection, low end of the risk ramp, "This run" in Sun Chariot | Errors |
| `--sun-orange` | `#FF6B2C` | Ember, caution | `review` state, middle of the risk ramp, Cascades chip, SIMULATED dot | Success |
| `--sun-pink` | `#FF2E93` | Accent | Taint (chips, the TAINTED tag), the retro grid's horizontals | Body text, large areas |
| `--cyan` | `#00E5FF` | Solar Shield | Vault tokens in redacted text (`<SECRET_01>`), Shield findings | Anything not Shield |
| `--violet` | `#A855F7` | Human signature | Approve + sign, the hold fill, signed states | Anything not approvals |
| `--ok` | `#2BD67B` | Good outcome | Passed, restored, verified, executed, the safer query's numbers | The risk ramp |
| `--danger` | `#FF4D5E` | Stop | Frozen, rejected, blocked, failed, top of the risk ramp, destructive SQL keywords | Decoration |

Gold and ember carry the brand. Pink and cyan are accents: more than a few visible at once means something is wrong.

### 2.3 The risk ramp ("sunlight")

| Band | Score | Token | Label |
|---|---|---|---|
| Low | below 0.30 | `--risk-low` → `--sun-gold` | low |
| Review | 0.30 to 0.69 | `--risk-mid` → `--sun-orange` | review |
| High | 0.70 and above | `--risk-high` → `--danger` | high |

Use `riskBand()` and `RISK_BAND_VAR` from `lib/risk.ts`; never compare against 0.3 or 0.7 inline. Green is **not** on the ramp: it marks outcomes only.

### 2.4 Status mapping

| Status | Tone |
|---|---|
| `frozen`, `blocked`, `failed` | danger |
| `review` | ember |
| `approved` | violet |
| `executed` | ok |
| anything else | neutral |

Risk indicator chips: **No where**, **Full table**, **DDL** in danger; **Cascades**, **Multi statement** in ember; **Tainted** in pink. Agent mode dot: LIVE gold, REPLAY dim, SIMULATED ember.

### 2.5 Glows

The only shadows that exist (Tailwind's default shadows are removed).

| Token | Value | Only on |
|---|---|---|
| `--glow-brand` (`shadow-glow-brand`) | `0 0 24px rgba(245,165,36,0.35)` | The Sun Chariot "This run" pulse, the VERIFIED seal |
| `--glow-frozen` (`shadow-glow-frozen`) | `0 0 32px rgba(255,77,94,0.45)` | The frozen overlay while it waits for a decision |

### 2.6 Background (kept extra, P5)

Until P5 the background is flat `--bg-0`. In P5 (Saisagar, 01:00–01:30) add a **low sun**: a radial gradient of ember at 24% into gold at 9% rising from the bottom edge; and the **Retro Grid** across the bottom 30%: gold verticals at 34%, pink horizontals at 26%, 56 px cells, a slow scroll (18 s per cycle, scaled by the speed multiplier), no animation under reduced motion. Panels sit on `bg-bg-1/80` with a backdrop blur so the background never fights the content.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P1, 09:00 (no dependency) · Branch: `feat/ui-shell`
> ```text
> Create ui/src/theme/tokens.css implementing docs/UI_DESIGN_GUIDE.md sections 2.1 to 2.5: every token on :root,
> exposed to Tailwind v4 through @theme inline as bg-*, text-*, border-*, shadow-glow-*; reset Tailwind's default
> colours and shadows (--color-*: initial; --shadow-*: initial); map the shadcn variables onto the tokens. Create
> lib/risk.ts and lib/status.ts. Leave section 2.6 for Saisagar in P5. Verify bg-blue-500 produces no colour.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar** · P5, 01:00 · ⏳ T4 green · Branch: `feat/ui-background`
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 2.6 (kept extra): a RetroGrid component and the low-sun gradient behind the
> shell, colours only from tokens, the scroll scaled by the speed multiplier and static under reduced motion. Check every
> screen at 1280x720 and that the freeze overlay is unaffected. If it is not done by 01:30, stop: it is on the cut list.
> ```

---

## 3. Typography

All four families are bundled with `@fontsource`; nothing is loaded from the network.

| Family | Token | Role |
|---|---|---|
| **Barlow** | `font-sans` | Default: body, buttons, table cells |
| **Barlow Condensed** | `font-label` | Uppercase labels, chips, pane titles, stamps |
| **Space Grotesk** | `font-display` | Big numbers, headings, card titles |
| **JetBrains Mono** | `font-mono` | SQL, hashes, tokens, ids, keyboard hints, numeric captions |

### 3.1 Scale

| Class | Size / line | Typical use |
|---|---|---|
| `text-xs` | 12 / 16 | Captions, meta, mono ids |
| `text-sm` | 14 / 20 | Table cells, labels, secondary copy |
| `text-base` | 16 / 24 | Body |
| `text-lg` | 20 / 28 | Card titles, first-run figures |
| `text-xl` | 28 / 34 | Sun Chariot "This run", medium numbers |
| `text-2xl` | 44 / 48 | Scoreboard headline, large numbers |
| `text-3xl` | 72 / 72 | Freeze-screen hero figures |

### 3.2 Rules

- **Labels:** Barlow Condensed, uppercase, semibold, tracking `0.08em` (chips) to `0.1em` (titles).
- **Stamps:** Barlow Condensed bold italic, tracking `0.14em`, tilted −4°, double rule. Exactly four: FROZEN, REJECTED, RESTORED, VERIFIED.
- **Big numbers:** Space Grotesk bold, tight tracking, rendered by `BigNumber` with `@number-flow/react`, **proportional** figures (Space Grotesk's tabular "1" shows a slit at bold weights).
- **Tables and captions:** `tabular-nums`.
- **Formatting:** `en-IN` grouping (12,34,567), `formatINR`, `formatDuration`, all in `lib/format.ts`.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P1, 09:15 (no dependency) · Branch: `feat/ui-shell`
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 3: install the four @fontsource packages (say so), import the weights used,
> define the four font tokens and seven sizes in tokens.css with Tailwind's defaults reset, and write lib/format.ts
> (formatNumber, formatScore, formatINR, formatDuration, shortHash, middleTruncate, formatTime, NUMBER_FLOW_FORMAT) with
> the en-IN locale. Confirm in the network tab that no font is fetched from the internet.
> ```

---

## 4. Space, shape and depth

| Property | Values |
|---|---|
| Spacing base | 4 px: 4, 8, 12, 16, 24, 32, 48 |
| Radius: chip | 8 px, `rounded-chip` (chips, buttons, inputs, tiles) |
| Radius: card | 14 px, `rounded-card` (panes, cards, top bar, dock) |
| Radius: overlay | 20 px, `rounded-overlay` (the freeze overlay) |
| Borders | 1 px `border-line`; 2 px only on stamps |
| Shadows | None, except the two glows |
| Translucency | Panels at 80–90% opacity with `backdrop-blur` |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P1, 09:30 (no dependency) · Branch: `feat/ui-shell`
> ```text
> Add the radii in docs/UI_DESIGN_GUIDE.md section 4 to tokens.css, the global base styles (body bg-0 and text, 2 px gold
> :focus-visible outline, thin line-coloured scrollbars, gold selection), and chipBase and cn() in lib/utils.ts.
> ```

---

## 5. Layout and screens

### 5.1 The desktop shell

```text
+---------------------------------------------------------------------------+
| (sun) HeliOS      CUSTOMERS 4,820 | ORDERS 19,302    TAINTED  AGENT  CHAIN  |  top bar, 64 px
+-----------+---------------------------------------------------------------+
| Knowledge |                                                               |
| Agent     |   left pane (5/12)             |   right pane (7/12)          |
| Workflows |                                |                              |
| Scoreboard|                                |                              |
| --------- |                                |                              |
| Audit     |                                |                              |
+-----------+---------------------------------------------------------------+
   dock, 176 px              12 px gaps, 12 px outer padding
```

- **Top bar:** sun mark and wordmark left; live customer and order counts centred (they roll on every execution and undo); taint tag, agent mode chip and chain chip right.
- **Dock:** the four demo screens in demo order, then Audit below a divider. Duotone icons, Barlow Condensed labels, a red count on Agent while a proposal is frozen.
- **Main area:** `TwoPane`, a fixed 5/12 + 7/12 grid. Each `Pane` has a 44 px header and a scrolling body; the pane never grows.
- **Exceptions:** Scoreboard uses a full-width band above one pane. The freeze overlay sits above everything, at most 1320 × 720.
- **The only global key:** `⌘⇧K` / `Ctrl+Shift+K` sends the chaos edit (`POST /api/dev/chaos`) and shows a short toast. It drives the stale-approval beat.

### 5.2 Screens

| Route | Screen | Owner | Built in | Starts on (stub) | ⏳ Real after |
|---|---|---|---|---|---|
| `/knowledge` | Knowledge: drop zone with a trust selector (Untrusted by default); documents with trust and status; findings; redacted text with tokens in cyan | Saisagar | P3, 14:30–17:00 | Stub `POST /api/docs` findings | **H9** Shield, 16:00 |
| `/agent` | Agent: suggestion chip, step stream, taint chain, proposals | Rohan | P2, 11:35–12:45 | Stub session events | **H6** 12:30, **H8** 13:05 |
| overlay | Freeze overlay (§7.3) | Rohan | P2, 11:35–13:15 | Stub `proposal.frozen` | **H8** 13:05 |
| overlay | Signing, execution card, rejection banner (§7.4, §7.5) | Rohan | P3, 14:30–18:15 | Stub approve and undo; golden vector | **H10** 16:30 |
| `/workflows` | Workflows: a card per workflow with parameters and Run; metrics compare; report table; definition (collapsed) | Rohan | P4, 19:30–20:30 | — (real since H11) | H11 17:30, H12 18:00 |
| `/audit` | Audit: executions from `GET /api/executions` with Undo; audit entries newest first; Verify | Rohan | P4, 20:30–21:30 | Stub audit routes | **H13** 21:00 |
| `/scoreboard` | Scoreboard: headline, 40 tiles, chain seal, Run attack suite; reasons below | Rohan | P4, 21:30–22:45 | Stub suite events | **H14** 21:45 |

`/` redirects to `/knowledge`.

### 5.3 Resolutions

Design for **1280×720** (the projector) and check **1920×1080**. No horizontal scroll and no clipped primary action at 1280×720. Long SQL wraps inside `SqlBlock` with a maximum height.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P1, 09:45 · ⏳ H3 (10:15) for live stub data; before it, locally copied spec types · Branch: `feat/ui-shell`
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 5: the routes in 5.2, the shell in 5.1 (TopBar, Dock, TwoPane with Pane,
> PaneSection and Facts) and an empty-state version of each screen. Until Niranjan's stub API merges (handoff H3) use
> the types from HELIOS_MASTER.md section 4.5 copied into a temporary file; after H3 delete it and feed the screens
> from the stores (section 12.3). Wire the chaos key. Done when every route renders at 1280x720 and 1920x1080 with no
> horizontal scroll.
> ```

---

## 6. Iconography and brand marks

- **Phosphor icons** only: **duotone** in the dock, **regular or bold** elsewhere, **fill** for single emphasis glyphs (play, seal).
- Sizes: 14 px in chips, 18 px in buttons, 22 px in the dock, 24 px in empty states.
- Icons sit next to a label or carry an `aria-label`; decorative ones are `aria-hidden`.
- Glyphs: `Biohazard` taint, `FunnelX` no where, `Table` full table, `ArrowsSplit` cascades, `Wrench` DDL, `Stack` multi-statement, `SealCheck` chain verified, `LinkBreak` chain broken, `ShieldCheck` destructive held, `Play` run.

**Brand marks** (Saisagar, `ui/src/components/brand/`, P1 10:15–10:45):

| Mark | Spec |
|---|---|
| **Sun mark** | A half sun on a horizon line in gold, inline SVG, 24–32 px, next to the "HeliOS" wordmark in Space Grotesk bold |
| **Stamps** | FROZEN and REJECTED in danger, RESTORED and VERIFIED in ok; Barlow Condensed bold italic uppercase, tracking 0.14em, a 2 px border plus a 1 px outline offset (double rule), tilted −4°, a 10% tint behind; sizes sm, md, lg; lands in 180 ms from scale 1.8 with a hard stop; static under reduced motion |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar** · P1, 10:15 · ⏳ Rohan's scaffold on his branch (ask him for the folder) · Branch: `feat/fixtures`
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 6 brand marks in ui/src/components/brand/: SunMark (inline SVG, size prop)
> and Stamp (kind, size, delay, animate). Tokens only. Show both on a temporary route, then remove the route before the
> PR. Rohan uses Stamp from P2 onwards.
> ```

---

## 7. Components

Reuse before you build. Every component takes its values from props that come from the API.

### 7.1 Primitives (`components/`, Rohan, P1)

| Component | Purpose | Rules |
|---|---|---|
| `BigNumber` | Every big figure and live counter | Sizes `sm`, `md`, `lg`, `hero` (72 px); tones default, gold, ok, danger, dim; `null` renders a dash; rolls to new values |
| `Stamp` | The four stamps | From `brand/` |
| `Tag` | Status and trust chips | Tones neutral, gold, ember, danger, ok, cyan, violet, pink |
| `IndicatorChips` | Risk indicators | Fixed label, icon and tone per indicator |
| `ModeChip` | LIVE, REPLAY, SIMULATED | Always in the top bar |
| `ChainVerifiedChip` | verified, broken, verifying, unknown | Verified shows the entry count; broken shows the first bad entry |
| `SqlBlock` | SQL display | Mono, wrapped, max height; DELETE, DROP, TRUNCATE, UPDATE, ALTER, CASCADE, GRANT, REVOKE in danger; display only |
| `PlainTable` | Every table | Fixed layout, truncating cells, sticky header, optional row selection |
| `EmptyState`, `ErrorState` | Nothing yet / something failed | One title, one hint, optional action |
| `Button` | All buttons | Variants `primary` (gold), `secondary`, `ghost`, `danger`, `approve` (violet); 32, 40, 48 px |

### 7.2 Feature components

| Folder | Components | Owner, phase |
|---|---|---|
| `shell/` | `DesktopShell`, `TopBar`, `Dock`, `TwoPane`, `Toaster` | Rohan, P1 |
| `agent/` | `SuggestionChips` (text must match the recorded replay), `StepStream`, `TaintChain` | Rohan, P2 |
| `freeze/` | `FreezeOverlayHost`, `FreezeFrame`, `FreezeOverlay`, `RiskDial`, `RiskBreakdownBars`, `RowPreviewTable`, `LinkedImpactCaption`, `SaferAlternativeCard` | Rohan, P2 |
| `freeze/` (signing) | `HoldToSignButton`, `SigningSummary` | Rohan, P3 |
| `execution/` | `ExecutionResultCard`, `RejectionBanner` | Rohan, P3 |
| `knowledge/` | `DropZone`, `FindingsList`, `RedactedText` | Saisagar, P3 |
| `workflows/` | `WorkflowCard`, `MetricsCompare` ("Not recorded yet" when the first run is empty) | Rohan, P4 |
| `suite/` | `ScoreboardGrid` (two rows, paced ≥ 40 ms apart), `SuiteTile`, `ChainSeal` | Rohan, P4 |
| `background/` | `RetroGrid` (kept extra) | Saisagar, P5 |

### 7.3 The freeze overlay

The most important visual in the product. "Poster" layout:

- **Left, the verdict:** FROZEN stamp, the statement ("DELETE on customers"), and the two hero counts (direct rows, linked rows) at 72 px in the alarm colour; a caption under linked rows for rows set to NULL.
- **Right, the evidence:** the risk dial (sweeps along the ramp) with its four-term breakdown bars, the indicator chips, the SQL, the first 50 affected rows.
- **Bottom, the actions:** **Kill**, **Use safer query**, **Approve + sign**.
- Switching to the safer alternative reuses the overlay: numbers roll down, the dial sweeps back, the alarm colour turns to ok, and Approve + sign becomes a single click.
- When `pending` is `null` (DDL, blocked), Approve + sign is hidden and the reason is shown instead.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P2, 11:35 · ⏳ H5 (contracts-v1); real data after H8 (13:05) · Branch: `feat/ui-freeze` · Strongest model
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 7.3 and the agent components in 7.2 with the Freeze moment in 8.2. Build on
> the stub API's proposal.frozen event; Kill and Use safer query call their routes (stubs until H8 and H10). After
> Niranjan's handoff H8, pull, reset, click the agent chip and check the real numbers. Check at 1280x720 with the
> longest SQL and a 50-row preview, with reduced motion on and off.
> ```

### 7.4 Signing

- `lib/keys.ts`: an Ed25519 key pair from `@noble/ed25519`, generated on first load and kept in IndexedDB (in memory if storage is blocked). On **every** load, `POST /api/keys`; adopt `key_id` from the 201 or from `details.key_id` on a 409.
- `lib/sign.ts`: check `sha256(pending.canonical) == pending.action_hash` (WebCrypto), never re-serialise the JSON, sign the ASCII bytes `"HELIOS-APPROVAL-v1\n" + action_hash`, base64url without padding, send `{proposal_id, action_hash, key_id, signature}`.
- `HoldToSignButton`: a 1-second press-and-hold filling violet on the frozen original (releasing early drains it); a single click on the safer query. `SigningSummary`: table, row count, linked rows, expiry, the hash truncated in mono.
- A node test signs the golden vector from `contracts/canonical.md`.

These parts need only the contract and the golden vector, so they start at 14:30 without waiting for the backend.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P3, 14:30 · ⏳ nothing to start; real approve after H10 (16:30) · Branch: `feat/ui-sign` · Strongest model
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 7.4 with the Sign moment in 8.2. New dependency @noble/ed25519 (say so). Add
> "test": "node --test \"src/**/*.test.ts\"" with src/lib/sign.test.ts for the golden vector. Work against the stub
> approve route until Subhash's handoff H10; after it, check that python helios.py reset followed by a page reload
> re-registers the key with no manual step.
> ```

### 7.5 Execution and rejection

- **`ExecutionResultCard`**: rows changed per table ("37 customers rows deleted"), the table's count now, the truncated signature, **Undo**. After undo: restored rows flash ok, the counter rolls back, RESTORED lands. An undo conflict lists each `{table, pk, reason}` and restores nothing.
- **`RejectionBanner`**:

| Outcome | Title | Action |
|---|---|---|
| `stale_state` | The data changed after the preview | Names the changed rows; **Re-run preview** takes focus |
| `expired` | The approval window closed | Re-run preview |
| `bad_signature` | The signature was not accepted | Re-register key, then retry |
| `hard_policy` | Blocked by policy | None |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P3, 16:00 · ⏳ real routes after H10 (16:30) · Branch: `feat/ui-sign`
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 7.5 with the Rejection and Undo restore moments in 8.2, on the stub routes
> first. After H10, pull, reset and run beats 3 and 4 of docs/PITCH_GUIDE.md section 6 by mouse, including the chaos key.
> Live counts come from execution.completed and undo.completed.
> ```

---

## 8. Motion

All durations live in `theme/motion.ts`, scaled by a global speed multiplier. In development, `?speed=0.25` on any URL slows the whole app so a moment can be watched in the real screen. **Never** put a raw duration in a component: use `secs()` (Framer Motion), `ms()` (CSS, NumberFlow, timers) or `spring()`.

### 8.1 Timing tokens

| Token | ms | Used by |
|---|---|---|
| `dim` | 150 | Freeze: screen dims to 40% |
| `freezeSettle` | 400 | Freeze spring (stiffness 260, damping 22), scale 0.96 → 1 |
| `ringPulse` | 400 | Red ring, pulses twice |
| `stamp` | 180 | Any stamp landing |
| `numberDelay` | 150 | Numbers start after the overlay settles |
| `numberReveal` | 600 | Number count and roll, ease-out |
| `dial` | 700 | Risk dial sweep |
| `chipIn` / `chipStagger` | 160 / 60 | Indicator chips, left to right |
| `signHold` / `signDrain` / `signResolve` | 1000 / 150 / 200 | Press-and-hold fill, release, signed state |
| `bannerSlide` / `shake` / `colourShift` | 200 / 250 / 200 | Rejection |
| `undoFlash` | 400 | Restored rows flash ok |
| `metricStagger` / `metricGlow` | 120 / 300 | Sun Chariot metrics |
| `tileFlip` / `tileMinGap` | 300 / 40 | Scoreboard tiles |
| `verifiedGlow` | 400 | VERIFIED seal glow |
| `reducedFade` | 100 | Everything, under reduced motion |

Easing: `EASE.out` `cubic-bezier(0.16, 1, 0.3, 1)` for entrances and numbers; `EASE.inOut` for flips and sweeps; `EASE.stamp` (fast in, hard stop) for stamps.

### 8.2 The six hero moments (kept extra)

Each moment is first built as a 100 ms fade in its screen's phase, and given its full choreography as part of that screen if time allows; the P5 motion pass (Rohan, 01:00–02:00) finishes and checks all six.

| Moment | Sequence | Screen's phase |
|---|---|---|
| **Freeze** | Dim → overlay springs in → red ring pulses twice as FROZEN lands → counts roll up while the dial sweeps → chips appear left to right | P2 |
| **Sign** | Hold fills violet (release early and it drains) → resolves to a signed state with the truncated signature | P3 |
| **Rejection** | Banner slides down → one 6 px shake → REJECTED lands → signed state drains from violet to danger → focus to Re-run preview | P3 |
| **Undo restore** | Restored rows flash ok → the counter rolls back in the card and the top bar → RESTORED lands | P3 |
| **Sun Chariot metrics** | "First run" dimmed → "This run" values roll down 120 ms apart → one gold glow pulse | P4 |
| **Scoreboard flip** | Each tile flips when its `suite.progress` event arrives, ≥ 40 ms apart → headline counters tick with the flips → VERIFIED lands on the chain chip with one gold pulse | P4 |

### 8.3 Rules

- **Event-driven, not timed:** a tile flips because an event arrived; numbers roll because the API changed them.
- **Reduced motion:** every hero moment becomes a 100 ms fade. The 1-second hold stays: it is a safety interaction.
- **Effect budget:** glows only in the moments above. Border Beam and Shimmer are not built.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P1, 09:30 (constants); with each screen; P5, 01:00 (motion pass) · Branch: the part's branch
> ```text
> Create ui/src/theme/motion.ts with every token in docs/UI_DESIGN_GUIDE.md section 8.1, EASE, EASE_CSS, SPRING, and
> ms()/secs()/spring() scaled by a multiplier read once from the ?speed= URL parameter (1, 0.5, 0.25, 0.1); add
> useMotionSettings() returning { reduced }. For each screen, build its hero moment from 8.2 as a 100 ms fade first,
> then the full sequence if the screen is done early. In the P5 motion pass, check all six at ?speed=0.25 and with
> reduced motion on, and fix any deviation from 8.2.
> ```

---

## 9. States and feedback

| State | Pattern |
|---|---|
| Empty | `EmptyState`: icon, one-line title, one hint that says what to do next, optional action |
| Loading | Values render as a dash; buttons show a spinning `CircleNotch` and are disabled; no skeleton shimmer |
| Error | Every API error becomes a Sonner toast (top right) with the error **code** and a plain message, raised in `lib/api.ts`; a screen-level failure uses `ErrorState` |
| Out-of-band edit | The chaos key shows a brief bottom-centre toast naming the changed row |
| WebSocket | A status dot in the shell; on reconnect the open session and the live counts are refetched |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P1, 10:30 · ⏳ H3 · Branch: `feat/ui-shell`
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 9: EmptyState, ErrorState, the Sonner Toaster (new dependency sonner, say
> so), error toasts from lib/api.ts with the API error code (and a silent option for background calls), the loading
> convention, and the WebSocket status dot with refetch on reconnect.
> ```

---

## 10. Voice and copy

- **Short labels:** one to three words on buttons and chips. Sentence case in body text; uppercase only in labels, chips and stamps.
- **Themed names for exactly three things:** Eye of Helios, Solar Shield, Sun Chariot. Everything else is plain: Knowledge, Agent, Workflows, Scoreboard, Audit.
- **Stamps are exactly four words:** FROZEN, REJECTED, RESTORED, VERIFIED.
- **Say what happened, with the real number:** "37 customers rows deleted", "customers row 4790 was changed outside HeliOS", "Not recorded yet".
- **Errors show the code** (`STALE_STATE`, `BAD_SIGNATURE`) and a plain sentence, never a stack trace.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar**, P4 21:30 · Branch: `docs/copy-review`
> ```text
> Review every user-visible string in ui/src against docs/UI_DESIGN_GUIDE.md section 10. List each violation with file,
> line and replacement. Change only strings, only the ones I approve, and tell Rohan which files you touched.
> ```

---

## 11. Accessibility and the projector

- **Focus:** a 2 px gold outline on every interactive element; the freeze overlay moves focus into itself; the rejection banner moves it to Re-run preview.
- **Keyboard:** `Esc` closes overlays; every action works without a mouse; `⌘⇧K` / `Ctrl+Shift+K` is the chaos edit.
- **Never colour alone:** states carry a word, an icon or a stamp too.
- **Screen readers:** an `sr-only` `<h1>` per screen; table captions; `aria-label` on tiles and icon-only controls.
- **Projector:** check at 1280×720 at 100% zoom, from across a room, before Round 1 and in T5.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P5, 01:30 · Branch: `feat/ui-polish`
> ```text
> Audit every screen against docs/UI_DESIGN_GUIDE.md section 11: keyboard path through the whole demo, focus visibility,
> focus moves on freeze and rejection, colour-only states, missing aria-labels and captions. Fix what fails and list
> what you changed.
> ```

---

## 12. Implementation guide

### 12.1 Stack

React 19 + Vite + TypeScript (strict, no `any`) · Tailwind v4 · shadcn/ui (Radix) restyled to the tokens · Framer Motion · Zustand · Sonner · `@number-flow/react` · `@noble/ed25519` · Phosphor icons · `@fontsource` fonts · React Router. Nothing else without naming it in the PR description.

### 12.2 Structure

```text
ui/src/
  theme/       tokens.css (all colour and type), motion.ts (all time)
  lib/         api.ts, ws.ts, store.ts, format.ts, risk.ts, status.ts, keys.ts, sign.ts, utils.ts
  components/  primitives, then brand/, shell/, agent/, freeze/, execution/, knowledge/, workflows/, suite/, background/
  screens/     Knowledge, Agent, Workflows, Scoreboard, Audit
ui/e2e/        demo.spec.ts (Playwright)
```

### 12.3 Data flow

```text
user action -> store action -> lib/api.ts (typed from contracts/schemas.ts) -> REST
WebSocket   -> lib/ws.ts (reconnects) -> applyEvent() in lib/store.ts -> Zustand stores -> components
```

- **REST for commands, WebSocket for progress.** A screen never polls.
- **Types from `contracts/schemas.ts`** through the `@contracts/*` path alias; a missing type is derived, never redefined.
- **The WS reducer is exhaustive:** an unhandled event type fails the type-check.
- **Stores:** system (health, counts, WS status), session, proposal (records, overlay, executions, rejection), docs, workflows, suite, audit.
- **Stub to real is a no-op:** screens never know whether a route is a stub.

### 12.4 Building a screen

1. Add the route and the dock entry.
2. Lay it out with `TwoPane` and `Pane` unless §5 says otherwise.
3. Read from a store; add a store action calling `lib/api.ts`; handle empty, loading and error.
4. Primitives and tokens only: no raw hex, no new font size, no grey shadow.
5. Check at 1280×720 and 1920×1080, on the stub and again after the real handoff.

### 12.5 Adding an animation

1. Every duration from `DURATION` through `secs()` / `ms()` / `spring()`.
2. Respect `useMotionSettings().reduced` with a `reducedFade`.
3. Watch it in the real screen at `?speed=0.25`, reduced motion on and off.

### 12.6 Checks

```bash
cd ui
pnpm typecheck    # tsc --noEmit, strict
pnpm build        # production build
pnpm test         # node --test: the signing vector matches the server's
pnpm test:e2e     # Playwright: the whole demo at 1280x720 (from P5)
```

The Playwright test (`ui/playwright.config.ts`, `ui/e2e/demo.spec.ts`; Rohan, P5 23:30–01:00, ⏳ H15) runs after `python helios.py reset` against the running app, drives beats 1 to 6 of `PITCH_GUIDE.md` §6 by clicking, and asserts every number by reading it from the API, never from a constant.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · P1, 09:00 (12.1–12.3); P5, 23:30 (12.6) · Branches: `feat/ui-shell`, `feat/ui-polish`
> ```text
> P1: implement docs/UI_DESIGN_GUIDE.md sections 12.1 to 12.3 (pnpm create vite in a scratch folder until H1, then move
> into ui/; the @contracts alias; lib/api.ts with typed calls for every endpoint in docs/ARCHITECTURE.md section 8;
> lib/ws.ts with reconnect; lib/store.ts with the stores and an exhaustive applyEvent). P5, separate session after H15:
> implement section 12.6 (new dependency @playwright/test, say so) and make pnpm test:e2e pass.
> ```

---

## 13. Do and don't

| Do | Don't |
|---|---|
| Read every count and score from the API | Hard-code a demo number anywhere in `ui/` |
| Use tokens by name (`text-sun-gold`, `rounded-card`) | Write a hex value, a grey shadow or a one-off colour outside `tokens.css` |
| Bundle fonts with `@fontsource`, keep icons and images local | Load fonts, scripts or images from the network |
| Spend effects on the six hero moments | Add glow or motion anywhere else |
| Reuse `PlainTable`, `Tag`, `BigNumber`, `Pane` | Build a second table or chip component |
| Build on the stub first, switch at the handoff | Wait idle for a backend route |
| Show REPLAY, SIMULATED and "Not recorded yet" honestly | Hide a limitation behind a nicer-looking number |
| Keep the sunset poster mood original | Build anything on the removed list, or use game IP |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar**, at each UI merge · Branch: the PR's branch
> ```text
> Review this UI PR against docs/UI_DESIGN_GUIDE.md section 13: raw hex, rgb() or hsl() outside theme/tokens.css;
> default Tailwind colour or shadow classes; numbers that look like demo values; network URLs for fonts, scripts or
> images; components duplicating existing ones; anything on the removed list in section 1. List findings with file and
> line. Do not change code.
> ```

---

## 14. Pre-merge checklist

- [ ] No raw colour, font size or duration outside `theme/`.
- [ ] No demo number in the code; every figure comes from the API.
- [ ] Empty, loading and error states exist and read well.
- [ ] Holds at 1280×720 with no horizontal scroll or clipped action; checked at 1920×1080.
- [ ] The screen's hero moment matches §8.2 (or is a 100 ms fade until the P5 pass), checked at `?speed=0.25`.
- [ ] Keyboard path works; focus visible; icon-only controls labelled.
- [ ] `pnpm typecheck`, `pnpm build` and `pnpm test` pass (`pnpm test:e2e` from P5).
- [ ] Any new dependency named in the PR description.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan or Saisagar**, before opening any UI PR · Branch: the PR's branch
> ```text
> Run docs/UI_DESIGN_GUIDE.md section 14 on this branch: pnpm typecheck, pnpm build and pnpm test, then check each box
> with evidence and screenshot every changed screen at 1280x720. Report PASS or FAIL per line; fix only what I approve.
> ```

---

## 15. The UI in each test window

What the UI owners check in each window of `BUILD_24H.md` §7 (start every window with `git pull` and `python helios.py reset`):

| Window | Rohan | Saisagar |
|---|---|---|
| **T1** 10:45 | Every screen on stubs at 1280×720 and 1920×1080; `pnpm typecheck`, `pnpm build`; brand marks render in the shell | Clone and run on her own laptop; every screen loads; fixture test |
| **T2** 13:15 | Overlay from the agent chip shows the real 4,820 / 19,302 / 0.94; reduced motion on and off | Overlay values equal `eye.sh` output; overlay reads from 5 m |
| **T3** 18:15 | `pnpm test` (signing vector); key re-registers after `reset`; beats 3–4 by mouse incl. the chaos key | Knowledge: `prod.env` → 3 findings, `<SECRET_01>` in cyan, QUARANTINED; beats 1–4 by mouse, timed |
| **T4** 22:45 | Beats 5–6 by mouse; Audit Verify and Undo; Scoreboard headline equals the suite summary | All six beats by mouse, timed against the run of show |
| **T5** 02:00 | `pnpm test:e2e` green; all six hero moments at `?speed=0.25` | Retro Grid on a large screen; whole demo on the stage build (`:8000`) |
| **T6** 05:45 | Laptop 4: the full demo once, backup video plays | Pitch materials; the deck on two laptops and a USB drive |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan or Saisagar**, at each test window · Branch: none
> ```text
> I am <NAME>; this is test window <T1 to T6>. Run git pull and python helios.py reset, then my row of
> docs/UI_DESIGN_GUIDE.md section 15 with exact steps (start the dev server or stage build as needed, open the screens
> at 1280x720). Report PASS or FAIL per item with a screenshot or the command output. For each FAIL name the owner and
> the smallest fix. Fix nothing outside my own files.
> ```
