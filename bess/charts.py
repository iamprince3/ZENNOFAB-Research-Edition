"""Interactive offline-ready figures using existing interval results."""

import plotly.graph_objects as go

from .degradation import DegradationResult
from .simulation import SimulationResult


def _figure(y_title: str) -> go.Figure:
    figure = go.Figure()
    figure.update_layout(
        height=365, margin=dict(l=60, r=22, t=22, b=44),
        xaxis=dict(title=dict(text="Time (UTC)"), showgrid=False),
        yaxis=dict(title=dict(text=y_title), gridcolor="#dce6de", zerolinecolor="#b2c6bb"),
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", font=dict(color="#172923"),
        hovermode="x unified", legend=dict(orientation="h", yanchor="bottom", y=1.03),
    )
    return figure


def _mark_violations(figure: go.Figure, result: SimulationResult) -> None:
    for violation in result.violations:
        figure.add_vrect(x0=violation.start, x1=violation.end, fillcolor="#D97706",
                         opacity=0.27, layer="below", line_width=0)


def energy_flow_chart(result: SimulationResult) -> go.Figure:
    """Plot ledger energies as interval-average AC powers in kW."""
    figure = _figure("Average AC power (kW)")
    rows = result.intervals
    times = [row.start for row in rows] + [rows[-1].end]
    series = (
        ("Requested load", "#22362f", [row.load_kwh / row.duration_h for row in rows]),
        ("Used PV", "#047857", [(row.solar_kwh - row.curtailed_solar_kwh) / row.duration_h for row in rows]),
        ("Grid import", "#5572a2", [row.grid_import_kwh / row.duration_h for row in rows]),
        ("Grid export", "#8961a1", [-row.grid_export_kwh / row.duration_h for row in rows]),
        ("Battery request (±)", "#b66937", [row.battery_power_kw for row in rows]),
        ("Curtailed PV", "#D97706", [row.curtailed_solar_kwh / row.duration_h for row in rows]),
    )
    for label, color, values in series:
        figure.add_scatter(x=times, y=[*values, values[-1]], name=label, mode="lines",
                           line=dict(color=color, shape="hv", width=2.5))
    _mark_violations(figure, result)
    return figure


def soc_chart(result: SimulationResult) -> go.Figure:
    """Show SOC samples and the configured operating window in percent."""
    figure = _figure("State of charge (%)")
    spec = result.battery_spec
    figure.add_hrect(y0=100 * spec.min_soc, y1=100 * spec.max_soc, fillcolor="#deefe6",
                     opacity=0.75, layer="below", line_width=0)
    times, fractions = zip(*result.soc_history)
    figure.add_scatter(x=times, y=[100 * fraction for fraction in fractions], name="SOC",
                       mode="lines+markers", line=dict(color="#128363", width=3),
                       marker=dict(size=4))
    figure.update_yaxes(range=(0, 100))
    _mark_violations(figure, result)
    return figure


def aging_throughput_chart(result: DegradationResult) -> go.Figure:
    """Plot cumulative internal charge and discharge from the simulated profile."""
    figure = _figure("Cumulative internal energy (kWh)")
    times = [sample.timestamp for sample in result.history]
    for name, color, values in (
        ("Charged", "#128363", [sample.cumulative.battery_charged_kwh for sample in result.history]),
        ("Discharged", "#5572a2", [sample.cumulative.battery_discharged_kwh for sample in result.history]),
    ):
        figure.add_scatter(x=times, y=values, name=name, mode="lines", line=dict(color=color, width=3))
    return figure


def soh_projection_chart(result: DegradationResult) -> go.Figure:
    """Show one detailed pass followed by repeats at whole-profile boundaries."""
    figure = _figure("Projected SOH (%)")
    figure.update_xaxes(title_text="Modeled elapsed time (days)")
    points = [sample.cumulative for sample in result.history]
    points.extend(result.projection[2:])
    figure.add_scatter(
        x=[point.elapsed_hours / 24 for point in points],
        y=[100 * point.projected_soh for point in points],
        name="Hypothetical SOH", mode="lines+markers", line=dict(color="#128363", width=3),
        marker=dict(size=4), hovertemplate="SOH %{y:.6f}%<extra></extra>",
    )
    return figure


def aging_components_chart(result: DegradationResult) -> go.Figure:
    """Show how the two terms build up over the replayed profile."""
    figure = _figure("Additional loss (percentage points)")
    times = [sample.timestamp for sample in result.history]
    for name, color, values in (
        ("Calendar", "#128363", [sample.cumulative.calendar_loss_fraction for sample in result.history]),
        ("Cycle", "#5572a2", [sample.cumulative.cycle_loss_fraction for sample in result.history]),
    ):
        figure.add_scatter(x=times, y=[100 * value for value in values], name=name,
                           mode="lines", line=dict(color=color, width=3))
    return figure
