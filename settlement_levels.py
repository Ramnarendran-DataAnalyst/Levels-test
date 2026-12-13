import argparse
import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path


def number(value):
    """Parse numbers that may contain thousands separators or a dash for missing."""
    value = (value or "").strip().replace(",", "")
    if not value or value in {"-", "—"}:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def main():
    parser = argparse.ArgumentParser(
        description="Create opposite-named call/put settlement levels from an options CSV."
    )
    parser.add_argument("input", type=Path, help="Input CSV file")
    parser.add_argument("-o", "--output", type=Path, help="Output CSV (default: <input>_levels.csv)")
    parser.add_argument("--min-price", type=Decimal, default=Decimal("40"), help="Minimum settlement price (default: 40)")
    parser.add_argument("--max-price", type=Decimal, default=Decimal("400"), help="Maximum settlement price (default: 400)")
    args = parser.parse_args()

    if args.min_price > args.max_price:
        parser.error("--min-price must be less than or equal to --max-price")
    output = args.output or args.input.with_name(args.input.stem + "_levels.csv")

    required = {"Date", "Expiry Date", "Option Type", "Strike Price", "Settlement Price"}
    rows = []
    with args.input.open("r", newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        missing = required - set(reader.fieldnames or [])
        if missing:
            parser.error("Input is missing required columns: " + ", ".join(sorted(missing)))

        for row in reader:
            option_type = (row.get("Option Type") or "").strip().upper()
            if option_type not in {"CE", "PE"}:
                continue
            settlement = number(row.get("Settlement Price"))
            strike = number(row.get("Strike Price"))
            if settlement is None or strike is None or not (args.min_price <= settlement <= args.max_price):
                continue

            # Requested inversion: CE settlement -> Put Levels; PE settlement -> Call Levels.
            rows.append({
                "Date": (row.get("Date") or "").strip(),
                "Expiry Date": (row.get("Expiry Date") or "").strip(),
                "Strike Price": str(strike),
                "Put Levels": str(settlement) if option_type == "CE" else "",
                "Call Levels": str(settlement) if option_type == "PE" else "",
            })

    rows.sort(key=lambda r: (r["Date"], r["Expiry Date"], Decimal(r["Strike Price"])))
    with output.open("w", newline="", encoding="utf-8-sig") as target:
        fields = ["Date", "Expiry Date", "Strike Price", "Put Levels", "Call Levels"]
        writer = csv.DictWriter(target, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} settlement levels to {output}")


if __name__ == "__main__":
    main()
