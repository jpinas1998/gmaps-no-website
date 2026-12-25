# Changelog

## 0.2.0

### A new way to use it

- New dashboard: set the area on a map, follow the search and review the results one by one.
- One settings file, `config/config.yaml`, with every option explained. Scores, limits and WhatsApp are
  configurable.
- OpenStreetMap as an alternative source.
- `gmaps-no-website` replaces `python main.py`, and there is a Docker image to build.
- The radius is 200 m by default, and nothing runs until the settings are filled in and the terms accepted.
- WhatsApp is off by default, sends by hand and has a daily limit that covers every run.

### Privacy and security

- The author of a review is never collected.
- Chromium runs with its sandbox on, and the automation is not hidden.
- Optional Google cookies are rejected.

### More accurate

- Searches adapt to the radius and can split the area to find more businesses.
- Businesses without a position of their own no longer take the centre of the map.
- Permanently closed businesses are detected.
- Fewer false positives when checking a website; sites that block automatic checks are no longer
  reported as broken.

### More reliable

- One failing business no longer stops the rest, and each one is saved completely or not at all.
- Two businesses with the same name no longer share a folder.

### Removed

- Questions and answers, the full photo gallery, and booking and ordering links: they did not return
  reliable data.
