"""
Style of the charts, shared by app.py and 03_plots.ipynb.

Colours: blue = main data or chosen category, red = a problem,
grey = the other bars, for comparison.
"""

import seaborn as sns


BLUE = "steelblue"
LIGHT_BLUE = "skyblue"
LIGHT_RED = "lightcoral"
RED = "firebrick"
GREY = "lightgray"

# A HALF chart fills half of the page, so the text has the same size as in a WIDE one
WIDE = (12, 4)
HALF = (6, 4)

# Delivery classes of classify_delivery, with a simple label and a colour
DELIVERY_CLASSES = ["early", "on time", "late", "very late"]
DELIVERY_LABELS = ["7+ days early", "On time", "1-7 days late", "More than 7 days late"]
DELIVERY_COLORS = [BLUE, LIGHT_BLUE, LIGHT_RED, RED]


def set_style():
    """Theme of all the charts. Call it once, before the first chart."""
    sns.set_theme(style="whitegrid")


def two_lines(names, separator):
    """Split each label on more lines ("health_beauty" -> "health" / "beauty"), so no rotation is needed."""
    labels = []
    for name in names:
        labels.append(name.replace(separator, "\n"))
    return labels


def add_values(ax, bars, value_format):
    """Write the value above each bar (value_format like "%.1f") and remove the grid."""
    ax.bar_label(bars, fmt=value_format, fontsize=10, padding=3)
    ax.grid(False)


def set_height(ax, values):
    """The y axis starts from 0 and leaves some space above the highest value."""
    highest = max(values)
    if highest == 0:
        highest = 1
    ax.set_ylim(0, highest * 1.1)


def horizontal_grid(ax):
    """Keep only light horizontal grid lines."""
    ax.grid(False)
    ax.grid(axis="y", linestyle="--", alpha=0.6)


def finish_chart(fig, ax, title, x_label, y_label):
    """Title, labels of the axes and margins, the same for all the charts."""
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    sns.despine(ax=ax)
    fig.tight_layout()
