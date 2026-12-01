"""Build a completed-work list (the "laundry list") from a Harvest project's time entries.

One row per ticket, its hours and the dates worked, a total, and the plan balance under it.
The look comes from an existing doc for the same client, so the logo, palette, heading
bullet and studio mark match what they already receive.

Usage:
  python3 completed-work.py notes   <project_id> <from> [to]       # step 1: read the raw notes
  python3 completed-work.py build   <spec.json> <brand.html> <out.html>

  notes   prints each ticket's entries (date, person, hours, note) so the descriptions can be
          written from them; entry ids are shown for the hour overrides.
  build   spec.json carries everything the client sees; see SPEC below.
  brand   any client doc built with the client-report design system (a maintenance record
          is ideal): its :root palette, .title .logo SVG, h2::before bullet and footer.mark
          are lifted as-is.

Credentials as for the harvest CLI: ~/.config/harvest/credentials.env (HARVEST_ACCOUNT_ID,
HARVEST_TOKEN), or the path in HARVEST_CREDENTIALS. Read-only: nothing here writes to Harvest.

SPEC (JSON):
  project_id   Harvest project id
  from, to     the window, YYYY-MM-DD; to defaults to today
  title        <title> and file name, e.g. "Acme Completed Work - September to December 2026"
  logo_label   aria-label for the logo, the client's name
  site         the Project value in the header, e.g. "acme.com"
  desc         the line under the heading
  titles       {key: title}       replace a ticket's title (typos, unclear wording)
  descriptions {key: text}        the gloss under a title; leave a clear title without one
  exclude      [key, ...]         rows to leave off (e.g. work that belongs to another plan)
  hours        {entry_id: hours}  entries corrected in Harvest but not yet saved there
  balance      false to leave the balance off; otherwise it is computed from every entry on
               the project (overrides applied) against the project budget
  Keys: a ticket number ("28652"), "pm" for project management and meetings, or
  "misc-<entry id>" for development time logged without a ticket.
"""
import collections
import datetime
import html
import json
import os
import re
import sys
import urllib.request

API = 'https://api.harvestapp.com/v2/'
TICKET = re.compile(r'#(\d+):\s*([^\n]*)')


def creds():
    path = os.environ.get('HARVEST_CREDENTIALS', os.path.expanduser('~/.config/harvest/credentials.env'))
    env = {}
    for line in open(path):
        if '=' in line and not line.lstrip().startswith('#'):
            k, v = line.strip().split('=', 1)
            env[k.removeprefix('export ').strip()] = v.strip().strip('"\'')
    return env['HARVEST_ACCOUNT_ID'], env['HARVEST_TOKEN']


