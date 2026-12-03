"""用 pytest 驗證分析邏輯本身是正確的（測試工具也要被測試）。"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from analyze import add_metrics, analyze_waveform, clean_log, judge  # noqa: E402

SPEC = {
    "dut": "test", "vout_nominal": 12.0, "vout_tolerance_pct": 5.0,
    "ripple_max_mvpp": 120, "load_regulation_max_pct": 1.0,
    "efficiency_min_pct": {"50": 94.0}, "rated_current_a": 100.0,
}


def make_row(**kw):
    row = {"serial": "T1", "vin_v": 230, "load_pct": 50, "vout_v": 12.0,
           "iout_a": 50.0, "pin_w": 630.0, "ripple_mvpp": 60.0}
    row.update(kw)
    return row


def run(rows):
    df, _ = clean_log(pd.DataFrame(rows))
    return judge(add_metrics(df), SPEC)


def test_normal_unit_passes():
    r = run([make_row()]).iloc[0]          # 600W / 630W = 95.2%
    assert r.overall == "PASS"


def test_vout_out_of_spec_fails():
    assert run([make_row(vout_v=11.3)]).iloc[0].vout_result == "FAIL"


def test_vout_boundary_is_pass():
    assert run([make_row(vout_v=11.4)]).iloc[0].vout_result == "PASS"


def test_ripple_over_limit_fails():
    assert run([make_row(ripple_mvpp=121)]).iloc[0].ripple_result == "FAIL"


def test_low_efficiency_fails():
    assert run([make_row(pin_w=700)]).iloc[0].eff_result == "FAIL"   # 85.7%


def test_unit_text_is_cleaned():
    df, notes = clean_log(pd.DataFrame([make_row(vout_v="12.01V")]))
    assert df.vout_v.iloc[0] == 12.01


def test_bad_reading_becomes_no_data():
    r = run([make_row(ripple_mvpp="ERR")]).iloc[0]
    assert r.ripple_result == "NO DATA" and r.overall == "CHECK"


def test_duplicates_removed():
    df, _ = clean_log(pd.DataFrame([make_row(), make_row()]))
    assert len(df) == 1


def test_waveform_vpp_and_frequency():
    t = np.arange(0, 20e-6, 1e-8)                       # 100 MS/s
    v = 12 + 0.05 * np.sin(2 * np.pi * 500e3 * t)      # 100 mVpp, 500 kHz
    res = analyze_waveform(pd.DataFrame({"time_s": t, "vout_v": v}))
    assert abs(res["vpp_full_bw_mv"] - 100) < 1
    assert abs(res["switching_freq_khz"] - 500) < 1
