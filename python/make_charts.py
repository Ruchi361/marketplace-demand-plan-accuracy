"""Draw the dashboard mock-up used in the README.

Run after run_pipeline.py and forecast_backtest.py:  python python/make_charts.py
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from run_pipeline import PROCESSED, ROOT

IMAGES = ROOT / "dashboard" / "images"
BLUE, GREY, INK, MUTED, GRID = "#257de0", "#c9ccd1", "#191919", "#666666", "#e8e8e8"
CAUSES = {
    "STOCK_OUT": "Stock-out",
    "DEMAND_ABOVE_PLAN": "Demand above plan",
    "DEMAND_BELOW_PLAN": "Demand below plan",
    "CHANNEL_SHIFT": "Channel shift",
    "LAUNCH_OVERPLANNED": "Launch overplanned",
    "ON_PLAN": "Normal variation",
}


def bars(ax, labels, values, title, highlight):
    """Horizontal bars with the value written at the end of each bar."""
    colours = [BLUE if label in highlight else GREY for label in labels]
    ax.barh(labels, values, color=colours, height=0.6)
    for i, value in enumerate(values):
        ax.text(value + max(values) * 0.02, i, f"{value:.1f}%", va="center", color=INK, fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, max(values) * 1.2)
    ax.set_xticks([])
    ax.set_title(title, loc="left", fontsize=11.5, color=INK, fontweight="bold", pad=10)
    ax.tick_params(length=0, colors=INK, labelsize=10)
    for side in ax.spines.values():
        side.set_visible(False)


def dashboard():
    monthly = pd.read_csv(PROCESSED / "monthly_accuracy.csv", parse_dates=["month"])
    grain = pd.read_csv(PROCESSED / "accuracy_by_grain.csv")
    causes = pd.read_csv(PROCESSED / "root_cause_summary.csv").dropna(subset=["error_units"])
    channels = pd.read_csv(PROCESSED / "channel_accuracy.csv")
    fact = pd.read_csv(PROCESSED / "fact_plan_vs_actual.csv")
    planned = fact.dropna(subset=["planned_units"])

    fig = plt.figure(figsize=(13, 8.6), facecolor="white")
    grid = fig.add_gridspec(3, 2, height_ratios=[0.5, 2, 2], hspace=0.5, wspace=0.38,
                            left=0.14, right=0.97, top=0.89, bottom=0.07)
    fig.text(0.03, 0.955, "Demand plan accuracy, 2025", fontsize=17, fontweight="bold", color=INK)
    fig.text(0.03, 0.925, "Synthetic data. Plan issued one month ahead, compared with units sold.",
             fontsize=10.5, color=MUTED)

    bias = 100 * (planned.planned_units.sum() - planned.actual_units.sum()) / planned.actual_units.sum()
    wape = 100 * planned.abs_error_units.sum() / planned.actual_units.sum()
    cards = [
        ("Plan error (WAPE)", f"{wape:.1f}%"),
        ("Bias", f"{bias:+.1f}%"),
        ("Estimated lost units", f"{fact.est_lost_units.sum():,.0f}"),
        ("Rows without a plan", f"{fact.planned_units.isna().sum()}"),
    ]
    for i, (label, value) in enumerate(cards):
        fig.text(0.03 + i * 0.24, 0.835, value, fontsize=21, fontweight="bold", color=INK)
        fig.text(0.03 + i * 0.24, 0.808, label, fontsize=10.5, color=MUTED)

    ax = fig.add_subplot(grid[1, 0])
    ax.plot(monthly.month, monthly.wape_pct, color=GREY, linewidth=2, marker="o", markersize=5, label="Month")
    ax.plot(monthly.month, monthly.rolling_3m_wape_pct, color=BLUE, linewidth=2.4, label="Rolling 3 months")
    ax.set_ylim(0, 30)
    ax.set_yticks([0, 10, 20, 30], ["0%", "10%", "20%", "30%"])
    ax.set_xticks(monthly.month[::2], monthly.month[::2].dt.strftime("%b"))
    ax.grid(axis="y", color=GRID)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=9.5, loc="lower right", ncol=2, labelcolor=MUTED)
    ax.set_title("Plan error did not steadily improve", loc="left", fontsize=11.5,
                 color=INK, fontweight="bold", pad=10)
    ax.tick_params(length=0, colors=MUTED, labelsize=9.5)
    for side in ax.spines.values():
        side.set_visible(False)

    bars(fig.add_subplot(grid[1, 1]), causes.root_cause.map(CAUSES).tolist(), causes.share_of_error_pct.tolist(),
         "Share of total plan error by cause", {"Stock-out"})
    bars(fig.add_subplot(grid[2, 0]), grain.grain.tolist(), grain.wape_pct.tolist(),
         "The company total hides most of the error", {"SKU and channel"})
    bars(fig.add_subplot(grid[2, 1]), channels.channel_name.tolist(), channels.wape_pct.tolist(),
         "Plan error by channel", {channels.channel_name.iloc[0]})
    fig.savefig(IMAGES / "dashboard_mockup.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    IMAGES.mkdir(parents=True, exist_ok=True)
    dashboard()
    print("Saved dashboard/images/dashboard_mockup.png")
