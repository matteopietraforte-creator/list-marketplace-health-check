"""
Style of the charts.

This is a module: the app (app.py) and the notebook 03_plots.ipynb import
it, so all the charts have the same theme, colours, sizes and titles.

Meaning of the colours:
- blue: main data, or the chosen category;
- red:  a problem (for example more late deliveries than the average);
- grey: the other bars, shown for comparison.
"""

import seaborn as sns


# Colours
BLUE = "steelblue"
LIGHT_BLUE = "skyblue"
LIGHT_RED = "lightcoral"
RED = "firebrick"
GREY = "lightgray"

# Sizes of the figures. A HALF chart is shown in half of the page: its width
# is the half of a WIDE chart, so the text has the same size in both.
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
    """
    Write each name on more lines, so the labels do not need a rotation.

    For example "health_beauty" with separator "_" becomes "health" and
    "beauty" on two lines.
    """
    labels = []
    for name in names:
        labels.append(name.replace(separator, "\n"))
    return labels


def add_values(ax, bars, value_format):
    """
    Write the value above each bar of a bar chart.

    bars is the result of ax.bar; value_format is for example "%.1f".
    The lines of the grid are removed: the values are already written.
    """
    ax.bar_label(bars, fmt=value_format, fontsize=10, padding=3)
    ax.grid(False)


def set_height(ax, values):
    """The y axis starts from 0 and leaves some space above the highest value."""
    highest = max(values)
    if highest == 0:
        highest = 1
    ax.set_ylim(0, highest * 1.1)


def horizontal_grid(ax):
    """Keep only light horizontal lines (used for line charts and histograms)."""
    ax.grid(False)
    ax.grid(axis="y", linestyle="--", alpha=0.6)


def finish_chart(fig, ax, title, x_label, y_label):
    """Title, labels of the axes and margins, the same for all the charts."""
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    sns.despine(ax=ax)
    fig.tight_layout()
