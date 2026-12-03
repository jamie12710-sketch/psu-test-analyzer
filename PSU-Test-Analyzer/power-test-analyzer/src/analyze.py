"""
伺服器電源測試數據分析工具

流程：資料輸入 → 資料清理 → 計算指標 → 規格判定 (Pass/Fail) → 異常清單 → 圖表與報告

用法：
  python src/analyze.py
  python src/analyze.py --log data/psu_test_log.csv --wave data/ripple_waveform.csv --spec spec.json
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # 不開視窗，直接存圖
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
NUMERIC_COLS = ["vin_v", "load_pct", "vout_v", "iout_a", "pin_w", "ripple_mvpp"]


# ---------------------------------------------------------------- 1. 讀取
def load_spec(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- 2. 清理
def clean_log(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """清理測試紀錄，回傳 (乾淨資料, 清理紀錄)。"""
    notes = []
    df = df.copy()

    n = len(df)
    df = df.drop_duplicates()
    if n - len(df):
        notes.append(f"移除重複紀錄 {n - len(df)} 筆")

    for col in NUMERIC_COLS:
        raw = df[col].astype(str).str.strip()
        stripped = raw.str.replace(r"[A-Za-z]+$", "", regex=True)  # 去掉 "12.01V" 這類單位
        fixed = (stripped != raw) & pd.to_numeric(stripped, errors="coerce").notna()
        if fixed.any():
            notes.append(f"{col}: 移除單位文字 {int(fixed.sum())} 筆")
        converted = pd.to_numeric(stripped, errors="coerce")
        bad = converted.isna() & df[col].notna() & (raw.str.lower() != "nan")
        if bad.any():
            notes.append(f"{col}: 無法解析的值 {int(bad.sum())} 筆 {raw[bad].tolist()} → 視為缺值")
        df[col] = converted

    missing = df[NUMERIC_COLS].isna().any(axis=1)
    # 無載 (0%) 的效率本來就不計算，其餘缺值列出來
    if missing.any():
        notes.append(f"含缺值的紀錄 {int(missing.sum())} 筆（保留，相關項目標記為 NO DATA）")
    return df.reset_index(drop=True), notes


# ---------------------------------------------------------------- 3. 計算指標
def add_metrics(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["pout_w"] = df["vout_v"] * df["iout_a"]
    df["efficiency_pct"] = np.where(df["load_pct"] > 0, df["pout_w"] / df["pin_w"] * 100, np.nan)
    return df


def load_regulation(df: pd.DataFrame) -> pd.DataFrame:
    """負載調整率 = (V無載 - V滿載) / V額定 × 100%，每台、每種輸入電壓各算一次。"""
    out = []
    for (sn, vin), g in df.groupby(["serial", "vin_v"]):
        g = g.dropna(subset=["vout_v"])
        v0 = g.loc[g.load_pct == g.load_pct.min(), "vout_v"].mean()
        vfl = g.loc[g.load_pct == g.load_pct.max(), "vout_v"].mean()
        out.append({"serial": sn, "vin_v": vin, "v_noload": v0, "v_fullload": vfl,
                    "load_reg_pct": (v0 - vfl) / 12.0 * 100})
    return pd.DataFrame(out)


# ---------------------------------------------------------------- 4. 規格判定
def judge(df: pd.DataFrame, spec: dict) -> pd.DataFrame:
    df = df.copy()
    vnom, tol = spec["vout_nominal"], spec["vout_tolerance_pct"] / 100
    vmin, vmax = vnom * (1 - tol), vnom * (1 + tol)

    def verdict(ok, valid):
        return np.where(~valid, "NO DATA", np.where(ok, "PASS", "FAIL"))

    df["vout_result"] = verdict(df.vout_v.between(vmin, vmax), df.vout_v.notna())
    df["ripple_result"] = verdict(df.ripple_mvpp <= spec["ripple_max_mvpp"], df.ripple_mvpp.notna())

    eff_limit = df["load_pct"].astype("Int64").astype(str).map(spec["efficiency_min_pct"]).astype(float)
    has_limit = eff_limit.notna()
    df["eff_limit_pct"] = eff_limit
    df["eff_result"] = np.where(
        ~has_limit, "N/A",
        verdict(df.efficiency_pct >= eff_limit, df.efficiency_pct.notna()))

    # 效率規格通常以 230V 為準；115V 只記錄不判定
    df.loc[df.vin_v != 230, "eff_result"] = np.where(has_limit[df.vin_v != 230], "INFO", "N/A")

    results = df[["vout_result", "ripple_result", "eff_result"]]
    df["overall"] = np.where((results == "FAIL").any(axis=1), "FAIL",
                             np.where((results == "NO DATA").any(axis=1), "CHECK", "PASS"))
    return df


def failure_list(df: pd.DataFrame, spec: dict) -> pd.DataFrame:
    rows = []
    vnom, tol = spec["vout_nominal"], spec["vout_tolerance_pct"]
    for _, r in df.iterrows():
        base = {"serial": r.serial, "vin_v": int(r.vin_v), "load_pct": int(r.load_pct)}
        if r.vout_result == "FAIL":
            rows.append({**base, "item": "Vout", "measured": f"{r.vout_v:.3f} V",
                         "limit": f"{vnom}V ±{tol}%"})
        if r.ripple_result == "FAIL":
            rows.append({**base, "item": "Ripple", "measured": f"{r.ripple_mvpp:.1f} mVpp",
                         "limit": f"≤ {spec['ripple_max_mvpp']} mVpp"})
        if r.eff_result == "FAIL":
            rows.append({**base, "item": "Efficiency", "measured": f"{r.efficiency_pct:.2f} %",
                         "limit": f"≥ {r.eff_limit_pct} %"})
        for item, col in [("Vout", "vout_result"), ("Ripple", "ripple_result"), ("Efficiency", "eff_result")]:
            if r[col] == "NO DATA":
                rows.append({**base, "item": item, "measured": "NO DATA", "limit": "需重測"})
    return pd.DataFrame(rows, columns=["serial", "vin_v", "load_pct", "item", "measured", "limit"])


# ---------------------------------------------------------------- 5. 波形分析
def analyze_waveform(wave: pd.DataFrame) -> dict:
    t, v = wave["time_s"].to_numpy(), wave["vout_v"].to_numpy()
    fs = 1 / np.median(np.diff(t))
    ac = v - v.mean()
    spectrum = np.abs(np.fft.rfft(ac))
    freqs = np.fft.rfftfreq(ac.size, 1 / fs)
    # 模擬示波器 20 MHz 頻寬限制（量漣波的常見設定）
    bw_limited = np.fft.irfft(np.where(freqs <= 20e6, np.fft.rfft(ac), 0), n=ac.size) + v.mean()
    return {
        "sample_rate_msps": fs / 1e6,
        "vmean_v": v.mean(),
        "vpp_full_bw_mv": (v.max() - v.min()) * 1000,
        "vpp_20mhz_mv": (bw_limited.max() - bw_limited.min()) * 1000,
        "switching_freq_khz": freqs[spectrum[1:].argmax() + 1] / 1e3,
        "bw_limited": bw_limited,
    }


# ---------------------------------------------------------------- 6. 圖表
def plot_all(df, wave, wave_result, spec, out: Path):
    plt.rcParams["axes.grid"] = True
    plt.rcParams["grid.alpha"] = 0.3

    # 效率曲線
    fig, ax = plt.subplots(figsize=(8, 5))
    for (sn, vin), g in df[df.load_pct > 0].groupby(["serial", "vin_v"]):
        ax.plot(g.load_pct, g.efficiency_pct, marker="o", ms=4,
                ls="-" if vin == 230 else "--", label=f"{sn} @ {vin}V")
    lim = {int(k): v for k, v in spec["efficiency_min_pct"].items()}
    ax.scatter(list(lim), list(lim.values()), marker="_", s=400, c="red", lw=3, label="Spec (230V)", zorder=5)
    ax.set(xlabel="Load (%)", ylabel="Efficiency (%)", title="Efficiency vs Load", ylim=(80, 97))
    ax.legend(fontsize=8, ncol=2)
    fig.tight_layout(); fig.savefig(out / "efficiency_curve.png", dpi=120); plt.close(fig)

    # 輸出電壓與漣波
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.5))
    vnom, tol = spec["vout_nominal"], spec["vout_tolerance_pct"] / 100
    for (sn, vin), g in df.groupby(["serial", "vin_v"]):
        a1.plot(g.load_pct, g.vout_v, marker="o", ms=3, label=f"{sn} @ {vin}V")
        a2.plot(g.load_pct, g.ripple_mvpp, marker="o", ms=3, label=f"{sn} @ {vin}V")
    for y in (vnom * (1 - tol), vnom * (1 + tol)):
        a1.axhline(y, c="red", ls="--", lw=1)
    a2.axhline(spec["ripple_max_mvpp"], c="red", ls="--", lw=1, label="Spec")
    fails = df[df.overall == "FAIL"]
    a1.scatter(fails[fails.vout_result == "FAIL"].load_pct, fails[fails.vout_result == "FAIL"].vout_v,
               s=120, facecolors="none", edgecolors="red", lw=2, zorder=5)
    a2.scatter(fails[fails.ripple_result == "FAIL"].load_pct, fails[fails.ripple_result == "FAIL"].ripple_mvpp,
               s=120, facecolors="none", edgecolors="red", lw=2, zorder=5)
    a1.set(xlabel="Load (%)", ylabel="Vout (V)", title="Output Voltage vs Load")
    a2.set(xlabel="Load (%)", ylabel="Ripple (mVpp)", title="Output Ripple vs Load")
    a2.legend(fontsize=7, ncol=2)
    fig.tight_layout(); fig.savefig(out / "vout_ripple.png", dpi=120); plt.close(fig)

    # 示波器波形
    fig, ax = plt.subplots(figsize=(9, 4))
    us = wave.time_s * 1e6
    ax.plot(us, wave.vout_v, lw=0.6, alpha=0.5, label="Full bandwidth")
    ax.plot(us, wave_result["bw_limited"], lw=1, label="20 MHz BW limit")
    ax.set(xlabel="Time (µs)", ylabel="Vout (V)", xlim=(0, 10),
           title=f"Ripple Waveform @100% load  |  {wave_result['vpp_20mhz_mv']:.1f} mVpp, "
                 f"f_sw ≈ {wave_result['switching_freq_khz']:.0f} kHz")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out / "ripple_waveform.png", dpi=120); plt.close(fig)


# ---------------------------------------------------------------- 7. 報告
def write_report(df, reg, fails, notes, wave_result, spec, out: Path):
    units = df.groupby("serial")["overall"].apply(
        lambda s: "FAIL" if (s == "FAIL").any() else ("CHECK" if (s == "CHECK").any() else "PASS"))
    lines = [
        "# PSU 測試報告（模擬數據）", "",
        f"- 待測物 (DUT)：{spec['dut']}",
        f"- 測試筆數：{len(df)}（{df.serial.nunique()} 台 × {df.vin_v.nunique()} 種輸入電壓 × {df.load_pct.nunique()} 個負載點）",
        f"- 判定結果：PASS {(df.overall=='PASS').sum()} / FAIL {(df.overall=='FAIL').sum()} / CHECK {(df.overall=='CHECK').sum()}",
        "", "## 各機台結果", "", "| Serial | 結果 |", "|---|---|",
        *[f"| {sn} | {res} |" for sn, res in units.items()],
        "", "## 異常清單", "",
    ]
    if fails.empty:
        lines.append("無異常。")
    else:
        lines += ["| Serial | Vin | Load | 項目 | 量測值 | 規格 |", "|---|---|---|---|---|---|"]
        lines += [f"| {r.serial} | {r.vin_v}V | {r.load_pct}% | {r.item} | {r.measured} | {r.limit} |"
                  for r in fails.itertuples()]
    lines += ["", "## 負載調整率 (Load Regulation)", "",
              f"規格：≤ {spec['load_regulation_max_pct']}%", "",
              "| Serial | Vin | V 無載 | V 滿載 | 調整率 | 結果 |", "|---|---|---|---|---|---|"]
    for r in reg.itertuples():
        ok = abs(r.load_reg_pct) <= spec["load_regulation_max_pct"]
        lines.append(f"| {r.serial} | {r.vin_v}V | {r.v_noload:.3f} | {r.v_fullload:.3f} | "
                     f"{r.load_reg_pct:.2f}% | {'PASS' if ok else 'FAIL'} |")
    lines += ["", "## 漣波波形分析（100% 負載）", "",
              f"- 取樣率：{wave_result['sample_rate_msps']:.0f} MS/s",
              f"- 平均輸出電壓：{wave_result['vmean_v']:.4f} V",
              f"- Vpp（全頻寬）：{wave_result['vpp_full_bw_mv']:.1f} mV",
              f"- Vpp（20 MHz 頻寬限制）：{wave_result['vpp_20mhz_mv']:.1f} mV",
              f"- 主要切換頻率（FFT）：{wave_result['switching_freq_khz']:.0f} kHz",
              "", "## 資料清理紀錄", "", *[f"- {n}" for n in notes],
              "", "## 圖表", "",
              "![效率曲線](efficiency_curve.png)", "", "![輸出電壓與漣波](vout_ripple.png)", "",
              "![漣波波形](ripple_waveform.png)", ""]
    (out / "test_report.md").write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description="PSU test data analyzer")
    p.add_argument("--log", default=ROOT / "data/psu_test_log.csv", type=Path)
    p.add_argument("--wave", default=ROOT / "data/ripple_waveform.csv", type=Path)
    p.add_argument("--spec", default=ROOT / "spec.json", type=Path)
    p.add_argument("--out", default=ROOT / "output", type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=True)

    spec = load_spec(a.spec)
    df, notes = clean_log(pd.read_csv(a.log))
    df = judge(add_metrics(df), spec)
    reg = load_regulation(df)
    fails = failure_list(df, spec)
    wave = pd.read_csv(a.wave)
    wave_result = analyze_waveform(wave)

    df.to_csv(a.out / "judged_results.csv", index=False, float_format="%.4f")
    fails.to_csv(a.out / "failures.csv", index=False)
    plot_all(df, wave, wave_result, spec, a.out)
    write_report(df, reg, fails, notes, wave_result, spec, a.out)

    print("資料清理：", *notes, sep="\n  - ")
    print(f"\n判定：PASS {(df.overall=='PASS').sum()} / FAIL {(df.overall=='FAIL').sum()} / CHECK {(df.overall=='CHECK').sum()}")
    print("\n異常清單：")
    print(fails.to_string(index=False) if not fails.empty else "  無")
    print(f"\n報告已輸出：{a.out / 'test_report.md'}")


if __name__ == "__main__":
    main()
