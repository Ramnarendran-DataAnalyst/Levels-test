import io
import math
from decimal import Decimal, ROUND_HALF_UP
from itertools import zip_longest

import pandas as pd
import streamlit as st
from pdf_report import make_pdf_report


st.set_page_config(page_title="NIFTY Settlement Levels", page_icon="📈", layout="wide")
st.title("NIFTY Settlement Levels")
st.write(
    "Upload an options CSV. The app uses the latest date in the file, takes the minimum "
    "settlement price per strike and option type, and displays each level with its strike. "
    "Levels are sorted by settlement price in ascending order."
)

uploaded_file = st.file_uploader("Upload options data (CSV)", type=["csv"])
open_value = st.number_input("Today's opening value", value=25677.0, step=1.0)
min_price, max_price = st.columns(2)
with min_price:
    min_settlement = st.number_input("Minimum settlement price", value=40.0, step=1.0)
with max_price:
    max_settlement = st.number_input("Maximum settlement price", value=400.0, step=1.0)

range_low = open_value - 800
range_high = open_value + 800
st.caption(f"Strike window: {range_low:,.0f} to {range_high:,.0f} (±800 points)")

# The nearest lower 100-point strike is one-step ITM for calls; the nearest
# higher 100-point strike is one-step ITM for puts.
call_itm_strike = math.ceil(open_value / 100) * 100 - 100
put_itm_strike = math.floor(open_value / 100) * 100 + 100
st.subheader("One-step ITM strikes")
call_col, put_col = st.columns(2)
call_col.text_input("Call Level", value=f"{call_itm_strike:.0f}", key="call_level_copy")
put_col.text_input("Put Level", value=f"{put_itm_strike:.0f}", key="put_level_copy")

if min_settlement > max_settlement:
    st.error("The minimum settlement price must be less than or equal to the maximum price.")
