# Gate.io 合約籌碼與資金博弈（OI 未平倉量 + 資金費率）自動掃描與 Telegram 推播機器人 - 開發藍圖計畫書

> **文件目標**：本藍圖提供完整、可直接落地的技術規格與施工步驟。將本文件放入 **`gateio-oi-funding-scanner`** 專案的 GitHub Codespaces 後，開發者或 AI 輔助工具可嚴格按照本藍圖建立專案、完成開發、進行本地驗證，並透過 GitHub Actions 實現每 4 小時全自動掃描與 Telegram 推播。

## 1. 系統架構與核心目標

### 1.1 專案定位與互補性

* **策略核心**：**合約籌碼面博弈（Open Interest 未平倉量異常暴增 + Funding Rate 資金費率極端偏離）**。

* **互補價值**：前四套策略（維加斯通道、TTM Squeeze、海龜突破、一目均衡表）皆屬於純技術面 K 線指標；本策略**直接透視主力與散戶的真金白銀倉位變化**，專抓即將引爆的**「軋空（Short Squeeze）」**與**「多殺多（Long Squeeze）」**，作為領先指標或二次共振確認威力極強。

* **全自動排程**：利用免費的 **GitHub Actions** 每 4 小時自動觸發執行。

* **即時推播**：推播至獨立的 Telegram Bot（`TELEGRAM_BOT_TOKEN` 與 `TELEGRAM_CHAT_ID`），每次篩選出 **「軋空潛力起漲（Top 10）」** 與 **「殺多風險起跌（Top 10）」** 合約標的。

### 1.2 技術棧（Tech Stack）

* **語言**：Python 3.11+

* **非同步網路請求**：`aiohttp` + `asyncio`（搭配 `Semaphore` 控制併發與速率限制）

* **資料處理**：`pandas` + `numpy`

* **排程與部署**：GitHub Actions (`.github/workflows/scan.yml`)

* **通知管道**：Telegram Bot API (`POST https://api.telegram.org/bot<TOKEN>/sendMessage`)

## 2. 專案目錄結構

請在專案根目錄建立以下結構：

```text
gateio-oi-funding-scanner/
├── .github/
│   └── workflows/
│       └── scan.yml              # GitHub Actions 排程與手動觸發設定
├── src/
│   ├── __init__.py
│   ├── config.py                 # 參數集中管理 (流動性、OI 變化門檻、費率門檻)
│   ├── gate_client.py            # Gate.io Futures API v4 非同步抓取與重試機制
│   ├── strategy.py               # OI 變化率、資金費率極端值與軋空/殺多評分邏輯
│   ├── notifier.py               # Telegram 訊息排版與推播 (含防超長分段)
│   └── main.py                   # 主程式進入點 (編排抓取 -> 計算 -> 排序 -> 推播)
├── requirements.txt              # aiohttp, pandas, numpy, python-dotenv
├── .env.example                  # 本地測試環境變數範本
├── .gitignore                    # 排除 .env, __pycache__ 等
└── README.md
```

## 3. Gate.io Futures API v4 串接規格

### 3.1 Base URL 與公開端點（免 API Key）

本專案僅讀取 USDT 本位永續合約的公開籌碼與行情資料，**不需要**申請 Gate.io API Key。

* **Base URL**：`https://api.gateio.ws/api/v4`（備選：`https://fx-api.gateio.ws/api/v4`）

#### 步驟 A：取得所有 USDT 永續合約清單與即時籌碼數據

* **端點**：`GET /futures/usdt/tickers`

* **關鍵欄位**：
  * `contract`：合約名稱（例如 `"BTC_USDT"`）
  * `last`：最新成交價
  * `volume_24h_quote`：24h 成交額（USDT）
  * `funding_rate`：當前資金費率（例如 `"0.0001"` 代表 `0.01%`）
  * `total_size`：當前未平倉總張數（Open Interest，或直接透過步驟 B 取得精準歷史變化）

* **流動性初篩**：
  * 僅保留 `float(volume_24h_quote) >= MIN_QUOTE_VOLUME_USDT`（預設 `2000000` USDT，合約市場門檻建議略高以過濾極端插針小幣）。

#### 步驟 B：批量抓取合約統計歷史（未平倉量 OI 變化）

* **端點**：`GET /futures/usdt/contract_stats`

* **查詢參數**：
  * `contract`：例如 `BTC_USDT`
  * `interval`：`1h`（配合每 4 小時掃描，觀察過去 4 小時與 24 小時的 OI 變化率）
  * `limit`：`25`（足以計算 4H 與 24H OI 變化率）

* **關鍵欄位**：
  * `open_interest_usd`：以 USDT 計價的未平倉總價值（優先使用 USD 價值避免幣價波動失真）
  * `lsr_account`：多空帳戶數比（選用參考）
  * `top_lsr_size`：大戶持倉量多空比（選用參考）

### 3.2 非同步併發與限速設計

* 使用 `asyncio.Semaphore(15)` 控制最大同時連線數。

* 遇到 HTTP `429 Too Many Requests` 或 `5xx` 時實作指數退避重試（Exponential Backoff），最多重試 3 次。

## 4. 核心籌碼量化邏輯與評分公式

### 4.1 關鍵籌碼指標定義

假設 `oi_now` 為最新一筆 `open_interest_usd`，`oi_4h` 為 4 根前（4 小時前），`oi_24h` 為 24 根前（24 小時前）：

1. **4H 未平倉量變化率（`oi_change_4h`）**：
   $$\text{oi\_change\_4h} = \frac{\text{oi\_now} - \text{oi\_4h}}{\text{oi\_4h}} \times 100\%$$

