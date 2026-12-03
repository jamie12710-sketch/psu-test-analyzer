# PSU Test Data Analyzer｜伺服器電源測試數據分析工具

用 Python 自動整理伺服器電源（PSU）的測試數據：清理資料、計算效率與負載調整率、依規格判定 Pass/Fail、列出異常清單，並輸出圖表與測試報告。

> ⚠️ **數據說明**：本專案使用的是**模擬數據**（由 `src/generate_data.py` 產生），用來練習電源測試數據的分析流程，並非真實產品的量測結果。規格數值參考 12V 伺服器電源常見的測試項目設定。

## 動機

電源驗證每一輪都會產生大量量測數據（不同機台 × 輸入電壓 × 負載點）。如果靠人工在 Excel 逐筆比對規格，既費時又容易漏看。這個工具把「整理 → 判定 → 找異常 → 出報告」的流程自動化，讓工程師把時間花在分析異常原因上。

## 流程

```
資料輸入 → 資料清理 → 計算指標 → 規格判定 → 異常清單 → 圖表 / 報告
```

| 步驟 | 內容 |
|---|---|
| 資料清理 | 移除重複紀錄、去除數值後的單位文字（如 `12.01V`）、儀器錯誤值（`ERR`）與漏記的資料標記為 NO DATA，並在報告中列出需要重測的項目 |
| 計算指標 | 輸出功率 Pout = Vout × Iout、效率 η = Pout / Pin、負載調整率 |
| 規格判定 | 輸出電壓 ±5%、漣波 ≤ 120 mVpp、效率（20% / 50% / 100% 負載）、負載調整率 ≤ 1% |
| 波形分析 | 讀取示波器波形 CSV，計算 Vpp（全頻寬，以及模擬 20 MHz 頻寬限制後的值），並用 FFT 找出切換頻率 |
| 輸出 | `test_report.md` 報告、`failures.csv` 異常清單、`judged_results.csv` 完整判定結果、3 張圖表 |

規格集中寫在 `spec.json`，換一個產品只要改這個檔案，不用動程式碼。

## 執行結果

```
判定：PASS 61 / FAIL 3 / CHECK 2

serial  vin_v  load_pct       item   measured       limit
 SN001    230        20 Efficiency    88.18 %    ≥ 90.0 %
 SN001    230        60     Ripple    NO DATA         需重測
 SN002    115        90       Vout   11.310 V 12.0V ±5.0%
 SN002    230        50 Efficiency    NO DATA         需重測
 SN003    230       100     Ripple 148.6 mVpp  ≤ 120 mVpp
```

![效率曲線](output/efficiency_curve.png)
![輸出電壓與漣波](output/vout_ripple.png)
![漣波波形](output/ripple_waveform.png)

完整報告：[output/test_report.md](output/test_report.md)

## 使用方式

```bash
pip install -r requirements.txt
python src/generate_data.py   # 產生模擬數據
python src/analyze.py         # 分析並輸出報告到 output/
python -m pytest              # 執行單元測試
```

也可以指定自己的檔案：

```bash
python src/analyze.py --log 你的測試紀錄.csv --wave 你的波形.csv --spec spec.json
```

## 測試

`tests/test_analyze.py` 共 9 個測試案例，驗證判定邏輯本身是否正確，包含：

- 規格邊界值（11.4 V 剛好落在 -5%，應判定 PASS）
- 超規值判定為 FAIL
- 髒資料清理（單位文字、ERR、重複紀錄）
- 用已知的 100 mVpp、500 kHz 正弦波驗證波形分析的計算結果

## 檔案結構

```
├── spec.json               規格設定
├── src/
│   ├── generate_data.py    模擬數據產生器
│   └── analyze.py          分析主程式
├── tests/test_analyze.py   單元測試
├── data/                   輸入數據 (CSV)
└── output/                 報告、異常清單、圖表
```

## 使用技術

Python · Pandas · NumPy (FFT) · Matplotlib · pytest

## 作者

洪卓君 Jamie｜國立陽明交通大學「半導體與 AI 應用專業人才養成班」結業 (2026)
