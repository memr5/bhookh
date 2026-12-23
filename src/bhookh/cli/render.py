"""Rich terminal renderers for OAuth links, auth status tables, and price comparisons."""

from __future__ import annotations

from decimal import Decimal

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from bhookh.auth.models import AuthStatus, Platform, PlatformAuthReport
from bhookh.models.comparison import (
    ComparisonResult,
    PlatformQuote,
    PlatformQuoteStatus,
    RestaurantComparison,
)

_PLATFORM_DISPLAY: dict[Platform, str] = {
    Platform.SWIGGY: "Swiggy Food",
    Platform.ZOMATO: "Zomato",
}

_STATUS_STYLE: dict[AuthStatus, tuple[str, str]] = {
    AuthStatus.CONNECTED: ("Connected", "bold green"),
    AuthStatus.EXPIRED: ("Expired", "bold yellow"),
    AuthStatus.NOT_CONFIGURED: ("Not Configured", "dim"),
    AuthStatus.UNREACHABLE: ("Unreachable", "bold red"),
    AuthStatus.REDIRECT_REJECTED: ("Redirect Rejected", "bold red"),
}


def render_oauth_link(
    platform: Platform,
    authorization_url: str,
    console: Console | None = None,
) -> None:
    """Display a clickable OSC-8 terminal authorization link with raw URL fallback.

    Args:
        platform: Platform being authenticated.
        authorization_url: OAuth 2.1 authorization URL to open in the user's browser.
        console: Optional Rich ``Console`` instance (defaults to stdout).
    """
    out = console or Console()
    display = _PLATFORM_DISPLAY.get(platform, platform.value.title())

    link_text = Text()
    link_text.append(f"Authorize {display} in your browser:\n\n", style="bold")
    link_text.append(
        "Open Authorization Page", style=f"bold cyan underline link {authorization_url}"
    )
    link_text.append("\n\nIf the link is not clickable, copy and open this URL:\n", style="dim")
    link_text.append(authorization_url, style="cyan")

    out.print(
        Panel(
            link_text,
            title=f"[bold]{display} OAuth 2.1 Sign-In[/bold]",
            border_style="cyan",
        )
    )


def render_auth_reports(
    reports: list[PlatformAuthReport],
    console: Console | None = None,
    title: str = "bhookh Platform Authentication Status",
) -> None:
    """Render a Rich status/verification table for one or more platforms.

    Args:
        reports: List of ``PlatformAuthReport`` records to display.
        console: Optional Rich ``Console`` instance (defaults to stdout).
        title: Table title shown above the output.
    """
    out = console or Console()
    table = Table(title=title, show_lines=True)
    table.add_column("Platform", style="bold")
    table.add_column("Status")
    table.add_column("Saved Addresses")
    table.add_column("Detail")

    for report in reports:
        display = _PLATFORM_DISPLAY.get(report.platform, report.platform.value.title())
        label, style = _STATUS_STYLE.get(report.status, (report.status.value, "white"))

        if report.saved_addresses_count is not None:
            labels_str = f" ({', '.join(report.address_labels)})" if report.address_labels else ""
            addr_cell = f"{report.saved_addresses_count} saved{labels_str}"
        else:
            addr_cell = "-"

        detail = report.detail or ""
        if not detail and report.status in {AuthStatus.NOT_CONFIGURED, AuthStatus.EXPIRED}:
            detail = f"Run `bhookh auth login {report.platform.value}`"

        table.add_row(display, Text(label, style=style), addr_cell, detail)

    out.print(table)


