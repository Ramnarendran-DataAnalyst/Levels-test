import io
import math
from decimal import Decimal, ROUND_HALF_UP
from itertools import zip_longest

import pandas as pd
import streamlit as st


st.set_page_config(page_title="NIFTY Settlement Levels", page_icon="📈", layout="wide")
st.title("NIFTY Settlement Levels")
st.write(
    "Upload an options CSV. The app uses the latest date in the file, takes the minimum "
    "settlement price per strike and option type, and displays the levels in ascending order."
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
            for column in ("Strike Price", "Settlement Price"):
                data[column] = pd.to_numeric(
                    data[column].fillna("").str.replace(",", "", regex=False).str.strip(),
                    errors="coerce",
                )

            data = data.dropna(subset=["Date Parsed", "Strike Price", "Settlement Price"])
            if data.empty:
                st.info("No dated rows with valid strike and settlement prices were found.")
            else:
                latest_date = data["Date Parsed"].max()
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
                # Requested swapped naming: PE values become Call Levels; CE values become Put Levels.
                call_values = minima.xs("PE", level="Option Type").tolist() if "PE" in minima.index.get_level_values("Option Type") else []
                put_values = minima.xs("CE", level="Option Type").tolist() if "CE" in minima.index.get_level_values("Option Type") else []

                def rounded_integer(value):
                    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

                call_values = sorted(rounded_integer(value) for value in call_values)
                put_values = sorted(rounded_integer(value) for value in put_values)
                result = pd.DataFrame(
                    zip_longest(call_values, put_values, fillvalue=None),
                    columns=["Call Level", "Put Level"],
                )

                st.caption(f"Latest data date: {latest_date.strftime('%d-%b-%Y')}")
                if result.empty:
                    st.info("No settlement values matched the strike window and price range.")
                else:
                    st.dataframe(result, use_container_width=True, hide_index=True)
                    st.subheader("Levels to copy")
                    copy_call, copy_put = st.columns(2)
                    copy_call.text_area(
                        "CALL levels",
                        value=", ".join(str(value) for value in call_values),
                        height=120,
                    )
                    copy_put.text_area(
                        "PUT levels",
                        value=", ".join(str(value) for value in put_values),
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
    except Exception as exc:
        st.error(f"Could not process the uploaded CSV: {exc}")
