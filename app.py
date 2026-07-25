

import io
import pandas as pd
import streamlit as st
import plotly.express as px

# ----------------------------------------------------------------------
# Basic page configuration
# ----------------------------------------------------------------------
st.set_page_config(page_title="Railway Platform Assignment System", layout="wide")

# Total number of physical platforms available at the station.
# The system will try each of these, in order, as a fallback.
TOTAL_PLATFORMS = 3


# ----------------------------------------------------------------------
# CORE ENGINE: Greedy Interval Scheduling
# ----------------------------------------------------------------------
def optimize_platform_assignments(df: pd.DataFrame):
    """
    Assigns every train in `df` to a platform using a greedy, departure-time
    based interval scheduling rule.

    Greedy choice rule:
        Process trains in order of EARLIEST departure time first. This is
        the classical greedy strategy for interval scheduling and gives an
        optimal packing when platforms are treated as identical resources.

    Returns:
        result_df       : DataFrame with an added 'AssignedPlatform' column
        conflicts_count : number of trains that could NOT get their
                          preferred platform and had to be re-routed
        delayed_count   : number of trains that could not be seated at all
    """

    # --- Step 1: Convert time columns from text to real datetime objects.
    # This lets us compare "9:15" and "10:00" logically instead of as strings.
    df["ArrivalTime"] = pd.to_datetime(df["ArrivalTime"], format="%H:%M")
    df["DepartureTime"] = pd.to_datetime(df["DepartureTime"], format="%H:%M")

    # --- Step 2: Sort all trains by DepartureTime ascending.
    # This is the GREEDY CHOICE: always consider the train that frees up
    # its platform soonest, which maximizes the number of trains that can
    # ultimately be scheduled without conflict.
    df = df.sort_values(by="DepartureTime").reset_index(drop=True)

    # --- Step 3: Initialize a hash map (Python dict) that tracks, for each
    # platform, the timestamp at which it next becomes free.
    # We start every platform as "free from the beginning of time".
    epoch = pd.Timestamp("1900-01-01 00:00")
    platform_free_at = {p: epoch for p in range(1, TOTAL_PLATFORMS + 1)}

    assigned_platforms = []   # final platform (or "Delayed") for each train
    conflicts_count = 0       # trains that needed a fallback platform
    delayed_count = 0         # trains that got no platform at all

    # --- Step 4: Walk through the sorted trains one at a time.
    for _, train in df.iterrows():
        allocated = False
        preferred = int(train["PreferredPlatform"])

        # Step 4a: Try the train's PREFERRED platform first.
        # A platform is usable if it becomes free at or before this
        # train's arrival time.
        if preferred in platform_free_at and platform_free_at[preferred] <= train["ArrivalTime"]:
            platform_free_at[preferred] = train["DepartureTime"]
            assigned_platforms.append(preferred)
            allocated = True

        # Step 4b: FALLBACK - preferred platform was busy, so scan every
        # other platform in order and grab the first one that is free.
        if not allocated:
            for platform_id in sorted(platform_free_at.keys()):
                if platform_free_at[platform_id] <= train["ArrivalTime"]:
                    platform_free_at[platform_id] = train["DepartureTime"]
                    assigned_platforms.append(platform_id)
                    allocated = True
                    conflicts_count += 1   # this train needed re-routing
                    break

        # Step 4c: RESOURCE EXHAUSTION - every platform is still occupied,
        # so this train cannot be seated and is marked as Delayed.
        if not allocated:
            assigned_platforms.append("Delayed")
            delayed_count += 1

    df["AssignedPlatform"] = assigned_platforms
    return df, conflicts_count, delayed_count


# ----------------------------------------------------------------------
# SIDEBAR: File uploader
# ----------------------------------------------------------------------
st.sidebar.title("Upload Schedule")
st.sidebar.write(
    "Upload a `.txt` file with comma-separated columns:\n\n"
    "`TrainID, TrainName, ArrivalTime, DepartureTime, PreferredPlatform`"
)
uploaded_file = st.sidebar.file_uploader("Choose a schedule file", type=["txt"])

st.title("🚉 Railway Platform Assignment and Conflict Minimization System")

if uploaded_file is not None:
    # Read the uploaded bytes into a Pandas DataFrame.
    raw_text = io.StringIO(uploaded_file.getvalue().decode("utf-8"))
    schedule_df = pd.read_csv(raw_text)

    # Run the greedy scheduling engine on the parsed data.
    result_df, conflicts_count, delayed_count = optimize_platform_assignments(schedule_df.copy())

    total_trains = len(result_df)

    # Efficiency = percentage of trains that were seated (not delayed).
    seated_trains = total_trains - delayed_count
    efficiency = (seated_trains / total_trains * 100) if total_trains > 0 else 0

    # ------------------------------------------------------------------
    # MAIN PAGE: Metric blocks
    # ------------------------------------------------------------------
    col1, col2, col3 = st.columns(3)
    col1.metric("Total Trains Monitored", total_trains)
    col2.metric("Overlaps/Conflicts Resolved", conflicts_count)
    col3.metric("Station Efficiency Rating (%)", f"{efficiency:.1f}%")

    # ------------------------------------------------------------------
    # VISUALIZATION LAYER: Generate each platform's occupancy timeline
    # ------------------------------------------------------------------
    st.subheader("Platform Occupancy Timeline")
    chart_df = result_df.copy()

    # FIX: Convert datetime columns explicitly to string timestamps so Plotly can read them
    chart_df["ArrivalTime"] = chart_df["ArrivalTime"].dt.strftime("%Y-%m-%d %H:%M:%S")
    chart_df["DepartureTime"] = chart_df["DepartureTime"].dt.strftime("%Y-%m-%d %H:%M:%S")
    chart_df["Platform"] = chart_df["AssignedPlatform"].apply(
        lambda p: f"Platform {p}" if p != "Delayed" else "Delayed"
    )
    # Render the corrected interactive timeline
    fig = px.timeline(
        chart_df,
        x_start="ArrivalTime",
        x_end="DepartureTime",
        y="Platform",
        color="TrainName",
        hover_data=["TrainID", "PreferredPlatform"],
        title="Train Occupancy per Platform",
    )
    fig.update_yaxes(autorange="reversed")  # Platform 1 on top
    st.plotly_chart(fig, use_container_width=True)

    # ------------------------------------------------------------------
    # OUTPUT TABLE: final structured assignment result
    # ------------------------------------------------------------------
    st.subheader("Optimized Schedule Output")
    display_df = result_df.copy()
    # Convert datetimes back to simple HH:MM strings for readability.
    display_df["ArrivalTime"] = display_df["ArrivalTime"].dt.strftime("%H:%M")
    display_df["DepartureTime"] = display_df["DepartureTime"].dt.strftime("%H:%M")
    st.dataframe(display_df, use_container_width=True)

else:
    # No file uploaded yet - show a friendly placeholder message.
    st.info("👈 Upload a train schedule `.txt` file from the sidebar to begin.")