elif uploaded_file is not None:
    try:
        source = pd.read_csv(uploaded_file, encoding="utf-8-sig", dtype=str)
        required = {"Date", "Option Type", "Strike Price", "Settlement Price"}
        missing = required.difference(source.columns)
        if missing:
            st.error("Missing required columns: " + ", ".join(sorted(missing)))
        else:
            data = source.copy()
            data["Option Type"] = data["Option Type"].fillna("").str.strip().str.upper()
            data["Date Parsed"] = pd.to_datetime(data["Date"], errors="coerce", dayfirst=True)
            numeric_columns = ["Strike Price", "Settlement Price"]
            if "Open Interest" in data.columns:
                numeric_columns.append("Open Interest")
            for column in numeric_columns:
                data[column] = pd.to_numeric(
                    data[column].fillna("").str.replace(",", "", regex=False).str.strip(),
                    errors="coerce",
                )

            data = data.dropna(subset=["Date Parsed", "Strike Price", "Settlement Price"])
            if data.empty:
                st.info("No dated rows with valid strike and settlement prices were found.")
            else:
                latest_date = data["Date Parsed"].max()
                latest_chain = data[
                    (data["Date Parsed"] == latest_date)
                    & data["Option Type"].isin(["CE", "PE"])
                    & data["Strike Price"].between(range_low, range_high, inclusive="both")
                ].copy()
                data = data[
                    (data["Date Parsed"] == latest_date)
                    & data["Option Type"].isin(["CE", "PE"])
                    & data["Strike Price"].between(range_low, range_high, inclusive="both")
                    & data["Settlement Price"].between(
                        min_settlement, max_settlement, inclusive="both"
                    )
                ]

                # Keep the lowest settlement for each strike and option type.
                minima = data.groupby(["Strike Price", "Option Type"])["Settlement Price"].min()
                def rounded_integer(value):
                    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

                # Keep each settlement value paired with the strike it came from.
                # Requested swapped naming: PE values become Call Levels; CE values become Put Levels.
                call_pairs = [
                    (strike, rounded_integer(value))
                    for (strike, option_type), value in minima.items()
                    if option_type == "PE"
                ]
                put_pairs = [
                    (strike, rounded_integer(value))
                    for (strike, option_type), value in minima.items()
                    if option_type == "CE"
                ]
                call_pairs.sort(key=lambda pair: pair[1])
                put_pairs.sort(key=lambda pair: pair[1])
                result = pd.DataFrame(
                    [
                        {
                            "Call Strike": call[0],
                            "Call Level": call[1],
                            "Put Strike": put[0],
                            "Put Level": put[1],
                        }
                        for call, put in zip_longest(
                            call_pairs, put_pairs, fillvalue=(None, None)
                        )
                    ],
                    columns=["Call Strike", "Call Level", "Put Strike", "Put Level"],
                )

                st.caption(f"Latest data date: {latest_date.strftime('%d-%b-%Y')}")
                if result.empty:
                    st.info("No settlement values matched the strike window and price range.")
                else:
                    key_summary = None
                    if "Open Interest" in latest_chain.columns:
                        oi_by_strike = latest_chain.dropna(subset=["Open Interest"]).groupby(
                            ["Strike Price", "Option Type"]
                        )["Open Interest"].sum().unstack(fill_value=0)
                        oi_by_strike = oi_by_strike.reindex(columns=["CE", "PE"], fill_value=0)
                        oi_by_strike["Combined OI"] = oi_by_strike["CE"] + oi_by_strike["PE"]

                        if not oi_by_strike.empty and oi_by_strike["Combined OI"].max() > 0:
                            key_strike = oi_by_strike["Combined OI"].idxmax()
                            key_quote = minima.unstack("Option Type").reindex(columns=["CE", "PE"])
                            key_ce = key_quote.at[key_strike, "CE"] if key_strike in key_quote.index else float("nan")
                            key_pe = key_quote.at[key_strike, "PE"] if key_strike in key_quote.index else float("nan")
                            key_summary = {
                                "strike": key_strike,
                                "ce": key_ce,
                                "pe": key_pe,
                                "combined_oi": oi_by_strike.at[key_strike, "Combined OI"],
                            }
                            st.subheader("Key strike by combined open interest")
                            st.caption("Highest combined CE + PE open interest within the strike window.")
                            key_col, key_ce_col, key_pe_col, key_oi_col = st.columns(4)
                            key_col.metric("Key strike", f"{key_strike:,.0f}")
                            key_ce_col.metric(
                                "CE settlement",
                                "—" if pd.isna(key_ce) else f"{key_ce:.0f}",
                            )
                            key_pe_col.metric(
                                "PE settlement",
                                "—" if pd.isna(key_pe) else f"{key_pe:.0f}",
                            )
                            key_oi_col.metric("Combined OI", f"{oi_by_strike.at[key_strike, 'Combined OI']:,.0f}")
                        else:
                            st.info("Open-interest values are unavailable for identifying a key strike.")
                    else:
                        st.info("This CSV has no Open Interest column, so a key strike cannot be ranked by OI.")

                    # Show the CE and PE settlements together at each strike.
                    # This makes values such as 180 CE and 188 PE at 26,000 easy to compare.
                    strike_quotes = minima.unstack("Option Type").reindex(columns=["CE", "PE"])
                    strike_quotes.columns = ["CE Settlement", "PE Settlement"]
                    strike_quotes.index.name = "Strike Price"
                    strike_quotes = strike_quotes.reset_index()

                    st.subheader("Call and put settlement by strike")
                    available_strikes = strike_quotes["Strike Price"].tolist()
                    default_strike_index = min(
                        range(len(available_strikes)),
                        key=lambda index: abs(available_strikes[index] - open_value),
                    )
                    selected_strike = st.selectbox(
                        "Strike to inspect",
                        options=available_strikes,
                        index=default_strike_index,
                        format_func=lambda strike: f"{strike:,.0f}",
                    )
                    selected_quote = strike_quotes.loc[
                        strike_quotes["Strike Price"] == selected_strike
                    ].iloc[0]
                    ce_col, pe_col = st.columns(2)
                    ce_value = selected_quote["CE Settlement"]
                    pe_value = selected_quote["PE Settlement"]
                    ce_col.metric(
                        f"{selected_strike:,.0f} CE settlement",
                        "—" if pd.isna(ce_value) else f"{ce_value:.0f}",
                    )
                    pe_col.metric(
                        f"{selected_strike:,.0f} PE settlement",
                        "—" if pd.isna(pe_value) else f"{pe_value:.0f}",
                    )
                    st.dataframe(strike_quotes, use_container_width=True, hide_index=True)

                    st.subheader("Settlement-derived levels")
                    st.dataframe(result, use_container_width=True, hide_index=True)
                    call_levels_by_strike = dict(call_pairs)
                    put_levels_by_strike = dict(put_pairs)
                    all_strikes = sorted(
                        set(call_levels_by_strike) | set(put_levels_by_strike)
                    )

                    def average_for_strike(strike):
                        levels = [
                            level
                            for level in (
                                call_levels_by_strike.get(strike),
                                put_levels_by_strike.get(strike),
                            )
                            if level is not None
                        ]
                        return sum(levels) / len(levels) if levels else None

                    average_by_strike = pd.DataFrame(
                        [
                            {
                                "Strike Price": strike,
                                "Call Level": call_levels_by_strike.get(strike),
                                "Put Level": put_levels_by_strike.get(strike),
                                "Average Level": average_for_strike(strike),
                                "Average + 25%": round(
                                    average_for_strike(strike) * 1.25, 2
                                ),
                            }
                            for strike in all_strikes
                        ],
                        columns=[
                            "Strike Price",
                            "Call Level",
                            "Put Level",
                            "Average Level",
                            "Average + 25%",
                        ],
                    )
                    st.subheader("Average level by strike")
                    st.caption(
                        "Average Level is the mean of the available Call Level and Put Level. "
                        "Average + 25% is the average multiplied by 1.25."
                    )
                    st.dataframe(average_by_strike, use_container_width=True, hide_index=True)
                    st.subheader("Levels to copy")
                    copy_call, copy_put = st.columns(2)
                    copy_call.text_area(
                        "CALL levels",
                        value=", ".join(str(level) for _, level in call_pairs),
                        height=120,
                    )
                    copy_put.text_area(
                        "PUT levels",
                        value=", ".join(str(level) for _, level in put_pairs),
                        height=120,
                    )
                    def format_number(value):
                        return f"{value:.2f}".rstrip("0").rstrip(".")

                    adjusted_average_values = []
                    for _, row in average_by_strike.iterrows():
                        average = row["Average Level"]
                        if pd.isna(average):
                            continue
                        quarter = average * 0.25
                        adjusted = average + quarter
                        adjusted_average_values.append(format_number(adjusted))
                    st.text_area(
                        "Final average + 25% values",
                        value=", ".join(adjusted_average_values),
                        height=120,
                    )
                    output = io.StringIO()
                    result.to_csv(output, index=False)
                    st.download_button(
                        "Download levels CSV",
                        data="\ufeff" + output.getvalue(),
                        file_name="settlement_levels.csv",
                        mime="text/csv",
                    )
                    pdf_report = make_pdf_report(
                        report_date=latest_date.strftime("%d-%b-%Y"),
                        source_name=uploaded_file.name,
                        open_value=open_value,
                        strike_window=(range_low, range_high),
                        settlement_range=(min_settlement, max_settlement),
                        call_itm_strike=call_itm_strike,
                        put_itm_strike=put_itm_strike,
                        result=result,
                        strike_quotes=strike_quotes,
                        average_by_strike=average_by_strike,
                        call_pairs=call_pairs,
                        put_pairs=put_pairs,
                        selected_strike=selected_strike,
                        selected_ce=ce_value,
                        selected_pe=pe_value,
                        key_summary=key_summary,
                    )
                    st.download_button(
                        "Download full report as PDF",
                        data=pdf_report,
                        file_name=f"settlement_levels_{latest_date:%Y%m%d}.pdf",
                        mime="application/pdf",
                        type="primary",
                    )
    except Exception as exc:
        st.error(f"Could not process the uploaded CSV: {exc}")
