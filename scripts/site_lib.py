"""Static-site helpers for the demo pages. Standard library only.

Used by scripts/build_site.py. Every number on a page comes from the repo's
committed output (docs/*.json) or from the in-browser mock providers running the
same synthetic suite.
"""
from __future__ import annotations

import html
import shutil
from pathlib import Path

PORTFOLIO = "https://www.draketalley.ai"
AUTHOR = "Drake Talley"
esc = html.escape

CSS = """
:root{
  --bg:#07090f;--bg-elev:#0c1018;--card:#0e1420;--border:#1c2436;--border-strong:#2a3550;
  --fg:#e8eef9;--muted:#8b96ad;--faint:#5c6780;
  --accent:#6d9bff;--accent-d:#3d6fe0;--accent-soft:rgba(109,155,255,.12);
  --bad:#e0707a;--bad-soft:rgba(224,112,122,.12);
  --ok:#6cc59a;--ok-soft:rgba(108,197,154,.12);
  --warn:#d9a24b;
  --mono:ui-monospace,SFMono-Regular,"JetBrains Mono",Menlo,Consolas,monospace;
  --sans:"IBM Plex Sans",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
  --radius:10px;
}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%;scroll-behavior:smooth;overflow-x:clip}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 var(--sans);-webkit-font-smoothing:antialiased;overflow-x:clip;max-width:100%}
a{color:var(--accent);text-decoration-thickness:1px;text-underline-offset:2px}a:hover{color:#fff}
code,pre,.mono{font-family:var(--mono)}
.wrap{max-width:1080px;margin:0 auto;padding:0 20px;width:100%;min-width:0}
.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);border:0}

/* nav */
nav{border-bottom:1px solid var(--border);background:rgba(7,9,15,.85);backdrop-filter:blur(10px);position:sticky;top:0;z-index:40}
nav .wrap{display:flex;gap:16px;align-items:center;justify-content:space-between;min-height:56px;font-size:13px}
nav .l{display:flex;gap:16px;flex-wrap:wrap;align-items:center}
nav a{color:var(--muted);text-decoration:none}nav a:hover{color:var(--fg)}
nav .brand{color:var(--fg);font-weight:600;letter-spacing:-.01em}

/* hero / story */
header.hero{padding:28px 0 8px}
.kicker{font:12px/1.4 var(--mono);color:var(--accent);letter-spacing:.04em;text-transform:uppercase}
h1{font-size:clamp(24px,4.2vw,36px);line-height:1.15;margin:8px 0 10px;letter-spacing:-.025em;font-weight:600;max-width:28ch}
.lede{font-size:16px;color:#c2cad9;max-width:640px;margin:0 0 14px;line-height:1.45}
.btns{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:11px 18px;border:1px solid var(--border);border-radius:9px;text-decoration:none;color:var(--fg);font-size:14px;font-weight:500;background:var(--card);cursor:pointer;font-family:inherit;line-height:1.2}
.btn.p{background:var(--accent-d);border-color:var(--accent-d);color:#fff;box-shadow:0 0 0 1px rgba(109,155,255,.25)}.btn:hover{border-color:var(--accent);color:#fff}
.btn.p:hover{background:#4d7eef;border-color:#4d7eef}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.pill{display:inline-block;font:11px var(--mono);padding:3px 9px;border:1px solid #3a2e18;border-radius:999px;color:var(--warn);background:rgba(217,162,75,.08);white-space:nowrap}

.brief{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:0 0 16px}
.brief-card{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:12px 14px}
.brief-card .t{font:11px var(--mono);color:var(--accent);text-transform:uppercase;letter-spacing:.05em;margin:0 0 6px}
.brief-card p{margin:0;font-size:13.5px;line-height:1.4;color:#c9d2e4}
.client-story{margin:0 0 16px;border:1px solid var(--border);border-radius:12px;background:var(--card);padding:14px 16px}
.client-story .cs-head{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin:0 0 12px}
.client-story h2{font-size:15px;margin:0;font-weight:600}
.client-story .cs-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.client-story .cs-cell{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:12px 14px;min-width:0}
.client-story .cs-cell .t{font:11px var(--mono);color:var(--accent);text-transform:uppercase;letter-spacing:.05em;margin:0 0 6px}
.client-story .cs-cell p{margin:0;font-size:13.5px;line-height:1.4;color:#c9d2e4}
.client-story .roles{margin:12px 0 0;font-size:13px;color:var(--muted);line-height:1.45}
.client-story .roles strong{color:var(--fg);font-weight:600}

.story{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:16px;margin:0 0 8px;min-width:0;max-width:100%;overflow-x:clip}
.story-top{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin-bottom:12px}
.story-top h2{font-size:15px;margin:0;font-weight:600}
.story-steps{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}
.story-steps .step{padding:8px 12px;border:1px solid var(--border);border-radius:999px;background:var(--bg);color:var(--muted);font:12px var(--mono)}
.story-steps .step.active{border-color:var(--accent);color:var(--accent);background:var(--accent-soft)}
.story-steps .step.done{border-color:#2a4a3a;color:var(--ok)}
.story-controls{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px;align-items:center}
#story-status{color:var(--muted);font-size:13px;margin:0 0 12px}

.story-gate{border:1px solid var(--border);border-radius:10px;padding:14px 16px;margin:0 0 12px;background:var(--bg);transition:background .25s,border-color .25s}
.story-gate.ok{border-color:#2a4a3a;background:var(--ok-soft)}
.story-gate.bad{border-color:#5a2a32;background:var(--bad-soft)}
.story-gate .gate-kicker{font:11px var(--mono);color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.story-gate.ok .gate-kicker{color:var(--ok)}
.story-gate.bad .gate-kicker{color:var(--bad)}
.story-gate .gate-title{font-size:22px;font-weight:700;letter-spacing:-.02em;margin:4px 0}
.story-gate.bad .gate-title{color:var(--bad)}
.story-gate.ok .gate-title{color:var(--ok)}
.story-gate .gate-detail{font-size:13.5px;color:#c9d2e4;line-height:1.4}

#story-metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:0 0 12px}
.metric{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:10px 12px}
.metric .v{font-size:20px;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.metric .k{font:11px var(--mono);color:var(--muted);margin-top:4px;text-transform:uppercase;letter-spacing:.04em}
.metric .gloss{font-size:12px;color:#9aa6bd;line-height:1.35;margin-top:6px}

#story-stage{background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:12px 14px;margin:0 0 12px}
#story-stage h3{margin:0 0 6px;font-size:14px}
#story-stage .sub{margin:0 0 10px;font-size:13px}
.case-chips{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(118px,100%),1fr));gap:6px;min-width:0}
.case-chip{border:1px solid var(--border);border-radius:8px;padding:8px;display:flex;flex-direction:column;gap:4px;background:#0a0e16;font-size:11px;min-width:0;max-width:100%}
.case-chip span{font-family:var(--mono);color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.case-chip strong{font-family:var(--mono);font-size:12px}
.case-chip.pass{box-shadow:inset 3px 0 0 var(--ok);background:var(--ok-soft)}
.case-chip.fail{box-shadow:inset 3px 0 0 var(--bad);background:var(--bad-soft)}
.case-chip.pending{opacity:.55}

.prod-line{border:1px solid var(--border);border-radius:10px;padding:12px 14px;background:var(--accent-soft);margin:0 0 4px}
.prod-line strong{display:block;font:11px var(--mono);color:var(--accent);text-transform:uppercase;letter-spacing:.05em;margin-bottom:4px}
.prod-line p{margin:0;font-size:13.5px;line-height:1.4;color:#d5dceb}

#story-fails{margin-top:14px}
#story-fails h3{margin:0 0 6px;font-size:15px}
.fail-list{display:grid;gap:12px}
.more-fails{margin-top:12px;border:1px solid var(--border);border-radius:10px;background:var(--bg);padding:0}
.more-fails>summary{cursor:pointer;padding:12px 14px;font:13px var(--mono);color:var(--muted);list-style:none}
.more-fails>summary::-webkit-details-marker{display:none}
.more-fails[open]>summary{border-bottom:1px solid var(--border)}
.more-fails .fail-list{padding:12px 14px}
.fail-card{border:1px solid var(--border);border-radius:10px;padding:12px 14px;background:var(--bg)}
.fail-card header{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:8px}
.fail-card .caught{font:11px var(--mono);color:var(--muted)}
.fail-q p{margin:0 0 10px;font-size:13.5px;color:#c9d2e4}
.fail-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.fail-card .lbl{font:11px var(--mono);color:var(--muted);text-transform:uppercase;letter-spacing:.04em;margin-bottom:4px}
.fail-card .tools{font-size:12px;color:var(--accent);margin-bottom:6px;word-break:break-word}
.fail-reason{margin-top:10px;padding-top:10px;border-top:1px solid var(--border)}
.fail-reason p{margin:0;font-size:13.5px;color:#d7deec;line-height:1.4}
pre.reply{background:#070a10;border:1px solid var(--border);border-radius:8px;padding:10px 12px;overflow-x:auto;font-size:12.5px;line-height:1.45;margin:0;white-space:pre-wrap;word-break:break-word}
pre.reply.wrong{border-color:#5a2a32;background:rgba(224,112,122,.06)}
.bars{margin:0}.br{display:grid;grid-template-columns:minmax(90px,140px) 1fr 56px;gap:10px;align-items:center;margin:8px 0}
.bl{font:12.5px var(--mono);color:#c9d2e4;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bt{background:#121a2c;border-radius:4px;height:14px;overflow:hidden}.bf{height:100%;border-radius:4px;transition:width .35s ease}
.bv{font:12.5px var(--mono);text-align:right;font-variant-numeric:tabular-nums}

/* sections */
section{padding:36px 0;border-top:1px solid var(--border)}
h2{font-size:22px;margin:0 0 8px;letter-spacing:-.015em;font-weight:650}
h3{font-size:16px;margin:22px 0 8px;font-weight:600}
p{margin:10px 0}.sub{color:var(--muted);margin:0 0 16px;max-width:760px}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));margin:16px 0}
.stat{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px}
.stat .v{font-size:26px;font-weight:650;letter-spacing:-.02em;line-height:1.1;font-variant-numeric:tabular-nums}
.stat .k{color:var(--muted);font-size:13px;margin-top:6px}
.stat .gloss{font-size:12px;color:#9aa6bd;line-height:1.35;margin-top:6px}
.stat .s{font:11px var(--mono);color:var(--warn);margin-top:8px}
.card{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:16px;margin:14px 0}
.card h3{margin-top:0}
.tbl-wrap{position:relative;margin:14px 0;max-width:100%;min-width:0}
.tbl-hint{display:none;font:12px var(--mono);color:var(--muted);margin:0 0 8px}
.tbl{overflow-x:auto;border:1px solid var(--border);border-radius:10px;-webkit-overflow-scrolling:touch;scrollbar-width:thin;max-width:100%}
.tbl-fade{display:none;position:absolute;top:28px;right:0;bottom:0;width:36px;border-radius:0 10px 10px 0;pointer-events:none;background:linear-gradient(90deg,rgba(7,9,15,0),rgba(7,9,15,.55) 40%,rgba(7,9,15,.95))}
table{border-collapse:collapse;width:100%;font-size:13.5px;min-width:480px}
th,td{padding:9px 11px;text-align:left;border-bottom:1px solid var(--border);vertical-align:top}
th{background:var(--card);color:var(--muted);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.04em}
tr:last-child td{border-bottom:0}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
tr.fail td:first-child{box-shadow:inset 3px 0 0 var(--bad)}
tr.pass td:first-child{box-shadow:inset 3px 0 0 var(--ok)}
.badge{display:inline-block;font:11.5px var(--mono);padding:2px 8px;border-radius:6px;border:1px solid var(--border)}
.badge.ok{color:var(--ok);border-color:#2a4a3a;background:#0c1a14}
.badge.bad{color:var(--bad);border-color:#4a2a30;background:#1a0c10}
.gate{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;margin:12px 0;padding:12px 14px;background:var(--bg);border:1px solid var(--border);border-radius:8px;font-size:14px}
pre{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px 16px;overflow-x:auto;font-size:13px;line-height:1.55;margin:14px 0;max-width:100%}
code{font-size:.92em;background:#121a2c;padding:1px 5px;border-radius:4px;word-break:break-word}pre code{background:none;padding:0;word-break:normal}
figure{margin:16px 0}figcaption{color:var(--muted);font-size:13px;margin-top:8px}
svg{display:block;max-width:100%;height:auto}
.fig{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px;overflow:hidden}
.desk{display:block}.mob{display:none}
.two{display:grid;gap:16px;grid-template-columns:1fr 1fr}
ul.tight{padding-left:18px;margin:8px 0}ul.tight li{margin:5px 0}
.build-list{list-style:none;padding:0;margin:12px 0;display:grid;gap:10px}
.build-list li{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px 16px}
.build-list strong{display:block;margin-bottom:4px;font-size:14.5px}
.build-list span{color:var(--muted);font-size:13.5px;line-height:1.45}
footer{border-top:1px solid var(--border);padding:28px 0 44px;color:var(--muted);font-size:13.5px}

@media(max-width:900px){
  .brief{grid-template-columns:1fr}
  .client-story .cs-grid{grid-template-columns:1fr 1fr}
  #story-metrics{grid-template-columns:repeat(2,1fr)}
  .fail-grid{grid-template-columns:1fr}
}
@media(max-width:560px){
  .client-story .cs-grid{grid-template-columns:1fr}
}
@media(max-width:700px){
  .grid{grid-template-columns:repeat(2,1fr);gap:10px}
  .stat{padding:12px}.stat .v{font-size:20px}
  .br{grid-template-columns:1fr 52px;gap:4px 8px}.bl{grid-column:1/-1}
  .desk{display:none}.mob{display:block}
  .two{grid-template-columns:1fr}
  header.hero{padding:20px 0 6px}
  nav .brand{display:none}
  nav .l{gap:12px;font-size:12px}
  h1{max-width:none}
  h2{font-size:20px}
  .tbl-hint{display:block}.tbl-fade{display:block}
  .story-steps .step{flex:1 1 auto}
  .case-chips{grid-template-columns:repeat(2,1fr)}
  #story-metrics{grid-template-columns:1fr}
}
@media(max-width:400px){
  .wrap{padding:0 14px}
  .story-controls .btn{flex:1 1 auto}
}
@media(prefers-reduced-motion:reduce){
  *{transition:none!important;animation:none!important}
  html{scroll-behavior:auto}
}
"""


