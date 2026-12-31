# Ethiopian Medical Business Data Warehouse

Ethiopian pharmacies and health organisations publish offers, courses and health information on
Telegram. This project turns 6,722 of those public posts into a tested PostgreSQL warehouse, and uses
it to answer a question the posts cannot answer directly: how did pharmacy prices change?

**Main finding:** advertised prices of the same packs rose by 34% between 2022 and 2024 (95% interval
19% to 44%). This covers 13 products from 9 brands at one Addis Ababa retailer.

![Dashboard comparing the price of the same pack in 2022 and 2024](docs/images/dashboard.png)

## Business problem

Ethiopia has no convenient public record of retail prices for imported medicines, infant formula and
supplements. Retailers do announce prices on Telegram, but as free text, mixed with delivery fees,
repeated posts and several spellings of one product.

| Who | Question | Where the answer is |
| --- | --- | --- |
| Pharmacy buyers and distributors | How have prices of the same pack moved? | `mart_product_price_change` |
| Category managers | What does a competitor advertise, and at what price? | `fct_product_offers`, dashboard |
| Health communication teams | Which channels are active, and in what format do they post? | `mart_channel_monthly` |

**Success criteria:** every source post is accounted for, prices are parsed from at least 95% of priced
posts, no contact details are stored, and one command rebuilds everything. Tests enforce each one.

## How it works

```mermaid
flowchart LR
    T[Public Telegram<br>channels] -->|extract| C[CSV files<br>contact details removed]
    C -->|validate| V{Data<br>contract}
    V -->|valid| R[(raw)]
    V -->|invalid| Q[(rejected_posts<br>with reasons)]
    P[Pharmacy photos] -->|YOLOv8| R
    R -->|dbt| S[(staging)]
    S -->|dbt + tests| M[(marts)]
    M --> F[Findings report]
    M --> A[FastAPI]
    M --> D[Streamlit]
```

```mermaid
erDiagram
    dim_channel ||--o{ fct_posts : publishes
    dim_date ||--o{ fct_posts : "posted on"
    fct_posts ||--o| fct_product_offers : "may state a price"
    dim_product ||--o{ fct_product_offers : "is offered in"
    fct_posts ||--o{ fct_photo_detections : "may have a scanned photo"
```

| Fact table | One row is |
| --- | --- |
| `fct_posts` | one Telegram post |
| `fct_product_offers` | one pharmacy post that states a single price |
| `fct_photo_detections` | one object class found in one photo |

## Run it

