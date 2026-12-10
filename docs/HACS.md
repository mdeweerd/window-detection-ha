# HACS listing preparation

The repository is prepared for a HACS default listing. Nothing is
published yet: every step below that touches GitHub settings, a
release or another repository is an owner action, deliberately not
done.

## What is already in place

- `hacs.json` at the repository root: `name`, `render_readme: true`
  (there is no `info.md`, the README is what HACS shows) and
  `homeassistant: "2026.10.4"`, the oldest Home Assistant version the
  CI exercises (the behaviour test job runs against that pinned pair).
  Keys follow the hacs.json reference on the Home Assistant
  contributors site and the HACS publishing docs.
- The integration lives under
  `custom_components/open_window_detection` with a valid
  `manifest.json` (domain, name, version, codeowners, documentation
  and issue tracker links); HACS installs that subtree from the
  release archive, so no `zip_release` is needed.
- A README with usage and installation instructions.
- The harness (`tools/window_detection_ha_check/harness.py`) fails
  the pipeline if `hacs.json` is missing, not valid JSON, or misses
  `name`/`homeassistant`.

## Owner actions on publication day (not done)

1. GitHub repository settings (no code change): a short repository
   description and topics for searchability.
2. Add the icon and brand images to the
   [home-assistant/brands](https://github.com/home-assistant/brands)
   repository (HACS check for integrations).
3. Create a release: tag `v0.1.0` matching the `version` key in
   `custom_components/open_window_detection/manifest.json`; the
   release notes summarize the features and link the paper.
4. Submit the repository to the HACS default list: a pull request
   adding `mdeweerd/window-detection-ha` to the integration type
   file in [hacs/default](https://github.com/hacs/default)
   (alphabetical order). Only the repository owner or a major
   contributor may submit it, and the HACS CI checks must pass.
   Re-check the current process in the
   [HACS publishing docs](https://hacs.dev/docs/publish/include/)
   before submitting, the requirements may have moved with the
   Home Assistant Marketplace.
5. After the review: watch the issue tracker referenced in the
   manifest.

Until then, users can add the repository manually in HACS as a
custom repository (type: Integration) or copy the
`custom_components/open_window_detection` directory; see the
installation section of the README.
