"""Extract holding-company CET1 and profitability facts from US 10-K XBRL."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import pandas as pd

from gsib_cet1.config import RAW_DIR, US_BANKS, US_FISCAL_YEARS
from gsib_cet1.http import download, get_json, get_text

RATIO_TAGS = {
    "commonequitytieronecapitalratio",
    "commonequitytier1capitaltoriskweightedassets",
    "commonequitytieronecapitaltoriskweightedassets",
    "commonequitytier1toriskweightedassets",
    "tieronecommoncapitalratio",
    "tieronecommonriskbasedcapitaltototalriskweightedassets",
    "tieronecommonequitytoriskweightedassets",
    "tieroneriskbasedcommoncapitalratio",
    "tieroneriskbasedcommonequitycapitaltoriskweightedassets",
    "cet1riskbasedcapitaltoriskweightedassets",
}
CAPITAL_TAGS = {
    "commonequitytieronecapital",
    "commonequitytier1capital",
    "tieronecommoncapital",
    "tieronecommonriskbasedcapital",
    "tieronecommonequity",
    "tieroneriskbasedcommoncapital",
    "tieroneriskbasedcommonequitycapital",
    "cet1riskbasedcapital",
    "cet1",
}
RWA_TAGS = {"riskweightedassets", "totalriskweightedassets"}
SLR_TAGS = {"supplementaryleverageratio"}
NI_TAGS = {"netincomeloss", "profitloss"}
EQUITY_TAGS = {
    "stockholdersequity",
    "stockholdersequityincludingportionattributabletononcontrollinginterest",
}
ASSET_TAGS = {"assets"}

# Common cash dividends. PaymentsOfDividendsCommonStock is the preferred
# cash-flow tag. Several US G-SIBs never use it, so the extractor falls back
# in the order documented in data/README.md.
DIVIDEND_COMMON_CASHFLOW_TAGS = {"paymentsofdividendscommonstock"}
DIVIDEND_COMMON_CASH_TAGS = {"dividendscommonstockcash"}
DIVIDEND_TOTAL_CASHFLOW_TAGS = {"paymentsofdividends"}
DIVIDEND_ORDINARY_CASHFLOW_TAGS = {"paymentsofordinarydividends"}
PREFERRED_DIVIDEND_CASHFLOW_TAGS = {"paymentsofdividendspreferredstockandpreferencestock"}
PREFERRED_DIVIDEND_CASH_TAGS = {"dividendspreferredstockcash"}
PREFERRED_DIVIDEND_DECLARED_TAGS = {"dividendspreferredstock"}

# Common share repurchases. PaymentsForRepurchaseOfCommonStock is the
# preferred cash-flow tag. Morgan Stanley does not use it in this window.
BUYBACK_CASHFLOW_TAGS = {"paymentsforrepurchaseofcommonstock"}
BUYBACK_RETIRED_TAGS = {"stockrepurchasedandretiredduringperiodvalue"}
BUYBACK_PERIOD_TAGS = {"stockrepurchasedduringperiodvalue"}

EXCLUDE_TAG_TOKENS = (
    "required",
    "minimum",
    "wellcapitalized",
    "excess",
    "increase",
    "decrease",
    "impact",
    "adjustment",
    "buffer",
)


def _local(tag: str) -> str:
    return tag.split("}")[-1] if tag else tag


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def list_10k_filings(cik: str) -> list[dict]:
    cik_nolead = str(int(cik))
    url = (
        "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany"
        f"&CIK={cik_nolead}&type=10-K&dateb=&owner=exclude&count=40&output=atom"
    )
    xml = get_text(url, pause=0.25)
    filings = []
    for entry in re.findall(r"<entry>.*?</entry>", xml, flags=re.S):
        href = re.search(r'href="(.*?)"', entry)
        updated = re.search(r"<updated>(.*?)</updated>", entry)
        term = re.search(r'term="(.*?)"', entry)
        form = term.group(1) if term else ""
        if form and form != "10-K":
            continue
        if not href:
            continue
        index_htm = href.group(1)
        if not index_htm.endswith("-index.htm") and not index_htm.endswith("-index.html"):
            continue
        filings.append(
            {
                "index_url": index_htm,
                "updated": updated.group(1) if updated else "",
            }
        )
    return filings


def filing_index_json_url(index_url: str) -> str:
    return index_url.replace("-index.htm", "-index.json").replace("-index.html", "-index.json")


def instance_url_from_index(index_json: dict) -> tuple[str, str]:
    period = (index_json.get("filingInfo") or {}).get("period") or ""
    docs = index_json.get("filingDocs") or {}
    data_files = ((docs.get("data-files") or {}).get("files")) or []
    extracted = None
    instance = None
    extracted_size = 0
    instance_size = 0
    for wrap in data_files:
        item = wrap.get("file", wrap)
        doc = item.get("doc") or ""
        href = item.get("doc-href") or ""
        typ = item.get("type") or ""
        desc = (item.get("desc") or "").upper()
        size = int(item.get("size") or 0)
        if doc.endswith("_htm.xml"):
            extracted = href
            extracted_size = size
        if typ == "EX-101.INS" or "INSTANCE DOCUMENT" in desc:
            instance = href
            instance_size = size
    if extracted and extracted_size >= 100_000:
        return extracted, period
    if instance and instance_size >= 100_000:
        return instance, period
    url = extracted or instance
    if not url:
        raise RuntimeError("No XBRL instance found in filing index")
    return url, period


def parse_instance(path: Path) -> tuple[dict, list[dict]]:
    # Two passes: some older instances place facts before context definitions.
    contexts: dict[str, dict] = {}
    for _event, elem in ET.iterparse(path, events=("end",)):
        tag = _local(elem.tag)
        if tag == "context":
            cid = elem.attrib.get("id")
            instant = start = end = None
            dims = []
            for child in elem.iter():
                ct = _local(child.tag)
                if ct == "instant":
                    instant = (child.text or "").strip()
                elif ct == "startDate":
                    start = (child.text or "").strip()
                elif ct == "endDate":
                    end = (child.text or "").strip()
                elif ct in ("explicitMember", "typedMember"):
                    dims.append(
                        (
                            child.attrib.get("dimension") or "",
                            (child.text or "").strip(),
                        )
                    )
            contexts[cid] = {
                "instant": instant,
                "start": start,
                "end": end,
                "dims": dims,
            }
            elem.clear()

    facts: list[dict] = []
    for _event, elem in ET.iterparse(path, events=("end",)):
        tag = _local(elem.tag)
        if elem.attrib.get("contextRef"):
            text = (elem.text or "").strip()
            if text:
                facts.append(
                    {
                        "tag": tag,
                        "norm": _norm(tag),
                        "context": elem.attrib.get("contextRef"),
                        "unit": elem.attrib.get("unitRef"),
                        "value": text,
                    }
                )
        elem.clear()
    return contexts, facts


def _year_end(ctx: dict) -> str | None:
    date = ctx.get("instant") or ctx.get("end")
    if date and date.endswith("-12-31"):
        return date
    return None


def _dim_pairs(ctx: dict) -> list[tuple[str, str]]:
    return [(d.lower(), m.lower()) for d, m in (ctx.get("dims") or [])]


def _is_holding_company(ctx: dict) -> bool:
    pairs = _dim_pairs(ctx)
    blob = " ".join(f"{d} {m}" for d, m in pairs)
    if "assetacquisitionaxis" in blob:
        return False
    if "businesssegment" in blob:
        return False
    if "subsidiariesmember" in blob:
        return False
    subsidiary_tokens = (
        "banknamember",
        "bankn.a",
        "citibank",
        "chasebank",
        "jpmorganchasebank",
        "insureddepository",
        "subsidiary",
    )
    if any(tok in blob for tok in subsidiary_tokens):
        return False
    for dim, member in pairs:
        if "legalentityaxis" in dim:
            if "parentcompany" in member or "bankholding" in member:
                continue
            return False
        if "consolidatedentitiesaxis" in dim:
            if "parentcompany" in member:
                continue
            return False
    return True


def _approach(ctx: dict) -> str:
    blob = " ".join(f"{d} {m}" for d, m in _dim_pairs(ctx))
    if "advanced" in blob:
        return "advanced"
    if "standard" in blob:
        return "standardized"
    return "unspecified"


def _phase(ctx: dict) -> str:
    blob = " ".join(f"{d} {m}" for d, m in _dim_pairs(ctx))
    if "transitional" in blob:
        return "transitional"
    return "fully_phased_or_unspecified"


def _to_float(value: str) -> float | None:
    try:
        return float(value.replace(",", ""))
    except ValueError:
        return None


def _classify(norm: str) -> str | None:
    if any(tok in norm for tok in EXCLUDE_TAG_TOKENS):
        return None
    if norm in RATIO_TAGS:
        return "cet1_ratio"
    if norm in CAPITAL_TAGS:
        return "cet1_capital"
    if norm in RWA_TAGS:
        return "rwa"
    if norm in SLR_TAGS:
        return "slr"
    if norm in NI_TAGS:
        return "net_income"
    if norm in EQUITY_TAGS:
        return "equity"
    if norm in ASSET_TAGS:
        return "assets"
    return None


def _match_capital_rwa(capitals, rwas, reported, capital, rwa):
    if not capitals or not rwas or reported is None:
        return capital, rwa
    best = None
    for cap in capitals:
        for rw in rwas:
            if not rw["value"]:
                continue
            implied = cap["value"] / rw["value"]
            gap = abs(implied - reported)
            score = gap
            if cap["approach"] == "standardized":
                score -= 0.00001
            if best is None or score < best[0]:
                best = (score, cap, rw)
    if best and best[0] < 0.01:
        return best[1], best[2]
    return capital, rwa


def _pick_fact(candidates: list[dict], prefer_standardized: bool) -> dict | None:
    if not candidates:
        return None
    ranked = []
    for fact in candidates:
        score = 0
        if prefer_standardized:
            if fact["approach"] == "standardized":
                score += 30
            elif fact["approach"] == "unspecified":
                score += 15
            elif fact["approach"] == "advanced":
                score += 5
            if fact["phase"] != "transitional":
                score += 8
        score -= fact["n_dims"]
        ranked.append((score, fact))
    ranked.sort(key=lambda x: x[0], reverse=True)
    return ranked[0][1]


def extract_year_rows(path: Path, bank: dict, source_url: str, filing_period: str) -> list[dict]:
    contexts, facts = parse_instance(path)
    buckets: dict[tuple[int, str], list[dict]] = {}
    min_year = min(US_FISCAL_YEARS)
    max_year = max(US_FISCAL_YEARS)

    for fact in facts:
        ctx = contexts.get(fact["context"])
        if not ctx:
            continue
        date = _year_end(ctx)
        if not date:
            continue
        year = int(date[:4])
        if year < min_year or year > max_year:
            continue
        value = _to_float(fact["value"])
        if value is None:
            continue
        kind = _classify(fact["norm"])
        if kind is None:
            continue
        if kind == "net_income" and not ctx.get("start"):
            continue
        if kind in {"cet1_ratio", "cet1_capital", "rwa", "slr"} and not _is_holding_company(ctx):
            continue
        if kind in {"net_income", "equity", "assets"} and ctx.get("dims"):
            continue
        rec = {
            "value": value,
            "tag": fact["tag"],
            "approach": _approach(ctx),
            "phase": _phase(ctx),
            "n_dims": len(ctx.get("dims") or []),
        }
        buckets.setdefault((year, kind), []).append(rec)

    rows = []
    for year in sorted({year for year, _kind in buckets}):
        ratio = _pick_fact(buckets.get((year, "cet1_ratio"), []), True)
        capital = _pick_fact(buckets.get((year, "cet1_capital"), []), True)
        rwa = _pick_fact(buckets.get((year, "rwa"), []), True)
        if ratio and ratio["value"] > 1:
            ratio = dict(ratio)
            ratio["value"] = ratio["value"] / 100.0
        capital, rwa = _match_capital_rwa(
            buckets.get((year, "cet1_capital"), []),
            buckets.get((year, "rwa"), []),
            ratio["value"] if ratio else None,
            capital,
            rwa,
        )
        slr = _pick_fact(buckets.get((year, "slr"), []), False)
        ni = _pick_fact(buckets.get((year, "net_income"), []), False)
        equity = _pick_fact(buckets.get((year, "equity"), []), False)
        assets = _pick_fact(buckets.get((year, "assets"), []), False)
        row = {
            "bank_id": bank["bank_id"],
            "bank_name": bank["name"],
            "country": bank["country"],
            "region": bank["region"],
            "year": year,
            "source": "SEC EDGAR Form 10-K XBRL",
            "source_url": source_url,
            "filing_period": filing_period,
            "cet1_ratio_reported": ratio["value"] if ratio else None,
            "cet1_capital": capital["value"] if capital else None,
            "rwa": rwa["value"] if rwa else None,
            "tier1_leverage_ratio": slr["value"] if slr else None,
            "net_income": ni["value"] if ni else None,
            "equity": equity["value"] if equity else None,
            "total_assets": assets["value"] if assets else None,
            "capital_approach": (ratio or capital or {}).get("approach") if (ratio or capital) else None,
            "cet1_ratio_tag": ratio["tag"] if ratio else None,
            "cet1_capital_tag": capital["tag"] if capital else None,
            "rwa_tag": rwa["tag"] if rwa else None,
            "total_assets_tag": assets["tag"] if assets else None,
        }
        if row["cet1_capital"] and row["rwa"]:
            row["cet1_ratio"] = row["cet1_capital"] / row["rwa"]
        else:
            row["cet1_ratio"] = row["cet1_ratio_reported"]
        rows.append(row)
    return rows


def _coalesce_latest(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["bank_id", "year", "filing_fiscal_year"])
    capital_cols = [
        "cet1_ratio",
        "cet1_ratio_reported",
        "cet1_capital",
        "rwa",
        "tier1_leverage_ratio",
        "capital_approach",
        "cet1_ratio_tag",
        "cet1_capital_tag",
        "rwa_tag",
        "source_url",
        "filing_period",
        "filing_fiscal_year",
    ]
    rows = []
    for (_, _), grp in df.groupby(["bank_id", "year"], sort=False):
        out = {}
        complete = grp.dropna(subset=["cet1_capital", "rwa"])
        source = complete if len(complete) else grp
        for col in grp.columns:
            series = source[col] if col in capital_cols else grp[col]
            valid = series.dropna()
            out[col] = valid.iloc[-1] if len(valid) else pd.NA
        if pd.notna(out.get("cet1_capital")) and pd.notna(out.get("rwa")) and out["rwa"]:
            out["cet1_ratio"] = out["cet1_capital"] / out["rwa"]
        rows.append(out)
    return pd.DataFrame(rows)


def _duration_days(ctx: dict) -> int | None:
    start = ctx.get("start")
    end = ctx.get("end")
    if not start or not end:
        return None
    try:
        start_d = date.fromisoformat(start)
        end_d = date.fromisoformat(end)
    except ValueError:
        return None
    return (end_d - start_d).days


def _is_annual_duration(ctx: dict) -> bool:
    days = _duration_days(ctx)
    return days is not None and days >= 350


def _classify_payout(norm: str) -> str | None:
    if any(tok in norm for tok in EXCLUDE_TAG_TOKENS):
        return None
    if norm in DIVIDEND_COMMON_CASHFLOW_TAGS:
        return "dividends_common_cashflow"
    if norm in DIVIDEND_COMMON_CASH_TAGS:
        return "dividends_common_cash"
    if norm in DIVIDEND_TOTAL_CASHFLOW_TAGS:
        return "dividends_total_cashflow"
    if norm in DIVIDEND_ORDINARY_CASHFLOW_TAGS:
        return "dividends_ordinary_cashflow"
    if norm in PREFERRED_DIVIDEND_CASHFLOW_TAGS:
        return "dividends_preferred_cashflow"
    if norm in PREFERRED_DIVIDEND_CASH_TAGS:
        return "dividends_preferred_cash"
    if norm in PREFERRED_DIVIDEND_DECLARED_TAGS:
        return "dividends_preferred_declared"
    if norm in BUYBACK_CASHFLOW_TAGS:
        return "buybacks_cashflow"
    if norm in BUYBACK_RETIRED_TAGS:
        return "buybacks_retired"
    if norm in BUYBACK_PERIOD_TAGS:
        return "buybacks_period"
    return None


def _pick_payout_fact(candidates: list[dict]) -> dict | None:
    if not candidates:
        return None
    ranked = sorted(
        candidates,
        key=lambda fact: (fact["n_dims"], -abs(fact["value"])),
    )
    return ranked[0]


def _as_outflow(fact: dict | None) -> dict | None:
    if fact is None:
        return None
    out = dict(fact)
    out["value"] = abs(float(fact["value"]))
    return out


def _select_common_dividends(year_buckets: dict[str, list[dict]]) -> tuple[dict | None, str | None]:
    common_cf = _as_outflow(_pick_payout_fact(year_buckets.get("dividends_common_cashflow", [])))
    if common_cf:
        return common_cf, "PaymentsOfDividendsCommonStock"

    common_cash = _as_outflow(_pick_payout_fact(year_buckets.get("dividends_common_cash", [])))
    if common_cash:
        return common_cash, "DividendsCommonStockCash"

    preferred = _as_outflow(
        _pick_payout_fact(year_buckets.get("dividends_preferred_cashflow", []))
        or _pick_payout_fact(year_buckets.get("dividends_preferred_cash", []))
        or _pick_payout_fact(year_buckets.get("dividends_preferred_declared", []))
    )
    total_cf = _as_outflow(_pick_payout_fact(year_buckets.get("dividends_total_cashflow", [])))
    if total_cf and preferred and total_cf["value"] >= preferred["value"]:
        isolated = dict(total_cf)
        isolated["value"] = total_cf["value"] - preferred["value"]
        isolated["tag"] = f"{total_cf['tag']}-preferred"
        return isolated, "PaymentsOfDividends minus preferred dividends"
    if total_cf:
        return total_cf, "PaymentsOfDividends"

    ordinary = _as_outflow(_pick_payout_fact(year_buckets.get("dividends_ordinary_cashflow", [])))
    if ordinary and preferred and ordinary["value"] >= preferred["value"]:
        isolated = dict(ordinary)
        isolated["value"] = ordinary["value"] - preferred["value"]
        isolated["tag"] = f"{ordinary['tag']}-preferred"
        return isolated, "PaymentsOfOrdinaryDividends minus preferred dividends"
    return None, None


def _select_common_buybacks(year_buckets: dict[str, list[dict]]) -> tuple[dict | None, str | None]:
    cashflow = _as_outflow(_pick_payout_fact(year_buckets.get("buybacks_cashflow", [])))
    if cashflow:
        return cashflow, "PaymentsForRepurchaseOfCommonStock"
    retired = _as_outflow(_pick_payout_fact(year_buckets.get("buybacks_retired", [])))
    if retired:
        return retired, "StockRepurchasedAndRetiredDuringPeriodValue"
    period = _as_outflow(_pick_payout_fact(year_buckets.get("buybacks_period", [])))
    if period:
        return period, "StockRepurchasedDuringPeriodValue"
    return None, None


def extract_payout_year_rows(path: Path, bank: dict, source_url: str, filing_period: str) -> list[dict]:
    """Pull annual common dividends and common buybacks from a 10-K instance."""
    contexts, facts = parse_instance(path)
    buckets: dict[tuple[int, str], list[dict]] = {}
    min_year = min(US_FISCAL_YEARS)
    max_year = max(US_FISCAL_YEARS)

    for fact in facts:
        ctx = contexts.get(fact["context"])
        if not ctx:
            continue
        date = _year_end(ctx)
        if not date or not _is_annual_duration(ctx):
            continue
        year = int(date[:4])
        if year < min_year or year > max_year:
            continue
        value = _to_float(fact["value"])
        if value is None:
            continue
        kind = _classify_payout(fact["norm"])
        if kind is None:
            continue
        if ctx.get("dims"):
            continue
        rec = {
            "value": value,
            "tag": fact["tag"],
            "n_dims": len(ctx.get("dims") or []),
        }
        buckets.setdefault((year, kind), []).append(rec)

    rows = []
    years = sorted({year for year, _kind in buckets})
    for year in years:
        year_buckets = {
            kind: recs for (bucket_year, kind), recs in buckets.items() if bucket_year == year
        }
        dividends, dividend_method = _select_common_dividends(year_buckets)
        buybacks, buyback_method = _select_common_buybacks(year_buckets)
        if dividends is None and buybacks is None:
            continue
        rows.append(
            {
                "bank_id": bank["bank_id"],
                "bank_name": bank["name"],
                "country": bank["country"],
                "region": bank["region"],
                "year": year,
                "common_dividends": dividends["value"] if dividends else None,
                "common_buybacks": buybacks["value"] if buybacks else None,
                "common_dividends_tag": dividends["tag"] if dividends else None,
                "common_buybacks_tag": buybacks["tag"] if buybacks else None,
                "dividend_method": dividend_method,
                "buyback_method": buyback_method,
                "source": "SEC EDGAR Form 10-K XBRL",
                "source_url": source_url,
                "filing_period": filing_period,
            }
        )
    return rows


def _coalesce_latest_payouts(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["bank_id", "year", "filing_fiscal_year"])
    rows = []
    for (_, _), grp in df.groupby(["bank_id", "year"], sort=False):
        out = {}
        for col in grp.columns:
            valid = grp[col].dropna()
            out[col] = valid.iloc[-1] if len(valid) else pd.NA
        rows.append(out)
    return pd.DataFrame(rows)


def _download_us_10k_instance(bank: dict, filing: dict, raw_dir: Path) -> tuple[Path, str, str, int] | None:
    index_url = filing_index_json_url(filing["index_url"])
    try:
        index_json = get_json(index_url, pause=0.2)
    except Exception:
        return None
    form = (index_json.get("filingInfo") or {}).get("type") or ""
    if form and form != "10-K":
        return None
    period = (index_json.get("filingInfo") or {}).get("period") or ""
    if not period:
        return None
    fy = int(period[:4])
    if fy < 2015 or fy > 2025:
        return None
    try:
        inst_url, period = instance_url_from_index(index_json)
    except RuntimeError:
        return None
    dest = raw_dir / f"{bank['bank_id']}_{period}_{Path(inst_url).name}"
    if dest.exists() and dest.stat().st_size < 100_000:
        dest.unlink()
    download(inst_url, dest, pause=0.25)
    if dest.stat().st_size < 100_000:
        print(f"Skip tiny instance {dest.name}")
        return None
    return dest, inst_url, period, fy


def fetch_and_extract_us_with_payouts() -> tuple[pd.DataFrame, pd.DataFrame]:
    capital_rows: list[dict] = []
    payout_rows: list[dict] = []
    raw_dir = RAW_DIR / "sec"
    raw_dir.mkdir(parents=True, exist_ok=True)
    for bank in US_BANKS:
        filings = list_10k_filings(bank["cik"])
        for filing in filings:
            downloaded = _download_us_10k_instance(bank, filing, raw_dir)
            if downloaded is None:
                continue
            dest, inst_url, period, fy = downloaded
            rows = extract_year_rows(dest, bank, inst_url, period)
            payouts = extract_payout_year_rows(dest, bank, inst_url, period)
            for row in rows:
                row["filing_fiscal_year"] = fy
            for row in payouts:
                row["filing_fiscal_year"] = fy
            capital_rows.extend(rows)
            payout_rows.extend(payouts)
            print(
                f"US {bank['bank_id']} FY{fy}: {len(rows)} capital rows, "
                f"{len(payouts)} payout rows from {Path(inst_url).name}"
            )
    capital = pd.DataFrame(capital_rows)
    payouts = pd.DataFrame(payout_rows)
    if capital.empty:
        raise RuntimeError("No US 10-K rows extracted")
    if payouts.empty:
        raise RuntimeError("No US 10-K payout rows extracted")
    return (
        _coalesce_latest(capital).reset_index(drop=True),
        _coalesce_latest_payouts(payouts).reset_index(drop=True),
    )


def fetch_and_extract_us() -> pd.DataFrame:
    capital, _payouts = fetch_and_extract_us_with_payouts()
    return capital


def fetch_and_extract_us_payouts() -> pd.DataFrame:
    _capital, payouts = fetch_and_extract_us_with_payouts()
    return payouts
