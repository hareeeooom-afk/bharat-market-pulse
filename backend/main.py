"""FastAPI application for BharatMarket Pulse — Indian Equity Screener, Entry Fixer & F&O Analyzer."""

from __future__ import annotations

import asyncio
import json
import mimetypes
from contextlib import asynccontextmanager

# Fix Windows registry MIME type quirk where .js can resolve to text/plain
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/json", ".json")
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .database import BASE_DIR, get_connection, init_db, rows_to_dicts
from .fixer import refresh_nse_master_csvs, run_registry_audit_and_fix
from .fo_analyzer import evaluate_oi_and_pcr, get_expiry_calendar
from .market_sync import (
    YF_HEADERS,
    fetch_yf_chart,
    parse_yf_chart_metrics,
    run_batch_sync,
    sync_manager,
    sync_single_symbol,
)

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

ALLOWED_SORT_COLS = {
    "ret_3m",
    "ret_4m",
    "ret_5m",
    "ret_1y",
    "ret_3y",
    "ret_3y_cagr",
    "ret_5y",
    "ret_5y_cagr",
    "consistency_score",
    "momentum_score",
    "day_change_pct",
    "last_price",
    "rsi_14",
    "hv_20",
    "listing_years",
    "symbol",
}

ALLOWED_FO_SORTS = {
    "timing_score",
    "ret_3m",
    "ret_4m",
    "ret_5m",
    "ret_1y",
    "hv_20",
    "iv_hv_spread",
    "rsi_14",
    "vol_ratio_20d",
}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    conn = get_connection()
    try:
        cnt = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    finally:
        conn.close()
    if cnt == 0:
        run_registry_audit_and_fix()
    yield


