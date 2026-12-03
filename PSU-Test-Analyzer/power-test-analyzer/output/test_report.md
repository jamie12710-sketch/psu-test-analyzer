# PSU 測試報告（模擬數據）

- 待測物 (DUT)：12V 1200W Server PSU (simulated)
- 測試筆數：66（3 台 × 2 種輸入電壓 × 11 個負載點）
- 判定結果：PASS 61 / FAIL 3 / CHECK 2

## 各機台結果

| Serial | 結果 |
|---|---|
| SN001 | FAIL |
| SN002 | FAIL |
| SN003 | FAIL |

## 異常清單

| Serial | Vin | Load | 項目 | 量測值 | 規格 |
|---|---|---|---|---|---|
| SN001 | 230V | 20% | Efficiency | 88.18 % | ≥ 90.0 % |
| SN001 | 230V | 60% | Ripple | NO DATA | 需重測 |
| SN002 | 115V | 90% | Vout | 11.310 V | 12.0V ±5.0% |
| SN002 | 230V | 50% | Efficiency | NO DATA | 需重測 |
| SN003 | 230V | 100% | Ripple | 148.6 mVpp | ≤ 120 mVpp |

## 負載調整率 (Load Regulation)

規格：≤ 1.0%

| Serial | Vin | V 無載 | V 滿載 | 調整率 | 結果 |
|---|---|---|---|---|---|
| SN001 | 115V | 12.052 | 11.971 | 0.67% | PASS |
| SN001 | 230V | 12.046 | 11.963 | 0.69% | PASS |
| SN002 | 115V | 12.048 | 11.953 | 0.79% | PASS |
| SN002 | 230V | 12.046 | 11.955 | 0.75% | PASS |
| SN003 | 115V | 12.053 | 11.971 | 0.69% | PASS |
| SN003 | 230V | 12.046 | 11.956 | 0.75% | PASS |

## 漣波波形分析（100% 負載）

- 取樣率：100 MS/s
- 平均輸出電壓：12.0000 V
- Vpp（全頻寬）：111.5 mV
- Vpp（20 MHz 頻寬限制）：90.2 mV
- 主要切換頻率（FFT）：500 kHz

## 資料清理紀錄

- 移除重複紀錄 1 筆
- vout_v: 移除單位文字 1 筆
- ripple_mvpp: 無法解析的值 1 筆 ['ERR'] → 視為缺值
- 含缺值的紀錄 2 筆（保留，相關項目標記為 NO DATA）

## 圖表

![效率曲線](efficiency_curve.png)

![輸出電壓與漣波](vout_ripple.png)

![漣波波形](ripple_waveform.png)