def render_saved_addresses(
    reports: list[PlatformAuthReport],
    console: Console | None = None,
    title: str = "Saved Delivery Addresses",
) -> None:
    """Render a Rich table of saved delivery addresses across platforms.

    Args:
        reports: Platform auth reports containing structured ``addresses``.
        console: Optional Rich ``Console`` instance (defaults to stdout).
        title: Table title shown above the output.
    """
    out = console or Console()
    table = Table(title=title, show_lines=True)
    table.add_column("Platform", style="bold")
    table.add_column("Badge", style="bold magenta", no_wrap=True)
    table.add_column("Label", style="cyan")
    table.add_column("Building / Society", style="bold green")
    table.add_column("Full Address")
    table.add_column("Default", justify="center")
    table.add_column("ID", style="dim")

    row_count = 0
    notices: list[str] = []
    sample_badge: str | None = None
    sample_building: str | None = None

    for report in reports:
        display = _PLATFORM_DISPLAY.get(report.platform, report.platform.value.title())
        if report.status is not AuthStatus.CONNECTED:
            reason = report.detail or f"Run `bhookh auth login {report.platform.value}`."
            notices.append(f"{display} ({report.status.value}): {reason}")
            continue
        if not report.addresses:
            notices.append(f"{display}: No saved delivery addresses found.")
            continue
        for loc in report.addresses:
            if sample_badge is None and loc.badge:
                sample_badge = loc.badge
            if sample_building is None and loc.building_or_society:
                sample_building = loc.building_or_society
            table.add_row(
                display,
                loc.badge,
                loc.label,
                loc.building_or_society or "-",
                loc.formatted_address or "-",
                "✓" if loc.is_default else "",
                loc.address_id,
            )
            row_count += 1

    if row_count > 0:
        out.print(table)
        badge_example = sample_badge or "shantiniketan-4k"
        hint_example = sample_building or "Prestige Shantiniketan"
        out.print(
            f"[dim]Tip: target a platform with[/dim] "
            f"[bold]bhookh compare --swiggy-address {badge_example} "
            f'--zomato-address <badge> "<query>"[/bold], '
            f'[dim]pass a shared hint with[/dim] [bold]--address "{hint_example}"[/bold], '
            f"[dim]or run[/dim] [bold]/address swiggy {badge_example}[/bold] "
            f"[dim]in bhookh chat.[/dim]"
        )

    if notices:
        out.print(
            Panel(
                "\n".join(f"• {notice}" for notice in notices),
                title="[bold yellow]Address Fetch Notice[/bold yellow]",
                border_style="yellow",
            )
        )


def _fmt_inr(value: Decimal | None) -> str:
    """Format a Decimal INR amount as ``₹X.XX``.

    Args:
        value: Optional monetary amount in INR.

    Returns:
        Formatted rupee string or ``"-"`` when ``None``.
    """
    if value is None:
        return "-"
    return f"₹{value:.2f}"


def _format_quote_items(quote: PlatformQuote) -> str:
    """Format matched item lines and missing items for display in a comparison table.

    Args:
        quote: Platform quote containing matched and/or missing items.

    Returns:
        Multi-line human-readable summary string.
    """
    if quote.status is not PlatformQuoteStatus.AVAILABLE:
        return f"[{quote.status.value}] {quote.status_reason or ''}".strip()

    lines: list[str] = []
    for item in quote.items:
        variant = f" ({item.variant})" if item.variant else ""
        lines.append(
            f"{item.quantity}x {item.platform_item_name}{variant} — {_fmt_inr(item.unit_price_inr)}"
        )
    if quote.missing_items:
        lines.append(f"MISSING / OUT OF STOCK: {', '.join(quote.missing_items)}")
    return "\n".join(lines) if lines else "-"


def _format_coupon(quote: PlatformQuote) -> str:
    """Format applied coupon details for a platform quote.

    Args:
        quote: Platform quote with optional landed cost and coupon.

    Returns:
        Coupon code and discount string, or ``"None"`` / ``"-"``.
    """
    if quote.status is not PlatformQuoteStatus.AVAILABLE or quote.cost is None:
        return "-"
    if quote.cost.coupon is None:
        if quote.cost.nearby_threshold_offer:
            return f"None ({quote.cost.nearby_threshold_offer})"
        return "None"
    return f"{quote.cost.coupon.code} (-{_fmt_inr(quote.cost.coupon.discount_inr)})"


