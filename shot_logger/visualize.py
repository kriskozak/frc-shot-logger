"""Visualize shot annotation data from a session JSON file.

Can be run standalone:
    python -m shot_logger.visualize path/to/annotations.json

Or called programmatically from the GUI via ``plot_match()``.
"""
from __future__ import annotations

import argparse
import bisect
import json
from itertools import groupby

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np

SEGMENT_COLORS = {
    "auto": "#4CAF50",
    "transition": "#BDBDBD",
    "teleop1": "#2196F3",
    "teleop2": "#1976D2",
    "teleop3": "#1565C0",
    "teleop4": "#0D47A1",
    "endgame": "#FF9800",
}

CATEGORY_COLORS = {
    "shooting": "#E53935",
    "intake": "#43A047",
    "transition": "#9E9E9E",
}


def _load_json(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def plot_match(
    data: dict,
    match_id: str | None = None,
    teams: list[str] | None = None,
    show: bool = True,
    save_path: str | None = None,
) -> plt.Figure:
    """Create a shot visualization for a single match.

    Parameters
    ----------
    data : dict
        Parsed annotation JSON (top-level dict).
    match_id : str, optional
        Which match to plot. If None, plots the first match.
    teams : list[str], optional
        Team numbers (as strings) to include. If None or empty, all teams
        with shot data are plotted.
    show : bool
        Whether to call plt.show().
    save_path : str, optional
        If given, save the figure to this path.

    Returns
    -------
    matplotlib.figure.Figure
    """
    fps = data.get("fps", 30.0)
    matches = data.get("matches", {})

    if not matches:
        raise ValueError("No matches found in data.")

    if match_id is None:
        match_id = next(iter(matches))
    if match_id not in matches:
        raise ValueError(f"Match '{match_id}' not found. Available: {list(matches.keys())}")

    mdata = matches[match_id]
    match_start = mdata["start_frame"]
    segment_ranges = mdata.get("segment_ranges", [])

    # Collect teams: (team_num_str, alliance, frame_counts, category_ranges)
    teams_with_data: list[tuple[str, str, dict, list[dict]]] = []
    filter_teams = set(teams) if teams else None
    for alliance_color, adata in mdata.get("alliances", {}).items():
        for tn_str, tdata in adata.get("teams", {}).items():
            if filter_teams and tn_str not in filter_teams:
                continue
            fc = tdata.get("frame_counts", {})
            if fc:
                cr = tdata.get("category_ranges", [])
                teams_with_data.append((tn_str, alliance_color, fc, cr))

    if not teams_with_data:
        if filter_teams:
            raise ValueError(f"No shot data for teams {filter_teams} in match '{match_id}'.")
        raise ValueError(f"No shot data found for match '{match_id}'.")

    teams_with_data.sort(key=lambda x: (x[1], x[0]))
    n_teams = len(teams_with_data)

    # 3 rows per team: shots, firing rate, category bar
    fig, axes = plt.subplots(
        n_teams * 3, 1,
        figsize=(14, 2.5 + 4.0 * n_teams),
        sharex=True,
        squeeze=False,
        gridspec_kw={"height_ratios": [3, 1.5, 0.4] * n_teams},
    )
    fig.suptitle(f"Shot Timeline — {match_id}", fontsize=14, fontweight="bold")

    # Determine the time extent
    all_frames = []
    for _, _, fc, _ in teams_with_data:
        all_frames.extend(int(f) for f in fc.keys())
    if segment_ranges:
        all_frames.extend(s["start_frame"] for s in segment_ranges)
    all_frames.append(match_start)
    min_frame = match_start
    max_frame = max(all_frames) if all_frames else match_start + 1
    max_time = (max_frame - min_frame) / fps + 2

    for i, (tn_str, alliance, fc, cat_ranges) in enumerate(teams_with_data):
        ax_shots = axes[i * 3, 0]
        ax_rate = axes[i * 3 + 1, 0]
        ax_cat = axes[i * 3 + 2, 0]

        # --- Segment background bands on shots + rate rows ---
        for ax in (ax_shots, ax_rate):
            for si, sr in enumerate(segment_ranges):
                seg_start_t = (sr["start_frame"] - min_frame) / fps
                seg_end_t = (segment_ranges[si + 1]["start_frame"] - min_frame) / fps if si + 1 < len(segment_ranges) else max_time
                color = SEGMENT_COLORS.get(sr["segment"], "#EEEEEE")
                ax.axvspan(seg_start_t, seg_end_t, alpha=0.2, color=color, zorder=0)
            if ax is ax_shots and i == 0:
                for si, sr in enumerate(segment_ranges):
                    seg_start_t = (sr["start_frame"] - min_frame) / fps
                    seg_end_t = (segment_ranges[si + 1]["start_frame"] - min_frame) / fps if si + 1 < len(segment_ranges) else max_time
                    mid_t = (seg_start_t + seg_end_t) / 2
                    ax.text(
                        mid_t, 1.02, sr["segment"],
                        transform=ax.get_xaxis_transform(),
                        ha="center", va="bottom", fontsize=8, color="#555555",
                    )

        # --- Shot deltas as stems ---
        frames_sorted = sorted(fc.items(), key=lambda x: int(x[0]))
        frame_nums = [int(f) for f, _ in frames_sorted]
        times = [(fn - min_frame) / fps for fn in frame_nums]
        deltas = [d["delta"] if isinstance(d, dict) else d for _, d in frames_sorted]

        bar_color = "#1565C0" if alliance == "blue" else "#C62828"
        markerline, stemlines, baseline = ax_shots.stem(
            times, deltas, linefmt="-", markerfmt="o", basefmt="-",
        )
        plt.setp(stemlines, color=bar_color, linewidth=1.5)
        plt.setp(markerline, color=bar_color, markersize=4)
        plt.setp(baseline, color="gray", linewidth=0.5)

        # Cumulative line
        cumulative = np.cumsum(deltas)
        ax2 = ax_shots.twinx()
        ax2.plot(times, cumulative, color=bar_color, alpha=0.4, linewidth=1.5, linestyle="--")
        ax2.set_ylabel("Cumul.", fontsize=8, color="gray")
        ax2.tick_params(axis="y", labelcolor="gray", labelsize=7)

        ax_shots.set_ylabel(f"Team {tn_str}\n({alliance.upper()})\nShots", fontsize=9)
        ax_shots.set_xlim(0, max_time)
        ax_shots.grid(axis="x", alpha=0.3)

        # --- Per-category shot count annotations ---
        cat_starts = [cr["start_frame"] for cr in cat_ranges] if cat_ranges else []

        def _cat_index(fn: int) -> int:
            return bisect.bisect_right(cat_starts, fn) - 1

        if cat_ranges:
            for ci, cr in enumerate(cat_ranges):
                cat_start_f = cr["start_frame"]
                cat_end_f = cat_ranges[ci + 1]["start_frame"] if ci + 1 < len(cat_ranges) else max_frame + int(fps * 2)
                cat_total = sum(
                    d for fn_i, d in zip(frame_nums, deltas)
                    if cat_start_f <= fn_i < cat_end_f
                )
                if cat_total == 0:
                    continue
                cat_start_t = (cat_start_f - min_frame) / fps
                cat_end_t = (cat_end_f - min_frame) / fps
                mid_t = (cat_start_t + cat_end_t) / 2
                y_max = ax_shots.get_ylim()[1]
                ax_shots.annotate(
                    f"{cat_total}",
                    xy=(mid_t, y_max * 0.85),
                    ha="center", va="center", fontsize=11, fontweight="bold",
                    color="white",
                    bbox=dict(boxstyle="round,pad=0.3", fc=bar_color, ec="black", alpha=0.85, linewidth=1.5),
                )

        # Group shots by category range index, plot each group as a separate line
        for _cat_idx, group in groupby(
            zip(frame_nums, times, deltas), key=lambda x: _cat_index(x[0])
        ):
            if _cat_idx < 0:
                continue
            grp = list(group)
            shot_entries = [(fn, t, d) for fn, t, d in grp if d > 0]
            seg_rate_times: list[float] = []
            seg_rate_values: list[float] = []
            for j in range(1, len(shot_entries)):
                dt = shot_entries[j][1] - shot_entries[j - 1][1]
                if dt > 0:
                    seg_rate_times.append(shot_entries[j][1])
                    seg_rate_values.append(1.0 / dt)
            if seg_rate_times:
                ax_rate.plot(
                    seg_rate_times, seg_rate_values, marker="o", markersize=4,
                    linestyle="-", linewidth=1, color=bar_color, alpha=0.7, zorder=2,
                )

        # Collect all rate values for average line
        all_rate_values: list[float] = []
        for _cat_idx, group in groupby(
            zip(frame_nums, times, deltas), key=lambda x: _cat_index(x[0])
        ):
            if _cat_idx < 0:
                continue
            grp = list(group)
            shot_entries = [(fn, t, d) for fn, t, d in grp if d > 0]
            for j in range(1, len(shot_entries)):
                dt = shot_entries[j][1] - shot_entries[j - 1][1]
                if dt > 0:
                    all_rate_values.append(1.0 / dt)
        if all_rate_values:
            avg_rate = np.mean(all_rate_values)
            ax_rate.axhline(avg_rate, color=bar_color, alpha=0.3, linewidth=1, linestyle=":")
            ax_rate.text(
                max_time * 0.99, avg_rate, f"avg {avg_rate:.1f}/s",
                ha="right", va="bottom", fontsize=7, color=bar_color, alpha=0.6,
            )

        ax_rate.set_ylabel("Rate\n(shots/s)", fontsize=8)
        ax_rate.set_xlim(0, max_time)
        ax_rate.grid(axis="x", alpha=0.3)
        ax_rate.tick_params(axis="y", labelsize=7)

        # --- Category color bar ---
        ax_cat.set_xlim(0, max_time)
        ax_cat.set_yticks([])
        ax_cat.set_ylabel("Cat.", fontsize=7)
        if cat_ranges:
            for ci, cr in enumerate(cat_ranges):
                cat_start_t = (cr["start_frame"] - min_frame) / fps
                if ci + 1 < len(cat_ranges):
                    cat_end_t = (cat_ranges[ci + 1]["start_frame"] - min_frame) / fps
                else:
                    cat_end_t = max_time
                cat_name = cr["category"]
                color = CATEGORY_COLORS.get(cat_name, "#DDDDDD")
                ax_cat.axvspan(cat_start_t, cat_end_t, color=color, alpha=0.7)
                mid_t = (cat_start_t + cat_end_t) / 2
                width_t = cat_end_t - cat_start_t
                if width_t > max_time * 0.04:
                    ax_cat.text(
                        mid_t, 0.5, cat_name, transform=ax_cat.get_xaxis_transform(),
                        ha="center", va="center", fontsize=7, color="white", fontweight="bold",
                    )
        else:
            ax_cat.axvspan(0, max_time, color="#DDDDDD", alpha=0.5)

    axes[-1, 0].set_xlabel("Time (seconds from match start)", fontsize=10)

    # Legend for segments + categories
    seg_patches = [
        mpatches.Patch(color=SEGMENT_COLORS.get(s, "#EEEEEE"), alpha=0.4, label=s)
        for s in dict.fromkeys(sr["segment"] for sr in segment_ranges)
    ] if segment_ranges else []
    cat_patches = [
        mpatches.Patch(color=CATEGORY_COLORS.get(c, "#DDDDDD"), alpha=0.7, label=c)
        for c in CATEGORY_COLORS
    ]
    all_patches = seg_patches + cat_patches
    if all_patches:
        fig.legend(
            handles=all_patches, loc="lower center",
            ncol=len(all_patches), fontsize=9, frameon=False,
        )

    fig.tight_layout(rect=[0, 0.04, 1, 0.96])

    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
    if show:
        plt.show()

    return fig


def plot_from_file(
    path: str,
    match_id: str | None = None,
    teams: list[str] | None = None,
    show: bool = True,
    save_path: str | None = None,
) -> plt.Figure:
    """Load a JSON annotation file and plot it."""
    data = _load_json(path)
    return plot_match(data, match_id=match_id, teams=teams, show=show, save_path=save_path)


def main():
    parser = argparse.ArgumentParser(description="Visualize FRC shot annotation data.")
    parser.add_argument("json_file", help="Path to the annotations JSON file")
    parser.add_argument("--match", default=None, help="Match ID to plot (default: first match)")
    parser.add_argument("--teams", nargs="*", default=None, help="Team numbers to plot (default: all with data)")
    parser.add_argument("--save", default=None, help="Save figure to file (e.g. plot.png)")
    parser.add_argument("--no-show", action="store_true", help="Don't open the plot window")
    args = parser.parse_args()

    plot_from_file(
        args.json_file, match_id=args.match, teams=args.teams,
        show=not args.no_show, save_path=args.save,
    )


if __name__ == "__main__":
    main()
