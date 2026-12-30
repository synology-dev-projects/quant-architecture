---
name: bloomberg-terminal-components
description: >-
  Scaffolds modular, production-ready Bloomberg-terminal dark UI components
  for Quant PWA. Enforces zero horizontal overflow, responsive layouts
  (375px/768px/1280px), and terminal typography tokens.
  Use when building UI cards, tables, ribbons, strike ladders, or running /scaffold-ui.
---

# 📊 Bloomberg Terminal UI Components (`/scaffold-ui`, `/terminal-ui`)

All UI in Quant PWA adheres to the **Pure Bloomberg Terminal Dark Theme** defined in:
- `quant-pwa/frontend/src/styles/00-bloomberg-tokens.css` (design tokens)
- `quant-pwa/frontend/src/styles/01-bloomberg-primitives.css` (reusable `.bb-*` primitives)

Always compose `.bb-*` primitives first; add tab-specific CSS in `quant-pwa/frontend/src/styles/<tab>.css` only for layout/overrides.

---

## 1. Canonical Design System Tokens (`00-bloomberg-tokens.css`)

| Token | Hex Value | Usage |
| :--- | :--- | :--- |
| `--bb-bg-void` | `#05080f` | Canvas charts, table backdrops, deepest well |
| `--bb-bg-panel` | `#070b14` | Panel/card surfaces, KPI tiles, banners |
| `--bb-bg-control` | `#0b1120` | Inputs, selects, buttons, table headers |
| `--bb-bg-elevated` | `#0f172a` | Modal headers, hover states, active pills |
| `--bb-border` | `#1e293b` | `1px` crisp hairline borders & grid separators |
| `--bb-border-strong` | `#334155` | Control borders, table header dividers |
| `--bb-amber` / `--bb-amber-bright` | `#f59e0b` / `#fbbf24` | Primary terminal accent, section titles, active tabs/controls |
| `--bb-bull` / `--bb-bull-bright` | `#10b981` / `#34d399` | Calls, positive delta, live dots, bullish metrics |
| `--bb-bear` / `--bb-bear-bright` | `#ef4444` / `#f87171` | Puts, negative delta, bearish metrics, danger actions |
| `--bb-info` | `#38bdf8` | Secondary highlight, VWAP/spot markers, improving state |
| `--bb-radius` | `2px` | Sharp terminal corners everywhere (zero `backdrop-filter: blur()`) |

---

## 2. Component Scaffolder Templates (Compose `.bb-*` Primitives)

### A. Terminal KPI Strip (`1px` Hairline Grid)
```html
<div class="bb-kpi-strip">
  <div class="bb-kpi-tile">
    <span class="bb-kpi-label">SPOT PRICE</span>
    <span class="bb-kpi-val">$217.50</span>
    <span class="bb-kpi-sub bb-val-bull">+1.4% Today</span>
  </div>
  <div class="bb-kpi-tile">
    <span class="bb-kpi-label">ZERO FLIP</span>
    <span class="bb-kpi-val">$214.00</span>
    <span class="bb-kpi-sub">Support Line</span>
  </div>
  <div class="bb-kpi-tile">
    <span class="bb-kpi-label">CALL WALL</span>
    <span class="bb-kpi-val bb-val-bull">$230.00</span>
    <span class="bb-kpi-sub">Resistance</span>
  </div>
  <div class="bb-kpi-tile">
    <span class="bb-kpi-label">PUT WALL</span>
    <span class="bb-kpi-val bb-val-bear">$200.00</span>
    <span class="bb-kpi-sub">Floor</span>
  </div>
</div>
```

### B. Terminal Panel & Dense Table
```html
<section class="bb-panel">
  <div class="bb-panel-header">
    <h3 class="bb-panel-title">TOP INSTITUTIONAL FLOW</h3>
    <div class="bb-panel-controls">
      <span class="bb-badge bb-badge-bull">LIVE</span>
      <button type="button" class="bb-btn">REFRESH</button>
    </div>
  </div>
  <div class="bb-table-wrap">
    <table class="bb-table">
      <thead>
        <tr>
          <th>TICKER</th>
          <th>SIDE</th>
          <th>PREMIUM</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td class="bb-sym">NVDA</td>
          <td><span class="bb-badge bb-badge-bull">CALL</span></td>
          <td class="bb-val-bull">$15.5M</td>
        </tr>
      </tbody>
    </table>
  </div>
</section>
```

---

## 3. Mandatory Responsive, Canvas & Drift Invariants

1. `box-sizing: border-box;` on all wrappers, columns, and tiles.
2. Parent containers enforce `overflow-x: hidden;` or wrap wide tables in `.bb-table-wrap` / `.quant-table-wrapper` with `overflow-x: auto;`.
3. Zero `backdrop-filter: blur()`, zero GitHub Dark (`#161b22`, `#30363d`), zero cyberpunk neon (`#00e699`, `#00e676`).
4. HTML5 Canvas charts use `#05080f` background, `#1e293b` gridlines, `#f59e0b` crosshairs, and `JetBrains Mono` axis labels.
5. Keep CSS flat (no `@layer` or native CSS nesting) so `audit_layout.js` parses all rules accurately.
6. Verify every UI change by running:
   ```bash
   node quant-pwa/frontend/tests/audit_layout.js
   node quant-pwa/frontend/tests/run_all.js
   ```
