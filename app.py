import geopandas as gpd
import pandas as pd
import plotly.express as px
import streamlit as st

DATA_PATH = "data/atlasplus_fl_hiv_2024.csv"
COUNTIES_PATH = "data/us_counties.geojson"
FL_STATE_FIPS = "12"
TOP_N = 10

st.set_page_config(page_title="Florida HIV Data Explorer", layout="wide")


@st.cache_data
def load_data(path):
    """Read the CDC AtlasPlus export into a clean DataFrame."""
    df = pd.read_csv(
        path,
        skiprows=9,
        dtype={"FIPS": str},
        thousands=",",
        na_values=["Data suppressed", "Data not available"],
    )
    return df


@st.cache_data
def load_counties(path):
    """Read US county boundaries and keep only Florida's."""
    gdf = gpd.read_file(path)
    gdf = gdf[gdf["STATE"] == FL_STATE_FIPS]
    # 2-digit state code + 3-digit county code = the 5-character FIPS in the CSV
    gdf["FIPS"] = gdf["STATE"] + gdf["COUNTY"]
    return gdf[["FIPS", "geometry"]]


st.title("Florida HIV Data Explorer")

df = load_data(DATA_PATH)

# Sidebar: what to look at
indicator = st.sidebar.selectbox("Indicator", df["Indicator"].unique())
# Rate comes first so the map opens on a population-adjusted value
measure = st.sidebar.radio("Measure", ["Rate per 100000", "Cases"])

# Rows for the chosen indicator only (should be 67)
selected = df[df["Indicator"] == indicator]
counties = load_counties(COUNTIES_PATH)

# One row per Florida county: shape + the chosen indicator's numbers
merged = counties.merge(selected, on="FIPS", how="left")

# Stop with a clear message if the join is not exactly 67 matched counties
# A left join always keeps all 67 shapes, so also count rows that found no data
unmatched = merged["County"].isna().sum()
if len(merged) != 67 or unmatched > 0:
    st.error(
        f"County join failed: {len(merged)} rows, {unmatched} with no data "
        "(expected 67 rows and 0 unmatched)."
    )
    st.stop()

# Map: FIPS becomes the index so Plotly can match rows to shapes
merged = merged.set_index("FIPS")
missing = merged[merged[measure].isna()]

fig_map = px.choropleth_map(
    merged,
    geojson=merged.geometry,
    locations=merged.index,
    color=measure,
    hover_name="County",
    hover_data={"Cases": ":,", "Rate per 100000": True, "Population": ":,"},
    color_continuous_scale="Reds",
    center={"lat": 27.8, "lon": -83.8},
    zoom=4.8,
    height=500,
    title=f"{indicator} - {measure}",
)

# Counties with no published value, drawn in gray on top
if len(missing) > 0:
    gray = px.choropleth_map(
        missing,
        geojson=missing.geometry,
        locations=missing.index,
        hover_name="County",
        color_discrete_sequence=["lightgray"],
    )
    fig_map.add_traces(gray.data)

fig_map.update_layout(showlegend=False, margin={"l": 0, "r": 0, "t": 40, "b": 0})

# Top counties
top = selected.nlargest(TOP_N, measure)
fig = px.bar(
    top,
    x=measure,
    y="County",
    orientation="h",
    title=f"Top {TOP_N} Counties by {measure} for {indicator}",
)
fig.update_yaxes(autorange="reversed")

col_map, col_chart = st.columns([3, 2])

with col_map:
    st.plotly_chart(fig_map)
    if len(missing) > 0:
        st.caption(
            f"Gray: {len(missing)} counties with no published value. CDC withholds "
            "counts of 1 to 4 to protect privacy, and reports no rate for counties "
            "with zero cases."
        )
    else:
        st.caption("All 67 counties have a published value.")

with col_chart:
    st.plotly_chart(fig)

st.caption("Data source: [CDC AtlasPlus](https://gis.cdc.gov/grasp/nchhstpatlas/tables.html) (Florida, 2024, ages 13 and older)")