def _format_meta(quote: PlatformQuote) -> str:
    """Format ETA, rating, and distance metadata for a platform quote.

    Args:
        quote: Platform quote.

    Returns:
        Compact metadata summary string.
    """
    if quote.status is not PlatformQuoteStatus.AVAILABLE:
        return "-"
    parts: list[str] = []
    if quote.eta_minutes:
        parts.append(f"ETA {quote.eta_minutes}")
    if quote.rating is not None:
        parts.append(f"★ {quote.rating:.1f}")
    if quote.distance_km is not None:
        parts.append(f"{quote.distance_km:.1f} km")
    return " | ".join(parts) if parts else "-"


def _fmt_signed_inr(value: Decimal | None) -> str:
    """Format a signed Decimal INR adjustment as ``+₹X.XX``, ``-₹X.XX``, or ``₹0.00``.

    Args:
        value: Optional signed monetary amount in INR.

    Returns:
        Formatted signed rupee string or ``"-"`` when ``None``.
    """
    if value is None:
        return "-"
    if value > Decimal("0.00"):
        return f"+₹{value:.2f}"
    if value < Decimal("0.00"):
        return f"-₹{abs(value):.2f}"
    return "₹0.00"


def _format_other_discount(quote: PlatformQuote) -> str:
    """Format automatic non-coupon discount or fee waiver for a platform quote.

    Args:
        quote: Platform quote with optional landed cost breakdown.

    Returns:
        Formatted discount string with optional label, ``"None"``, or ``"-"``.
    """
    if quote.status is not PlatformQuoteStatus.AVAILABLE or quote.cost is None:
        return "-"
    discount = quote.cost.other_discount_inr
    if discount <= Decimal("0.00"):
        return "None"
    label = quote.cost.other_discount_label
    return f"-{_fmt_inr(discount)} ({label})" if label else f"-{_fmt_inr(discount)}"


