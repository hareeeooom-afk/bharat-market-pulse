"""Indian Equity Registry Loader and Automated Data-Fixer Engine."""

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .database import DATA_DIR, get_connection, init_db

NSE_EQUITY_CSV_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
NSE_FO_LOTS_CSV_URL = "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv"

RAW_EQUITY_PATH = DATA_DIR / "nse_equity_raw.csv"
RAW_FO_PATH = DATA_DIR / "nse_fo_mktlots.csv"

INDEX_YF_MAP: dict[str, tuple[str, str, float]] = {
    "NIFTY": ("^NSEI", "NIFTY 50", 50.0),
    "BANKNIFTY": ("^NSEBANK", "NIFTY BANK", 100.0),
    "FINNIFTY": ("NIFTY_FIN_SERVICE.NS", "NIFTY FINANCIAL SERVICES", 50.0),
    "MIDCPNIFTY": ("^NSEMDCP50", "NIFTY MIDCAP SELECT", 25.0),
    "NIFTYNXT50": ("^NSMIDCP", "NIFTY NEXT 50", 100.0),
}

# Curated high-precision sector overrides for major NSE tickers
TICKER_SECTOR_OVERRIDES: dict[str, str] = {
    "RELIANCE": "Energy, Oil & Power",
    "ONGC": "Energy, Oil & Power",
    "IOC": "Energy, Oil & Power",
    "BPCL": "Energy, Oil & Power",
    "HPCL": "Energy, Oil & Power",
    "GAIL": "Energy, Oil & Power",
    "NTPC": "Energy, Oil & Power",
    "POWERGRID": "Energy, Oil & Power",
    "TATAPOWER": "Energy, Oil & Power",
    "ADANIPOWER": "Energy, Oil & Power",
    "ADANIGREEN": "Energy, Oil & Power",
    "ADANIENSOL": "Energy, Oil & Power",
    "JSWENERGY": "Energy, Oil & Power",
    "COALINDIA": "Energy, Oil & Power",
    "NHPC": "Energy, Oil & Power",
    "SJVN": "Energy, Oil & Power",
    "TCS": "IT & Software",
    "INFY": "IT & Software",
    "WIPRO": "IT & Software",
    "HCLTECH": "IT & Software",
    "TECHM": "IT & Software",
    "LTIM": "IT & Software",
    "PERSISTENT": "IT & Software",
    "COFORGE": "IT & Software",
    "MPHASIS": "IT & Software",
    "LTTS": "IT & Software",
    "TATAELXSI": "IT & Software",
    "KPITTECH": "IT & Software",
    "OFSS": "IT & Software",
    "CYIENT": "IT & Software",
    "ZOMATO": "Consumer Tech & Platforms",
    "ETERNAL": "Consumer Tech & Platforms",
    "NAUKRI": "Consumer Tech & Platforms",
    "PAYTM": "Consumer Tech & Platforms",
    "POLICYBZR": "Banking & Finance",
    "NYKAA": "Consumer Tech & Platforms",
    "DMART": "FMCG & Retail",
    "TRENT": "FMCG & Retail",
    "TITAN": "FMCG & Retail",
    "ITC": "FMCG & Retail",
    "HINDUNILVR": "FMCG & Retail",
    "NESTLEIND": "FMCG & Retail",
    "BRITANNIA": "FMCG & Retail",
    "TATACONSUM": "FMCG & Retail",
    "DABUR": "FMCG & Retail",
    "MARICO": "FMCG & Retail",
    "GODREJCP": "FMCG & Retail",
    "COLPAL": "FMCG & Retail",
    "VBL": "FMCG & Retail",
    "ASIANPAINT": "Chemicals & Materials",
    "PIDILITIND": "Chemicals & Materials",
    "BERGEPAINT": "Chemicals & Materials",
    "HDFCBANK": "Banking & Finance",
    "ICICIBANK": "Banking & Finance",
    "SBIN": "Banking & Finance",
    "KOTAKBANK": "Banking & Finance",
    "AXISBANK": "Banking & Finance",
    "INDUSINDBK": "Banking & Finance",
    "BANKBARODA": "Banking & Finance",
    "PNB": "Banking & Finance",
    "CANBK": "Banking & Finance",
    "UNIONBANK": "Banking & Finance",
    "BAJFINANCE": "Banking & Finance",
    "BAJAJFINSV": "Banking & Finance",
    "JIOFIN": "Banking & Finance",
    "CHOLAFIN": "Banking & Finance",
    "SHRIRAMFIN": "Banking & Finance",
    "MUTHOOTFIN": "Banking & Finance",
    "PFC": "Banking & Finance",
    "RECLTD": "Banking & Finance",
    "IRFC": "Banking & Finance",
    "IREDA": "Banking & Finance",
    "SBILIFE": "Banking & Finance",
    "HDFCLIFE": "Banking & Finance",
    "ICICIPRULI": "Banking & Finance",
    "ICICIGI": "Banking & Finance",
    "LICI": "Banking & Finance",
    "BSE": "Banking & Finance",
    "CDSL": "Banking & Finance",
    "MCX": "Banking & Finance",
    "ANGELONE": "Banking & Finance",
    "MOTILALOFS": "Banking & Finance",
    "SUNPHARMA": "Pharma & Healthcare",
    "CIPLA": "Pharma & Healthcare",
    "DRREDDY": "Pharma & Healthcare",
    "DIVISLAB": "Pharma & Healthcare",
    "APOLLOHOSP": "Pharma & Healthcare",
    "MAXHEALTH": "Pharma & Healthcare",
    "FORTIS": "Pharma & Healthcare",
    "LUPIN": "Pharma & Healthcare",
    "AUROPHARMA": "Pharma & Healthcare",
    "TORNTPHARM": "Pharma & Healthcare",
    "ZYDUSLIFE": "Pharma & Healthcare",
    "BIOCON": "Pharma & Healthcare",
    "ALKEM": "Pharma & Healthcare",
    "MANKIND": "Pharma & Healthcare",
    "MARUTI": "Auto & EV",
    "M&M": "Auto & EV",
    "TATAMOTORS": "Auto & EV",
    "TMPV": "Auto & EV",
    "BAJAJ-AUTO": "Auto & EV",
    "EICHERMOT": "Auto & EV",
    "HEROMOTOCO": "Auto & EV",
    "TVSMOTOR": "Auto & EV",
    "ASHOKLEY": "Auto & EV",
    "BHARATFORG": "Auto & EV",
    "MOTHERSON": "Auto & EV",
    "BOSCHLTD": "Auto & EV",
    "MRF": "Auto & EV",
    "APOLLOTYRE": "Auto & EV",
    "BALKRISIND": "Auto & EV",
    "EXIDEIND": "Auto & EV",
    "AMARAJABAT": "Auto & EV",
    "ARE&M": "Auto & EV",
    "HAL": "Capital Goods & Defence",
    "BEL": "Capital Goods & Defence",
    "MAZDOCK": "Capital Goods & Defence",
    "COCHINSHIP": "Capital Goods & Defence",
    "GRSE": "Capital Goods & Defence",
    "BDL": "Capital Goods & Defence",
    "SOLARINDS": "Capital Goods & Defence",
    "LT": "Infra, Realty & Cement",
    "SIEMENS": "Capital Goods & Defence",
    "ABB": "Capital Goods & Defence",
    "CGPOWER": "Capital Goods & Defence",
    "BHEL": "Capital Goods & Defence",
    "CUMMINSIND": "Capital Goods & Defence",
    "THERMAX": "Capital Goods & Defence",
    "SUZLON": "Energy, Oil & Power",
    "POLYCAB": "Capital Goods & Defence",
    "HAVELLS": "Capital Goods & Defence",
    "DIXON": "Capital Goods & Defence",
    "KAYNES": "Capital Goods & Defence",
    "AMBER": "Capital Goods & Defence",
    "BLUESTARCO": "Capital Goods & Defence",
    "VOLTAS": "Capital Goods & Defence",
    "TATASTEEL": "Metals & Mining",
    "JSWSTEEL": "Metals & Mining",
    "HINDALCO": "Metals & Mining",
    "VEDL": "Metals & Mining",
    "JINDALSTEL": "Metals & Mining",
    "SAIL": "Metals & Mining",
    "NMDC": "Metals & Mining",
    "HINDZINC": "Metals & Mining",
    "NATIONALUM": "Metals & Mining",
    "ULTRACEMCO": "Infra, Realty & Cement",
    "AMBUJACEM": "Infra, Realty & Cement",
    "SHREECEM": "Infra, Realty & Cement",
    "GRASIM": "Infra, Realty & Cement",
    "DLF": "Infra, Realty & Cement",
    "LODHA": "Infra, Realty & Cement",
    "GODREJPROP": "Infra, Realty & Cement",
    "OBEROIRLTY": "Infra, Realty & Cement",
    "PRESTIGE": "Infra, Realty & Cement",
    "PHOENIXLTD": "Infra, Realty & Cement",
    "RVNL": "Infra, Realty & Cement",
    "IRCON": "Infra, Realty & Cement",
    "NBCC": "Infra, Realty & Cement",
    "BHARTIARTL": "Telecom & Media",
    "IDEA": "Telecom & Media",
    "INDUSTOWER": "Telecom & Media",
    "TATACOMM": "Telecom & Media",
    "SUNTV": "Telecom & Media",
    "ZEEL": "Telecom & Media",
    "INDIGO": "Logistics & Aviation",
    "ADANIPORTS": "Logistics & Aviation",
    "CONCOR": "Logistics & Aviation",
    "DELHIVERY": "Logistics & Aviation",
    "BLUEDART": "Logistics & Aviation",
    "GMRAIRPORT": "Logistics & Aviation",
    "IRCTC": "Logistics & Aviation",
    "INDHOTEL": "Hospitality & Travel",
    "EIHOTEL": "Hospitality & Travel",
    "CHALET": "Hospitality & Travel",
    "ADANIENT": "Diversified Conglomerates",
    "SRF": "Chemicals & Materials",
    "PIIND": "Chemicals & Materials",
    "UPL": "Chemicals & Materials",
    "AARTIIND": "Chemicals & Materials",
    "NAVINFLUOR": "Chemicals & Materials",
    "DEEPAKNTR": "Chemicals & Materials",
    "TATACHEM": "Chemicals & Materials",
    "COROMANDEL": "Chemicals & Materials",
    "PAGEIND": "Textiles & Apparel",
    "KPRMILL": "Textiles & Apparel",
    "RAYMOND": "Textiles & Apparel",
    "ARVIND": "Textiles & Apparel",
}

