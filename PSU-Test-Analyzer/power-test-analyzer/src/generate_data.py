"""
產生模擬的伺服器電源 (PSU) 測試數據。

說明：本專案的數據為「模擬資料」，用來練習測試數據分析流程，
並非真實產品量測結果。模擬內容參考一般 12V 伺服器電源常見的
測試項目：負載掃描 (Load Sweep)、效率、輸出漣波 (Ripple)。

輸出：
  data/psu_test_log.csv      負載掃描測試紀錄（刻意加入髒資料，練習 Data Cleaning）
  data/ripple_waveform.csv   示波器擷取的輸出電壓波形（100% 負載）
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RNG = np.random.default_rng(42)  # 固定亂數種子 → 每次產生結果一致，方便驗證

RATED_A = 100.0
LOAD_STEPS = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
VIN_LIST = [115, 230]
UNITS = ["SN001", "SN002", "SN003"]


def efficiency_curve(load_pct: float, vin: int) -> float:
    """模擬效率曲線：輕載效率低、約 50% 負載最高、滿載略降。"""
    if load_pct == 0:
        return np.nan  # 無載時效率無意義
    x = load_pct / 100
    peak = 0.945 if vin == 230 else 0.930
    eff = peak - 0.10 * np.exp(-x / 0.08) - 0.035 * (x - 0.5) ** 2
    return eff + RNG.normal(0, 0.002)


def make_sweep() -> pd.DataFrame:
    rows = []
    for sn in UNITS:
        for vin in VIN_LIST:
            for load in LOAD_STEPS:
                iout = RATED_A * load / 100
                # 負載越重，輸出電壓略降 (負載調整率)
                vout = 12.05 - 0.0009 * load + RNG.normal(0, 0.005)
                ripple = 35 + 0.55 * load + RNG.normal(0, 4)
                eff = efficiency_curve(load, vin)
                pout = vout * iout
                pin = pout / eff if load > 0 else 8.0 + RNG.normal(0, 0.3)
                rows.append({
                    "serial": sn,
                    "vin_v": vin,
                    "load_pct": load,
                    "vout_v": round(vout, 4),
                    "iout_a": round(iout, 3),
                    "pin_w": round(pin, 2),
                    "ripple_mvpp": round(ripple, 1),
                })
    df = pd.DataFrame(rows)

    # ---- 刻意植入異常，模擬真實測試會遇到的狀況 ----
    # 1) SN003 在 230V / 100% 負載時漣波超規
    m = (df.serial == "SN003") & (df.vin_v == 230) & (df.load_pct == 100)
    df.loc[m, "ripple_mvpp"] = 148.6
    # 2) SN002 在 115V / 90% 負載時輸出電壓掉出規格
    m = (df.serial == "SN002") & (df.vin_v == 115) & (df.load_pct == 90)
    df.loc[m, "vout_v"] = 11.31
    # 3) SN001 在 230V / 20% 負載時效率偏低 (Pin 偏高)
    m = (df.serial == "SN001") & (df.vin_v == 230) & (df.load_pct == 20)
    df.loc[m, "pin_w"] = round(float(df.loc[m, "pin_w"].iloc[0]) * 1.06, 2)

    # ---- 刻意植入髒資料，練習 Data Cleaning ----
    df = df.astype({"vout_v": object, "ripple_mvpp": object})
    df.loc[5, "vout_v"] = "12.01V"            # 數值帶單位
    df.loc[17, "ripple_mvpp"] = "ERR"         # 儀器讀值錯誤
    df.loc[38, "pin_w"] = np.nan              # 漏記 (SN002 230V 50%)
    df = pd.concat([df, df.iloc[[40]]], ignore_index=True)  # 重複紀錄
    return df


def make_waveform() -> pd.DataFrame:
    """模擬示波器擷取 100% 負載下的輸出電壓 (取樣 100 MS/s, 20 µs)。"""
    fs = 100e6
    t = np.arange(0, 20e-6, 1 / fs)
    f_sw = 500e3  # 切換頻率 500 kHz
    # 三角波漣波 + 高頻雜訊
    tri = 2 * np.abs(2 * ((t * f_sw) % 1) - 1) - 1
    v = 12.0 + 0.035 * tri + RNG.normal(0, 0.004, t.size)
    # 偶發的切換尖峰 (spike)
    spike_idx = (np.arange(0, t.size, int(fs / f_sw)) + 3)[:-1]
    v[spike_idx] += 0.03
    return pd.DataFrame({"time_s": t, "vout_v": np.round(v, 5)})


def main():
    DATA_DIR.mkdir(exist_ok=True)
    make_sweep().to_csv(DATA_DIR / "psu_test_log.csv", index=False)
    make_waveform().to_csv(DATA_DIR / "ripple_waveform.csv", index=False)
    print(f"已產生模擬數據於 {DATA_DIR}")


if __name__ == "__main__":
    main()
