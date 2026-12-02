"""Draw the scissor actuator (side view) at two gaps using the geometry in config.py.

    python3 docs/draw_scissor.py            # writes docs/scissor_layout.png (needs matplotlib)
"""
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import config  # noqa: E402

L, S = config.LONG_BAR_MM, config.SHORT_BAR_MM
SCREW = 200.0
FIXED_X = 190.0      # fixed pivot sits near the motor end of the screw
SCREW_START = FIXED_X - SCREW + 10


def draw(ax, g, title):
    h = math.sqrt(L**2 - g**2)
    a = math.sqrt(S**2 - (g / 2) ** 2)
    F, D = (FIXED_X, 0), (FIXED_X - g, 0)          # fixed pivot (motor end), driven pivot (nut)
    TF, TD = (FIXED_X, h), (FIXED_X - g, h)        # top ends of long bars
    X = (FIXED_X - g / 2, h / 2)                   # crossed at midpoints
    P = (FIXED_X - g / 2, h + a)                   # short bars pinned together: output

    # lead screw, motor, pivots
    ax.add_patch(Rectangle((SCREW_START, -22), SCREW, 8, color="#bbb", zorder=1))
    for x in range(int(SCREW_START), int(SCREW_START + SCREW) - 2, 4):
        ax.plot([x, x + 2], [-22, -14], color="#888", lw=0.6, zorder=1)
    ax.add_patch(Rectangle((SCREW_START + SCREW, -34), 42, 32, color="#445", zorder=2))
    ax.text(SCREW_START + SCREW + 21, -18, "NEMA 17", color="white", ha="center", va="center", fontsize=7)
    ax.text(SCREW_START + SCREW / 2, -40, f"T8 lead screw, {SCREW:.0f} mm, {config.LEAD_MM:g} mm lead",
            ha="center", fontsize=8)
    ax.add_patch(Polygon([(F[0] - 12, -12), (F[0] + 12, -12), F], color="#c33", zorder=2))
    ax.text(F[0], -58, "FIXED pivot", ha="center", color="#c33", fontsize=8, weight="bold")
    ax.add_patch(Rectangle((D[0] - 12, -26), 24, 26, color="#2a7", zorder=2))
    ax.text(D[0], -62, "DRIVEN pivot\n(lead-screw nut)", ha="center", color="#2a7", fontsize=8, weight="bold")
    ax.annotate("", xy=(D[0] + 45, -5), xytext=(D[0] + 15, -5),
                arrowprops=dict(arrowstyle="->", color="#2a7", lw=1.5))
    ax.text(D[0] + 30, 3, "extend", color="#2a7", fontsize=7, ha="center")

    # bars
    for p, q, c in ((F, TD, "#1f5fbf"), (D, TF, "#1f5fbf"), (TD, P, "#e08a00"), (TF, P, "#e08a00")):
        ax.plot(*zip(p, q), color=c, lw=5, solid_capstyle="round", zorder=4)
    for pt in (F, D, TF, TD, X, P):
        ax.plot(*pt, "o", ms=7, mfc="white", mec="black", zorder=5)
    ax.text(X[0] + 10, X[1] - 4, "midpoint pin", fontsize=7, va="center")
    ax.text(D[0] - 6, h / 4, f"long {L:g}", color="#1f5fbf", fontsize=8, ha="right")
    ax.text(D[0] + g / 4 - 8, h + a / 2, f"short {S:g}", color="#e08a00", fontsize=8, ha="right")
    ax.text(P[0], P[1] + 10, "OUTPUT (TV side)", ha="center", fontsize=8, weight="bold")

    # dimensions
    ax.annotate("", xy=(D[0], -80), xytext=(F[0], -80), arrowprops=dict(arrowstyle="<->"))
    ax.text((D[0] + F[0]) / 2, -92, f"gap g = {g:.0f} mm", ha="center", fontsize=8)
    ax.annotate("", xy=(-55, 0), xytext=(-55, h + a), arrowprops=dict(arrowstyle="<->", color="purple"))
    ax.text(-60, (h + a) / 2, f"extension\n{h + a:.0f} mm", ha="right", va="center", color="purple", fontsize=8)
    ax.set_title(title, fontsize=10)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-140, 260)
    ax.set_ylim(-105, 340)


fig, axes = plt.subplots(1, 2, figsize=(12, 7.5))
draw(axes[0], 200, "Near collapsed (g = 200 mm)")
draw(axes[1], 100, "Extended (g = 100 mm)")
fig.suptitle("Scissor actuator, side view. Base = lead screw; output moves away from the base "
             "(horizontal on the mount)", fontsize=10)
fig.tight_layout()
out = os.path.join(HERE, "scissor_layout.png")
fig.savefig(out, dpi=130)
print(out)