app = FastAPI(
    title="BharatMarket Pulse API",
    description="Complete NSE Company Registry Fixer, Multi-Horizon Return Ranker & F&O Timing Engine",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SyncRequest(BaseModel):
    mode: str = "unsynced"  # priority | unsynced | all | fo_only
    limit: int | None = None


class FixerRunRequest(BaseModel):
    refresh_from_nse: bool = False


class OIEvaluateRequest(BaseModel):
    spot_price: float
    fut_price_change_pct: float
    fut_oi_change_pct: float
    total_call_oi: float
    total_put_oi: float
    max_call_oi_strike: float
    max_put_oi_strike: float
    india_vix: float = 14.85


@app.get("/api/overview")
def get_overview() -> dict[str, Any]:
    conn = get_connection()
    try:
        total_companies = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        synced_companies = conn.execute(
            "SELECT COUNT(*) FROM companies WHERE data_status = 'LIVE_SYNCED'"
        ).fetchone()[0]
        fo_companies = conn.execute("SELECT COUNT(*) FROM companies WHERE is_fo = 1").fetchone()[0]
        fo_synced = conn.execute(
            "SELECT COUNT(*) FROM fo_underlyings WHERE spot_price IS NOT NULL"
        ).fetchone()[0]
        total_fixes = conn.execute("SELECT COUNT(*) FROM data_fix_log").fetchone()[0]
        active_eq = conn.execute(
            "SELECT COUNT(*) FROM companies WHERE series = 'EQ'"
        ).fetchone()[0]

        sectors = rows_to_dicts(
            conn.execute(
                """
                SELECT
                    sector,
                    COUNT(*) AS total_count,
                    SUM(CASE WHEN data_status = 'LIVE_SYNCED' THEN 1 ELSE 0 END) AS synced_count,
                    ROUND(AVG(ret_3m), 2) AS avg_3m,
                    ROUND(AVG(ret_4m), 2) AS avg_4m,
                    ROUND(AVG(ret_5m), 2) AS avg_5m,
                    ROUND(AVG(ret_1y), 2) AS avg_1y,
                    ROUND(AVG(ret_3y_cagr), 2) AS avg_3y_cagr
                FROM companies
                GROUP BY sector
                ORDER BY total_count DESC
                """
            ).fetchall()
        )

        # Top gainers for quick dashboard cards
        leaders = {}
        for h in ("ret_3m", "ret_4m", "ret_5m", "ret_1y", "ret_3y", "ret_5y"):
            leaders[h] = rows_to_dicts(
                conn.execute(
                    f"""
                    SELECT symbol, name, sector, series, is_fo, last_price, day_change_pct,
                           ret_3m, ret_4m, ret_5m, ret_1y, ret_3y, ret_5y, momentum_score
                    FROM companies
                    WHERE {h} IS NOT NULL AND series = 'EQ'
                    ORDER BY {h} DESC
                    LIMIT 5
                    """
                ).fetchall()
            )

        vix_row = conn.execute("SELECT value, updated_at FROM market_meta WHERE key = 'india_vix'").fetchone()
        vix_data = json.loads(vix_row["value"]) if vix_row else {"vix": 14.85, "vix_52w_pct": 42.0, "source": "baseline"}

        audit_row = conn.execute("SELECT value, updated_at FROM market_meta WHERE key = 'last_registry_audit'").fetchone()
        audit_info = {"summary": audit_row["value"], "updated_at": audit_row["updated_at"]} if audit_row else None
    finally:
        conn.close()

    return {
        "counts": {
            "total_companies": total_companies,
            "synced_companies": synced_companies,
            "active_eq": active_eq,
            "fo_companies": fo_companies,
            "fo_synced": fo_synced,
            "total_fixes": total_fixes,
        },
        "sectors": sectors,
        "leaders": leaders,
        "india_vix": vix_data,
        "expiry_calendar": get_expiry_calendar(),
        "audit_info": audit_info,
        "sync_status": sync_manager.snapshot(),
    }


@app.get("/api/companies")
def list_companies(
    search: str = "",
    sector: str = "ALL",
    horizon: str = "ret_3m",
    sort_dir: str = "desc",
    fo_only: bool = False,
    series: str = "ALL",
    only_synced: bool = False,
    positive_short: bool = False,
    min_return: float | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=10, le=200),
) -> dict[str, Any]:
    sort_col = horizon if horizon in ALLOWED_SORT_COLS else "ret_3m"
    direction = "ASC" if sort_dir.lower() == "asc" else "DESC"

    where_clauses = ["1=1"]
    params: list[Any] = []

    if search.strip():
        q = f"%{search.strip()}%"
        where_clauses.append("(symbol LIKE ? OR name LIKE ? OR isin LIKE ?)")
        params.extend([q, q, q])

    if sector and sector != "ALL":
        where_clauses.append("sector = ?")
        params.append(sector)

    if fo_only:
        where_clauses.append("is_fo = 1")

    if series and series != "ALL":
        where_clauses.append("series = ?")
        params.append(series.upper())

    if only_synced:
        where_clauses.append("data_status = 'LIVE_SYNCED'")

    if positive_short:
        where_clauses.append("ret_3m > 0 AND ret_4m > 0 AND ret_5m > 0")

    if min_return is not None and sort_col != "symbol":
        where_clauses.append(f"{sort_col} >= ?")
        params.append(min_return)

    where_sql = " AND ".join(where_clauses)

    # Always push NULLs to bottom when sorting by numeric return/metric
    if sort_col == "symbol":
        order_sql = f"symbol {direction}"
    else:
        order_sql = f"CASE WHEN {sort_col} IS NULL THEN 1 ELSE 0 END ASC, {sort_col} {direction}, is_fo DESC, symbol ASC"

    offset = (page - 1) * page_size
    conn = get_connection()
    try:
        total = conn.execute(
            f"SELECT COUNT(*) FROM companies WHERE {where_sql}",
            params,
        ).fetchone()[0]

        items = rows_to_dicts(
            conn.execute(
                f"""
                SELECT
                    symbol, yf_symbol, name, isin, series, listing_date, listing_years,
                    sector, is_fo, fo_lot_size, trade_status, data_status, fix_count, fix_notes,
                    last_price, day_change_pct, ret_3m, ret_4m, ret_5m, ret_1y,
                    ret_3y, ret_3y_cagr, ret_5y, ret_5y_cagr,
                    consistency_score, momentum_score, rsi_14, dma_20, dma_50, dma_200,
                    high_52w, low_52w, pct_from_52w_high, hv_20, vol_ratio_20d,
                    bb_squeeze, sparkline_json, last_synced_at
                FROM companies
                WHERE {where_sql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, offset],
            ).fetchall()
        )
    finally:
        conn.close()

    for it in items:
        raw_sp = it.pop("sparkline_json", None)
        it["sparkline"] = json.loads(raw_sp) if raw_sp else []

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "sort_col": sort_col,
        "items": items,
    }


@app.get("/api/companies/{symbol}")
async def get_company_detail(symbol: str, refresh: bool = False) -> dict[str, Any]:
    sym = symbol.strip().upper()
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM companies WHERE symbol = ?", (sym,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Company '{sym}' not found in NSE registry.")
        company = dict(row)
        fixes = rows_to_dicts(
            conn.execute(
                "SELECT * FROM data_fix_log WHERE symbol = ? ORDER BY id DESC LIMIT 25",
                (sym,),
            ).fetchall()
        )
        fo_row = conn.execute("SELECT * FROM fo_underlyings WHERE symbol = ?", (sym,)).fetchone()
        fo_data = dict(fo_row) if fo_row else None
    finally:
        conn.close()

    history_series: list[dict[str, Any]] = []
    if refresh or company["data_status"] != "LIVE_SYNCED":
        metrics = await sync_single_symbol(sym)
        if metrics:
            history_series = metrics.get("history_series", [])
            conn = get_connection()
            try:
                company = dict(conn.execute("SELECT * FROM companies WHERE symbol = ?", (sym,)).fetchone())
            finally:
                conn.close()
    else:
        # Fetch 1Y chart series directly for interactive chart
        async with httpx.AsyncClient(headers=YF_HEADERS, timeout=12.0) as client:
            payload = await fetch_yf_chart(client, company["yf_symbol"], "5y")
            if payload:
                parsed = parse_yf_chart_metrics(payload, sym)
                if parsed:
                    history_series = parsed.get("history_series", [])

    if fo_data and fo_data.get("rationale_json"):
        fo_data["rationale"] = json.loads(fo_data.pop("rationale_json"))

    company["sparkline"] = json.loads(company.pop("sparkline_json", None) or "[]")
    return {
        "company": company,
        "fo_signal": fo_data,
        "fixes": fixes,
        "history_series": history_series,
    }


@app.get("/api/fixer/logs")
def get_fixer_logs(
    issue_type: str = "ALL",
    search: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=10, le=200),
) -> dict[str, Any]:
    conn = get_connection()
    try:
        summary = rows_to_dicts(
            conn.execute(
                """
                SELECT issue_type, severity, COUNT(*) AS count
                FROM data_fix_log
                GROUP BY issue_type, severity
                ORDER BY count DESC
                """
            ).fetchall()
        )

        where_parts = ["1=1"]
        params: list[Any] = []
        if issue_type and issue_type != "ALL":
            where_parts.append("issue_type = ?")
            params.append(issue_type)
        if search.strip():
            q = f"%{search.strip()}%"
            where_parts.append("(symbol LIKE ? OR description LIKE ?)")
            params.extend([q, q])

        where_sql = " AND ".join(where_parts)
        total = conn.execute(f"SELECT COUNT(*) FROM data_fix_log WHERE {where_sql}", params).fetchone()[0]
        logs = rows_to_dicts(
            conn.execute(
                f"""
                SELECT * FROM data_fix_log
                WHERE {where_sql}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, page_size, (page - 1) * page_size],
            ).fetchall()
        )
    finally:
        conn.close()

    return {
        "summary": summary,
        "total": total,
        "page": page,
        "page_size": page_size,
        "logs": logs,
    }


