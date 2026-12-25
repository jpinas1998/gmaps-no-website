# gmaps-no-website

Drop a pin, set a radius and see which nearby businesses **have no website**, only use social
media, or have a site that does not load. Each one gets a score you can understand and change,
so you know where to start.

It runs on your own computer and needs no account.

![List of businesses next to a map with the search circle](docs/review.png)

*The businesses in these screenshots are made up.*

> [!IMPORTANT]
> This is a tool, not a service: the authors run nothing for you and are not responsible for what
> you do with it. **You are.** Read [LEGAL.md](LEGAL.md) before you start.

## Get started

You need Python 3.11 or later.

```bash
git clone https://github.com/jpinas1998/gmaps-no-website.git
cd gmaps-no-website
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
playwright install chromium                          # Linux: add --with-deps
gmaps-no-website dashboard
```

The dashboard opens in your browser and asks for what it needs.

<details>
<summary>With Docker instead</summary>

```bash
docker compose up
```

Then open <http://localhost:8700>. Your settings and results stay in this folder. On Linux, if your
user id is not 1000, start it with `APP_UID=$(id -u) docker compose up`.

</details>

## How it works

### 1. Say where and what

Search for a place or click the map, choose how far to go and add the kinds of business you want.

![Search settings: place, radius, name and categories, next to the map](docs/setup.png)

### 2. Let it look

Businesses appear as they are checked. You can stop at any time and keep what was found; the next
search skips it.

![A search in progress: checking 12 of 34](docs/search.png)

### 3. Decide

Open a business to see why it has that score, then shortlist it, mark it as contacted or discard it.
The next one opens by itself, and you can undo.

![Detail of a business with its score explained](docs/detail.png)

Your notes and decisions are kept when you search again. Export any list to CSV or Excel.

![Shortlist with a note on the selected business](docs/shortlist.png)

| Key | Action |
| --- | --- |
| <kbd>↓</kbd> <kbd>↑</kbd> or <kbd>J</kbd> <kbd>K</kbd> | Next or previous business |
| <kbd>S</kbd> <kbd>C</kbd> <kbd>X</kbd> <kbd>R</kbd> | Shortlist, mark as contacted, discard, back to review |
| <kbd>/</kbd> | Filter by name or street |
| <kbd>Esc</kbd> | Close the detail |

It also fits on a small screen:

<img src="docs/phone.png" alt="The dashboard on a phone-sized screen" width="280">

## Settings

Everything is in one file, **`config/config.yaml`**, and every option in it is explained. The
dashboard creates it and edits the common options without touching the explanations. If you prefer to
work with the file:

```bash
gmaps-no-website init     # creates config/config.yaml
gmaps-no-website check    # says what is missing or wrong
```

Nothing runs until these are filled in:

```yaml
accept_terms: true          # you have read LEGAL.md
city: Covent Garden         # any name you will recognise
geo:
  center_lat: 51.5117       # right-click a place in Google Maps to copy both numbers
  center_lon: -0.1240
  radius_m: 200             # optional; 200 m unless you change it
categories:
  - cafe
  - hairdresser
```

### Adapt it to you

| I want to… | Change |
| --- | --- |
| Cover a neighbourhood instead of a street | `geo.radius_m`, up to 25000 |
| Find more businesses in the same area | `scraper.searches_per_category: 7` |
| Search in another language | Write `categories` as you would type them in Google Maps |
| Use open data instead of Google Maps | `source: osm` |
| Give more weight to what I sell | `scoring.points`; for example `no_https: 40` |
| Leave big chains at the bottom | `scoring.franchise_blocklist` |
| Go slower, or see the browser working | `scraper.min_delay_s`, `scraper.headless: false` |
| Keep photos or screenshots | `downloads.images`, `downloads.screenshots` |
| Save the results somewhere else | `output_dir`, `db_path` |
| Keep several searches | One file each, with `--config path/to/file.yaml` |

See the [complete file](gmaps_no_website/config.example.yaml) for every option and its default.

## Google Maps or OpenStreetMap

| | Google Maps | OpenStreetMap |
| --- | --- | --- |
| Finds | More businesses | Only what volunteers have mapped |
| Ratings | Yes | No |
| Speed | A few seconds per business | One request, then the websites |
| “No website” means | Google shows none | Nobody has added one, so check |
| Conditions | [Google's terms](https://www.google.com/intl/en/help/terms_maps/) limit copying its content | [Open licence](https://www.openstreetmap.org/copyright), with attribution |

## The score

A business adds the points of everything that applies to it. These are the defaults, and you can
change all of them:

| Finding | Points |
| --- | --- |
| No website | 50 |
| OpenStreetMap lists no website | 30 |
| Only Instagram, or only another social network | 40 or 35 |
| The website does not load | 35 |
| Not adapted to phones | 15 |
| No HTTPS, no contact form, no direct contact link, no title or description, old copyright | 10 each |
| Slow to load | 5 |
| Many reviews | 20 |
| Very well rated | 15 |
| Belongs to a chain on your list | −40 |

## Good to know

- **Check before you write to anyone.** A business may have a website that Google Maps or
  OpenStreetMap does not show.
- Google does not show the number of reviews to people who are not signed in, so that data is
  usually empty. The tool does not try to get around it.
- Google cuts long lists short. A smaller radius or more searches per category find more.
- Google changes its pages without notice, and a search may stop working until the tool is updated.
- If Google asks for a verification, the search stops. It is not bypassed.

## Your data

Results stay in `data/` and `output/`, on your computer and ignored by git. They contain contact
details: do not publish them. The dashboard only answers to your own computer. It asks OpenStreetMap
for the map and for the places you look up.

## Without the dashboard

```bash
gmaps-no-website run                    # search with the current settings
gmaps-no-website run --category cafe    # only one category
gmaps-no-website whatsapp --preview     # optional, see whatsapp/README.md
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and the
[changelog](CHANGELOG.md). Released under the [MIT licence](LICENSE). The project is not affiliated
with Google, WhatsApp or OpenStreetMap.