def get(path, query=''):
    account, token = creds()
    req = urllib.request.Request(API + path + ('?' + query if query else ''), headers={
        'Authorization': f'Bearer {token}', 'Harvest-Account-Id': account, 'User-Agent': 'harvest-cli'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def entries(project_id):
    """Every entry on the project: the balance needs all of them, the list only its window."""
    out, page = [], 1
    while page:
        d = get('time_entries', f'project_id={project_id}&per_page=2000&page={page}')
        out += d['time_entries']
        page = d['next_page']
    return out


def key_of(e):
    m = TICKET.match(e['notes'] or '')
    if m:
        # Zendesk subjects arrive as "Re: #7 Additional payment options".
        return m.group(1), re.sub(r'^(Re:\s*)*(#\d+\s+)?', '', m.group(2)).strip()
    if e['task']['name'].lower().startswith('dev'):
        return f"misc-{e['id']}", (e['notes'] or 'Development').split('\n')[0][:80]
    return 'pm', 'Project management and meetings'


def notes(project_id, frm, to=None):
    to = to or datetime.date.today().isoformat()
    groups = collections.defaultdict(list)
    for e in sorted(entries(project_id), key=lambda e: (e['spent_date'], e['id'])):
        if frm <= e['spent_date'] <= to:
            groups[key_of(e)].append(e)
    for (k, t), es in groups.items():
        print(f"\n== {k}  {t}  ({sum(e['hours'] for e in es):.2f} h)")
        for e in es:
            n = TICKET.sub('', e['notes'] or '', count=1).strip().replace('\n', ' / ')
            print(f"   {e['id']}  {e['spent_date']}  {e['user']['name']:<18} {e['hours']:>5}  {n[:160]}")


def brand(path):
    src = open(path).read()
    def pick(pattern, default=''):
        m = re.search(pattern, src, re.S)
        return m.group(0) if m else default
    return {
        'root': pick(r':root\{[^}]*\}', ':root{--ink:#424242;--muted:#6b6b6b;--deep:#1f3a4d;--brand:#2f6690;--rule:#dedbdb;--bg:#fff;'
                     '--sans:system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;'
                     '--mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;--bm:22px;--bm-gap:12px;'
                     '--indent:calc(var(--bm) + var(--bm-gap));--page-pad:clamp(20px,5vw,64px)}'),
        'logo_css': pick(r'\.title \.logo\{[^}]*\}', '.title .logo{width:260px;flex:none}'),
        'logo': (re.search(r'class="logo"[^>]*>(<svg.*?</svg>)', src, re.S) or [None, ''])[1],
        'bullet': pick(r'h2::before\{[^}]*\}', 'h2::before{content:"";flex:none;width:12px;height:12px;border-radius:50%;background:var(--brand)}'),
        'mark': pick(r'<footer class="mark">.*?</footer>'),
        'mark_css': pick(r'(?<![\w-])\.mark\{[^}]*\}') + pick(r'\.mark svg\{[^}]*\}'),
    }


CSS = """
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.65 var(--sans);-webkit-font-smoothing:antialiased}
.sheet{max-width:1080px;margin:0 auto;padding:0 var(--page-pad)}
p{max-width:46em;margin:0 0 1em}
.title{display:flex;align-items:center;gap:40px;flex-wrap:wrap;padding:56px 0 40px;border-bottom:1px solid var(--rule)}
.title .logo svg{display:block;width:100%;height:auto}
.meta{display:flex;margin-left:auto}
.meta div{padding:0 28px;border-left:1px solid var(--rule)}
.meta div:first-child{border-left:0;padding-left:0}
.meta div:last-child{padding-right:0}
.label{display:block;font-size:13px;font-weight:600;letter-spacing:.06em;font-variant:all-small-caps;color:var(--muted);line-height:1.3}
.val{display:block;font-weight:700;font-size:17px;color:var(--deep)}
.val.mono{font-family:var(--mono);font-variant-numeric:tabular-nums}
section{padding:44px 0 0}
h2{display:flex;align-items:center;gap:var(--bm-gap);margin:0 0 18px;font-size:26px;line-height:1.2;font-weight:800;letter-spacing:-.01em;color:var(--deep)}
section > .desc{margin:-16px 0 12px var(--indent);color:var(--muted);font-size:15px;line-height:1.3;max-width:46em}
.sec-body{margin-left:var(--indent)}
/* A scroll container would trap the sticky header, so the table only sidescrolls where it has to. */
.tablewrap{overflow:visible}
@media (max-width:720px){.tablewrap{overflow-x:auto}}
table{width:100%;border-collapse:collapse;font-size:16px}
/* Collapsed borders don't travel with a stuck cell; the inset shadow does. */
thead th{position:sticky;top:0;z-index:1;background:var(--bg);text-align:left;font-size:13px;font-weight:600;letter-spacing:.06em;font-variant:all-small-caps;color:var(--muted);padding:14px 12px 10px;box-shadow:inset 0 -1px 0 var(--rule);white-space:nowrap}
th:first-child,td:first-child{padding-left:0}
th:last-child,td:last-child{padding-right:0;text-align:right}
tbody td{padding:14px 12px;border-bottom:1px solid #ecebe8;vertical-align:top}
td .name{font-weight:700;color:var(--ink)}
td .gloss{display:block;color:var(--muted);font-size:15px;line-height:1.4;max-width:40em}
td.num{font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
td.tk{color:var(--brand);font-weight:600}
td.date{color:var(--muted);font-size:15px;white-space:nowrap}
tfoot td{padding:16px 12px 0;border-top:2px solid var(--deep);font-weight:800;color:var(--deep)}
tfoot td.num{font-size:19px}
@media (max-width:640px){.meta{margin-left:0} .sec-body{margin-left:0} section > .desc{margin-left:0}}
/* The balance borrows the header's label/value treatment, centred and larger. */
.balance{display:flex;justify-content:center;margin:32px 0 0}
.balance div{padding:0 44px}
.balance .label{font-size:15px}
.balance .val{font-size:30px;line-height:1.25}
@media (max-width:640px){.balance div{padding:0 18px} .balance .val{font-size:22px}}
"""


def build(spec_path, brand_path, out):
    spec = json.load(open(spec_path))
    b = brand(brand_path)
    frm, to = spec['from'], spec.get('to') or datetime.date.today().isoformat()
    over = {int(k): v for k, v in spec.get('hours', {}).items()}
    every = entries(spec['project_id'])
    for e in every:
        e['hours'] = over.get(e['id'], e['hours'])

    rows = collections.OrderedDict()
    for e in sorted(every, key=lambda e: (e['spent_date'], e['id'])):
        if not frm <= e['spent_date'] <= to:
            continue
        k, t = key_of(e)
        if k in spec.get('exclude', []):
            continue
        r = rows.setdefault(k, {'title': spec.get('titles', {}).get(k, t), 'hours': 0.0, 'dates': []})
        r['hours'] += e['hours']
        r['dates'].append(e['spent_date'])
    if 'pm' in rows:  # project management closes the list
        rows.move_to_end('pm')

    def day(d):
        d = datetime.date.fromisoformat(d)
        return f'{d:%b} {d.day}'

    trs = []
    for k, r in rows.items():
        a, z = min(r['dates']), max(r['dates'])
        gloss = spec.get('descriptions', {}).get(k)
        trs.append(
            f'<tr><td class="num tk">{"#" + k if k.isdigit() else "—"}</td>'
            f'<td><span class="name">{html.escape(r["title"])}</span>'
            f'{f"<span class=gloss>{html.escape(gloss)}</span>" if gloss else ""}</td>'
            f'<td class="date">{day(a) if a == z else day(a) + " – " + day(z)}</td>'
            f'<td class="num">{r["hours"]:.2f}</td></tr>')
    total = sum(r['hours'] for r in rows.values())

    balance = ''
    if spec.get('balance', True) is not False:
        budget = get(f"projects/{spec['project_id']}")['budget'] or 0
        used = sum(e['hours'] for e in every)
        cells = [('Plan hours', budget), ('Used', used), ('Balance', budget - used)]
        balance = ('<aside class="balance meta" aria-label="Plan balance">' + ''.join(
            f'<div><span class="label">{l}</span><span class="val mono">{v:.2f}</span></div>' for l, v in cells)
            + '</aside>')

    f, t = datetime.date.fromisoformat(frm), datetime.date.fromisoformat(to)
    period = f'{f:%Y.%m.%d} – {t:%m.%d}' if f.year == t.year else f'{f:%Y.%m.%d} – {t:%Y.%m.%d}'
    doc = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(spec["title"])}</title>
<style>
{b["root"]}{CSS}{b["logo_css"]}
{b["bullet"]}
{b["mark_css"]}
</style>
</head>
<body>
<div class="sheet">
  <header class="title">
    <div class="logo" role="img" aria-label="{html.escape(spec["logo_label"])}">{b["logo"]}</div>
    <div class="meta">
      <div><span class="label">Project</span><span class="val">{html.escape(spec["site"])}</span></div>
      <div><span class="label">Sheet</span><span class="val">Completed work</span></div>
      <div><span class="label">Period</span><span class="val mono">{period}</span></div>
    </div>
  </header>
</div>
<main class="sheet">
  <section id="work">
    <h2>Completed work</h2>
    <p class="desc">{html.escape(spec["desc"])}</p>
    <div class="sec-body">
      <div class="tablewrap">
        <table>
          <thead><tr><th>Ticket</th><th>Work</th><th>Dates</th><th>Hours</th></tr></thead>
          <tbody>
            {chr(10).join(trs)}
          </tbody>
          <tfoot><tr><td></td><td>Total</td><td></td><td class="num">{total:.2f}</td></tr></tfoot>
        </table>
      </div>
    </div>
  </section>
  {balance}
</main>
{b["mark"]}
</body>
</html>
'''
    open(out, 'w').write(doc)
    print(f'{len(rows)} rows, {total:.2f} h -> {out}')
    if re.findall(r'(?:src|href)="(?!#)([^"]+)"', doc):
        sys.exit('external reference in the output; it will not open offline')
    for part, v in (('logo', b['logo']), ('studio mark', b['mark'])):
        if not v:
            print(f'warning: no {part} found in {brand_path}')


if __name__ == '__main__':
    if len(sys.argv) >= 4 and sys.argv[1] == 'notes':
        notes(*sys.argv[2:5])
    elif len(sys.argv) == 5 and sys.argv[1] == 'build':
        build(*sys.argv[2:5])
    else:
        sys.exit(__doc__)