def pill(text="Synthetic data"):
    return f'<span class="pill">{esc(text)}</span>'


def stat(value, label, synthetic=True, gloss=""):
    s = '<div class="s">Synthetic data</div>' if synthetic else ""
    g = f'<div class="gloss">{esc(gloss)}</div>' if gloss else ""
    return f'<div class="stat"><div class="v">{esc(str(value))}</div><div class="k">{label}</div>{g}{s}</div>'


def stats(items, synthetic=True):
    """items: (value, label) or (value, label, gloss)."""
    parts = []
    for it in items:
        if len(it) >= 3:
            parts.append(stat(it[0], it[1], synthetic, it[2]))
        else:
            parts.append(stat(it[0], it[1], synthetic))
    return '<div class="grid">' + "".join(parts) + "</div>"


def table(headers, rows, numeric=(), row_classes=None):
    th = "".join(f'<th class="{"n" if i in numeric else ""}">{h}</th>' for i, h in enumerate(headers))
    body = ""
    for i, r in enumerate(rows):
        cls = ""
        if row_classes and i < len(row_classes) and row_classes[i]:
            cls = f' class="{esc(row_classes[i])}"'
        body += f"<tr{cls}>" + "".join(
            f'<td class="{"n" if j in numeric else ""}">{c}</td>' for j, c in enumerate(r)
        ) + "</tr>"
    return (
        '<div class="tbl-wrap">'
        '<div class="tbl-hint" aria-hidden="true">Swipe sideways to see all columns</div>'
        f'<div class="tbl"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'
        '<div class="tbl-fade" aria-hidden="true"></div>'
        "</div>"
    )