@app.post("/api/fixer/run")
async def trigger_fixer_run(req: FixerRunRequest) -> dict[str, Any]:
    refresh_res = None
    if req.refresh_from_nse:
        refresh_res = await refresh_nse_master_csvs()
    audit_stats = run_registry_audit_and_fix()
    return {
        "refresh_result": refresh_res,
        "audit_stats": audit_stats,
    }


@app.get("/api/fo/dashboard")
def get_fo_dashboard(
    search: str = "",
    verdict: str = "ALL",
    regime: str = "ALL",
    sort_by: str = "timing_score",
) -> dict[str, Any]:
    sort_col = sort_by if sort_by in ALLOWED_FO_SORTS else "timing_score"
    conn = get_connection()
    try:
        vix_row = conn.execute("SELECT value, updated_at FROM market_meta WHERE key = 'india_vix'").fetchone()
        vix_data = json.loads(vix_row["value"]) if vix_row else {"vix": 14.85, "vix_52w_pct": 42.0, "source": "baseline"}

        indices = rows_to_dicts(
            conn.execute(
                "SELECT * FROM fo_underlyings WHERE kind = 'INDEX' ORDER BY symbol ASC"
            ).fetchall()
        )

        where_parts = ["kind = 'STOCK'"]
        params: list[Any] = []
        if search.strip():
            q = f"%{search.strip()}%"
            where_parts.append("(symbol LIKE ? OR underlying_name LIKE ?)")
            params.extend([q, q])
        if verdict and verdict != "ALL":
            where_parts.append("timing_verdict = ?")
            params.append(verdict)
        if regime and regime != "ALL":
            where_parts.append("trend_regime = ?")
            params.append(regime)

        where_sql = " AND ".join(where_parts)
        stocks = rows_to_dicts(
            conn.execute(
                f"""
                SELECT * FROM fo_underlyings
                WHERE {where_sql}
                ORDER BY CASE WHEN {sort_col} IS NULL THEN 1 ELSE 0 END ASC, {sort_col} DESC, symbol ASC
                """,
                params,
            ).fetchall()
        )

        verdict_counts = rows_to_dicts(
            conn.execute(
                """
                SELECT timing_verdict, COUNT(*) AS count
                FROM fo_underlyings
                WHERE timing_verdict IS NOT NULL
                GROUP BY timing_verdict
                ORDER BY count DESC
                """
            ).fetchall()
        )
    finally:
        conn.close()

    for row_list in (indices, stocks):
        for r in row_list:
            raw_rat = r.pop("rationale_json", None)
            r["rationale"] = json.loads(raw_rat) if raw_rat else []
            if r.get("spot_price") and r.get("lot_size"):
                r["contract_notional"] = round(r["spot_price"] * r["lot_size"], 0)
            else:
                r["contract_notional"] = None

    return {
        "india_vix": vix_data,
        "expiry_calendar": get_expiry_calendar(),
        "indices": indices,
        "stocks": stocks,
        "verdict_counts": verdict_counts,
    }


@app.post("/api/fo/oi-evaluate")
def post_oi_evaluate(req: OIEvaluateRequest) -> dict[str, Any]:
    return evaluate_oi_and_pcr(
        spot_price=req.spot_price,
        fut_price_change_pct=req.fut_price_change_pct,
        fut_oi_change_pct=req.fut_oi_change_pct,
        total_call_oi=req.total_call_oi,
        total_put_oi=req.total_put_oi,
        max_call_oi_strike=req.max_call_oi_strike,
        max_put_oi_strike=req.max_put_oi_strike,
        india_vix=req.india_vix,
    )


@app.post("/api/sync/start")
async def start_sync(req: SyncRequest) -> dict[str, Any]:
    if sync_manager.running:
        return {"started": False, "message": "Sync already in progress", "status": sync_manager.snapshot()}
    mode = req.mode if req.mode in {"priority", "unsynced", "all", "fo_only"} else "unsynced"
    sync_manager._task = asyncio.create_task(run_batch_sync(mode=mode, limit=req.limit))
    return {"started": True, "status": sync_manager.snapshot()}


@app.get("/api/sync/status")
def get_sync_status() -> dict[str, Any]:
    return sync_manager.snapshot()


# Serve built React frontend when available
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")
        target = FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
