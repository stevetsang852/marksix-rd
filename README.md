# marksix-rd

香港六合彩 **數據分析／機械學習研究實驗室**（不是投注系統、不是必中工具）。

Repo: https://github.com/stevetsang852/marksix-rd

攪珠是隨機事件，長期期望值為負。本專案把「策略能不能打敗均匀隨機」當成要檢驗的假說，用 walk-forward 回測與官方波色／機代分窗來驗證。

## 快速開始

### 一鍵啟動

| 檔 | 用途 |
|---|---|
| `install_local.sh` / `install_local.bat` | 建 `.venv` 並 `pip install -r requirements.txt`（要 Python 3.10+） |
| `start_in_local.sh` / `start_in_local.bat` | 先安裝，再開 dashboard :8501 同 API :8000 |
| `start_in_docker.sh` / `start_in_docker.bat` | `docker compose up --build dashboard api` |

Linux / macOS 先 `chmod +x *.sh`。Docker 要已裝 Docker Desktop 或 engine。詳見 `docs/START.md`。

### Docker（建議）

```bash
docker compose up --build dashboard
```

瀏覽器：http://localhost:8501

```bash
docker compose --profile test run --rm test
docker compose --profile api up api
```

### 本機 Python

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src
pytest -q
streamlit run app/dashboard.py
uvicorn app.api:app --reload --app-dir .
```

## 歷史驗證（Data Hygiene）

每張研究單會附上：
- `history`：是否曾完整開出、最佳命中
- `verify`：命中 0–6 的經驗次數 vs 超幾何理論期望（χ² 粗檢）

API：
- `GET /v1/predictions` — seed 可省略，由 server 生成
- `GET /v1/verify?n1=&n2=&n3=&n4=&n5=&n6=` — 單獨驗證一組號碼

用途是數據衛生與心理去重，**不是**選號優勢。

## Dashboard

頂部分頁依攪珠機代排列，**第5代是主力**。

## 策略

`random` `hot` `cold` `balanced` `color_spread` `sum_band` `pair_affinity` `exp_smooth` `sklearn_rank` `ensemble`

回測基準：正碼期望命中 ≈ `6×6/49 ≈ 0.735`；特別號 ≈ `1/49 ≈ 2.04%`。

## 邊界

換機只是制度分窗，不等於新機可預測。馬會開獎數據版權屬香港馬會；本 repo 僅供個人研究。