SECTOR_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("Banking & Finance", (
        "bank", "financ", "fincorp", "capital", "invest", "securities", "broking",
        "credit", "housing fin", "insurance", "wealth", "asset manage", "amc",
        "leasing", "microfin", "nbfc", "mutual", "exchange", "depository", "holding",
    )),
    ("IT & Software", (
        "technolog", "software", "infotech", "infosys", "cyber", "digital",
        "systems", "solutions", "data ", "cloud", "consult", "e-govern", "it ",
        "analytics", "tech ", "comput", "soft",
    )),
    ("Pharma & Healthcare", (
        "pharma", "drug", "medic", "health", "hospital", "laborator", "labs",
        "biotech", "bio ", "lifescience", "life science", "diagnostic", "clinic",
        "remedies", "therapeut", "surgical", "formulation", "chemical & pharm",
    )),
    ("Auto & EV", (
        "motor", "auto", "vehic", "tyre", "tire", "wheels", "axles", "gear",
        "forg", "ev ", "mobility", "tractor", "scooter", "car ", "brake", "battery",
    )),
    ("Energy, Oil & Power", (
        "power", "energy", "solar", "wind", "hydro", "petro", "oil", "gas",
        "coal", "refiner", "fuel", "electric", "renew", "thermal", "grid", "green",
    )),
    ("Capital Goods & Defence", (
        "defence", "defense", "aerospace", "shipyard", "shipbuild", "heavy",
        "engineer", "machine", "electrica", "cable", "wire", "switchgear",
        "transformer", "pump", "bearing", "turbine", "electronics", "semicon",
        "appliances", "air condition", "compressor", "robot", "tool",
    )),
    ("Metals & Mining", (
        "steel", "metal", "iron", "alumin", "copper", "zinc", "alloy",
        "mining", "mineral", "ferro", "cast", "roll", "tube", "pipe", "foundry",
    )),
    ("Chemicals & Materials", (
        "chemical", "agro", "fertiliz", "pesticid", "polymer", "plastic",
        "resin", "paint", "pigment", "dye", "rubber", "glass", "ceramic",
        "paper", "packaging", "pack", "fluor", "specialty", "soda", "acid",
    )),
    ("Infra, Realty & Cement", (
        "infra", "construct", "cement", "realty", "real estate", "propert",
        "build", "housing", "develop", "project", "highway", "road", "bridge",
        "rail", "concrete", "marble", "granite", "tile",
    )),
    ("FMCG & Retail", (
        "food", "beverag", "dairy", "sugar", "tea", "coffee", "brew", "distill",
        "consumer", "retail", "mart", "jewel", "gold", "diamond", "watch",
        "biscuit", "bakery", "spice", "flour", "edible", "personal care", "fmcg",
    )),
    ("Textiles & Apparel", (
        "textile", "spintex", "spin", "cotton", "yarn", "fabric", "garment",
        "apparel", "fashion", "knit", "denim", "silk", "wool", "synthet", "loom",
    )),
    ("Telecom & Media", (
        "telecom", "communic", "network", "media", "broadcast", "entertain",
        "film", "studio", "publish", "news", "print", "tv", "music",
    )),
    ("Logistics & Aviation", (
        "logistic", "transport", "shipping", "cargo", "freight", "port",
        "aviation", "air", "express", "courier", "warehous", "supply chain",
    )),
    ("Hospitality & Travel", (
        "hotel", "resort", "hospitality", "tour", "travel", "leisure", "restaur",
    )),
]


