# Bloomberg Terminal UI Design System (Quant PWA)

All frontend UI in `quant-pwa/frontend/` MUST follow the unified **Bloomberg Terminal** design system (`src/styles/00-bloomberg-tokens.css` + `src/styles/01-bloomberg-primitives.css`).

1. **Single Source of Truth:** Always use `var(--bb-*)` tokens from `src/styles/00-bloomberg-tokens.css`. Never hardcode legacy GitHub Dark (`#161b22`, `#30363d`), Cyberpunk neon (`#00e699`, `#00e676`), or SaaS blue/purple gradients.
2. **Reuse Primitives First:** All new panels, headers, KPI strips, buttons, selects, badges, and tables MUST compose `.bb-*` classes from `src/styles/01-bloomberg-primitives.css` before adding tab-specific CSS.
3. **1-to-1 Tab Stylesheets:** Keep global shell/modals in `styles.css` and tab-specific layout overrides in `src/styles/<tab>.css` with a 1-line header referencing `00-bloomberg-tokens.css`.
4. **Sharp Terminal Geometry:** Use `border-radius: var(--bb-radius)` (`2px`). Zero `backdrop-filter: blur()` glassmorphism or soft glow shadows. Circular `50%` is allowed only on `5px–6px` status dots and switch knobs.
5. **Typography & Accents:** Uppercase `JetBrains Mono` (`tabular-nums`) for all data, headers, badges, tabs, buttons, and chart axes; `#fbbf24`/`#f59e0b` amber for headers and active controls; `1px solid #1e293b` hairline grids.
6. **HTML5 Canvas Parity:** All Canvas charts MUST use `#05080f` fill, `#1e293b` gridlines, `#f59e0b` crosshairs, and `JetBrains Mono` labels.
7. **Layout & CI Gate:** Keep flat CSS (no `@layer` or native nesting) so `node frontend/tests/audit_layout.js` parses and enforces zero drift, zero horizontal overflow, and WCAG touch targets. See `.agents/skills/bloomberg-terminal-components/SKILL.md` for component templates.
