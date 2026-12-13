# NIFTY Settlement Levels

A small Streamlit app that extracts option settlement prices from an uploaded CSV.

## Mapping and filter

- CE (call) rows put their settlement price in **Put Levels**.
- PE (put) rows put their settlement price in **Call Levels**.
- The default settlement-price range is 40 through 400, inclusive. Adjust the inputs in the app as needed.
- The input must include `Date`, `Expiry Date`, `Option Type`, `Strike Price`, and `Settlement Price` columns.

## Run locally

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Upload a CSV in the browser page, review the matching rows, then download the result as `settlement_levels.csv`.

## Deploy from GitHub

Push `app.py`, `requirements.txt`, and this README to a GitHub repository. In Streamlit Community Cloud, create an app from that repository and set the app file path to `app.py`.

The repository also includes `settlement_levels.py`, a command-line version of the same CSV transformation.
