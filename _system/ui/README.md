# Practice app interface

Source of `_system/app/ui.js` and `ui.css`. Both files are already built and `guide.py app` copies them,
so building a course needs no Node, no install and no internet.

Three libraries, and only these three, supply the components:

| Library | Used for | Licence |
|---|---|---|
| Bencho (github.com/cabralorenzo/bencho) | switches, sliders, fields, segments, ticks, charts, sounds, the overall look | MIT, `src/bencho/LICENSE` |
| Libraries.dev (`border-beam`, `thinking-orbs`) | beam round the running test and main button, orb while the AI answers | MIT |
| shadcn/ui (github.com/shadcn-ui/ui), on Base UI, cmdk and sonner | menu bar, Ctrl+K menu, messages, theme icon | MIT, `src/shadcn/LICENSE` |

## How it works

`app.js` owns the questions, scoring and saved progress. `src/main.tsx` watches `#view`, puts a component in front of
each native control and sends every change back to that control as a normal event. New app screens therefore only
need plain HTML with the class names already in use:

- `<input type="checkbox">` listed in `TOGGLES`, `<input type="number">` listed in `SLIDERS`, `.pill-group` radios, text fields
- `<div data-widget="readiness|tests|orb" data-props='{...}'>` for the donut, the test bars and the orb
- `toast(msg)` for messages, `commandList()` in `app.js` for the Ctrl+K menu

Levels, XP, quests, badges and the pet are not part of this build. They are plain `game.js` (rules and pages), `pets.js`
(drawings) and `game.css` in `_system/app/`, and use none of the libraries above.

## Rebuild after changing `src/`

    cd _system/ui
    npm ci
    npm run build

Then run `guide.py app` for each course and delete `node_modules`.