def classify_sector(symbol: str, company_name: str) -> tuple[str, bool]:
    """Return (sector, was_inferred) using curated overrides and keyword rules."""
    if symbol in TICKER_SECTOR_OVERRIDES:
        return TICKER_SECTOR_OVERRIDES[symbol], False
    lowered = f" {company_name.lower()} "
    for sector, keywords in SECTOR_KEYWORDS:
        if any(kw in lowered for kw in keywords):
            return sector, True
    return "Diversified & Others", True


def clean_company_name(raw_name: str) -> tuple[str, bool]:
    """Normalize whitespace, casing quirks, and punctuation in NSE company names."""
    cleaned = re.sub(r"\s+", " ", raw_name.strip())
    changed = cleaned != raw_name
    if cleaned.isupper() and len(cleaned) > 6:
        # Preserve well-known acronyms while making ALL CAPS titles readable
        words = cleaned.split(" ")
        normalized_words = []
        for w in words:
            if w in {"NSE", "BSE", "BHEL", "NTPC", "ONGC", "IOC", "GAIL", "HAL", "BEL", "HUDCO", "IRCTC", "NBCC", "IT", "EV", "I", "II", "III"}:
                normalized_words.append(w)
            elif w == "LIMITED":
                normalized_words.append("Limited")
            elif w == "LTD":
                normalized_words.append("Ltd")
            else:
                normalized_words.append(w.capitalize())
        cleaned = " ".join(normalized_words)
        changed = True
    return cleaned, changed


