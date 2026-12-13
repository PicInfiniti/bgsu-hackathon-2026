"""Turn a report written in simple Markdown into a styled HTML file and a PDF (printed by headless Edge or Chrome).

Usage: python md_to_pdf.py <report.md> [<browser.exe>]
Handles what the reports use: headings, paragraphs, bullet lists, tables, images, **bold**, *italic*, `code`.
"""
import html
import re
import subprocess
import sys
from pathlib import Path

src = Path(sys.argv[1]).resolve()
browser = sys.argv[2] if len(sys.argv) > 2 else r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
CSS = """@page { size: Letter; margin: 16mm 15mm; }
body { font: 10.5pt/1.45 'Segoe UI', Arial, sans-serif; color: #2f2520; max-width: 900px; margin: 0 auto; }
h1 { font-size: 21pt; color: #4f2c1d; margin: 0 0 6px; } h2 { font-size: 14pt; color: #4f2c1d; border-bottom: 2px solid #f2c9a4; padding-bottom: 3px; margin-top: 22px; break-after: avoid; }
h3 { font-size: 11.5pt; color: #4f2c1d; } p, li { margin: 4px 0; } ul { padding-left: 20px; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 9pt; break-inside: auto; } tr { break-inside: avoid; }
th, td { border: 1px solid #e6d3c0; padding: 4px 6px; text-align: left; vertical-align: top; } th { background: #fbf3ea; } td.n { text-align: right; }
img { max-width: 78%; display: block; margin: 8px auto 14px; break-inside: avoid; } code { background: #f6efe6; padding: 0 3px; border-radius: 3px; font-size: 9pt; }
strong { color: #2f2520; } em { color: #6f5646; }"""


def inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'(?<![*\w])\*([^*]+)\*(?![*\w])', r'<em>\1</em>', text)
    return text


out, lines, i = [], src.read_text(encoding='utf-8').splitlines(), 0
while i < len(lines):
    line = lines[i]
    if not line.strip():
        i += 1; continue
    if m := re.match(r'^(#{1,3}) (.*)', line):
        n = len(m.group(1)); out.append(f'<h{n}>{inline(m.group(2))}</h{n}>'); i += 1; continue
    if m := re.match(r'^!\[([^\]]*)\]\(([^)]+)\)', line):
        out.append(f'<img alt="{html.escape(m.group(1))}" src="{html.escape(m.group(2))}">'); i += 1; continue
    if line.startswith('|'):
        rows = []
        while i < len(lines) and lines[i].startswith('|'):
            rows.append([c.strip() for c in lines[i].strip().strip('|').split('|')]); i += 1
        head, body = rows[0], [r for r in rows[1:] if not all(re.fullmatch(r':?-+:?', c) for c in r)]
        align = ['n' if re.fullmatch(r'-+:', c) else '' for c in rows[1]] if len(rows) > 1 else []
        cell = lambda r: ''.join(f'<td class="{align[k] if k < len(align) else ""}">{inline(c)}</td>' for k, c in enumerate(r))
        out.append('<table><thead><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in head) + '</tr></thead><tbody>'
                   + ''.join(f'<tr>{cell(r)}</tr>' for r in body) + '</tbody></table>')
        continue
    if line.startswith('- '):
        items = []
        while i < len(lines) and lines[i].startswith('- '):
            items.append(inline(lines[i][2:])); i += 1
        out.append('<ul>' + ''.join(f'<li>{x}</li>' for x in items) + '</ul>'); continue
    para = []
    while i < len(lines) and lines[i].strip() and not re.match(r'^(#|\||- |!\[)', lines[i]):
        para.append(lines[i]); i += 1
    out.append(f'<p>{inline(" ".join(para))}</p>')
title = re.sub(r'<[^>]+>', '', out[0]) if out else src.stem
page = src.with_suffix('.html')
page.write_text(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style></head><body>{"".join(out)}</body></html>', encoding='utf-8')
pdf = src.with_suffix('.pdf')
import tempfile
with tempfile.TemporaryDirectory() as profile:  # own browser profile, so an open browser window doesn't take the job
    subprocess.run([browser, '--headless=new', '--disable-gpu', '--no-pdf-header-footer', f'--user-data-dir={profile}', f'--print-to-pdf={pdf}', page.as_uri()],
                   check=True, timeout=180, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print('written', page.name, pdf.name, pdf.stat().st_size, 'bytes')
