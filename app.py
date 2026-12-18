import anthropic
import geopandas as gpd
import pandas as pd
import plotly.express as px
import streamlit as st
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportions_ztest
from streamlit.errors import StreamlitSecretNotFoundError

DATA_PATH = "data/atlasplus_fl_hiv_2024.csv"
COUNTIES_PATH = "data/us_counties.geojson"
FL_STATE_FIPS = "12"
TOP_N = 10
ALPHA = 0.05
MODEL = "claude-opus-5-5"
SYSTEM_PROMPT = (
    "You are the assistant inside the Florida HIV Data Explorer, a Streamlit app that "
    "maps 2024 county-level HIV diagnoses and HIV prevalence for Florida, using data "
    "from CDC AtlasPlus. Answer questions about HIV surveillance data briefly and in "
    "plain language. You cannot look up the app's numbers yet, so do not state figures "
    "for specific counties; say that you cannot see the data instead."
)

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


def compare_to_rest(data):
    """Test each county's proportion against all other tested counties combined."""
    # Counties with a suppressed count cannot be tested
    tested = data.dropna(subset=["Cases"]).copy()
    total_cases = tested["Cases"].sum()
    total_pop = tested["Population"].sum()

    z_scores = []
    p_values = []
    for cases, pop in zip(tested["Cases"], tested["Population"]):
        # First value is this county, second is the rest of the state
        z, p = proportions_ztest(
            count=[cases, total_cases - cases],
            nobs=[pop, total_pop - pop],
        )
        z_scores.append(z)
        p_values.append(p)

    tested["z"] = z_scores
    tested["p_value"] = p_values

    # Benjamini-Hochberg correction across all the tests
    reject, p_adjusted, _, _ = multipletests(tested["p_value"], alpha=ALPHA, method="fdr_bh")
    tested["p_adjusted"] = p_adjusted

    # Label each county
    tested["Result"] = "Not significant"
    tested.loc[reject & (tested["z"] > 0), "Result"] = "Higher"
    tested.loc[reject & (tested["z"] < 0), "Result"] = "Lower"
    return tested


def get_merged(indicator):
    """One row per Florida county, indexed by FIPS: shape + the indicator's numbers."""
    df = load_data(DATA_PATH)
    counties = load_counties(COUNTIES_PATH)

    # Rows for the chosen indicator only (should be 67)
    selected = df[df["Indicator"] == indicator]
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

    # FIPS becomes the index so Plotly can match rows to shapes
    return merged.set_index("FIPS")


def make_map(indicator, measure):
    """Choropleth of one measure, with unpublished counties in gray."""
    merged = get_merged(indicator)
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
    return fig_map


def top_counties(indicator, measure, n=TOP_N):
    """The n counties with the highest value. Counties with no value are skipped."""
    df = load_data(DATA_PATH)
    selected = df[df["Indicator"] == indicator]
    return selected.nlargest(n, measure)


st.title("Florida HIV Data Explorer")

df = load_data(DATA_PATH)

# Sidebar: what to look at
indicator = st.sidebar.selectbox("Indicator", df["Indicator"].unique())
# Rate comes first so the map opens on a population-adjusted value
measure = st.sidebar.radio("Measure", ["Rate per 100000", "Cases"])

# The statistics below need the chosen indicator's rows and the joined counties
selected = df[df["Indicator"] == indicator]
merged = get_merged(indicator)
missing = merged[merged[measure].isna()]

fig_map = make_map(indicator, measure)

# Top counties
top = top_counties(indicator, measure)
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
    st.plotly_chart(fig_map, config={"scrollZoom": False})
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

st.caption(
    "Data source: [CDC AtlasPlus](https://gis.cdc.gov/grasp/nchhstpatlas/tables.html) "
    "(Florida, 2024, ages 13 and older)"
)

st.subheader("Counties compared with the rest of Florida")

results = compare_to_rest(selected)

# Every county gets a label, including the ones that could not be tested
result_map = merged.join(results.set_index("FIPS")[["z", "p_adjusted", "Result"]])
result_map["Result"] = result_map["Result"].fillna("Not tested")

fig_result = px.choropleth_map(
    result_map,
    geojson=result_map.geometry,
    locations=result_map.index,
    color="Result",
    color_discrete_map={
        "Higher": "#d73027",
        "Lower": "#4575b4",
        "Not significant": "#ffffbf",
        "Not tested": "lightgray",
    },
    category_orders={"Result": ["Higher", "Lower", "Not significant", "Not tested"]},
    hover_name="County",
    hover_data={"Cases": ":,", "Rate per 100000": True, "z": ":.2f", "p_adjusted": ":.3g"},
    center={"lat": 27.8, "lon": -83.8},
    zoom=4.8,
    height=500,
    title=f"{indicator}: each county vs the rest of Florida",
)
fig_result.update_layout(margin={"l": 0, "r": 0, "t": 40, "b": 0})

# Say how many counties were left out, or that none were
untested = len(result_map) - len(results)
if untested > 0:
    untested_note = (
        f"{untested} counties could not be tested because CDC suppressed their counts."
    )
else:
    untested_note = "All 67 counties were tested."

col_result, col_notes = st.columns([3, 2])

with col_result:
    st.plotly_chart(fig_result, config={"scrollZoom": False})

with col_notes:
    st.markdown(
        f"""
**How to read this map**

- Each county is compared with all other tested counties combined, using a
  two-proportion z-test on cases and population.
- The p-values are adjusted with the Benjamini-Hochberg method, and a county
  is labelled Higher or Lower when its adjusted p-value is below {ALPHA}.
- {untested_note}
"""
    )

table_columns = [
    "County",
    "Cases",
    "Population",
    "Rate per 100000",
    "z",
    "p_adjusted",
    "Result",
]
st.dataframe(
    results[table_columns].sort_values("z", ascending=False),
    hide_index=True,
    column_config={
        "z": st.column_config.NumberColumn(format="%.2f"),
        "p_adjusted": st.column_config.NumberColumn(format="%.2e"),
    },
)

st.subheader("Ask about the data")

# Without a key the rest of the page still works; only the chat is switched off
# Streamlit raises one error if there is no secrets file and another if the key is absent
try:
    api_key = st.secrets["ANTHROPIC_API_KEY"]
except (KeyError, StreamlitSecretNotFoundError):
    st.info("The chat is unavailable because no API key is configured.")
    st.stop()

client = anthropic.Anthropic(api_key=api_key)

# The conversation survives reruns only in session_state
if "messages" not in st.session_state:
    st.session_state.messages = []

# Redraw the conversation so far
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

question = st.chat_input("Ask a question about Florida HIV data")
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Thinking..."):
                # The API keeps no memory, so the whole conversation is sent each time
                response = client.beta.messages.create(
                    model=MODEL,
                    max_tokens=16000,
                    system=SYSTEM_PROMPT,
                    messages=st.session_state.messages,
                    # If a safety check declines the request, retry on another model
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
        except anthropic.APIError as error:
            st.error(f"The assistant is unavailable right now ({type(error).__name__}).")
            st.stop()

        if response.stop_reason == "refusal":
            answer = "Sorry, I can't answer that question."
        else:
            # The reply is a list of blocks; keep only the text ones
            answer = "".join(
                block.text for block in response.content if block.type == "text"
            )
        st.markdown(answer)

    st.session_state.messages.append({"role": "assistant", "content": answer})