# Daily Paper Digest（每日學術論文追蹤與推播工具）

這是一套基於 **Python + GitHub Actions** 的自動化文獻追蹤工具，每天固定於台灣時間早上約 **07:20** 自動抓取多個學術資料庫的最新論文，依你的目標期刊與研究主題進行篩選與去重，並寄送支援深色模式的卡片式 HTML 摘要信件到你的 Gmail 收件匣。

## 功能特色

* **四大文獻來源整合**：同時支援 `CrossRef`、`PubMed`、`Europe PMC` 與 `OpenAlex`（含開放取用期刊與預印本），皆可在 `config.yaml` 自由開關。
* **跨來源合併與跨天去重**：自動以 `DOI` 與正規化標題合併重複文章（優先保留摘要最完整的版本），並記錄已推播文章於 `data/seen_articles.json`，確保只收到最新未讀文獻。
* **彈性條件過濾**：支援目標期刊白名單（期刊名／ISSN）、主題關鍵字、排除詞（如勘誤 `erratum`、撤稿 `retraction`）以及 `or` / `and` 過濾模式。
* **行動裝置友善排版**：卡片式 HTML 郵件設計，支援手機 Gmail 深色模式，快速瀏覽發表日、來源、標題（附原文連結）、期刊、作者與摘要。
* **零伺服器費用**：直接透過 GitHub Actions 免費排程執行，免開電腦即可每日收信。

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

## 快速開始：部署到 GitHub Actions（推薦）

### 步驟 1：取得 Gmail 應用程式密碼（App Password）
1. 前往 [Google 帳戶安全性設定](https://myaccount.google.com/security)，確認已開啟**兩步驟驗證**。
2. 在 Google 帳戶搜尋列搜尋「**應用程式密碼（App passwords）**」並進入建立頁面。
3. 名稱輸入 `Daily Paper Digest`，點擊建立，記下產生的 **16 碼密碼**（空格可省略）。

### 步驟 2：推送專案到你的 GitHub Repository
建議建立一個 **Private（私人）** Repository，將本專案推送上去：

```bash
git init
git add .
git commit -m "feat: 初始化 Daily Paper Digest 論文追蹤工具"
git branch -M main
git remote add origin https://github.com/<你的帳號>/<repo名稱>.git
git push -u origin main
```

### 步驟 3：在 GitHub 設定 Secrets
前往 Repository 的 **Settings → Secrets and variables → Actions → New repository secret**，新增以下機密變數：

| Secret 名稱 | 必填 | 說明 |
| :--- | :---: | :--- |
| `GMAIL_ADDRESS` | 是 | 你的 Gmail 信箱地址 |
| `GMAIL_APP_PASSWORD` | 是 | 步驟 1 產生的 16 碼 Gmail 應用程式密碼 |
| `RECIPIENT_EMAIL` | 否 | 收件人信箱（留空預設寄給自己，多組請用逗號分隔） |
| `CONTACT_EMAIL` | 否 | 提供給 CrossRef / OpenAlex 的禮貌聯絡信箱（可填與 Gmail 相同） |
| `NCBI_API_KEY` | 否 | NCBI PubMed API Key（一般個人用量可留空） |

### 步驟 4：手動觸發一次測試
1. 前往 Repository 上方的 **Actions** 分頁，點選左側的 **Daily Paper Digest**。
2. 點擊右側 **Run workflow** 按鈕即可立即執行一次（也可勾選 `dry_run` 先做純測試）。
3. 之後系統會在每天台灣時間約 **07:20** 自動執行並寄信。

---

## 自訂追蹤條件

直接編輯 `config.yaml` 即可修改：
* `target_journals`：新增或刪除想追蹤的期刊（建議同時填寫 `name` 與 `issn`，精準度最高）。
* `topics`：調整關注的研究主題關鍵字（不分大小寫）。
* `filter_mode`：
  * `"or"`（預設）：符合任一目標期刊**或**任一主題關鍵字就推播。
  * `"and"`：必須**同時**刊登在目標期刊且包含主題關鍵字才推播。
* `sources`：可個別將 `crossref`、`pubmed`、`europe_pmc`、`openalex` 的 `enabled` 設為 `true` 或 `false`。

---

## 本機測試與預覽

若想在自己的 Mac 上測試並於瀏覽器預覽郵件排版：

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
