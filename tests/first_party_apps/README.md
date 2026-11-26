# Test apps of the screen's own places

First party apps for the browser tests of slots (protocol 1.4: `[panel] slot`; frontend/compositor's
e2e/platform-slots.spec.ts): first party only as a test makes one -- this folder named by `GALAXIA_FIRST_PARTY_APPS`
and found through `AG_APPS_PATH` (the "platform" dashboard of frontend/compositor/playwright.config.ts) -- never
shipped (apps/ holds Galaxia's own). One app a slot: Dock (`side`), Veil (`overlay`), Nook (`corner`), Launch
(`new_tab`); each a panel alone that says which it is, Nook as tall as it asks, Dock taking what is dropped on it.
