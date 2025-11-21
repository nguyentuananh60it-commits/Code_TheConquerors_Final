"""
Core Matching module for Bank–GL reconciliation.

Implements:
- Core layer: normalization, FX conversion, candidate generation, scoring, and Hungarian/greedy matching.
- Business layer: fee/refund detection, duplicate handling, FX rounding, basic split/group heuristics.

No ML dependencies; text similarity is stubbed or simple.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import math
import numpy as np
import pandas as pd
import re
import unicodedata


def _strip_diacritics(s: str) -> str:
    try:
        nkfd = unicodedata.normalize("NFKD", s)
        return "".join(ch for ch in nkfd if not unicodedata.combining(ch))
    except Exception:
        return s


def normalize_text(s: Any) -> str:
    """
    Normalize arbitrary text for matching.
    - Replace unicode dashes with '-'
    - Lowercase, strip diacritics
    - Keep only a-z 0-9 () % - and spaces
    - Collapse spaces
    """
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return ""
    s = str(s)
    s = s.replace("–", "-").replace("—", "-")
    s = _strip_diacritics(s).lower().strip()
    s = re.sub(r"[^a-z0-9\s\-()%]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


_NOISE_TOKENS = {
    "cty", "cong", "ty", "tnhh", "co", "ltd", "company",
    "trach", "nhiem", "huu", "han", "jsc", "joint", "stock",
    "trachnhiem", "tnhhmtv", "mtv", "cp", "co.", "ltd.",
}


def normalize_partner(name: Any) -> str:
    """
    Normalize partner/customer/supplier name for matching.
    """
    base = normalize_text(name)
    if not base:
        return "unknown"
    tokens = [t for t in base.split() if t and t not in _NOISE_TOKENS]
    return " ".join(tokens) if tokens else "unknown"


def normalize_desc(desc: Any) -> str:
    """Apply normalize_text for description (ensuring dash normalization)."""
    if desc is None:
        return ""
    s = str(desc).replace("–", "-").replace("—", "-")
    return normalize_text(s)



def parse_bank_dates(bank: pd.DataFrame) -> pd.DataFrame:
    bank = bank.copy()
    bank["txn_date_dt"] = pd.to_datetime(bank["txn_date"], format="%m/%d/%Y", errors="coerce")
    bad = bank["txn_date_dt"].isna().mean()
    if bad > 0.01:
        raise ValueError(f"Too many invalid bank dates: {bad*100:.2f}%")
    return bank


def parse_gl_dates(gl: pd.DataFrame) -> pd.DataFrame:
    gl = gl.copy()
    gl["post_date_dt"] = pd.to_datetime(gl["post_date"], errors="coerce")
    bad = gl["post_date_dt"].isna().mean()
    if bad > 0.01:
        raise ValueError(f"Too many invalid GL dates: {bad*100:.2f}%")
    return gl


def prepare_fx_rates(fx: pd.DataFrame) -> pd.DataFrame:
    fx = fx.copy()
    date_col = "date" if "date" in fx.columns else ("rate_date" if "rate_date" in fx.columns else None)
    if date_col is None:
        raise ValueError("FX rates requires 'date' or 'rate_date' column")
    fx["date_dt"] = pd.to_datetime(fx[date_col], errors="coerce")
    fx = fx.dropna(subset=["date_dt"]).sort_values("date_dt")

    if not {"USD_VND", "EUR_VND"}.intersection(fx.columns):
        if {"currency", "rate_vnd"}.issubset(fx.columns):
            pivot = fx.pivot_table(index="date_dt", columns="currency", values="rate_vnd", aggfunc="last")
            pivot.columns = [f"{c}_VND" if c in {"USD", "EUR"} else str(c) for c in pivot.columns]
            pivot = pivot.reset_index()
            return pivot.sort_values("date_dt")
        else:
            raise ValueError("FX format not recognized: need USD_VND/EUR_VND or currency/rate_vnd format")
    return fx


def _merge_asof_rate(series_dates: pd.Series, fx: pd.DataFrame, col: str) -> Tuple[pd.Series, pd.Series]:
    left = pd.DataFrame({"date": series_dates})
    prev = pd.merge_asof(left.sort_values("date"), fx[["date_dt", col]].sort_values("date_dt"), left_on="date", right_on="date_dt", direction="backward")[col]
    need = prev.isna()
    if need.any():
        fwd = pd.merge_asof(left.loc[need, ["date"]].sort_values("date"), fx[["date_dt", col]].sort_values("date_dt"), left_on="date", right_on="date_dt", direction="forward")[col]
        prev.loc[need] = fwd.values
    source = pd.Series(index=series_dates.index, dtype=object)
    exact_mask = series_dates.isin(set(fx["date_dt"]))
    source.loc[exact_mask] = "exact"
    source.loc[source.isna()] = "approx"
    return prev, source


def apply_fx_policy(bank: pd.DataFrame, fx: pd.DataFrame) -> pd.DataFrame:
    bank = bank.copy()
    fx_clean = prepare_fx_rates(fx)

    amounts = []
    rates = []
    srcs = []
    for idx, row in bank.iterrows():
        cur = str(row.get("currency", "VND")).upper()
        amt = float(row.get("amount", 0.0))
        dt = row.get("txn_date_dt")
        if cur == "VND":
            amounts.append(amt)
            rates.append(math.nan)
            srcs.append(None)
        elif cur in {"USD", "EUR"}:
            col = f"{cur}_VND"
            if col not in fx_clean.columns:
                raise ValueError(f"FX column missing: {col}")
            rate_series, src_series = _merge_asof_rate(pd.Series([dt]), fx_clean, col)
            rate = float(rate_series.iloc[0]) if not pd.isna(rate_series.iloc[0]) else math.nan
            amounts.append(amt * rate if not math.isnan(rate) else math.nan)
            rates.append(rate)
            srcs.append(src_series.iloc[0])
        else:
            raise ValueError(f"Unsupported currency: {cur}")
    bank["amount_vnd"] = amounts
    bank["rate_used"] = rates
    bank["fx_lookup_source"] = srcs
    return bank


REF_PATTERN = re.compile(
    r"(USDTXN-[A-Z0-9]+|EURTXN-[A-Z0-9]+|TXN-[A-Z0-9]+|FEE-[A-Z0-9]+|FE-[A-Z0-9]+|SRV-[A-Z0-9]+|ADJ-[A-Z0-9]+)",
    re.IGNORECASE,
)


def extract_ref(raw_ref: Any, desc: Any) -> str:
    if raw_ref is not None and str(raw_ref).strip():
        return str(raw_ref).strip().upper()
    text = f"{desc or ''}"
    m = REF_PATTERN.search(text.upper())
    return m.group(0).upper() if m else "-"


def get_bank_prefix(ref_clean: str) -> str:
    r = (ref_clean or "").upper()
    if r.startswith("USDTXN-"): return "USDTXN"
    if r.startswith("EURTXN-"): return "EURTXN"
    if r.startswith("TXN-"):    return "TXN"
    if r.startswith("FEE-"):    return "FEE"
    if r.startswith("FE-"):     return "FE"
    if r.startswith("SRV-"):    return "SRV"
    if r.startswith("ADJ-"):    return "ADJ"
    return "OTHER"


def get_root_ref(ref_clean: str) -> str:
    if not ref_clean:
        return "-"
    r = ref_clean.upper()
    return r[:-2] if r.endswith("-R") else r


ACCOUNT_MAP: Dict[str, str] = {
    "511001": "TUITION",
    "642002": "FEE",
    "642001": "SERVICE",
    "711001": "REFUND",
    "131002": "FX_RECEIPT",
    "131003": "FX_RECEIPT",
    "338001": "ADJUSTMENT",
}


def get_gl_prefix(doc_no: str) -> str:
    d = (doc_no or "").upper()
    if d.startswith("RCPTFX-"): return "RCPTFX"
    if d.startswith("RCPT-"):   return "RCPT"
    if d.startswith("BANKFEE-"):return "BANKFEE"
    if d.startswith("ADJ-"):    return "ADJ"
    if d.startswith("EXP-"):    return "EXP"
    if d.startswith("SRV"):     return "SRVRCPT"
    return "OTHER"


def map_account_type(account: Any) -> str:
    return ACCOUNT_MAP.get(str(account), "OTHER")


def infer_txn_category(bank_prefix: str, desc_clean: str, amount_vnd: float) -> str:
    s = desc_clean or ""
    has_refund = any(k in s for k in ["refund", "reversal", "rfd", "hoan tien"])
    has_group = any(k in s for k in ["group", "batch"])
    has_part = ("part " in s) or ("(part" in s)
    is_negative = amount_vnd < 0

    if has_group: return "TUITION_GROUP"
    if has_part:  return "TUITION_SPLIT"
    if has_refund or is_negative: return "REFUND"
    if bank_prefix in {"USDTXN", "EURTXN"}: return "FX_RECEIPT"
    if bank_prefix == "TXN": return "TUITION"
    if bank_prefix in {"FEE", "FE"}: return "FEE"
    if bank_prefix == "SRV": return "SERVICE"
    if bank_prefix == "ADJ": return "ADJUSTMENT"
    return "OTHER"



def _date_amount_filter(bank: pd.DataFrame, gl: pd.DataFrame) -> pd.DataFrame:
    """Small-data approach: build candidates under date/amount windows."""
    b = bank[["bank_id", "txn_date_dt", "amount_vnd", "currency", "ref_clean", "bank_prefix", "desc_clean", "partner_clean"]].copy()
    g = gl[["gl_id", "post_date_dt", "amount", "doc_no", "gl_prefix", "gl_txn_type", "desc_clean", "partner_clean", "account"]].copy()

    b["key"] = 1
    g["key"] = 1
    merged = b.merge(g, on="key", suffixes=("_bank", "_gl"))
    merged.drop(columns=["key"], inplace=True)

    merged["delta_days"] = (merged["txn_date_dt"] - merged["post_date_dt"]).abs().dt.days
    merged["delta_amount_abs"] = (merged["amount_vnd"] - merged["amount"]).abs()
    denom = merged[["amount_vnd", "amount"]].abs().max(axis=1).replace(0, 1)
    merged["delta_amount_pct"] = merged["delta_amount_abs"] / denom

    mask = (merged["delta_days"] <= 3) & ((merged["delta_amount_pct"] <= 0.006) | (merged["delta_amount_abs"] <= 10_000))
    candidates = merged.loc[mask].copy()
    candidates["same_currency"] = True
    candidates["bank_currency"] = candidates["currency"]
    return candidates


def generate_core_candidates(bank: pd.DataFrame, gl: pd.DataFrame, fx: pd.DataFrame | None = None) -> pd.DataFrame:
    return _date_amount_filter(bank, gl)



def compute_f_ref(bank_prefix: str, gl_prefix: str, bank_currency: str) -> float:
    bp = (bank_prefix or "OTHER").upper()
    gp = (gl_prefix or "OTHER").upper()
    cur = (bank_currency or "VND").upper()

    top_pairs = {
        ("USDTXN", "RCPTFX"),
        ("EURTXN", "RCPTFX"),
        ("FEE", "BANKFEE"),
        ("TXN", "RCPT"),
        ("SRV", "RCPT"),
        ("SRV", "SRVRCPT"),
    }
    if (bp, gp) in top_pairs:
        return 1.0
    if bp == "TXN" and gp == "RCPTFX" and cur in {"USD", "EUR"}:
        return 1.0

    second_pairs = {("FE", "ADJ"), ("FEE", "EXP")}
    if (bp, gp) in second_pairs:
        return 0.8

    if bp == "TXN" and gp == "ADJ":
        return 0.6

    return 0.0



def _has_pending(desc: str) -> bool:
    s = desc or ""
    return ("pending" in s) or ("visa" in s)


def compute_f_amt(delta_amount_abs: float, delta_amount_pct: float, amount_bank_vnd: float, amount_gl: float, desc_bank: str, desc_gl: str) -> float:
    if delta_amount_abs <= 5_000:
        f = 1.0
    else:
        f = max(0.0, 1.0 - (delta_amount_pct / 0.006))
    sign_mismatch = (amount_bank_vnd >= 0) != (amount_gl >= 0)
    if sign_mismatch:
        desc = f"{desc_bank} {desc_gl}"
        if any(k in desc for k in ["fee", "refund", "reversal", "rfd", "phi"]):
            f *= 0.7
        else:
            f *= 0.2
    return float(max(0.0, min(1.0, f)))


def compute_f_date(delta_days: int, pending_flag: bool = False) -> float:
    if pending_flag:
        return max(0.0, 1.0 - 0.1 * float(delta_days))
    return max(0.0, 1.0 - 0.25 * float(delta_days))


def _token_set(s: str) -> set:
    return set(t for t in (s or "").split() if t)


def compute_f_partner(partner_bank: str, partner_gl: str) -> float:
    nb = normalize_partner(partner_bank)
    ng = normalize_partner(partner_gl)
    if nb == "unknown" or ng == "unknown":
        return 0.0
    a, b = _token_set(nb), _token_set(ng)
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def compute_score_row(row: pd.Series) -> float:
    f_amt = row["f_amt"]
    f_date = row["f_date"]
    f_text = 0.5
    f_ref = row["f_ref"]
    f_partner = row["f_partner"]
    score = 0.35 * f_amt + 0.20 * f_date + 0.25 * f_text + 0.15 * f_ref + 0.05 * f_partner
    return float(max(0.0, min(1.0, score)))


def score_core_candidates(candidates_df: pd.DataFrame) -> pd.DataFrame:
    df = candidates_df.copy()
    if df.empty:
        df["match_score"] = []
        return df

    df["f_amt"] = [
        compute_f_amt(a, p, ab, ag, db, dg)
        for a, p, ab, ag, db, dg in zip(
            df["delta_amount_abs"], df["delta_amount_pct"], df["amount_vnd"], df["amount"], df["desc_clean_bank"], df["desc_clean_gl"]
        )
    ]
    df["f_date"] = [compute_f_date(d, _has_pending(s)) for d, s in zip(df["delta_days"], df["desc_clean_bank"])]
    df["f_ref"] = [compute_f_ref(bp, gp, cur) for bp, gp, cur in zip(df["bank_prefix"], df["gl_prefix"], df["bank_currency"])]
    df["f_partner"] = [compute_f_partner(pb, pg) for pb, pg in zip(df["partner_clean_bank"], df["partner_clean_gl"])]
    df["match_score"] = [compute_score_row(r) for _, r in df.iterrows()]

    def _label(x: float) -> str:
        if x >= 0.80:
            return "Matched"
        if x >= 0.65:
            return "Review"
        return "Unmatched"

    df["initial_label"] = df["match_score"].map(_label)
    return df



def apply_hungarian_matching(scored_df: pd.DataFrame) -> pd.DataFrame:
    if scored_df.empty:
        return scored_df.copy()
    try:
        from scipy.optimize import linear_sum_assignment  # type: ignore

        banks = scored_df["bank_id"].astype(str).unique()
        gls = scored_df["gl_id"].astype(str).unique()
        bank_index = {b: i for i, b in enumerate(banks)}
        gl_index = {g: i for i, g in enumerate(gls)}
        cost = np.ones((len(banks), len(gls)), dtype=float)
        for _, r in scored_df.iterrows():
            i = bank_index[str(r["bank_id"])]
            j = gl_index[str(r["gl_id"])]
            cost[i, j] = min(cost[i, j], 1.0 - float(r["match_score"]))
        row_ind, col_ind = linear_sum_assignment(cost)
        chosen: List[int] = []
        for i, j in zip(row_ind, col_ind):
            if cost[i, j] < 1.0:  # there exists a candidate
                mask = (scored_df["bank_id"].astype(str) == banks[i]) & (scored_df["gl_id"].astype(str) == gls[j])
                idxs = scored_df[mask].sort_values("match_score", ascending=False).index
                if len(idxs) > 0:
                    chosen.append(int(idxs[0]))
        matched = scored_df.loc[chosen].copy()
    except Exception:
        temp = scored_df.sort_values("match_score", ascending=False).copy()
        used_b, used_g = set(), set()
        picks: List[int] = []
        for idx, r in temp.iterrows():
            b = r["bank_id"]
            g = r["gl_id"]
            if b in used_b or g in used_g:
                continue
            used_b.add(b)
            used_g.add(g)
            picks.append(idx)
        matched = temp.loc[picks].copy()

    def _to_label(s: float) -> str:
        if s >= 0.80:
            return "Matched"
        if s >= 0.65:
            return "Review"
        return "Unmatched"

    matched["label"] = matched["match_score"].map(_to_label)
    return matched.reset_index(drop=True)



def detect_fee_case(desc_clean: str, amount_vnd: float) -> bool:
    if abs(amount_vnd) >= 200_000:
        return False
    s = desc_clean or ""
    keys = ["fee", "bank fee", "bank charge", "swift", "charge", "phi ngan hang", "phi"]
    return any(k in s for k in keys)


def detect_refund_case(desc_clean: str, amount_vnd: float) -> bool:
    s = desc_clean or ""
    if amount_vnd < 0:
        return True
    return any(k in s for k in ["refund", "reversal", "rfd", "hoan tien"])


def _fx_rounding_ok(a: float, b: float) -> bool:
    return abs(a - b) < 1_000


def postprocess_business_logic(matched_df: pd.DataFrame, bank_df: pd.DataFrame, gl_df: pd.DataFrame) -> pd.DataFrame:
    if matched_df.empty:
        return matched_df.copy()
    bcols = [
        "bank_id", "txn_date_dt", "amount_vnd", "currency", "desc_clean", "partner_clean",
        "ref_clean", "bank_prefix", "txn_category",
    ]
    gcols = [
        "gl_id", "post_date_dt", "amount", "doc_no", "gl_prefix", "gl_txn_type", "partner_clean", "account",
    ]
    bank_sel = bank_df[bcols].rename(columns={c: f"bank_{c}" for c in bcols})
    gl_sel = gl_df[gcols].rename(columns={c: f"gl_{c}" for c in gcols})

    df = matched_df.merge(bank_sel, left_on="bank_id", right_on="bank_bank_id", how="left").merge(
        gl_sel, left_on="gl_id", right_on="gl_gl_id", how="left"
    )

    dup_key = (
        df["bank_txn_date_dt"].dt.date.astype(str)
        + "|" + df["bank_amount_vnd"].round(0).astype(str)
        + "|" + df["bank_desc_clean"].fillna("")
        + "|" + df["bank_ref_clean"].fillna("")
    )
    df["duplicate_flag"] = dup_key.duplicated(keep="first")
    df.loc[df["duplicate_flag"], ["label"]] = "Unmatched"
    df.loc[df["duplicate_flag"], "note"] = "Duplicate transaction ignored."

    fee_flags = []
    refund_flags = []
    match_types = []
    mismatch_types = []
    notes = []

    for _, r in df.iterrows():
        fee = detect_fee_case(r.get("bank_desc_clean", ""), float(r.get("bank_amount_vnd", 0.0)))
        refund = detect_refund_case(r.get("bank_desc_clean", ""), float(r.get("bank_amount_vnd", 0.0)))
        fee_flags.append(fee)
        refund_flags.append(refund)
        mtype = r.get("label", "Unmatched")
        mmtype = None
        note = r.get("note", "") or ""

        if fee:
            if float(r.get("bank_amount_vnd", 0.0)) < 0:
                mtype = "REFUND"
                mmtype = "REFUND"
                note = (note + " Refund fee detected (negative fee).").strip()
            else:
                mtype = "FEE"
                mmtype = "FEE_ADJUSTMENT"
                note = (note + " Bank fee detected and linked to nearest main transaction.").strip()
        elif refund:
            ab = abs(float(r.get("bank_amount_vnd", 0.0)))
            ag = abs(float(r.get("amount", 0.0)))
            if (abs(ab - ag) / max(1.0, max(ab, ag)) <= 0.006) or (abs(ab - ag) <= 10_000):
                mtype = "REFUND"
                mmtype = "REFUND"
                note = (note + " Refund detected, sign adjusted.").strip()

        if str(r.get("bank_currency", "VND")).upper() in {"USD", "EUR"}:
            if _fx_rounding_ok(float(r.get("bank_amount_vnd", 0.0)), float(r.get("amount", 0.0))):
                mmtype = (mmtype or "FX_ROUNDING")
                note = (note + " Difference < 1,000 VND considered as FX rounding.").strip()

        match_types.append(mtype)
        mismatch_types.append(mmtype)
        notes.append(note)

    df["match_type"] = match_types
    df["mismatch_type"] = mismatch_types
    df["fee_flag"] = fee_flags
    df["refund_flag"] = refund_flags
    df["note"] = notes

    split_groups = df[df["bank_txn_category"] == "TUITION_SPLIT"].groupby(df["bank_ref_clean"].map(get_root_ref))
    for root, grp in split_groups:
        total_bank = grp["bank_amount_vnd"].abs().sum()
        for gl_id, gl_grp in df[df["gl_id"].isin(grp["gl_id"])].groupby("gl_id"):
            if abs(abs(gl_grp["amount"].iloc[0]) - total_bank) / max(1.0, max(abs(gl_grp["amount"].iloc[0]), total_bank)) <= 0.01:
                df.loc[grp.index, "match_type"] = "TUITION_SPLIT"
                break

    group_banks = df[df["bank_txn_category"] == "TUITION_GROUP"]["bank_id"].unique()
    for b in group_banks:
        grp = df[df["bank_id"] == b]
        sum_gl = grp["amount"].abs().sum()
        bank_amt = abs(grp["bank_amount_vnd"].iloc[0])
        if abs(sum_gl - bank_amt) / max(1.0, max(sum_gl, bank_amt)) <= 0.01:
            df.loc[grp.index, "match_type"] = "TUITION_GROUP"

    df.rename(columns={"label": "match_status"}, inplace=True)

    return df



def _read_csv_any(path: str | Path) -> pd.DataFrame:
    return pd.read_csv(Path(path), encoding="utf-8")


def load_and_prepare_data(bank_path: str, gl_path: str, fx_path: str) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    bank_raw = _read_csv_any(bank_path)
    gl_raw = _read_csv_any(gl_path)
    fx_raw = _read_csv_any(fx_path)

    rename_bank = {"description": "desc", "description_raw": "desc", "bank_ref": "ref"}
    for k, v in rename_bank.items():
        if k in bank_raw.columns and v not in bank_raw.columns:
            bank_raw.rename(columns={k: v}, inplace=True)

    rename_gl = {"doc_no": "gl_doc", "document_no": "gl_doc"}
    for k, v in rename_gl.items():
        if k in gl_raw.columns and v not in gl_raw.columns:
            gl_raw.rename(columns={k: v}, inplace=True)

    bank = parse_bank_dates(bank_raw)
    gl = parse_gl_dates(gl_raw)

    bank["desc_clean"] = bank.get("desc", "").map(normalize_desc)
    gl["desc_clean"] = gl.get("desc", gl.get("description", "")).map(normalize_desc)
    bank["partner_clean"] = bank.get("partner", bank.get("partner_raw", "")).map(normalize_partner)
    gl["partner_clean"] = gl.get("partner", gl.get("partner_raw", "")).map(normalize_partner)

    bank["ref_clean"] = [extract_ref(r, d) for r, d in zip(bank.get("ref", "-"), bank.get("desc", bank["desc_clean"]))]
    bank["bank_prefix"] = bank["ref_clean"].map(get_bank_prefix)

    gl["gl_doc"] = gl.get("gl_doc", gl.get("doc_no", "")).fillna("")
    gl["gl_prefix"] = gl["gl_doc"].map(get_gl_prefix)
    gl["gl_txn_type"] = gl.get("account", "").map(map_account_type)

    bank = apply_fx_policy(bank, fx_raw)

    bank["txn_category"] = [
        infer_txn_category(p, dc, float(av) if not pd.isna(av) else 0.0)
        for p, dc, av in zip(bank["bank_prefix"], bank["desc_clean"], bank["amount_vnd"])
    ]

    bank = bank.reset_index(drop=True)
    gl = gl.reset_index(drop=True)
    bank["bank_id"] = bank.index.astype(str)
    gl["gl_id"] = gl.index.astype(str)

    return bank, gl, fx_raw


def run_core_pipeline(bank_path: str, gl_path: str, fx_path: str) -> pd.DataFrame:
    bank, gl, fx = load_and_prepare_data(bank_path, gl_path, fx_path)
    candidates = generate_core_candidates(bank, gl, fx)

    rename_map = {
        "desc_clean_bank": "desc_clean_bank",
        "desc_clean_gl": "desc_clean_gl",
    }
    if "desc_clean_bank" not in candidates.columns:
        candidates.rename(columns={"desc_clean_bank": "desc_clean_bank"}, inplace=True)
    if "desc_clean_bank" not in candidates.columns and "desc_clean_bank" not in rename_map:
        candidates["desc_clean_bank"] = candidates.get("desc_clean_bank", candidates.get("desc_clean_bank", ""))
    candidates.rename(columns={
        "partner_clean_bank": "partner_clean_bank",
        "partner_clean_gl": "partner_clean_gl",
    }, inplace=True)
    if "partner_clean_bank" not in candidates.columns:
        candidates["partner_clean_bank"] = candidates.get("partner_clean_bank", "")
    if "partner_clean_gl" not in candidates.columns:
        candidates["partner_clean_gl"] = candidates.get("partner_clean_gl", "")

    scored = score_core_candidates(candidates)
    matched = apply_hungarian_matching(scored)
    adjusted = postprocess_business_logic(matched, bank, gl)
    return adjusted
