# Chandler-PD---Data-Explorer

Search [Chandler Police Department's public records](https://data.chandlerpd.com/) in the [Data Explorer](https://dortizfi.github.io/Chandler-PD---Data-Explorer/).

GitHub Actions downloads the department's bulk CSV exports for Calls for Service, General Offenses, and Arrest Bookings every two days at midnight Arizona time. It serves the results from GitHub Pages by year. The year picker reflects the records in the latest published exports, which currently cover a rolling window. The page shows the snapshot's refresh date and loads the latest available year on open.

To change the refresh time, edit the first two fields of `cron` in [.github/workflows/refresh-data.yml](.github/workflows/refresh-data.yml). They set the minute and hour in `America/Phoenix` time. For example, `30 2 * * *` schedules 2:30 a.m. and keeps the two-day cadence.

If a download or validation fails, GitHub Pages continues to serve the last successful snapshot. To refresh early or retry, open **Actions → Refresh Chandler police data → Run workflow** on `main`. The workflow also deploys changes to the explorer from `main`.

To build and serve a local copy with Python 3 and `curl` installed, run the following from the repository root. Use a new output directory for each build.

```sh
python3 scripts/build_site.py /tmp/chandler-explorer
python3 -m http.server 8000 --directory /tmp/chandler-explorer
```