2. **24H 未平倉量變化率（`oi_change_24h`）**：
   $$\text{oi\_change\_24h} = \frac{\text{oi\_now} - \text{oi\_24h}}{\text{oi\_24h}} \times 100\%$$

3. **資金費率百分比（`funding_pct`）**：
   $$\text{funding\_pct} = \text{funding\_rate} \times 100\%$$
   *(正常中性費率約在 `+0.01%` 附近)*

### 4.2 進場觸發條件（軋空起漲 vs 殺多起跌）

#### 🟢 軋空潛力起漲（Short Squeeze Setup）

主力與散戶在空頭方向過度擁擠，一旦價格稍微向上拉抬即會引發連鎖空單爆倉：

1. **OI 明顯異常增倉**：`oi_change_4h >= 5.0%` 或 `oi_change_24h >= 15.0%`（代表有大量新資金進場博弈）

2. **負資金費率偏離**：`funding_pct <= -0.02%`（空軍正在持續付費給多軍，情緒偏空擁擠；負越多軋空威力越大）

#### 🔴 殺多風險起跌（Long Squeeze Setup）

多頭槓桿過度擁擠、市場極度貪婪，一旦失去買盤即會引發連鎖多單清算：

1. **OI 明顯異常增倉**：`oi_change_4h >= 5.0%` 或 `oi_change_24h >= 15.0%`

2. **正資金費率過熱**：`funding_pct >= +0.05%`（多軍正在支付高昂資金費率，情緒過熱擁擠）

### 4.3 多因子排序評分公式（Score — 選出 Top 10）

* **軋空分數（Long / Short Squeeze Score）**：
  $$\text{Score}_{\text{squeeze}} = (\vert \text{funding\_pct} \vert \times 100) + (\max(\text{oi\_change\_4h}, 0) \times 0.8) + (\max(\text{oi\_change\_24h}, 0) \times 0.3)$$

* **殺多分數（Short / Long Squeeze Score）**：
  $$\text{Score}_{\text{dump}} = (\text{funding\_pct} \times 100) + (\max(\text{oi\_change\_4h}, 0) \times 0.8) + (\max(\text{oi\_change\_24h}, 0) \times 0.3)$$

依分數由高至低分別選出 **前 10 名**。

## 5. Telegram 推播訊息格式 (`notifier.py`)

使用 HTML `parse_mode`，格式簡潔、方便手機一眼掃描：

```html
💰 <b>Gate.io 籌碼與資金博弈雷達 (OI + 費率)</b>
⏰ 時間：2026-12-17 12:04 UTC+8 | 合約：USDT 永續

🚀 <b>軋空潛力起漲 Top 10 (OI 暴增 + 負費率)</b>
1. <b>XYZ_USDT</b> | $1.234 | 費率 -0.15% | 4H OI +18.2% | 24H OI +42.5%
...

🔻 <b>殺多風險起跌 Top 10 (OI 暴增 + 費率過熱)</b>
1. <b>ABC_USDT</b> | $0.456 | 費率 +0.12% | 4H OI +14.6% | 24H OI +35.0%
...

⚠️ 免責聲明：本訊息為合約公開籌碼數據自動篩選結果，不構成任何投資建議。
```

*(若當輪無符合條件之極端標的，仍發送「本輪籌碼中性，無符合 OI 異常增倉＋極端費率標的」確認系統正常運作。)*

## 6. GitHub Actions 自動化排程設定 (`.github/workflows/scan.yml`)

```yaml
name: Gate.io OI & Funding Rate Scanner

on:
  schedule:
    # 每 4 小時整點後第 4 分鐘執行 (與前四套策略錯開執行)
    - cron: '4 */4 * * *'
  workflow_dispatch: # 支援手動點擊立即測試

jobs:
  scan-and-notify:
    runs-on: ubuntu-latest
    timeout-minutes: 10

    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt

      - name: Run OI & Funding Scanner
        env:
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          MIN_QUOTE_VOLUME_USDT: "2000000"
          MIN_OI_CHANGE_4H: "5.0"
          MIN_OI_CHANGE_24H: "15.0"
          NEG_FUNDING_THRESHOLD: "-0.02"
          POS_FUNDING_THRESHOLD: "0.05"
          TOP_N: "10"
        run: python -m src.main
```

## 7. `requirements.txt` 清單

```text
aiohttp>=3.9.0
pandas>=2.1.0
numpy>=1.26.0
python-dotenv>=1.0.0
```

## 8. Codespaces 按圖施工步驟（Checklist）

1. **建立檔案**：依照第 2 節目錄結構建立所有檔案與 `requirements.txt`。

2. **實作 `src/config.py`**：讀取環境變數與預設參數。

3. **實作 `src/gate_client.py`**：使用 `aiohttp` 抓取 `/futures/usdt/tickers` 與 `/futures/usdt/contract_stats`，內建 `Semaphore(15)` 與 `429` 指數退避重試。

4. **實作 `src/strategy.py`**：計算 4H / 24H OI 變化率、資金費率百分比、篩選軋空與殺多條件並排序取 Top 10。

5. **實作 `src/notifier.py`**：格式化 HTML 訊息並發送至 Telegram Bot API（注意 4096 字元上限）。

6. **實作 `src/main.py`**：串接完整流程並加上 `logging`。

7. **本地驗證**：在 Codespaces 設定 `.env` 後執行 `python -m src.main`，確認手機順利收到推播。

8. **上線部署**：Push 至 GitHub，於 **Settings → Secrets and variables → Actions → Repository secrets** 填入 `TELEGRAM_BOT_TOKEN` 與 `TELEGRAM_CHAT_ID`，至 **Actions** 頁面手動觸發 **Run workflow** 完成首次雲端驗證。