def parse_listing_date(raw_date: str) -> tuple[str | None, float, bool]:
    """Parse NSE DD-MMM-YYYY date to ISO YYYY-MM-DD and compute listing years."""
    cleaned = raw_date.strip()
    if not cleaned:
        return None, 0.0, False
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            dt = datetime.strptime(cleaned, fmt).replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            years = round(max(0.0, (now - dt).days / 365.25), 2)
            return dt.strftime("%Y-%m-%d"), years, fmt != "%Y-%m-%d"
        except ValueError:
            continue
    return None, 0.0, False


def normalize_trade_status(series: str) -> tuple[str, str]:
    """Map NSE series code to clean series and trade status."""
    s = series.strip().upper()
    if s == "EQ":
        return s, "ACTIVE"
    if s in {"BE", "ST"}:
        return s, "TRADE_TO_TRADE"
    if s in {"BZ", "SZ"}:
        return s, "SURVEILLANCE_BZ"
    if s in {"SM"}:
        return s, "SME_PLATFORM"
    return s or "EQ", "OTHER"


def parse_fo_lots(csv_path: Path) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Parse official NSE fo_mktlots.csv into equity map and index list."""
    equity_fo: dict[str, dict[str, Any]] = {}
    index_fo: list[dict[str, Any]] = []
    if not csv_path.exists():
        return equity_fo, index_fo

    with csv_path.open("r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) < 3:
                continue
            underlying = row[0].strip()
            symbol = row[1].strip().upper()
            lot_raw = row[2].strip()
            if not symbol or symbol in {"SYMBOL", "UNDERLYING"}:
                continue
            if "Derivatives on" in underlying:
                continue
            try:
                lot_size = int(float(lot_raw))
            except ValueError:
                continue
            if symbol in INDEX_YF_MAP:
                yf_sym, nice_name, step = INDEX_YF_MAP[symbol]
                index_fo.append(
                    {
                        "symbol": symbol,
                        "yf_symbol": yf_sym,
                        "underlying_name": nice_name,
                        "kind": "INDEX",
                        "lot_size": lot_size,
                        "strike_step": step,
                    }
                )
            else:
                equity_fo[symbol] = {
                    "symbol": symbol,
                    "underlying_name": underlying,
                    "lot_size": lot_size,
                }
    return equity_fo, index_fo


async def refresh_nse_master_csvs() -> dict[str, Any]:
    """Attempt to download fresh NSE EQUITY_L.csv and fo_mktlots.csv."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    result = {"equity_refreshed": False, "fo_refreshed": False, "errors": []}
    async with httpx.AsyncClient(headers=headers, timeout=15.0, follow_redirects=True) as client:
        for url, target, key in [
            (NSE_EQUITY_CSV_URL, RAW_EQUITY_PATH, "equity_refreshed"),
            (NSE_FO_LOTS_CSV_URL, RAW_FO_PATH, "fo_refreshed"),
        ]:
            try:
                resp = await client.get(url)
                if resp.status_code == 200 and len(resp.text) > 5000:
                    target.write_text(resp.text, encoding="utf-8")
                    result[key] = True
                else:
                    result["errors"].append(f"{url}: HTTP {resp.status_code}")
            except Exception as exc:
                result["errors"].append(f"{url}: {exc}")
    return result


