# Ethiopian Medical Business Data Warehouse

A PostgreSQL warehouse of public Telegram posts from Ethiopian pharmacies, health media and
medical training providers.

```sh
make setup      # install dependencies (needs uv)
make pipeline   # start PostgreSQL, load, transform, report (needs Docker)
make test
```

`docker compose run --build pipeline` runs the same pipeline without a local Python.

Results are in [reports/findings.md](reports/findings.md).
