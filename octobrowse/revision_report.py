"""Deterministic, script-free report for a selected paragraph and optional order witness."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path

from .number_report import MAX_REPORT_BYTES, validate_path
from .revision_map import KINDS, Reversal, RevisionMap, Track


@dataclass(frozen=True, slots=True)
class Report:
    data: RevisionMap
    row: int
    turn: Reversal | None = None
    identify: bool = False
    example: bool = False

    def __post_init__(self):
        if type(self.identify) is not bool or type(self.example) is not bool:
            raise ValueError("Choose a disclosure level.")
        if type(self.row) is not int or not 0 <= self.row < len(self.data.tracks):
            raise ValueError("Choose an existing paragraph.")
        track = self.data.tracks[self.row]
        if self.turn is not None and self.turn != track.endpoints and self.turn not in track.turns:
            raise ValueError("Choose a recorded order reversal.")

    def tracks(self) -> tuple[Track, ...]:
        a = self.data.tracks[self.row]
        return (a, self.data.tracks[self.turn.witness]) if self.turn else (a,)

    def heading(self) -> tuple[str, ...]:
        head = [
            "Fictional Ridge Line example" if self.example else "Saved Pages",
            f"{len(self.data.versions)} editions in save order. Version numbers are local to this interval.",
            "Counts refer to exact paragraphs in saved text. A zero says nothing about an unsaved edition.",
        ]
        if self.turn:
            head.append(f"A and B switched order between v{self.turn.before + 1} and v{self.turn.after + 1}. "
                        "Both occur once in each of those two saves. Other reversals may exist.")
        for label, track in zip("AB", self.tracks(), strict=False):
            head.append(f"{label} · {KINDS[track.kind]} · present in {track.present.bit_count()} saves")
            if self.identify:
                head.append(track.text)
        if self.identify:
            head.append("Offsets count Unicode characters from zero. The end is excluded. "
                        "SHA-256 covers the full UTF-8 saved text.")
        else:
            head.append("Count and position data only. Sources and paragraph text omitted.")
        return tuple(head)

    def details(self, i: int) -> tuple[str, ...]:
        lines = []
        if self.identify:
            edition = self.data.versions[i].edition
            lines.extend((f"Copy #{edition.copy_id} · {edition.stamp}", edition.title,
                          edition.url, "SHA-256 " + edition.text_sha256))
        for label, track in zip("AB", self.tracks(), strict=False):
            places = track.in_version(i)
            if self.identify:
                # Split exceptionally long runs into short, legible lines.
                for start in range(0, len(places), 5):
                    offsets = (f"¶{p.paragraph} [{p.start}, {p.end})" for p in places[start:start + 5])
                    lines.append(label + "  " + "   ".join(offsets))
            elif len(places) == 1:
                lines.append(f"{label} at paragraph {places[0].paragraph}")
        return tuple(lines)

    def columns(self, i: int) -> tuple[str, ...]:
        return (f"v{i + 1}", *(str(len(track.in_version(i))) for track in self.tracks()))

    def text(self) -> str:
        lines = ["Revision Map", *self.heading()]
        for i in range(len(self.data.versions)):
            cells = self.columns(i)
            counts = "   ·   ".join(f"{letter} × {value}" for letter, value in zip("AB", cells[1:], strict=False))
            lines.extend(("", f"{cells[0]}   ·   {counts}", *self.details(i)))
        return "\n".join(lines)

    def html(self) -> str:
        def block(text: str) -> str:
            return "<p>" + escape(text) + "</p>"

        parts = [_HEADER, *map(block, self.heading()), '<table><thead><tr><th scope="col">Save</th>']
        parts.extend(f'<th scope="col">{c} count</th>' for c in ("AB" if self.turn else "A"))
        parts.append('<th scope="col">Saved evidence</th></tr></thead><tbody>')
        for i in range(len(self.data.versions)):
            cells = self.columns(i)
            mark = ' class="turn"' if self.turn and i in (self.turn.before, self.turn.after) else ""
            parts.append(f'<tr{mark}><th scope="row">{cells[0]}</th>')
            for cell in cells[1:]:
                style = "miss" if cell == "0" else "once" if cell == "1" else "many"
                parts.append(f'<td class="{style}">{cell}</td>')
            parts.extend(("<td>", *map(block, self.details(i)), "</td></tr>"))
        parts.append("</tbody></table></main></body></html>\n")
        html = "".join(parts)
        if len(html.encode("utf-8")) > MAX_REPORT_BYTES:
            raise ValueError("This report exceeds 8 MiB. Use fewer versions or omit identifying details.")
        return html

    def matches(self, path: Path) -> bool:
        validate_path(path, existing=True)
        payload = self.html().encode("utf-8")
        if path.stat().st_size != len(payload):
            return False
        with path.open("rb") as stream:
            return stream.read(len(payload) + 1) == payload


_HEADER = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';
base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Revision Map · OctoBrowse</title><style>
body{margin:0;background:#f4f3ee;color:#192d3b;font:1rem/1.5 system-ui,sans-serif}
main{margin:auto;max-width:68rem;padding:clamp(.8rem,4vw,4rem)}
small{font-weight:750;letter-spacing:.12em;color:#11634d}
h1{font-size:clamp(1.9rem,6vw,4rem);letter-spacing:-.045em;margin:0 0 .7rem}
p{margin:.28rem 0;white-space:pre-wrap;overflow-wrap:anywhere;unicode-bidi:plaintext}
table{margin:1.6rem 0;width:100%;border-collapse:collapse;background:white;font-variant-numeric:tabular-nums}
th,td{padding:clamp(.23rem,1.1vw,1rem);border-bottom:1px solid #c2ccc8}
thead{background:#173744;color:white}th,td{text-align:left}td:last-child{font-size:.92rem}
td:not(:last-child){font-weight:700;text-align:center}
.once{background:#dbefe7;color:#025d47}.miss{background:#f3f4f6;color:#465363}
.many{background:#ece7ff;color:#493795}.turn th{box-shadow:inset 5px 0 #c35521}
@media print{body,thead{background:white;color:black}tr{break-inside:avoid}main{padding:0}}
</style></head><body><main><small>OCTOBROWSE / SAVED TEXT</small><h1>Revision Map</h1>"""
