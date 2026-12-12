# BharatMarket Pulse

Indian Equity Registry Fixer, Multi-Horizon Return Screener (**3M, 4M, 5M, 1Y, 3Y, 5Y**), and **F&O Trend & Timing Analyzer**.

## Features
- **NSE Equity Registry & Automated Entry Fixer**: Audits 2,648 NSE-listed companies (`data/nse_equity_raw.csv`) and F&O lots (`data/nse_fo_mktlots.csv`), deduplicates ISINs, normalizes company names, classifies sectors, flags non-`EQ` series (`BE`, `SM`, `BZ`), and adjusts historical price series for splits/bonuses.
- **Multi-Horizon Return Ranker**: Ranks Indian stocks across **3 Months**, **4 Months**, **5 Months**, **1 Year**, **3 Years (Total + CAGR)**, **5 Years (Total + CAGR)**, **Consistency Score**, and **Momentum Score**.
- **F&O Trend & Timing Analyzer**: Tracks **India VIX**, NSE monthly/weekly expiry cycles, **NIFTY / BANKNIFTY / FINNIFTY / MIDCPNIFTY / NIFTYNXT50**, and 218 F&O stocks with timing verdicts, IV–HV spread, hedged option strategies, and an interactive **Option Chain / OI & PCR Timing Evaluator**.

## Quick Start

### 1. Install Backend Dependencies
```powershell
pip install -r requirements.txt
```

### 2. Build Frontend
```powershell
cd frontend
npm install
npm run build
cd ..
```

### 3. Run the App
```powershell
.\start_app.ps1
```
Then open **http://127.0.0.1:8000** in your browser.
