# Florida HIV Data Explorer

An interactive Streamlit app that maps county-level HIV surveillance data for Florida's 67 counties and flags counties whose rates are statistically higher or lower than the rest of the state.

It is for anyone who wants a quick look at how HIV diagnoses and prevalence vary across Florida, such as public health students and analysts. It is a learning project built on public CDC data, not an official public health tool.

![County map of HIV diagnosis rates beside the top 10 counties](docs/Screenshot-1.png)
![Map and table of counties compared with the rest of Florida](docs/Screenshot-2.png)

**Live app:** [fl-hiv-explorer on Streamlit Cloud](https://fl-hiv-explorer-gfr4hwqcony2pvkuuruenn.streamlit.app/)

## What it shows
The app includes a county map with a metric selector, a top-10 bar chart, and a map and table comparing each county with the rest of the state.

## Data
* [CDC NCHHSTP AtlasPlus](https://gis.cdc.gov/grasp/nchhstpatlas/tables.html), exported 18 December 2026, year 2024, ages 13 and older.
* Indicators: HIV diagnoses (new in 2024) and HIV prevalence.
* County boundaries: US Census shapes, from the [Plotly datasets repository](https://github.com/plotly/datasets/blob/master/geojson-counties-fips.json).
* 21 counties have diagnosis counts suppressed, and 3 have zero cases with no published rate.


## Methods
* Counties are joined to boundaries on the 5-character FIPS code, with a check that all 67 match.
* Suppressed values are kept as missing and drawn in gray; they are never filled in.
* Each county is compared with all other tested counties using a two-proportion z-test, with Benjamini-Hochberg correction at 0.05.

## Limitations
* CDC flags 2024 prevalence as based on preliminary death data.
* Small counties with prisons can top the rate ranking, because people in custody are counted at the facility's address. Union County hosts Union Correctional Institution and the Reception and Medical Center, and a [2020 Orlando Sentinel estimate](https://www.pressreader.com/usa/orlando-sentinel/20200106/281539407886830) put prisoners at nearly a third of its population. Hamilton County hosts Hamilton Correctional Institution, with a capacity of about 2,800 against 12,308 residents aged 13 and over in this dataset.
* The z-test's normal approximation is weak for small counts; one county is labelled "Lower" on zero cases.
* The comparison group leaves out the suppressed counties, so it is not quite "the rest of Florida".
* Rates are not adjusted for age or other demographics.
* Statistically significant does not mean large: 60 of 67 prevalence tests are significant, mostly because populations are large.

## Run it locally

You need Python 3.12 and git.

```bash
git clone https://github.com/melodyyunghsin/fl-hiv-explorer
cd fl-hiv-explorer
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens in your browser at http://localhost:8501. The data files are included in the repository, so no downloads or API keys are needed.