# Prototype source (proto_src)

These are the source files of the clickable prototype, one `.dc.html` file per screen, plus `canvas.json` (the layout of the canvas board).

- `Nav.dc.html` and `Topbar.dc.html` are shared parts. Every staff screen includes them.
- Each `.dc.html` file has three parts: the HTML template, a `data-props` line, and a `class Component extends DCLogic` script that holds the sample data and the click behaviour.
- `tests/dc_check.py` checks markup, links, and template bindings. Run: `python3 dc_check.py <folder>`.
- `tests/voice_test.js` tests the Voice Studio logic (upload, clone, verify, activate per branch, disable, revoke). Run: `node voice_test.js VoiceStudio.dc.html`.
- `tests/ux2_test.js` tests the side panels, page links, and the state changes on each screen. Run: `node ux2_test.js <folder>`.

To open the prototype, use the Design-component runtime that the project lead provides. The runtime is not part of this folder. Visual check: the prototype was checked in code only, not rendered. The v2 screens (Lead sources, Notifications, Provider health, Plan and billing, Hospital onboarding) and the Integrations setup drawers were added in version 1795685272-f0ba. Please open it and look at each screen once before sprint planning.