You need [uv](https://docs.astral.sh/uv/) and Docker. The data is included, so no Telegram account is
needed.

```sh
git clone https://github.com/abigiyaayele/Ethiopian_Medical_Business_DataWare_House.git
cd Ethiopian_Medical_Business_DataWare_House
make setup       # install locked dependencies
make pipeline    # start PostgreSQL, load, transform, write reports/findings.md
make test        # all tests, in throwaway databases
make dashboard   # http://localhost:8501
make api         # http://localhost:8000/docs
```

With Docker only, `docker compose up --build` runs the pipeline and then starts the API and dashboard.

To change the database settings, copy `.env.example` to `.env`.

### Query the API

```sh
curl "http://localhost:8000/products?search=pediasure&limit=1"
```

```json
[{"product_key": "633f21ac545451eea0b0ccae8156cd47", "product_name": "PEDIASURE 3+ 1.6KG",
  "category": "infant_nutrition", "offers": 40, "last_offered": "2024-06-11", "latest_price_etb": 4600}]
```

| Endpoint | Returns |
| --- | --- |
| `GET /channels` | channels with post counts and date range |
| `GET /channels/{name}/activity` | posts per month |
| `GET /products` | products, with search and category filters |
| `GET /products/{key}/prices` | daily price history |
| `GET /price-changes` | 2022 and 2024 prices of matched products |
| `GET /health` | whether the database is reachable and built |

### Collect new posts

Create credentials at [my.telegram.org](https://my.telegram.org/apps), put them in `.env`, then:

```sh
uv run medwarehouse extract lobelia4cosmetics --since 2024-06-12
uv run medwarehouse run
```

Follow the [Telegram API terms](https://core.telegram.org/api/terms) and collect only public channels.

## Data

| Channel | Type | Posts | Period |
| --- | --- | --- | --- |
| Lobelia Pharmacy and Cosmetics | pharmacy | 3,327 | Oct 2021 to Jun 2024 |
| Ethio-American Health Consultancy | training | 1,637 | Mar 2021 to Jun 2024 |
| Yetena Weg | health media | 930 | Feb 2020 to Jun 2024 |
| Doctors Ethiopia | health media | 756 | Apr 2019 to Dec 2023 |
| CheMed | pharmacy | 72 | Sep 2022 to Feb 2023 |

Phone numbers, email addresses and bank accounts are replaced before anything is written to disk, and
forwards from private people are not attributed. `scripts/build_snapshot.py` documents how the committed
files were derived from the original June 2024 scrape.

## Method

**Validation.** Each file is checked against a typed [contract](src/medwarehouse/contract.py). Bad rows
go to `raw.rejected_posts` with a reason. A file with more than 5% bad rows loads nothing.

**Price parsing.** Only text before the contact block is read, so a "delivery fee 50 birr" line is never
taken as a price. Posts that list several sizes get no price instead of a guess.

**Product matching.** "S-26 NO. 1 900 GM" and "S 26 900GM NO.1" become one product by normalising
punctuation, units and word order. There is no fuzzy matching, because it would merge different sizes.

**Price comparison.** Only products offered in both years count, so a change in stock does not look like
a change in price. The name must state a pack size: "GLUCERNA" was a 380 birr bottle in 2022 and a 3,200
birr can in 2024. The interval resamples brands instead of products, because the pharmacy reprices a
brand's products together.

## Findings

Full results, generated from the marts, are in [reports/findings.md](reports/findings.md).

1. **Prices of matched packs rose 34%, unevenly.** S-26 infant formula rose 39% to 43%, while PediaSure
   rose 2% and Cerelac did not change.
2. **Supplements and infant formula lead the 2024 offers.** Vitamins and supplements account for 486
   product-days and infant nutrition for 286. Medicines account for 13.
3. **General object detection is not good enough for product photos.** YOLOv8s found bottles with 94%
   precision but only 50% recall, so no other finding uses it.

**What to do with this:** a buyer can use the matched list to see which brands' prices moved most before
negotiating. A retailer should put the pack size in every post, since most products named in both years
could not be compared without it.

## Technology choices

| Tool | Why |
| --- | --- |
| PostgreSQL | Enforces keys and types, and its regular expressions handle the parsing |
| dbt | Versioned SQL models, with data tests and unit tests that stop bad data reaching the marts |
| Pandera | One readable contract, with a reason for every rejected row |
| FastAPI and Streamlit | One serves other systems, the other serves people; both share the same queries |
| No Airflow or Dagster | This is one small batch, and `medwarehouse run` already orders and checks the steps |

## Tests

68 tests run in CI on every pull request, together with Ruff, strict MyPy and a Docker Compose start-up
check. They include regression tests for bugs in the first version and an end-to-end run on the real data.
`dbt build` adds 34 data tests and 2 unit tests.

A live Telegram download is not tested, because it needs personal credentials.

## Project structure

```
├── data/raw/            posts, photos, detections and photo labels
├── dbt/                 seeds, staging, intermediate and mart models, tests
├── reports/             generated findings and figures
├── scripts/             how the data snapshot was built
├── src/medwarehouse/
│   ├── extract.py       Telegram to CSV
│   ├── privacy.py       removal of contact details
│   ├── contract.py      schema and row validation
│   ├── load.py          idempotent load with audit rows
│   ├── transform.py     runs dbt
│   ├── detect.py        object detection and its accuracy
│   ├── analysis.py      price change statistics
│   ├── report.py        findings and figures
│   ├── warehouse.py     queries shared by the API and dashboard
│   ├── api.py, dashboard.py
│   └── cli.py           the `medwarehouse` command
└── tests/               unit and integration tests
```

## Limitations

- **One retailer sets the price result.** It is not a measure of national medicine prices, and the data
  does not explain why prices rose.
- **There is a gap in 2023.** The snapshot has no Lobelia posts from that year, and before mid-2022 most of
  its posts name the product only in the photo.
- **Views are totals on one day,** without subscriber counts, so they do not rank channels fairly.
- **Names of people inside free text are not removed.** The API and dashboard never show post text.

## Possible next steps

- Collect posts since June 2024 to continue the price series.
- Read product names from photos with text recognition, to recover the unnamed 2021 and 2022 offers.
- Compare the result with official inflation figures.

## Author

Abigiya Ayele ([@abigiyaayele](https://github.com/abigiyaayele))
