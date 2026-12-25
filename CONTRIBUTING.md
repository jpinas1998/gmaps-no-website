# Contributing

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium
```

Before you send a change:

```bash
ruff check .
mypy
pytest                    # pytest -m "not browser" if you do not have Chromium
```

- Tests never use the internet: they rely on a local server and a simulated Google Maps.
- If Google changes its page, update the selector in `gmaps_no_website/scraper/` and cover it with a test.
- A new option goes in `config.py` and, with its explanation, in `config.example.yaml`. A test checks
  that both match.
- The dashboard is plain HTML, CSS and JavaScript in `gmaps_no_website/web/static/`, with no build step.
- Do not include real data about businesses or people, not even as an example.
- Changes that bypass verifications, hide the automation or collect the names of reviewers are not
  accepted.
