"""Cross-check FRED's paired yields against Treasury's daily par yield feed."""

import argparse
from datetime import datetime
from decimal import Decimal
from urllib.request import urlopen
from xml.etree import ElementTree

from run import align, read_series

TREASURY_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
    "?data=daily_treasury_yield_curve&field_tdr_date_value="
)
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
XML_NAMESPACES = {
    "m": "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata",
    "d": "http://schemas.microsoft.com/ado/2007/08/dataservices",
}


def treasury_yields(raw, year):
    yields = {}
    seen = set()
    for entry in ElementTree.fromstring(raw).findall(".//m:properties", XML_NAMESPACES):
        day = datetime.fromisoformat(entry.findtext("d:NEW_DATE", "", XML_NAMESPACES)).date()
        if day.year != year or day in seen:
            raise ValueError(f"Unexpected or duplicate Treasury date {day}")
        seen.add(day)
        values = [entry.findtext(f"d:BC_{term}YEAR", "", XML_NAMESPACES).strip()
                  for term in (2, 10)]
        if not all(values):
            continue
        short, long = (Decimal(value) * 100 for value in values)
        if any(not bp.is_finite() or bp != bp.to_integral_value() for bp in (short, long)):
            raise ValueError(f"Unexpected Treasury yield precision on {day}")
        yields[day.isoformat()] = (int(short), int(long))
    return yields


def compare(fred, treasury):
    shared = fred.keys() & treasury.keys()
    if not shared:
        raise ValueError("No paired observation dates in common")
    cutoff = min(max(fred), max(treasury))
    print(f"{len(shared):,} common dates from {min(shared)} through {max(shared)}.")
    findings = 0
    for day in sorted(fred.keys() | treasury.keys()):
        if day > cutoff:
            source = "FRED" if day in fred else "Treasury"
            print(f"{day}: available only from {source} after the shared cutoff.")
        elif day not in shared:
            source = "FRED" if day not in fred else "Treasury"
            print(f"{day}: missing paired yields from {source} within shared coverage.")
            findings += 1
        elif fred[day] != treasury[day]:
            print(f"{day}: FRED {fred[day]}, Treasury {treasury[day]} (2Y, 10Y in bp).")
            findings += 1
    print(f"{findings:,} discrepancies through {cutoff}.")
    return int(findings > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int, help="Treasury publication year (1990 onward)")
    args = parser.parse_args()
    if not 1990 <= args.year <= 9999:
        parser.error("year must be between 1990 and 9999")

    series = []
    for name in ("DGS2", "DGS10"):
        with urlopen(FRED_URL + name, timeout=45) as response:
            series.append(read_series(name, response.read()))
    fred = {day: (short, long) for day, short, long, _ in align(*series)
            if day.startswith(str(args.year))}
    with urlopen(TREASURY_URL + str(args.year), timeout=45) as response:
        treasury = treasury_yields(response.read(), args.year)
    return compare(fred, treasury)


if __name__ == "__main__":
    raise SystemExit(main())
