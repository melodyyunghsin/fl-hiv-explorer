import pandas as pd
import plotly.express as px
import streamlit as st

DATA_PATH = "data/atlasplus_fl_hiv_2024.csv"
TOP_N = 10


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


st.title("Florida HIV Data Explorer")

df = load_data(DATA_PATH)

# Sidebar: what to look at
indicator = st.sidebar.selectbox("Indicator", df["Indicator"].unique())
measure = st.sidebar.radio("Measure", ["Cases", "Rate per 100000"])

# Rows for the chosen indicator only (should be 67)
selected = df[df["Indicator"] == indicator]

# Top counties
top = selected.nlargest(TOP_N, measure)
fig = px.bar(
    top, 
    x=measure, 
    y="County", 
    orientation="h", 
    title=f"Top {TOP_N} Counties by {measure} for {indicator}")
fig.update_yaxes(autorange="reversed")
st.plotly_chart(fig)
st.caption(f"Data source: [CDC AtlasPlus](https://gis.cdc.gov/grasp/nchhstpatlas/tables.html) (Florida, 2024, ages 13 and older)")