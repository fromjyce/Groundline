"""Static HTML viewer for a run: each candidate's image, false-colour ID buffer, question and answer."""

from __future__ import annotations

from html import escape
from pathlib import Path

from groundline.io.store import load_candidates
from groundline.render.idbuffer import decode, false_colour

CSS = """body{font:14px system-ui,sans-serif;margin:16px;background:#fafafa;color:#111}
.item{background:#fff;border:1px solid #ddd;margin:0 0 24px;padding:12px}
.row{display:flex;gap:8px;flex-wrap:wrap}.row img{max-width:49%;height:auto;border:1px solid #eee}
code{background:#f0f0f0;padding:1px 4px}@media(max-width:700px){.row img{max-width:100%}}"""


def write_viewer(run: Path) -> Path:
    parts = []
    for c in load_candidates(run):
        d = run / "candidates" / c.item_id
        (d / "idbuf_vis.png").write_bytes(false_colour(decode((d / "idbuf.png").read_bytes())))
        q = c.question
        parts.append(
            f'<div class="item"><h3>{escape(c.item_id)} · bin {c.bin} · {c.render_px[0]}×{c.render_px[1]}</h3>'
            f"<p>{escape(q.text)}</p><p>answer: <code>{escape(str(q.answer))}</code> · program: "
            f"<code>{escape(q.program)}</code> · uncertified</p>"
            f'<div class="row"><img src="candidates/{c.item_id}/image.png" alt="sheet">'
            f'<img src="candidates/{c.item_id}/idbuf_vis.png" alt="ID buffer"></div></div>'
        )
    out = run / "index.html"
    out.write_text(f"<!doctype html><meta charset=utf-8><title>Groundline run</title><style>{CSS}</style>"
                   f"<h1>{escape(run.name)}: {len(parts)} candidates</h1>{''.join(parts)}")  # fmt: skip
    return out
