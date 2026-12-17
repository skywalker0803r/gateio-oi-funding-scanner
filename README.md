# Gate.io OI & Funding Scanner

Gate.io USDT 永續合約的未平倉量（OI）與資金費率掃描器。程式每次執行會篩選具流動性的合約、計算 4 小時及 24 小時 OI 變化，並將軋空潛力與殺多風險結果推播至 Telegram。

## 功能

- 掃描 Gate.io 公開的 USDT 永續合約行情
- 依成交額門檻篩選流動性合約
- 計算 4H / 24H 未平倉量變化率
- 篩選負費率軋空潛力與正費率過熱殺多風險
- 依多因子分數排序並輸出 Top 10
- Telegram 訊息自動分段，避免超過 API 字元限制
- GitHub Actions 每 4 小時整點後第 4 分鐘執行，也支援手動觸發

本專案不需要 Gate.io API Key，只讀取公開 Futures API。

## 專案結構

```text
.github/workflows/scan.yml
src/
  config.py
  gate_client.py
  main.py
  notifier.py
  strategy.py
requirements.txt
.env.example
```

## 本機執行

1. 建立虛擬環境並安裝依賴：

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. 建立本機設定：

   ```bash
   cp .env.example .env
   ```

3. 在 `.env` 填入 Telegram Bot Token 與 Chat ID：

   ```env
   TELEGRAM_BOT_TOKEN=你的_bot_token
   TELEGRAM_CHAT_ID=你的_chat_id
   ```

4. 執行掃描：

   ```bash
   python -m src.main
   ```

若沒有符合條件的標的，程式仍會發送確認訊息。

## 環境變數

| 變數 | 預設值 | 說明 |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | 無 | Telegram Bot Token |
| `TELEGRAM_CHAT_ID` | 無 | 接收訊息的 Telegram Chat ID |
| `MIN_QUOTE_VOLUME_USDT` | `2000000` | 24 小時成交額最低門檻 |
| `MIN_OI_CHANGE_4H` | `5.0` | 4 小時 OI 變化最低門檻（%） |
| `MIN_OI_CHANGE_24H` | `15.0` | 24 小時 OI 變化最低門檻（%） |
| `NEG_FUNDING_THRESHOLD` | `-0.02` | 負費率軋空門檻（費率百分比） |
| `POS_FUNDING_THRESHOLD` | `0.05` | 正費率殺多門檻（費率百分比） |
| `TOP_N` | `10` | 每個類別最多顯示筆數 |

## GitHub Actions 部署

工作流程 [.github/workflows/scan.yml](.github/workflows/scan.yml) 排程為 `4 */4 * * *`，也可在 Actions 頁面手動執行。

請在 repository **Settings → Secrets and variables → Actions → Repository secrets** 設定：

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

首次設定完成後可至 Actions 頁面執行 **Run workflow** 驗證。

## 資料來源與風險聲明

資料來自 Gate.io 公開 Futures API。訊息僅為公開籌碼與資金費率資料的自動篩選結果，不構成投資建議。加密貨幣衍生品交易具有高風險，請自行評估風險。