def _render_single_comparison(comp: RestaurantComparison, console: Console) -> None:
    """Render a side-by-side Rich table for one ``RestaurantComparison``.

    Args:
        comp: Paired restaurant comparison across Swiggy Food and Zomato.
        console: Rich ``Console`` instance.
    """
    branch_suffix = f" ({comp.branch_locality})" if comp.branch_locality else ""
    sw_avail = comp.swiggy.status is PlatformQuoteStatus.AVAILABLE
    zm_avail = comp.zomato.status is PlatformQuoteStatus.AVAILABLE

    badge = ""
    if sw_avail and not zm_avail:
        badge = " [Swiggy Only]"
    elif zm_avail and not sw_avail:
        badge = " [Zomato Only]"

    table = Table(
        title=f"{comp.canonical_restaurant_name}{branch_suffix}{badge}",
        show_lines=True,
    )
    table.add_column("Component", style="bold")
    table.add_column("Swiggy Food", justify="right")
    table.add_column("Zomato", justify="right")

    sw_cost = comp.swiggy.cost if sw_avail else None
    zm_cost = comp.zomato.cost if zm_avail else None

    table.add_row(
        "Matched Item(s)", _format_quote_items(comp.swiggy), _format_quote_items(comp.zomato)
    )
    table.add_row(
        "Item Subtotal",
        _fmt_inr(sw_cost.item_subtotal_inr) if sw_cost else "-",
        _fmt_inr(zm_cost.item_subtotal_inr) if zm_cost else "-",
    )
    table.add_row(
        "Packaging Fee",
        _fmt_inr(sw_cost.packaging_fee_inr) if sw_cost else "-",
        _fmt_inr(zm_cost.packaging_fee_inr) if zm_cost else "-",
    )
    table.add_row(
        "Delivery Fee",
        _fmt_inr(sw_cost.delivery_fee_inr) if sw_cost else "-",
        _fmt_inr(zm_cost.delivery_fee_inr) if zm_cost else "-",
    )
    table.add_row(
        "Surge Fee",
        _fmt_inr(sw_cost.surge_fee_inr) if sw_cost else "-",
        _fmt_inr(zm_cost.surge_fee_inr) if zm_cost else "-",
    )
    table.add_row(
        "Platform Fee",
        _fmt_inr(sw_cost.platform_fee_inr) if sw_cost else "-",
        _fmt_inr(zm_cost.platform_fee_inr) if zm_cost else "-",
    )
    table.add_row(
        "Taxes & GST",
        _fmt_inr(sw_cost.taxes_gst_inr) if sw_cost else "-",
        _fmt_inr(zm_cost.taxes_gst_inr) if zm_cost else "-",
    )
    if (sw_cost is not None and sw_cost.other_charges_inr > Decimal("0.00")) or (
        zm_cost is not None and zm_cost.other_charges_inr > Decimal("0.00")
    ):
        table.add_row(
            "Other Charges",
            _fmt_inr(sw_cost.other_charges_inr) if sw_cost else "-",
            _fmt_inr(zm_cost.other_charges_inr) if zm_cost else "-",
        )
    table.add_row("Coupon Applied", _format_coupon(comp.swiggy), _format_coupon(comp.zomato))
    if (sw_cost is not None and sw_cost.other_discount_inr > Decimal("0.00")) or (
        zm_cost is not None and zm_cost.other_discount_inr > Decimal("0.00")
    ):
        table.add_row(
            "Discount / Waiver",
            _format_other_discount(comp.swiggy),
            _format_other_discount(comp.zomato),
        )
    if (sw_cost is not None and sw_cost.rounding_adjustment_inr != Decimal("0.00")) or (
        zm_cost is not None and zm_cost.rounding_adjustment_inr != Decimal("0.00")
    ):
        table.add_row(
            "Rounding",
            _fmt_signed_inr(sw_cost.rounding_adjustment_inr) if sw_cost else "-",
            _fmt_signed_inr(zm_cost.rounding_adjustment_inr) if zm_cost else "-",
        )
    sw_diff = sw_cost.reconciliation_diff_inr if sw_cost else Decimal("0.00")
    zm_diff = zm_cost.reconciliation_diff_inr if zm_cost else Decimal("0.00")
    has_unexplained = sw_diff != Decimal("0.00") or zm_diff != Decimal("0.00")
    if has_unexplained:
        table.add_row(
            "Unexplained Adj.",
            _fmt_signed_inr(sw_diff) if sw_cost else "-",
            _fmt_signed_inr(zm_diff) if zm_cost else "-",
        )
    table.add_row(
        Text("Final Payable", style="bold"),
        Text(_fmt_inr(sw_cost.final_payable_inr) if sw_cost else "-", style="bold cyan"),
        Text(_fmt_inr(zm_cost.final_payable_inr) if zm_cost else "-", style="bold cyan"),
    )
    table.add_row("ETA / Rating", _format_meta(comp.swiggy), _format_meta(comp.zomato))

    console.print(table)

    if has_unexplained:
        console.print(
            "[bold yellow]Reconciliation Note:[/bold yellow] one or more platforms returned an "
            "unexplained adjustment; the live Final Payable total remains authoritative."
        )

    if comp.cheaper_platform is not None and comp.savings_inr is not None:
        winner_name = _PLATFORM_DISPLAY.get(comp.cheaper_platform, comp.cheaper_platform.value)
        console.print(
            f"[bold green]Cheaper on {winner_name}: save {_fmt_inr(comp.savings_inr)}[/bold green]"
        )
    elif sw_avail and zm_avail and (comp.swiggy.missing_items or comp.zomato.missing_items):
        console.print(
            "[bold yellow]No winner declared:[/bold yellow] one or more requested items are out of "
            "stock on at least one platform."
        )
    elif sw_avail and zm_avail and comp.savings_inr == Decimal("0.00"):
        console.print(
            "[bold cyan]Exact tie:[/bold cyan] identical final payable total on both platforms."
        )

    for warning in comp.variant_mismatch_warnings:
        console.print(f"[bold yellow]Variant Warning:[/bold yellow] {warning}")

    _render_cart_links(comp, console)