def code(text):
    return f"<pre><code>{esc(text)}</code></pre>"


def hbar(items, vmax=None, title="", unit="", fmt="{:g}", label_w=None, width=None):
    vmax = vmax or max(v for _, v, *_ in items) or 1
    rows = []
    for it in items:
        label, v = it[0], it[1]
        color = it[2] if len(it) > 2 and it[2] else "#6d9bff"
        pct = max(0.5, 100.0 * v / vmax)
        rows.append(
            f'<div class="br"><div class="bl">{esc(label)}</div>'
            f'<div class="bt"><div class="bf" style="width:{pct:.2f}%;background:{color}"></div></div>'
            f'<div class="bv">{esc(fmt.format(v))}{esc(unit)}</div></div>'
        )
    return f'<div class="bars" role="img" aria-label="{esc(title)}">' + "".join(rows) + "</div>"


def chart_card(title, svg, caption="", synthetic=False):
    tag = pill() if synthetic else ""
    cap = f'<p class="sub" style="margin:10px 0 0">{caption}</p>' if caption else ""
    return f'<div class="card"><h3>{title}{tag}</h3>{svg}{cap}</div>'


def flow(nodes, edges, cols=3, node_w=210, node_h=70, gx=56, gy=46, mobile_order=None):
    def pos(c, r):
        return 12 + c * (node_w + gx), 12 + r * (node_h + gy)

    rows = max(n[3] for n in nodes.values()) + 1
    W = 24 + cols * node_w + (cols - 1) * gx
    H = 24 + rows * node_h + (rows - 1) * gy
    defs = '<defs><marker id="ah%s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#6d9bff"/></marker></defs>'

    def node_svg(x, y, label, sub, w=node_w, h=node_h):
        t = (
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="#0e1420" stroke="#2a3550"/>'
            f'<text x="{x + w / 2}" y="{y + (28 if sub else h / 2 + 5)}" text-anchor="middle" fill="#e8eef9" font-size="14" font-weight="600" font-family="IBM Plex Sans,Segoe UI,sans-serif">{esc(label)}</text>'
        )
        if sub:
            t += f'<text x="{x + w / 2}" y="{y + 50}" text-anchor="middle" fill="#8b96ad" font-size="12" font-family="IBM Plex Sans,Segoe UI,sans-serif">{esc(sub)}</text>'
        return t

    def build(uid):
        parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Architecture diagram" xmlns="http://www.w3.org/2000/svg">', defs % uid]
        for a, b, lab in edges:
            na, nb = nodes[a], nodes[b]
            ax, ay = pos(na[2], na[3])
            bx, by = pos(nb[2], nb[3])
            if na[3] == nb[3]:
                if nb[2] > na[2]:
                    x1, x2 = ax + node_w, bx
                else:
                    x1, x2 = ax, bx + node_w
                y1 = y2 = ay + node_h / 2
                d = f"M{x1} {y1}L{x2 + (-3 if x2 > x1 else 3)} {y2}"
                lx, ly = (x1 + x2) / 2, y1 - 8
            elif na[2] == nb[2]:
                x1 = x2 = ax + node_w / 2
                if nb[3] > na[3]:
                    y1, y2 = ay + node_h, by
                else:
                    y1, y2 = ay, by + node_h
                d = f"M{x1} {y1}L{x2} {y2 + (-3 if y2 > y1 else 3)}"
                lx, ly = x1 + 8, (y1 + y2) / 2 + 4
            else:
                x1, y1 = ax + node_w / 2, ay + node_h
                x2, y2 = bx + node_w / 2, by
                if nb[3] < na[3]:
                    y1, y2 = ay, by + node_h
                ym = (y1 + y2) / 2
                d = f"M{x1} {y1}L{x1} {ym}L{x2} {ym}L{x2} {y2 + (-3 if y2 > y1 else 3)}"
                lx, ly = (x1 + x2) / 2, ym - 6
            parts.append(f'<path d="{d}" fill="none" stroke="#6d9bff" stroke-width="1.6" marker-end="url(#ah{uid})"/>')
            if lab:
                parts.append(f'<text x="{lx}" y="{ly}" text-anchor="middle" fill="#8b96ad" font-size="12" font-family="IBM Plex Sans,Segoe UI,sans-serif">{esc(lab)}</text>')
        for nid, (label, sub, c, r) in nodes.items():
            x, y = pos(c, r)
            parts.append(node_svg(x, y, label, sub))
        parts.append("</svg>")
        return "".join(parts)

    order = mobile_order or sorted(nodes, key=lambda k: (nodes[k][3], nodes[k][2]))
    mw, mh, mg = 330, 62, 30
    MH = 24 + len(order) * mh + (len(order) - 1) * mg
    mp = [f'<svg viewBox="0 0 {mw + 24} {MH}" role="img" aria-label="Architecture diagram (stacked)" xmlns="http://www.w3.org/2000/svg">', defs % "m"]
    for i, nid in enumerate(order):
        y = 12 + i * (mh + mg)
        label, sub = nodes[nid][0], nodes[nid][1]
        if i:
            mp.append(f'<path d="M{12 + mw / 2} {y - mg}L{12 + mw / 2} {y - 3}" stroke="#6d9bff" stroke-width="1.6" marker-end="url(#ahm)"/>')
        mp.append(node_svg(12, y, label, sub, mw, mh).replace('y="%s"' % (y + 28), 'y="%s"' % (y + 25)).replace('y="%s"' % (y + 50), 'y="%s"' % (y + 45)))
    mp.append("</svg>")
    return f'<div class="fig"><div class="desk">{build("d")}</div><div class="mob">{"".join(mp)}</div></div>'


