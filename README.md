# Daily Paper Digest（每日學術論文追蹤與推播工具）

這是一套免費、免架伺服器的 **Python + GitHub Actions** 自動化文獻追蹤工具。每天早上（預設台灣時間約 **07:20**）自動抓取各大開放學術資料庫的最新論文，依你設定的目標期刊與研究主題篩選、去重後，寄送卡片式 HTML 摘要信件到你的 Gmail 收件匣。

## 功能特色

* **四大文獻來源整合**：同時支援 `CrossRef`、`PubMed`、`Europe PMC` 與 `OpenAlex`（含開放取用期刊與預印本），皆可在 `config.yaml` 自由開關。
* **跨來源合併與跨天去重**：自動以 `DOI` 與標題合併重複文章（保留摘要最完整版本），並記錄已推播文章於 `data/seen_articles.json`，確保只收到最新未讀文獻。
* **彈性條件過濾**：支援目標期刊白名單（期刊名／ISSN）、主題關鍵字、排除詞（如 `erratum`、`retraction`）以及 `or` / `and` 過濾模式。
* **行動裝置友善排版**：卡片式 HTML 郵件設計，支援手機 Gmail 深色模式。
* **完全免費雲端執行**：透過 GitHub Actions 自動排程，免開電腦即可每日收信。

---

## 5 分鐘快速開始（複製一份屬於你的追蹤工具）

不需要懂程式、也不需要安裝任何軟體，全程在網頁上點擊就能完成：

### 步驟 1：一鍵複製範本到自己的 GitHub
1. 登入你的 GitHub 帳號，點擊本頁右上角綠色的 **「Use this template」→「Create a new repository」**。
2. 輸入專案名稱（例如 `daily-paper-digest`），建議選擇 **Private（私人）**，點擊 **Create repository**。

### 步驟 2：取得 Google 16 碼應用程式密碼
1. 前往 [Google 帳戶安全性頁面](https://myaccount.google.com/security)，確認「**兩步驟驗證**」狀態為**已開啟**。
2. 在頁面最上方搜尋欄輸入 **`應用程式密碼`** 並點進去（或直接前往 [應用程式密碼設定頁](https://myaccount.google.com/apppasswords)）。
3. 應用程式名稱輸入 `Daily Paper Digest` → 點擊 **建立**。
4. **立刻複製**跳出來的 **16 碼英文字母密碼**（關閉後將無法再次檢視）。

### 步驟 3：在你的 GitHub Repository 設定寄信密鑰（Secrets）
1. 進入你剛建立好的 Repository，點選上方 **Settings → 左側 Secrets and variables → Actions**。
2. 點擊 **New repository secret**，**分兩次**新增以下兩個項目（Name 請全部大寫）：

| Name（全部大寫） | 必填 | Secret 內容 |
| :--- | :---: | :--- |
| `GMAIL_ADDRESS` | 是 | 你的 Gmail 信箱地址（例如 `you@gmail.com`） |
| `GMAIL_APP_PASSWORD` | 是 | 步驟 2 產生的 16 碼 Google 應用程式密碼 |
| `RECIPIENT_EMAIL` | 否 | 收件人信箱（留空預設寄給自己；要寄給多人可用逗號分隔） |
| `CONTACT_EMAIL` | 否 | 提供給 CrossRef / OpenAlex 的聯絡信箱（可填與 Gmail 相同） |
| `NCBI_API_KEY` | 否 | NCBI PubMed API Key（一般個人用量可留空） |

> 你的 Secrets 會由 GitHub 加密保存，不會外洩給任何人。

### 步驟 4：手動測試寄出第一封信
1. 點選 Repository 上方的 **Actions** 分頁。
2. 點選左側選單的 **`Daily Paper Digest`**。
3. 點擊右側的 **`Run workflow ▾`** 下拉按鈕 → 確認 `dry_run` **不要勾選** → 按下綠色的 **`Run workflow`**。
4. 等待約 1 分鐘出現綠色打勾 `✓` 後，打開 Gmail 收件匣就能看到第一封論文摘要信！之後每天台灣時間早上約 **07:20** 都會自動推播。

---

## 如何修改追蹤的期刊、關鍵字與排程時間？

全部都能直接在 GitHub 網頁上點開檔案、按右上角 **鉛筆圖示（Edit）** 修改並按 **Commit changes** 儲存：

* **修改期刊與關鍵字**：編輯 [`config.yaml`](config.yaml)
  * `target_journals`：增減想追蹤的期刊名稱與 `issn`。
  * `topics`：增減關注的研究主題關鍵字（不分大小寫）。
  * `filter_mode`：`"or"`（符合期刊**或**關鍵字，推薦）或 `"and"`（必須**同時**符合期刊與關鍵字）。
  * `max_articles`：調整每封信最多顯示幾篇論文（預設 `30`）。
  * `sources`：可個別開關 `crossref`、`pubmed`、`europe_pmc`、`openalex`。
* **修改每日寄信時間**：編輯 [`.github/workflows/daily_digest.yml`](.github/workflows/daily_digest.yml)
  * 修改 `cron: "20 23 * * *"`（此為 UTC 時間，UTC 23:20 = 台灣時間 UTC+8 早上 07:20）。

---

## 專案結構

```text
.
├── config.yaml                         # 期刊、關鍵字與資料來源設定檔
├── requirements.txt                    # Python 相依套件
├── .env.example                        # 本機測試環境變數範本
├── data/
│   └── seen_articles.json              # 已寄送論文的去重快取紀錄
├── src/
│   ├── main.py                         # 主程式 CLI 進入點
│   ├── models.py                       # Article 資料模型與清理工具
│   ├── filter.py                       # 過濾、排序與跨來源／跨天去重
│   ├── renderer.py                     # HTML 與純文字郵件渲染器
│   ├── mailer.py                       # Gmail SMTP 寄信模組
│   └── fetchers/                       # CrossRef / PubMed / Europe PMC / OpenAlex 抓取器
├── tests/
│   └── test_pipeline.py                # 單元測試
└── .github/workflows/
    └── daily_digest.yml                # GitHub Actions 每日排程設定
```

---

## 本機開發與預覽（選用）

若想在自己的電腦上測試並於瀏覽器預覽郵件排版：

```bash
# 1. 建立虛擬環境並安裝套件
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. 預覽模式（不寄信、不寫入去重檔，會於 output/ 產出 HTML 預覽檔）
python -m src.main --dry-run --no-save

# 3. 實際寄信測試（先複製 .env.example 為 .env 並填入帳密）
cp .env.example .env
python -m src.main --no-save

# 4. 執行單元測試
python -m unittest discover -s tests -v
```
