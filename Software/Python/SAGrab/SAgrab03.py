import pyvisa
import time
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime

# ============================================================
# Configuration
# ============================================================

COM_PORT = "ASRL9::INSTR"
GPIB_ADDR = 18

AVERAGES = 1
TIMEOUT_MS = 20000

BASE_FONT = 12

# ============================================================
# Formatting Helpers
# ============================================================

def fmt_freq(freq_hz):

    freq_hz = float(freq_hz)

    if abs(freq_hz) >= 1e9:
        return f"{freq_hz/1e9:.3f} GHz"

    if abs(freq_hz) >= 1e6:
        return f"{freq_hz/1e6:.3f} MHz"

    if abs(freq_hz) >= 1e3:
        return f"{freq_hz/1e3:.3f} kHz"

    return f"{freq_hz:.0f} Hz"


def fmt_time(sec):

    sec = float(sec)

    if sec >= 1:
        return f"{sec:.3f} s"

    if sec >= 1e-3:
        return f"{sec*1e3:.1f} ms"

    return f"{sec*1e6:.1f} us"


# ============================================================
# VISA Setup
# ============================================================

print("Opening AR488...")

rm = pyvisa.ResourceManager("@py")

inst = rm.open_resource(COM_PORT)

inst.timeout = TIMEOUT_MS
inst.write_termination = "\r"
inst.read_termination = "\n"

inst.write(f"++addr {GPIB_ADDR}")

print("Connected")

# ============================================================
# AR488 Query Functions
# ============================================================

def gpib_query(cmd, delay=0.2):

    inst.write(cmd)

    time.sleep(delay)

    inst.write("++read")

    return inst.read().strip()


def get_float(cmd, default=0.0):

    try:
        return float(gpib_query(cmd))
    except Exception:
        return default


# ============================================================
# Instrument Identification
# ============================================================

idn = gpib_query("ID?")

print("Instrument:", idn)

# ============================================================
# Analyzer State
# ============================================================

cf        = get_float("CF?")
span      = get_float("SP?")
rbw       = get_float("RB?")
vbw       = get_float("VB?")
sweep     = get_float("ST?")
ref_level = get_float("RL?")
db_div    = get_float("LG?", 10.0)
atten     = get_float("AT?", 0)

# ============================================================
# Trace Read
# ============================================================

def get_trace():

    inst.write("TRA?")
    time.sleep(0.5)

    inst.write("++read")

    raw = inst.read_raw().decode(errors="ignore")

    vals = np.array(
        [float(x) for x in raw.strip().split(",")]
    )

    return vals


print("Acquiring trace...")

trace_accum = None

for n in range(AVERAGES):

    vals = get_trace()

    print(f"Capture {n+1}/{AVERAGES}: {len(vals)} points")

    if trace_accum is None:
        trace_accum = vals
    else:
        trace_accum += vals

vals = trace_accum / AVERAGES

# ============================================================
# Frequency Scale
# ============================================================

start_freq = cf - span / 2
stop_freq  = cf + span / 2

freq = np.linspace(
    start_freq,
    stop_freq,
    len(vals)
)

# ============================================================
# Peak Search
# ============================================================

peak_idx = np.argmax(vals)

peak_freq = freq[peak_idx]
peak_level = vals[peak_idx]

# ============================================================
# Vertical Scale
# ============================================================

y_top = ref_level
y_bottom = ref_level - (10 * db_div)

# ============================================================
# Figure
# ============================================================

fig = plt.figure(
    figsize=(12, 8),
    facecolor="black"
)

# Main graph area

graph_left   = 0.06
graph_bottom = 0.12
graph_width  = 0.72
graph_height = 0.78

graph_right = graph_left + graph_width

ax = fig.add_axes(
    [
        graph_left,
        graph_bottom,
        graph_width,
        graph_height
    ]
)

ax.set_facecolor("black")

# ============================================================
# Grid
# ============================================================