OG_BASE = "https://agent-eval-harness-lemon.vercel.app"


def page(*, repo, title, tagline, lede, sections, desc, kicker=None, extra_links=(), head="", body_end="", hero_extra="", hero_ctas=""):
    gh = f"https://github.com/cdtalley/{repo}"
    links = "".join(f'<a class="btn" href="{esc(u)}">{esc(t)}</a>' for t, u in extra_links)
    ctas = hero_ctas or (
        f'<button type="button" class="btn p" id="run-demo-hero">Run the demo</button>'
        f'<a class="btn" href="{gh}">GitHub</a>'
        f'<a class="btn" href="{PORTFOLIO}">draketalley.ai</a>{links}'
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} | {AUTHOR}</title>
<meta name="description" content="{esc(desc)}">
<meta name="theme-color" content="#07090f">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website"><meta property="og:url" content="{OG_BASE}/">
<meta property="og:image" content="{OG_BASE}/og.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{esc(title)}"><meta name="twitter:description" content="{esc(desc)}"><meta name="twitter:image" content="{OG_BASE}/og.png">
<link rel="canonical" href="{OG_BASE}/">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>{CSS}</style>{head}</head>
<body>
<nav><div class="wrap"><a class="brand" href="{PORTFOLIO}">{AUTHOR}</a>
<div class="l"><a href="#demo">Demo</a><a href="#plain">Plain language</a><a href="#build">For your team</a><a href="{gh}">GitHub</a><a href="{PORTFOLIO}">draketalley.ai</a></div></div></nav>
<header class="hero"><div class="wrap">
<div class="kicker">{esc(kicker or repo)}</div>
<h1>{esc(tagline)}</h1>
<p class="lede">{lede}</p>
<div class="btns">{ctas}</div>
{hero_extra}
</div></header>
<main><div class="wrap">
{sections}
</div></main>
<footer><div class="wrap">Built by {AUTHOR}. Every result on this page comes from running the code in
<a href="{gh}">{repo}</a> on <strong>synthetic data</strong>; no client data is involved.
&middot; <a href="{PORTFOLIO}">draketalley.ai</a></div></footer>
{body_end}
</body></html>"""


def section(id_, heading, body, sub="", synthetic=False):
    p = pill() if synthetic else ""
    s = f'<p class="sub">{sub}</p>' if sub else ""
    return f'<section id="{id_}"><h2>{heading}{p}</h2>{s}{body}</section>'


def _favicon_ico_bytes() -> bytes:
    """Minimal 16x16 ICO (solid accent square) so /favicon.ico stops 404ing."""
    import struct
    import zlib

    w = h = 16
    row = bytes([0x6D, 0x9B, 0xFF, 0xFF]) * w
    png_rows = b"".join(b"\x00" + row for _ in range(h))

    def png_chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", zlib.compress(png_rows, 9))
        + png_chunk(b"IEND", b"")
    )
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(png), 22)
    return header + entry + png


def write_site(out: Path, html_text: str, copy=(), extra_files=None):
    out.mkdir(parents=True, exist_ok=True)
    og = Path(__file__).resolve().parent.parent / "docs" / "og.png"
    if og.exists():
        shutil.copy(og, out / "og.png")
    (out / "index.html").write_text(html_text, encoding="utf-8")
    (out / "favicon.ico").write_bytes(_favicon_ico_bytes())
    (out / "favicon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
        '<rect width="32" height="32" rx="6" fill="#0e1420"/>'
        '<rect x="6" y="6" width="20" height="20" rx="4" fill="#6d9bff"/>'
        "</svg>\n",
        encoding="utf-8",
    )
    (out / "img").mkdir(exist_ok=True)
    for src in copy:
        shutil.copy(src, out / "img" / Path(src).name)
    if extra_files:
        for name, content in extra_files.items():
            path = out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content, encoding="utf-8")
