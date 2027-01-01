"""Original Harbor Post fixtures, shared by desktop and offline examples."""

from __future__ import annotations

from html import escape

from .tables import Cell, Table

ROOT = "https://post.example.test"
TITLE = "Harbor Post"


def rates() -> tuple[Table, Table]:
    a = Table.flat([["Route", "On time", "Sent", "Journey"],
                    ["Town", "81", "90", "25 min"],
                    ["Island", "2", "10", "1.5 h"]], caption="Deliveries · April")
    b = Table.flat([["Route", "Sent", "Journey", "On time"],
                    ["Island", "90", "90 min", "27"],
                    ["Town", "10", "20 min", "10"]], caption="Deliveries · May")
    return a, b


def cargo() -> tuple[Table, Table]:
    # The two-level header and the North pier label are intentionally merged.
    head = ((Cell("Pier", 2), Cell("Shift", 2), Cell("Mail", 1, 2)),
            (Cell("Mass"), Cell("Bags")))
    a = Table("Pier log · April", 2, (*head,
              (Cell("North", 2), Cell("Dawn"), Cell("2 kg"), Cell("4")),
              (Cell("Dusk"), Cell("800 g"), Cell("3")),
              (Cell("West"), Cell("Dawn"), Cell("1 kg"), Cell("2")),
              (Cell("South"), Cell("Dusk"), Cell("400 g"), Cell("1"))))
    b = Table("Pier log · May", 2, (*head,
              (Cell("West"), Cell("Dawn"), Cell("1.4 kg"), Cell("3")),
              (Cell("North", 2), Cell("Dusk"), Cell("0.8 kg"), Cell("3")),
              (Cell("Dawn"), Cell("1700 g"), Cell("5")),
              (Cell("East"), Cell("Dawn"), Cell("500 g"), Cell("1"))))
    return a, b


def crossing() -> tuple[Table, Table]:
    return tuple(Table.flat([["Route", "On time", "Sent"], ["Town", a, b], ["Island", c, d]], caption=label)
                 for label, a, b, c, d in (("Storm · Morning", "18", "30", "6", "10"),
                                           ("Storm · Evening", "8", "10", "12", "30")))


EXAMPLES = (rates, cargo, crossing)


def render(table: Table) -> str:
    def row(cells, tag):
        parts = ["<tr>"]
        for c in cells:
            span = (f' rowspan="{c.down}"' if c.down != 1 else "") + (
                f' colspan="{c.across}"' if c.across != 1 else "")
            parts.append(f"<{tag}{span}>{escape(c.text)}</{tag}>")
        return "".join(parts) + "</tr>"

    return (f"<table><caption>{escape(table.caption)}</caption><thead>"
            + "".join(row(x, "th") for x in table.cells[:table.headers])
            + "</thead><tbody>" + "".join(row(x, "td") for x in table.cells[table.headers:]) + "</tbody></table>")


def page(side: int) -> str:
    title = "April" if not side else "May"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{TITLE} · {title}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<style>body{{margin:0;background:#fbf8ef;color:#18353d;font:17px/1.55 system-ui,sans-serif}}
main{{margin:auto;max-width:42em;padding:5%}}h1{{font:700 2.5em Georgia,serif;margin:8px 0}}
b{{color:#04695d;letter-spacing:.08em;font-size:.83em}}
table{{font-variant-numeric:tabular-nums;border-collapse:collapse;width:100%;background:white}}
td,th{{text-align:right;border:1px solid #ccd8d9;padding:.48em .7em}}
th{{background:#143c45;color:#fff}}td:first-child,th:first-child{{text-align:left}}
caption{{text-align:left;font:bold 1.3em Georgia,serif;margin:1.2em 0 .45em;color:#824219}}
@media(max-width:540px){{body{{font-size:15px}}td,th{{padding:.38em}}}}</style></head>
<body><main><b>HARBOR POST &nbsp; / &nbsp; FICTIONAL EXAMPLE</b><h1>{title} dispatch</h1>
<p>Did service improve? Compare each route with the other month, then look at the whole district.</p>
{render(rates()[side])}
<p>On time counts deliveries before the deadline. Sent includes all deliveries.</p>
{render(cargo()[side])}
<p>One pier has two shifts. Check both before adding up the mail.</p>
{render(crossing()[side])}
<p>The storm log is a separate exercise. Which route carries more mail can change which shift looks better.</p>
</main></body></html>"""