ax.set_xticks(
    np.linspace(
        freq[0]/1e6,
        freq[-1]/1e6,
        11
    )
)

ax.set_xticks(
    np.linspace(
        freq[0]/1e6,
        freq[-1]/1e6,
        51
    ),
    minor=True
)

ax.set_yticks(
    np.linspace(
        y_bottom,
        y_top,
        11
    )
)

ax.set_yticks(
    np.linspace(
        y_bottom,
        y_top,
        51
    ),
    minor=True
)

ax.grid(
    which="major",
    color="#008000",
    linewidth=0.8
)

ax.grid(
    which="minor",
    color="#003000",
    linewidth=0.20
)

# ============================================================
# CRT Glow Trace
# ============================================================

for lw, alpha in [
    (10, 0.04),
    (8, 0.08),
    (5, 0.12)
]:

    ax.plot(
        freq/1e6,
        vals,
        color="#FFD700",
        linewidth=lw,
        alpha=alpha
    )

ax.plot(
    freq/1e6,
    vals,
    color="#FFD700",
    linewidth=1.4
)

# ============================================================
# Marker
# ============================================================

ax.plot(
    peak_freq/1e6,
    peak_level,
    "ro",
    markersize=5
)

# ============================================================
# Axis Styling
# ============================================================

ax.set_xlim(
    freq[0]/1e6,
    freq[-1]/1e6
)

ax.set_ylim(
    y_bottom,
    y_top
)

ax.tick_params(
    colors="lime",
    labelsize=BASE_FONT
)

for spine in ax.spines.values():
    spine.set_color("lime")

# Hide X labels (HP style)

ax.set_xticklabels([])

ax.set_xlabel("")

ax.set_ylabel(
    "Amplitude (dBm)",
    color="lime"
)

# ============================================================
# Top Header
# ============================================================

header = (
    f"CF {fmt_freq(cf)}    "
    f"SPAN {fmt_freq(span)}"
)

fig.suptitle(
    header,
    color="white",
    fontsize=BASE_FONT+2
)

# ============================================================
# Left Status Block
# ============================================================

fig.text(
    0.01,
    0.93,
    (
        f"{idn}\n\n"
        f"REF {ref_level:.1f} dBm\n"
        f"{db_div:.1f} dB/DIV\n"
        f"ATT {atten:.0f} dB"
    ),
    color="cyan",
    fontsize=BASE_FONT,
    family="monospace"
)

# ============================================================
# Marker Readout
# ============================================================

fig.text(
    0.80,
    0.88,
    (
        "MARKER\n\n"
        f"{fmt_freq(peak_freq)}\n"
        f"{peak_level:.2f} dBm"
    ),
    color="yellow",
    fontsize=BASE_FONT,
    family="monospace"
)

# ============================================================
# Bottom HP8562A Style Readouts
# ============================================================

fig.text(
    graph_left,
    0.070,
    f"START {fmt_freq(start_freq)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="left"
)

fig.text(
    graph_right,
    0.070,
    f"STOP {fmt_freq(stop_freq)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="right"
)

fig.text(
    graph_left,
    0.040,
    f"RBW {fmt_freq(rbw)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="left"
)

fig.text(
    (graph_left + graph_right)/2,
    0.040,
    f"VBW {fmt_freq(vbw)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="center"
)

fig.text(
    graph_right,
    0.040,
    f"SWP {fmt_time(sweep)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="right"
)

# ============================================================
# Save PNG Automatically
# ============================================================

filename = datetime.now().strftime(
    "HP8562A_%Y%m%d_%H%M%S.png"
)

plt.savefig(
    filename,
    dpi=150,
    bbox_inches="tight",
    facecolor="black"
)

print()
print("Saved:", filename)

# ============================================================
# Display
# ============================================================

plt.show()

# ============================================================
# Cleanup
# ============================================================

inst.close()
rm.close()