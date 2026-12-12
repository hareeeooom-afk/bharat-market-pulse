"""SQLite database initialization and helper utilities for BharatMarket Pulse."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "market.db"


def get_connection() -> sqlite3.Connection:
    """Return a SQLite connection configured with row_factory and WAL mode."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db() -> None:
    """Create all database tables and indexes if they do not exist."""
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS companies (
                symbol TEXT PRIMARY KEY,
                yf_symbol TEXT NOT NULL,
                name TEXT NOT NULL,
                isin TEXT,
                series TEXT NOT NULL DEFAULT 'EQ',
                listing_date TEXT,
                listing_years REAL DEFAULT 0.0,
                face_value REAL,
                paid_up_value REAL,
                sector TEXT NOT NULL DEFAULT 'Diversified',
                is_fo INTEGER NOT NULL DEFAULT 0,
                fo_lot_size INTEGER,
                trade_status TEXT NOT NULL DEFAULT 'ACTIVE',
                data_status TEXT NOT NULL DEFAULT 'REGISTRY_ONLY',
                fix_count INTEGER NOT NULL DEFAULT 0,
                fix_notes TEXT,
                last_price REAL,
                prev_close REAL,
                day_change_pct REAL,
                ret_3m REAL,
                ret_4m REAL,
                ret_5m REAL,
                ret_1y REAL,
                ret_3y REAL,
                ret_3y_cagr REAL,
                ret_5y REAL,
                ret_5y_cagr REAL,
                consistency_score REAL,
                momentum_score REAL,
                rsi_14 REAL,
                dma_20 REAL,
                dma_50 REAL,
                dma_200 REAL,
                high_52w REAL,
                low_52w REAL,
                pct_from_52w_high REAL,
                hv_20 REAL,
                hv_60 REAL,
                vol_ratio_20d REAL,
                avg_vol_20d REAL,
                bb_squeeze INTEGER DEFAULT 0,
                sparkline_json TEXT,
                price_bars_count INTEGER DEFAULT 0,
                last_synced_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_companies_sector ON companies(sector);
            CREATE INDEX IF NOT EXISTS idx_companies_fo ON companies(is_fo);
            CREATE INDEX IF NOT EXISTS idx_companies_series ON companies(series);
            CREATE INDEX IF NOT EXISTS idx_companies_ret3m ON companies(ret_3m);
            CREATE INDEX IF NOT EXISTS idx_companies_ret4m ON companies(ret_4m);
            CREATE INDEX IF NOT EXISTS idx_companies_ret5m ON companies(ret_5m);
            CREATE INDEX IF NOT EXISTS idx_companies_ret1y ON companies(ret_1y);
            CREATE INDEX IF NOT EXISTS idx_companies_ret3y ON companies(ret_3y);
            CREATE INDEX IF NOT EXISTS idx_companies_ret5y ON companies(ret_5y);

            CREATE TABLE IF NOT EXISTS data_fix_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                issue_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                before_value TEXT,
                after_value TEXT,
                description TEXT NOT NULL,
                fixed_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_fixlog_symbol ON data_fix_log(symbol);
            CREATE INDEX IF NOT EXISTS idx_fixlog_type ON data_fix_log(issue_type);

            CREATE TABLE IF NOT EXISTS fo_underlyings (
                symbol TEXT PRIMARY KEY,
                yf_symbol TEXT NOT NULL,
                underlying_name TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'STOCK',
                lot_size INTEGER NOT NULL,
                strike_step REAL NOT NULL DEFAULT 10.0,
                spot_price REAL,
                day_change_pct REAL,
                ret_3m REAL,
                ret_4m REAL,
                ret_5m REAL,
                ret_1y REAL,
                rsi_14 REAL,
                dma_20 REAL,
                dma_50 REAL,
                dma_200 REAL,
                hv_20 REAL,
                hv_60 REAL,
                india_vix REAL,
                iv_hv_spread REAL,
                vol_ratio_20d REAL,
                bb_squeeze INTEGER DEFAULT 0,
                trend_regime TEXT,
                timing_verdict TEXT,
                timing_score REAL,
                recommended_strategy TEXT,
                strategy_direction TEXT,
                support_level REAL,
                resistance_level REAL,
                rationale_json TEXT,
                last_synced_at TEXT
            );

            CREATE TABLE IF NOT EXISTS market_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    """Convert sqlite3.Row sequence into plain dicts."""
    return [dict(r) for r in rows]