def _render_cart_links(comp: RestaurantComparison, console: Console) -> None:
    """Render clickable and copyable per-platform cart links below a comparison table.

    Args:
        comp: Paired restaurant comparison across Swiggy Food and Zomato.
        console: Rich ``Console`` instance.
    """
    if (
        comp.swiggy.status is not PlatformQuoteStatus.AVAILABLE
        and comp.zomato.status is not PlatformQuoteStatus.AVAILABLE
    ):
        return

    console.print("\n[bold]Cart Links (Manual Checkout)[/bold]")
    for quote in (comp.swiggy, comp.zomato):
        display = _PLATFORM_DISPLAY.get(quote.platform, quote.platform.value.title())
        line = Text()
        line.append(f"• {display}: ", style="bold")
        if quote.status is not PlatformQuoteStatus.AVAILABLE:
            line.append("Unavailable", style="dim")
        elif quote.cart_url:
            line.append(
                f"Open {display} Cart",
                style=f"bold cyan underline link {quote.cart_url}",
            )
            line.append(" — ", style="dim")
            line.append(quote.cart_url, style="cyan")
            if quote.missing_items:
                line.append(" (partial cart — some items unavailable)", style="yellow")
        else:
            line.append(
                f"No direct link returned — open the {display} app manually to check out.",
                style="dim",
            )
            if quote.missing_items:
                line.append(" (partial cart — some items unavailable)", style="yellow")
        console.print(line)


def render_comparison_result(
    result: ComparisonResult,
    console: Console | None = None,
) -> None:
    """Render a full ``ComparisonResult`` including tables, notices, refusals, and disclaimer.

    Args:
        result: Synthesized ``ComparisonResult`` from the LangGraph workflow.
        console: Optional Rich ``Console`` instance (defaults to stdout).
    """
    out = console or Console()

    if result.read_only_refusal:
        out.print(
            Panel(
                result.read_only_refusal,
                title="[bold red]Read-Only Mode (Phase 1)[/bold red]",
                border_style="red",
            )
        )
        out.print(f"[dim]{result.disclaimer}[/dim]")
        return

    if result.resolved_addresses:
        parts: list[str] = []
        warnings: list[str] = []
        for plat, addr in result.resolved_addresses.items():
            plat_name = _PLATFORM_DISPLAY.get(plat, plat.value.title())
            default_tag = " [dim](default)[/dim]" if addr.used_default else ""
            parts.append(
                f"{plat_name}: [bold]{addr.display_name}[/bold] "
                f"[cyan]({addr.badge})[/cyan]{default_tag}"
            )
            if addr.warning:
                warnings.append(f"{plat_name}: {addr.warning}")
        out.print(f"[dim]Delivery Address:[/dim] {' | '.join(parts)}")
        for warning in warnings:
            out.print(f"[bold yellow]Address Warning:[/bold yellow] {warning}")

    if result.clarification_needed and result.clarification_question:
        out.print(
            Panel(
                result.clarification_question,
                title="[bold yellow]Clarification Needed[/bold yellow]",
                border_style="yellow",
            )
        )

    for comp in result.comparisons:
        _render_single_comparison(comp, out)

    if not result.comparisons and not result.clarification_needed:
        out.print("[yellow]No matching options found within your criteria.[/yellow]")

    if result.partial_availability_notices:
        notices_body = "\n".join(f"• {notice}" for notice in result.partial_availability_notices)
        out.print(
            Panel(
                notices_body,
                title="[bold yellow]Partial Availability Notice[/bold yellow]",
                border_style="yellow",
            )
        )

    out.print(f"\n[dim]{result.disclaimer}[/dim]")
