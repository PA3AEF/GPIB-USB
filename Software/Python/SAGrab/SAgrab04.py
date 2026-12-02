import os
import pyvisa
import time
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime

# ============================================================
# Configuration
# ============================================================

DEFAULT_PORT = "ASRL9::INSTR"	# Default COM 9
DEFAULT_GPIB_ADDR = 18		# Default GPIB port 18

# Overides
COM_PORT = os.getenv("AR488_PORT", DEFAULT_PORT)
GPIB_ADDR = int(
    os.getenv(
        "AR488_GPIB_ADDR",
        str(DEFAULT_GPIB_ADDR)
    )
)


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
print(f"Using Port={COM_PORT}, GPIB Address={GPIB_ADDR}")
print("Environment overrides:")
print(f"  AR488_PORT      (default: {DEFAULT_PORT})")
print(f"  AR488_GPIB_ADDR (default: {DEFAULT_GPIB_ADDR})")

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
# Analyzer Settings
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
# Trace Acquisition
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

    print(
        f"Capture {n+1}/{AVERAGES}: "
        f"{len(vals)} points"
    )

    if trace_accum is None:
        trace_accum = vals
    else:
        trace_accum += vals

vals = trace_accum / AVERAGES

# ============================================================
# Frequency Scaling
# ============================================================

start_freq = cf - span / 2
stop_freq = cf + span / 2

freq = np.linspace(
    start_freq,
    stop_freq,
    len(vals)
)

# ============================================================
# Peak Marker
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
# Figure Layout
# ============================================================

fig = plt.figure(
    figsize=(12, 8),
    facecolor="black"
)

graph_left   = 0.09
graph_bottom = 0.15   # was 0.12
graph_width  = 0.72
graph_height = 0.75

graph_right  = graph_left + graph_width
graph_center = graph_left + graph_width / 2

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
# Graticule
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
# CRT Glow Effect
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
# Peak Marker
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
    labelsize=11
)

for spine in ax.spines.values():
    spine.set_color("lime")

ax.set_xticklabels([])

ax.set_xlabel("")

ax.set_ylabel(
    "Amplitude (dBm)",
    color="lime",
    fontsize=BASE_FONT
)

# ============================================================
# REF Block
# ============================================================

fig.text(
    graph_left,
    0.975,
    (
        f"REF {ref_level:.1f} dBm\n"
        f"{int(db_div)} dB/DIV\n"
        f"ATT {int(atten)} dB"
    ),
    color="cyan",
    fontsize=BASE_FONT,
    family="monospace",
    va="top",
    ha="left"
)

# ============================================================
# Marker Block
# ============================================================

fig.text(
    graph_center,
    0.975,
    (
        f"MARKER    "
        f"{fmt_freq(peak_freq)}    "
        f"{peak_level:.2f} dBm"
    ),
    color="yellow",
    fontsize=BASE_FONT,
    family="monospace",
    ha="center",
    va="top"
)

# ============================================================
# Footers
# ============================================================

# START / STOP
#y1 = 0.089
y1 = 0.12

# CF / SPAN
#y2 = 0.055
y2 = 0.096

# RBW / VBW / SWP
#y3 = 0.020
y3 = 0.072

# ============================================================
# Footer Row 1
# START / STOP
# ============================================================

fig.text(
    graph_left,
    y1,
    f"START {fmt_freq(start_freq)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="left"
)

fig.text(
    graph_right,
    y1,
    f"STOP {fmt_freq(stop_freq)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="right"
)

# ============================================================
# Footer Row 2
# CF / SPAN
# ============================================================

fig.text(
    graph_left,
    y2,
    f"CF {fmt_freq(cf)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="left"
)

fig.text(
    graph_right,
    y2,
    f"SPAN {fmt_freq(span)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="right"
)

# ============================================================
# Footer Row 3
# RBW / VBW / SWP
# ============================================================

fig.text(
    graph_left,
    y3,
    f"RBW {fmt_freq(rbw)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="left"
)

fig.text(
    (graph_left + graph_right) / 2,
    y3,
    f"VBW {fmt_freq(vbw)}",
    color="lime",
    fontsize=BASE_FONT,
    family="monospace",
    ha="center"
)

fig.text(
    graph_right,
    y3,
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