def run_registry_audit_and_fix() -> dict[str, Any]:
    """Load NSE raw CSVs, repair/normalize every entry, log fixes, and upsert into SQLite."""
    init_db()
    if not RAW_EQUITY_PATH.exists():
        raise FileNotFoundError(f"Missing NSE equity CSV at {RAW_EQUITY_PATH}")

    equity_fo_map, index_fo_list = parse_fo_lots(RAW_FO_PATH)
    now_iso = datetime.now(timezone.utc).isoformat()

    conn = get_connection()
    fix_logs: list[tuple[str, str, str, str, str, str, str]] = []
    seen_isins: dict[str, str] = {}
    processed_rows: dict[str, dict[str, Any]] = {}

    stats = {
        "raw_rows": 0,
        "unique_companies": 0,
        "fixes_applied": 0,
        "duplicates_merged": 0,
        "sectors_inferred": 0,
        "names_normalized": 0,
        "dates_standardized": 0,
        "surveillance_or_sme_flagged": 0,
        "fo_stocks_mapped": 0,
        "fo_indices_mapped": len(index_fo_list),
    }

    with RAW_EQUITY_PATH.open("r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        # Normalize header whitespace (NSE CSV has leading spaces like ' SERIES')
        if reader.fieldnames:
            clean_fields = [col.strip() for col in reader.fieldnames]
            if clean_fields != list(reader.fieldnames):
                fix_logs.append((
                    "REGISTRY",
                    "HEADER_WHITESPACE_FIX",
                    "LOW",
                    ",".join(reader.fieldnames),
                    ",".join(clean_fields),
                    "Trimmed leading/trailing whitespace in NSE CSV schema headers.",
                    now_iso,
                ))
            reader.fieldnames = clean_fields

        for raw in reader:
            stats["raw_rows"] += 1
            raw_symbol = (raw.get("SYMBOL") or "").strip().upper()
            raw_name = raw.get("NAME OF COMPANY") or ""
            raw_series = raw.get("SERIES") or "EQ"
            raw_date = raw.get("DATE OF LISTING") or ""
            raw_isin = (raw.get("ISIN NUMBER") or "").strip().upper()

            if not raw_symbol:
                fix_logs.append((
                    "UNKNOWN",
                    "DROPPED_EMPTY_SYMBOL",
                    "HIGH",
                    str(raw),
                    "SKIPPED",
                    "Removed malformed registry row with blank NSE symbol.",
                    now_iso,
                ))
                continue

            entry_fixes: list[str] = []

            # 1. ISIN deduplication
            if raw_isin and raw_isin in seen_isins:
                prev_sym = seen_isins[raw_isin]
                prev_series = processed_rows[prev_sym]["series"]
                curr_series, _ = normalize_trade_status(raw_series)
                # Prefer EQ series if duplicate ISIN exists
                if prev_series != "EQ" and curr_series == "EQ":
                    fix_logs.append((
                        raw_symbol,
                        "ISIN_DUPLICATE_MERGED",
                        "HIGH",
                        f"{prev_sym} ({prev_series})",
                        f"{raw_symbol} ({curr_series})",
                        f"Merged duplicate ISIN {raw_isin}, promoting EQ series ticker.",
                        now_iso,
                    ))
                    del processed_rows[prev_sym]
                    seen_isins[raw_isin] = raw_symbol
                else:
                    fix_logs.append((
                        raw_symbol,
                        "ISIN_DUPLICATE_SKIPPED",
                        "MEDIUM",
                        f"{raw_symbol} ({curr_series})",
                        f"Kept {prev_sym} ({prev_series})",
                        f"Skipped duplicate ISIN {raw_isin} already mapped to {prev_sym}.",
                        now_iso,
                    ))
                    stats["duplicates_merged"] += 1
                    continue
            elif raw_isin:
                seen_isins[raw_isin] = raw_symbol

            # 2. Clean company name
            clean_name, name_changed = clean_company_name(raw_name)
            if name_changed:
                stats["names_normalized"] += 1
                entry_fixes.append("Normalized name casing/spacing")
                fix_logs.append((
                    raw_symbol,
                    "NAME_NORMALIZED",
                    "LOW",
                    raw_name,
                    clean_name,
                    "Normalized inconsistent ALL-CAPS or whitespace in company name.",
                    now_iso,
                ))

            # 3. Listing date standardization
            iso_date, listing_years, date_fixed = parse_listing_date(raw_date)
            if date_fixed and iso_date:
                stats["dates_standardized"] += 1
                entry_fixes.append("Standardized listing date")
            elif not iso_date:
                entry_fixes.append("Missing listing date flagged")
                fix_logs.append((
                    raw_symbol,
                    "MISSING_LISTING_DATE",
                    "MEDIUM",
                    raw_date or "BLANK",
                    "NULL",
                    "Could not parse listing date; excluded from unverified multi-year assumptions.",
                    now_iso,
                ))

            # 4. Sector assignment
            sector, inferred = classify_sector(raw_symbol, clean_name)
            if inferred:
                stats["sectors_inferred"] += 1
                entry_fixes.append(f"Classified sector -> {sector}")

            # 5. Series & tradeability hygiene
            series, trade_status = normalize_trade_status(raw_series)
            if trade_status != "ACTIVE":
                stats["surveillance_or_sme_flagged"] += 1
                entry_fixes.append(f"Flagged {series} ({trade_status})")
                fix_logs.append((
                    raw_symbol,
                    "SERIES_HYGIENE_FLAG",
                    "MEDIUM",
                    series,
                    trade_status,
                    f"Flagged non-EQ series ({series}) for liquidity/surveillance awareness.",
                    now_iso,
                ))

            # 6. Numeric fields
            try:
                face_val = float((raw.get("FACE VALUE") or "0").strip() or 0)
            except ValueError:
                face_val = None
            try:
                paid_val = float((raw.get("PAID UP VALUE") or "0").strip() or 0)
            except ValueError:
                paid_val = None

            # 7. F&O eligibility mapping
            fo_info = equity_fo_map.get(raw_symbol)
            is_fo = 1 if fo_info else 0
            fo_lot = fo_info["lot_size"] if fo_info else None
            if is_fo:
                stats["fo_stocks_mapped"] += 1

            yf_symbol = f"{raw_symbol}.NS"
            if "&" in raw_symbol or "-" in raw_symbol:
                entry_fixes.append(f"Mapped Yahoo ticker {yf_symbol}")

            processed_rows[raw_symbol] = {
                "symbol": raw_symbol,
                "yf_symbol": yf_symbol,
                "name": clean_name,
                "isin": raw_isin or None,
                "series": series,
                "listing_date": iso_date,
                "listing_years": listing_years,
                "face_value": face_val,
                "paid_up_value": paid_val,
                "sector": sector,
                "is_fo": is_fo,
                "fo_lot_size": fo_lot,
                "trade_status": trade_status,
                "fix_count": len(entry_fixes),
                "fix_notes": "; ".join(entry_fixes) if entry_fixes else "Clean",
            }

    stats["unique_companies"] = len(processed_rows)
    stats["fixes_applied"] = len(fix_logs)

    try:
        # Upsert companies while preserving already-synced market return metrics
        for sym, row in processed_rows.items():
            conn.execute(
                """
                INSERT INTO companies (
                    symbol, yf_symbol, name, isin, series, listing_date, listing_years,
                    face_value, paid_up_value, sector, is_fo, fo_lot_size,
                    trade_status, fix_count, fix_notes
                ) VALUES (
                    :symbol, :yf_symbol, :name, :isin, :series, :listing_date, :listing_years,
                    :face_value, :paid_up_value, :sector, :is_fo, :fo_lot_size,
                    :trade_status, :fix_count, :fix_notes
                )
                ON CONFLICT(symbol) DO UPDATE SET
                    yf_symbol = excluded.yf_symbol,
                    name = excluded.name,
                    isin = excluded.isin,
                    series = excluded.series,
                    listing_date = excluded.listing_date,
                    listing_years = excluded.listing_years,
                    face_value = excluded.face_value,
                    paid_up_value = excluded.paid_up_value,
                    sector = excluded.sector,
                    is_fo = excluded.is_fo,
                    fo_lot_size = excluded.fo_lot_size,
                    trade_status = excluded.trade_status,
                    fix_count = excluded.fix_count,
                    fix_notes = excluded.fix_notes
                """,
                row,
            )

        # Upsert F&O underlyings (Indices + Equity F&O)
        for idx in index_fo_list:
            conn.execute(
                """
                INSERT INTO fo_underlyings (symbol, yf_symbol, underlying_name, kind, lot_size, strike_step)
                VALUES (:symbol, :yf_symbol, :underlying_name, :kind, :lot_size, :strike_step)
                ON CONFLICT(symbol) DO UPDATE SET
                    yf_symbol = excluded.yf_symbol,
                    underlying_name = excluded.underlying_name,
                    kind = excluded.kind,
                    lot_size = excluded.lot_size,
                    strike_step = excluded.strike_step
                """,
                idx,
            )

        for sym, fo_info in equity_fo_map.items():
            comp = processed_rows.get(sym)
            nice_name = comp["name"] if comp else fo_info["underlying_name"]
            conn.execute(
                """
                INSERT INTO fo_underlyings (symbol, yf_symbol, underlying_name, kind, lot_size, strike_step)
                VALUES (?, ?, ?, 'STOCK', ?, 10.0)
                ON CONFLICT(symbol) DO UPDATE SET
                    yf_symbol = excluded.yf_symbol,
                    underlying_name = excluded.underlying_name,
                    lot_size = excluded.lot_size
                """,
                (sym, f"{sym}.NS", nice_name, fo_info["lot_size"]),
            )

        # Replace registry audit logs (keep price anomaly logs if any)
        conn.execute("DELETE FROM data_fix_log WHERE issue_type != 'PRICE_ANOMALY_REPAIRED'")
        conn.executemany(
            """
            INSERT INTO data_fix_log (symbol, issue_type, severity, before_value, after_value, description, fixed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            fix_logs,
        )

        conn.execute(
            """
            INSERT INTO market_meta (key, value, updated_at)
            VALUES ('last_registry_audit', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (f"Audited {stats['raw_rows']} rows -> {stats['unique_companies']} companies", now_iso),
        )
        conn.commit()
    finally:
        conn.close()

    return stats
