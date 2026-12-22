
import streamlit as st
import mysql.connector
import pandas as pd
import plotly.express as px

from datetime import timedelta


# ==========================================
# 1. STREAMLIT PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Urban Records Analytics",
    page_icon="📊",
    layout="wide"
)


# ==========================================
# 2. MYSQL DATABASE CONFIGURATION
# ==========================================

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "MKK_Raiden03",
    "database": "urban_db"
}


# ==========================================
# 3. MYSQL CONNECTION
# ==========================================

def create_connection():

    return mysql.connector.connect(**DB_CONFIG)


# ==========================================
# 4. EXECUTE SQL AND FETCH DATA
# ==========================================

def fetch_data(query, params=None):

    conn = create_connection()

    cursor = conn.cursor(dictionary=True)

    try:

        cursor.execute(query, params or ())

        records = cursor.fetchall()

        return pd.DataFrame(records)

    finally:

        cursor.close()
        conn.close()


# ==========================================
# 5. LOAD FILTER OPTIONS FROM MYSQL
# ==========================================

@st.cache_data(ttl=300)
def get_filter_options():

    conn = create_connection()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            SELECT
                MIN(DATE(created_date)),
                MAX(DATE(created_date))
            FROM urban_records
        """)

        min_date, max_date = cursor.fetchone()

        cursor.execute("""
            SELECT DISTINCT borough
            FROM urban_records
            WHERE borough IS NOT NULL
            ORDER BY borough
        """)

        boroughs = [row[0] for row in cursor.fetchall()]

        cursor.execute("""
            SELECT DISTINCT complaint_type
            FROM urban_records
            WHERE complaint_type IS NOT NULL
            ORDER BY complaint_type
        """)

        complaint_types = [
            row[0] for row in cursor.fetchall()
        ]

        return min_date, max_date, boroughs, complaint_types

    finally:

        cursor.close()
        conn.close()


# ==========================================
# 6. LOAD FILTERED RECORDS
# ==========================================

@st.cache_data(ttl=300, show_spinner="Fetching records from MySQL...")

def load_filtered_data(
    start_date,
    end_date,
    selected_boroughs,
    selected_complaints
):

    query = """
        SELECT *
        FROM urban_records
        WHERE created_date >= %s
        AND created_date < %s
    """

    params = [
        start_date,
        end_date + timedelta(days=1)
    ]

    if selected_boroughs:

        placeholders = ", ".join(
            ["%s"] * len(selected_boroughs)
        )

        query += f" AND borough IN ({placeholders})"

        params.extend(selected_boroughs)

    if selected_complaints:

        placeholders = ", ".join(
            ["%s"] * len(selected_complaints)
        )

        query += f" AND complaint_type IN ({placeholders})"

        params.extend(selected_complaints)

    query += " ORDER BY created_date DESC"

    df = fetch_data(query, tuple(params))

    # Convert date columns
    df["created_date"] = pd.to_datetime(
        df["created_date"],
        errors="coerce"
    )

    df["closed_date"] = pd.to_datetime(
        df["closed_date"],
        errors="coerce"
    )

    # Convert numeric columns
    for column in [
        "resolution_hours",
        "latitude",
        "longitude"
    ]:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    return df


# ==========================================
# 7. PAGE TITLE
# ==========================================

st.title("Urban Records Analytics Dashboard")

st.markdown(
    "Analyze urban service requests, agency workload, "
    "resolution durations and geographical complaint patterns."
)

st.divider()


# ==========================================
# 8. LOAD FILTER OPTIONS
# ==========================================

try:

    min_date, max_date, borough_options, complaint_options = (
        get_filter_options()
    )

except Exception as e:

    st.error(
        "Unable to connect to MySQL or retrieve filter options."
    )

    st.code(str(e))

    st.info(
        "Check your MySQL server, database name, username and password."
    )

    st.stop()


if min_date is None or max_date is None:

    st.warning("No records are available in urban_records.")

    st.stop()


# ==========================================
# 9. SIDEBAR FILTERS
# ==========================================

st.sidebar.title("Dashboard Navigation")

page = st.sidebar.radio(
    "Select Analysis Page",
    [
        "Overview",
        "Request Analysis",
        "Resolution Analysis",
        "Geography & Closure",
        "Data Preview"
    ]
)

st.sidebar.divider()

st.sidebar.header("Data Filters")

date_range = st.sidebar.date_input(
    "Created Date Range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

selected_boroughs = st.sidebar.multiselect(
    "Select Borough",
    options=borough_options,
    default=[]
)

selected_complaints = st.sidebar.multiselect(
    "Select Complaint Type",
    options=complaint_options,
    default=[]
)

st.sidebar.caption(
    "Leave borough and complaint filters empty to include all values."
)


# ==========================================
# 10. VALIDATE DATE FILTER
# ==========================================

if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:

    st.warning("Please select both a start date and an end date.")

    st.stop()

start_date, end_date = date_range

if start_date > end_date:

    st.error("Start date cannot be after end date.")

    st.stop()


# ==========================================
# 11. FETCH FILTERED DATA
# ==========================================

try:

    df = load_filtered_data(
        start_date,
        end_date,
        tuple(selected_boroughs),
        tuple(selected_complaints)
    )

except Exception as e:

    st.error("Unable to fetch filtered records from MySQL.")

    st.code(str(e))

    st.stop()


# ==========================================
# 12. EMPTY DATA HANDLING
# ==========================================

if df.empty:

    st.warning(
        "No records found for the selected filters. "
        "Please change your date range or filter selection."
    )

    st.stop()


# ==========================================
# 13. COMMON DATA PREPARATION
# ==========================================

monthly = (
    df.dropna(subset=["created_date"])
    .assign(
        month=lambda x: x["created_date"].dt.to_period("M").astype(str)
    )
    .groupby("month")
    .size()
    .reset_index(name="total_requests")
)

df["is_closed"] = df["closed_date"].notna()

valid_resolution = df.loc[
    df["resolution_hours"].notna()
    & (df["resolution_hours"] >= 0),
    "resolution_hours"
]

total_requests = df["unique_key"].nunique()

total_rows = len(df)

closed_requests = int(df["is_closed"].sum())

open_requests = total_rows - closed_requests

closure_rate = (
    closed_requests / total_rows * 100
    if total_rows > 0 else 0
)

median_resolution = (
    valid_resolution.median()
    if not valid_resolution.empty else None
)

over_72_count = int(
    (valid_resolution > 72).sum()
)

over_72_percentage = (
    over_72_count / len(valid_resolution) * 100
    if len(valid_resolution) > 0 else None
)


# ==========================================
# 14. COMMON FILTER INFORMATION
# ==========================================

st.caption(
    f"Showing {total_rows:,} filtered rows | "
    f"{total_requests:,} distinct requests"
)




# ==========================================
# 15. FIVE DASHBOARD KPIs
# ==========================================

st.subheader("Dashboard KPIs")

col1, col2, col3, col4, col5 = st.columns(5)

col1.metric(
    "Total Requests",
    f"{total_requests:,}"
)

col2.metric(
    "Recorded Closure",
    f"{closure_rate:.2f}%"
)

col3.metric(
    "Open Requests",
    f"{open_requests:,}"
)

col4.metric(
    "Median Resolution",
    (
        f"{median_resolution:.2f} hrs"
        if median_resolution is not None
        else "N/A"
    )
)

col5.metric(
    "Over 72 Hours",
    (
        f"{over_72_percentage:.2f}%"
        if over_72_percentage is not None
        else "N/A"
    )
)

st.divider()


# ==========================================
# 16. OVERVIEW PAGE
# ==========================================

if page == "Overview":

    st.header("Overall Analysis")

    st.write(
        "Summary of urban complaints based on the selected filters."
    )

    col1, col2 = st.columns(2)

    # Monthly trend
    with col1:

        st.subheader("Monthly Request Trend")

        if not monthly.empty:

            fig = px.line(
                monthly,
                x="month",
                y="total_requests",
                markers=True,
                title="Monthly Complaint Volume"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

        else:

            st.info("No monthly data available.")

    # Top complaint categories
    with col2:

        st.subheader("Top 10 Complaint Categories")

        top_categories = (
            df.dropna(subset=["complaint_type"])
            .groupby("complaint_type")
            .size()
            .reset_index(name="total_requests")
            .sort_values(
                "total_requests",
                ascending=False
            )
            .head(10)
        )

        if not top_categories.empty:

            fig = px.bar(
                top_categories.sort_values("total_requests"),
                x="total_requests",
                y="complaint_type",
                orientation="h",
                title="Top Complaint Categories"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

        else:

            st.info("No complaint categories available.")

    # Borough summary
    st.subheader("Request Volume By Borough")

    borough_summary = (
        df.dropna(subset=["borough"])
        .groupby("borough")
        .size()
        .reset_index(name="total_requests")
        .sort_values("total_requests", ascending=False)
    )

    if not borough_summary.empty:

        fig = px.bar(
            borough_summary,
            x="borough",
            y="total_requests",
            color="borough",
            title="Borough-wise Request Volume"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    else:

        st.info("No borough data available.")


# ==========================================
# 17. REQUEST ANALYSIS PAGE
# ==========================================

elif page == "Request Analysis":

    st.header("Request Analysis")

    # Task 1
    st.subheader("1. Total Distinct Request Volume")

    st.metric(
        "Distinct Request Identifiers",
        f"{total_requests:,}"
    )

    # Task 2
    st.subheader("2. Top 10 Complaint Categories")

    top10 = (
        df.dropna(subset=["complaint_type"])
        .groupby("complaint_type")
        .size()
        .reset_index(name="complaint_count")
        .sort_values("complaint_count", ascending=False)
        .head(10)
    )

    st.dataframe(
        top10,
        use_container_width=True,
        hide_index=True
    )

    # Task 3
    st.subheader("3. Agency Workload Distribution")

    agency_workload = (
        df.dropna(subset=["agency"])
        .groupby("agency")
        .size()
        .reset_index(name="total_requests")
        .sort_values("total_requests", ascending=False)
    )

    if not agency_workload.empty:

        fig = px.bar(
            agency_workload,
            x="agency",
            y="total_requests",
            color="agency",
            title="Agency Workload"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.dataframe(
            agency_workload,
            use_container_width=True,
            hide_index=True
        )

    # Task 4
    st.subheader("4. Request Volume By Borough")

    borough_summary = (
        df.dropna(subset=["borough"])
        .groupby("borough")
        .size()
        .reset_index(name="total_requests")
        .sort_values("total_requests", ascending=False)
    )

    st.dataframe(
        borough_summary,
        use_container_width=True,
        hide_index=True
    )

    # Task 5
    st.subheader("5. Monthly Request Trend")

    st.dataframe(
        monthly,
        use_container_width=True,
        hide_index=True
    )

    # Task 6
    st.subheader("6. Demand By Weekday And Hour")

    if (
        "created_weekday" in df.columns
        and "created_hour" in df.columns
    ):

        weekday_order = [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday"
        ]

        weekday_data = df.dropna(
            subset=["created_weekday", "created_hour"]
        ).copy()

        weekday_data["created_hour"] = pd.to_numeric(
            weekday_data["created_hour"],
            errors="coerce"
        )

        weekday_data = weekday_data.dropna(
            subset=["created_hour"]
        )

        weekday_data = weekday_data[
            weekday_data["created_hour"].between(0, 23)
        ]

        weekday_summary = (
            weekday_data.groupby(
                ["created_weekday", "created_hour"]
            )
            .size()
            .reset_index(name="total_requests")
        )

        if not weekday_summary.empty:

            weekday_pivot = weekday_summary.pivot(
                index="created_weekday",
                columns="created_hour",
                values="total_requests"
            ).reindex(weekday_order)

            fig = px.imshow(
                weekday_pivot,
                labels={
                    "x": "Hour",
                    "y": "Weekday",
                    "color": "Requests"
                },
                title="Weekday And Hour Demand Heatmap",
                aspect="auto",
                color_continuous_scale="Blues"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

        else:

            st.info("No weekday/hour data available.")

    # Task 7
    st.subheader("7. Request Status Distribution")

    status_summary = (
        df.dropna(subset=["status"])
        .groupby("status")
        .size()
        .reset_index(name="total_requests")
        .sort_values("total_requests", ascending=False)
    )

    if not status_summary.empty:

        fig = px.pie(
            status_summary,
            names="status",
            values="total_requests",
            title="Request Status Distribution",
            hole=0.4
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.dataframe(
            status_summary,
            use_container_width=True,
            hide_index=True
        )


# ==========================================
# 18. RESOLUTION ANALYSIS PAGE
# ==========================================

elif page == "Resolution Analysis":

    st.header("Resolution Analysis")

    if valid_resolution.empty:

        st.warning(
            "No valid resolution durations are available "
            "for the selected filters."
        )

    else:

        # Task 8
        st.subheader("8. Descriptive Statistics")

        stats = valid_resolution.describe().to_frame(
            name="resolution_hours"
        )

        stats.index.name = "statistic"

        st.dataframe(
            stats,
            use_container_width=True
        )

        # Task 9
        st.subheader(
            "9. Median Resolution By Complaint Category"
        )

        category_median = (
            df[
                df["resolution_hours"].notna()
                & (df["resolution_hours"] >= 0)
            ]
            .dropna(subset=["complaint_type"])
            .groupby("complaint_type")["resolution_hours"]
            .median()
            .reset_index()
            .rename(
                columns={
                    "resolution_hours": "median_resolution_hours"
                }
            )
            .sort_values(
                "median_resolution_hours",
                ascending=False
            )
        )

        if not category_median.empty:

            fig = px.bar(
                category_median.head(15),
                x="median_resolution_hours",
                y="complaint_type",
                orientation="h",
                title="15 Categories With Highest Median Resolution",
                color="median_resolution_hours"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

            st.dataframe(
                category_median,
                use_container_width=True,
                hide_index=True
            )

        # Task 10
        st.subheader("10. Median Resolution By Agency")

        agency_median = (
            df[
                df["resolution_hours"].notna()
                & (df["resolution_hours"] >= 0)
            ]
            .dropna(subset=["agency"])
            .groupby("agency")["resolution_hours"]
            .median()
            .reset_index()
            .rename(
                columns={
                    "resolution_hours": "median_resolution_hours"
                }
            )
            .sort_values(
                "median_resolution_hours",
                ascending=False
            )
        )

        if not agency_median.empty:

            fig = px.bar(
                agency_median,
                x="agency",
                y="median_resolution_hours",
                color="agency",
                title="Median Resolution By Agency"
            )

            st.plotly_chart(
                fig,
                use_container_width=True
            )

            st.dataframe(
                agency_median,
                use_container_width=True,
                hide_index=True
            )

        # Task 11
        st.subheader("11. IQR-Based Outlier Investigation")

        q1 = valid_resolution.quantile(0.25)

        q3 = valid_resolution.quantile(0.75)

        iqr = q3 - q1

        lower_bound = q1 - (1.5 * iqr)

        upper_bound = q3 + (1.5 * iqr)

        lower_outliers = int(
            (valid_resolution < lower_bound).sum()
        )

        upper_outliers = int(
            (valid_resolution > upper_bound).sum()
        )

        outlier_summary = pd.DataFrame({
            "Metric": [
                "Q1",
                "Q3",
                "IQR",
                "Lower Bound",
                "Upper Bound",
                "Lower Outliers",
                "Upper Outliers"
            ],

            "Value": [
                q1,
                q3,
                iqr,
                lower_bound,
                upper_bound,
                lower_outliers,
                upper_outliers
            ]
        })

        st.dataframe(
            outlier_summary,
            use_container_width=True,
            hide_index=True
        )

        fig = px.box(
            df[
                df["resolution_hours"].notna()
                & (df["resolution_hours"] >= 0)
            ],
            y="resolution_hours",
            title="Resolution Hours - Box Plot",
            points="outliers"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        # Task 12
        st.subheader(
            "12. Resolution-Time Skewness And Distribution"
        )

        skewness = valid_resolution.skew()

        col1, col2 = st.columns(2)

        col1.metric(
            "Resolution Skewness",
            f"{skewness:.4f}"
        )

        if skewness > 0:

            interpretation = "Right-skewed distribution"

        elif skewness < 0:

            interpretation = "Left-skewed distribution"

        else:

            interpretation = "Approximately symmetrical"

        col2.metric(
            "Distribution",
            interpretation
        )

        fig = px.histogram(
            x=valid_resolution,
            nbins=50,
            title="Resolution Hours Distribution",
            labels={"x": "Resolution Hours"}
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        # Duration buckets
        duration_buckets = pd.cut(
            valid_resolution,
            bins=[0, 1, 4, 24, 72, float("inf")],
            labels=[
                "0-1 Hours",
                "1-4 Hours",
                "4-24 Hours",
                "24-72 Hours",
                "Above 72 Hours"
            ],
            include_lowest=True
        )

        distribution = (
            duration_buckets.value_counts(sort=False)
            .reset_index()
        )

        distribution.columns = [
            "resolution_range",
            "total_requests"
        ]

        st.dataframe(
            distribution,
            use_container_width=True,
            hide_index=True
        )

        # Task 15
        st.subheader(
            "15. High Volume And Long Resolution Categories"
        )

        category_counts = (
            df.dropna(subset=["complaint_type"])
            .groupby("complaint_type")
            .size()
            .rename("request_count")
        )

        overall_median = valid_resolution.median()

        average_volume = category_counts.mean()

        high_volume_long = category_counts.to_frame().join(
            category_median.set_index("complaint_type")
        )

        high_volume_long = high_volume_long[
            (high_volume_long["request_count"] > average_volume)
            &
            (
                high_volume_long["median_resolution_hours"]
                > overall_median
            )
        ].reset_index()

        high_volume_long = high_volume_long.sort_values(
            "request_count",
            ascending=False
        )

        if not high_volume_long.empty:

            st.dataframe(
                high_volume_long,
                use_container_width=True,
                hide_index=True
            )

        else:

            st.info(
                "No categories meet both high-volume and "
                "long-median-resolution conditions."
            )



# ==========================================
# 19. GEOGRAPHY AND CLOSURE PAGE
# ==========================================

elif page == "Geography & Closure":

    st.header("Geography And Closure Analysis")

    # Task 13
    st.subheader("13. Geographic Complaint Concentration")

    geo_df = df.dropna(
        subset=["latitude", "longitude"]
    ).copy()

    # Keep only valid geographical coordinates
    geo_df = geo_df[
        geo_df["latitude"].between(-90, 90)
        & geo_df["longitude"].between(-180, 180)
    ]

    if not geo_df.empty:

        # Group nearby coordinates
        geo_summary = (
            geo_df.assign(
                latitude_group=geo_df["latitude"].round(3),
                longitude_group=geo_df["longitude"].round(3)
            )
            .groupby(
                ["borough", "latitude_group", "longitude_group"],
                dropna=False
            )
            .size()
            .reset_index(name="total_requests")
            .sort_values(
                "total_requests",
                ascending=False
            )
        )

        st.dataframe(
            geo_summary.head(20),
            use_container_width=True,
            hide_index=True
        )

        # Plot geographic hotspots
        map_df = geo_summary.head(500)

        fig = px.scatter_map(
        map_df,
        lat="latitude_group",
        lon="longitude_group",
        size="total_requests",
        color="borough",
        hover_name="borough",
        hover_data=["total_requests"],
        zoom=8,
        title="Geographic Complaint Hotspots",
        map_style="open-street-map"
)

        fig.update_layout(
            height=600,
            margin=dict(l=0, r=0, t=50, b=0)
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

    else:

        st.info(
            "No usable latitude and longitude records "
            "are available. Use borough-level summaries instead."
        )

        borough_geo = (
            df.dropna(subset=["borough"])
            .groupby("borough")
            .size()
            .reset_index(name="total_requests")
            .sort_values("total_requests", ascending=False)
        )

        st.dataframe(
            borough_geo,
            use_container_width=True,
            hide_index=True
        )

    # Task 14
    st.subheader("14. Recorded Closure-Rate Comparison")

    closure_summary = (
        df.dropna(subset=["agency"])
        .groupby("agency")
        .agg(
            total_requests=("unique_key", "size"),
            recorded_closed=("is_closed", "sum")
        )
        .reset_index()
    )

    closure_summary["open_requests"] = (
        closure_summary["total_requests"]
        - closure_summary["recorded_closed"]
    )

    closure_summary["closure_rate_percentage"] = (
        closure_summary["recorded_closed"]
        / closure_summary["total_requests"]
        * 100
    ).round(2)

    closure_summary = closure_summary.sort_values(
        "closure_rate_percentage",
        ascending=False
    )

    if not closure_summary.empty:

        fig = px.bar(
            closure_summary,
            x="agency",
            y="closure_rate_percentage",
            color="agency",
            title="Recorded Closure Rate By Agency",
            labels={
                "closure_rate_percentage": "Closure Rate (%)"
            }
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.dataframe(
            closure_summary,
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No agency closure data available.")


# ==========================================
# 20. DATA PREVIEW PAGE
# ==========================================

elif page == "Data Preview":

    st.header("Filtered Urban Records")

    st.write(
        "Preview of records fetched from MySQL "
        "based on the selected dashboard filters."
    )

    col1, col2 = st.columns(2)

    col1.metric(
        "Filtered Rows",
        f"{len(df):,}"
    )

    col2.metric(
        "Distinct Request IDs",
        f"{df['unique_key'].nunique():,}"
    )

    # Display first 100 records
    st.subheader("Record Preview")

    st.dataframe(
        df.head(100),
        use_container_width=True,
        hide_index=True
    )

    # Download filtered records
    csv_data = df.to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        label="Download Filtered Records CSV",
        data=csv_data,
        file_name="filtered_urban_records.csv",
        mime="text/csv"
    )

    # Dataset information
    st.subheader("Dataset Information")

    col1, col2 = st.columns(2)

    col1.write("**Dataset Shape**")

    col1.write(df.shape)

    col2.write("**Missing Values**")

    missing_values = (
        df.isnull()
        .sum()
        .reset_index()
    )

    missing_values.columns = [
        "column_name",
        "missing_count"
    ]

    col2.dataframe(
        missing_values,
        use_container_width=True,
        hide_index=True
    )


# ==========================================
# 21. FOOTER
# ==========================================

st.divider()

st.caption(
    "Urban Records Analytics | "
    "Data Source: MySQL - urban_db | "
    "Built using Python, Pandas, Plotly and Streamlit"
)
