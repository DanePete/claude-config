#!/usr/bin/env python3
"""Combine several sites' maintenance records into one file, and split a returned one back.

  combine.py build OUT.html CODE=record.html [CODE=record.html ...] [--title T] [--label L] [--strip-pom]
  combine.py split COMBINED.html OUTDIR      (writes OUTDIR/<code>/<record file>)

One file, a site bar of client codes across the top (client-report §7, "Several sites, one
file"), and each record embedded whole in its own srcdoc frame, so every record keeps its own
CSS, script and POM+ bar untouched. Picking a site swaps the frame, and each site starts normal:
POM+ closed, the record at the top.

Save works from any site: a bridge script added to each embedded record hooks the template's
`record:snapshot` event and replaces the record's saved copy with the whole combined file,
that record's choices included. Each record therefore saves the combined file under its name;
the other sites carry what they held when last saved. `split` pulls every record back out of
a returned copy, choices and typed answers intact, under its original file name.

--strip-pom builds the client copy: each record's <aside class="pom"> and dialog.rules are
removed first (the skill's "client copy can drop POM+ wholesale").

Self-contained output: nothing loads from the network.
"""
import html, json, re, sys, os

BRIDGE = r"""
<script>
/* combine.py bridge: lets this record save the whole combined file. */
(function(){
  var P=window.parent; if(!P||P===window||!P.__combined) return;
  // Cross-site links (<a href="#id" data-site="metro">) work only here, so a standalone record
  // shows them as plain text until this class turns them on.
  document.documentElement.classList.add('in-combined');
  window.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a[data-site]');if(!a)return;
    e.preventDefault();e.stopImmediatePropagation();
    P.__combined.go(a.getAttribute('data-site'),a.getAttribute('href').slice(1));
  },true);
  document.addEventListener('record:snapshot',function(e){
    var site=P.__combined.siteOf(window);
    var root=e.detail.root, mine='<!DOCTYPE html>\n'+root.outerHTML;
    var doc=new DOMParser().parseFromString(P.__combined.build(site,mine),'text/html');
    [].slice.call(root.attributes).forEach(function(a){root.removeAttribute(a.name)});
    [].slice.call(doc.documentElement.attributes).forEach(function(a){root.setAttribute(a.name,a.value)});
    root.innerHTML=doc.documentElement.innerHTML;
  });
  // Links out of the record open in a new tab, not inside its frame.
  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a[href]');
    if(a&&/^https?:/i.test(a.getAttribute('href'))&&!a.target){a.target='_blank';a.rel='noopener';}
  },true);
})();
</script>
"""

NAME_PATTERNS = [
    # Template: the saved file is named after the page; inside a frame that would be "srcdoc".
    (r"var name=decodeURIComponent\(location\.pathname\.split\('/'\)\.pop\(\)\|\|'([^']*)'\);",
     "var name=(window.parent!==window&&window.parent.__combined&&window.parent.__combined.name)||decodeURIComponent(location.pathname.split('/').pop()||'\\1');"),
]

WRAPPER_CSS = """
:root{--bar:#14305f;--bar-ink:#fff;--bar-muted:rgba(255,255,255,.72);--bar-h:52px}
html,body{margin:0;height:100%;background:#fff}
body{display:flex;flex-direction:column;font-family:system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.site-bar{flex:none;height:var(--bar-h);background:var(--bar);color:var(--bar-ink);display:flex;align-items:center;gap:20px;padding:0 clamp(16px,4vw,48px);box-shadow:0 1px 0 rgba(0,0,0,.2)}
.site-bar .client{font-size:19px;font-weight:800;letter-spacing:.01em;color:var(--bar-ink);white-space:nowrap;padding-right:20px;border-right:1px solid rgba(255,255,255,.22)}
.site-bar ul{display:flex;gap:6px;margin:0;padding:0;list-style:none;overflow-x:auto;scrollbar-width:none}
.site-bar ul::-webkit-scrollbar{display:none}
.site-bar button{font:inherit;font-size:14px;font-weight:700;letter-spacing:.04em;color:var(--bar-muted);background:none;border:0;border-radius:999px;padding:8px 14px;cursor:pointer;white-space:nowrap}
.site-bar button:hover{color:var(--bar-ink);background:rgba(255,255,255,.08)}
.site-bar button[aria-current="page"]{color:var(--bar);background:var(--bar-ink)}
.site-bar button:focus-visible{outline:2px solid #e0a040;outline-offset:2px}
.frames{flex:1;position:relative}
.frames iframe{position:absolute;inset:0;width:100%;height:100%;border:0;display:none}
.frames iframe.is-active{display:block}
@media (max-width:720px){.site-bar{gap:12px}.site-bar .client{font-size:16px;padding-right:12px}}
"""

HEAD_JS = """
// Defined before any record frame loads, so a record can read the file name and save through it.
window.__combined={
  frames:function(){return [].slice.call(document.querySelectorAll('.frames iframe'));},
  frameOf:function(site){return this.frames().filter(function(f){return f.dataset.site===site})[0];},
  name:null,
  siteOf:function(w){var f=this.frames().filter(function(f){return f.contentWindow===w})[0];return f&&f.dataset.site;},
  // The file as it stands: each record's last saved copy, the saving record's fresh one.
  build:function(site,html){
    var self=this; self.frameOf(site).setAttribute('srcdoc',html);
    var out=document.documentElement.cloneNode(true);
    [].forEach.call(out.querySelectorAll('.frames iframe'),function(x){
      x.classList.remove('is-active');x.setAttribute('srcdoc',self.frameOf(x.dataset.site).getAttribute('srcdoc'));
    });
    [].forEach.call(out.querySelectorAll('.site-bar button'),function(b){b.removeAttribute('aria-current')});
    return '<!DOCTYPE html>\\n'+out.outerHTML;
  }
};
"""

WRAPPER_JS = """
(function(){
  var C=window.__combined, frames=C.frames(), tabs=[].slice.call(document.querySelectorAll('.site-bar button'));
  var active=null;
  function closePom(site){
    try{var d=C.frameOf(site).contentDocument,cur=d.querySelector('.pom-tab[aria-expanded="true"]');
      if(cur){var c=d.querySelector('#'+cur.getAttribute('aria-controls')+' .pom-close');if(c)c.click();}}catch(e){}
  }
  function show(site,push){
    var f=C.frameOf(site); if(!f||site===active) return;
    // Every site starts normal: POM+ closed, the record at the top (Kaza, MAC 2026.12).
    if(active)closePom(active);
    active=site;
    frames.forEach(function(x){x.classList.toggle('is-active',x===f)});
    tabs.forEach(function(t){if(t.dataset.site===site)t.setAttribute('aria-current','page');else t.removeAttribute('aria-current')});
    closePom(site);
    try{f.contentWindow.scrollTo(0,0);}catch(e){}
    // The POM+ first look plays once, on the site shown first (the record's bar decides when).
    if(!push){try{var w=f.contentWindow;if(w&&w.__pomIntro)w.__pomIntro();}catch(e){}}
    if(push&&history.replaceState)history.replaceState(null,'','#'+site);
  }
  tabs.forEach(function(t){t.addEventListener('click',function(){show(t.dataset.site,true)})});
  // A cross-site link: switch to the site, then follow an ordinary '#id' link inside its record,
  // so the record's own handlers open the POM+ pass or section that holds the target.
  C.go=function(site,id){
    var f=C.frameOf(site);if(!f)return;show(site,true);
    try{var d=f.contentDocument,a=d.createElement('a');a.href='#'+id;a.hidden=true;d.body.appendChild(a);a.click();a.remove();}catch(e){}
  };
  var start=(location.hash||'').slice(1);
  show(C.frameOf(start)?start:frames[0].dataset.site,false);
})();
"""


def parent_label(client):
    """The parent of the site menu: a long client name becomes its initials plus "Portfolio"
    ("Metropolitan Airports Commission" -> "MAC Portfolio"), set large so it reads as the parent,
    not one more tab (Kaza, MAC 2026.12). Short names stay as they are, with "Portfolio"."""
    if len(client) > 18:
        initials = ''.join(w[0] for w in client.split() if w[:1].isupper())
        if len(initials) >= 2:
            client = initials
    return f'{client} Portfolio'


def strip_pom(doc):
    doc = re.sub(r'<aside class="pom".*?</aside>\s*', '', doc, flags=re.S)
    doc = re.sub(r'<dialog class="rules".*?</dialog>\s*', '', doc, flags=re.S)
    return doc


BASE = '<base href="about:srcdoc">'
# A record links to another site's item with <a href="#item-id" data-site="metro">. It only
# resolves in the combined file; on its own the record shows the words as plain text.
XSITE_CSS = '<style>html:not(.in-combined) a[data-site]{color:inherit;text-decoration:none;pointer-events:none}</style>'


def prepare(doc):
    for pat, rep in NAME_PATTERNS:
        doc = re.sub(pat, rep, doc)
    # A frame's '#section' links resolve against the combined file's address without this, so
    # a nav click loaded the whole combined file inside the frame (Kaza, MAC 2026.12).
    if XSITE_CSS not in doc:
        doc = doc.replace('</head>', XSITE_CSS + '</head>', 1)
    if BASE not in doc:
        doc = re.sub(r'(<head[^>]*>)', r'\1' + BASE, doc, count=1)
    i = doc.rfind('</body>')
    if i < 0:
        sys.exit('record has no </body>')
    return doc[:i] + BRIDGE + doc[i:]


def build(out, pairs, title=None, strip=False, label=None):
    sites = []
    for p in pairs:
        code, path = p.split('=', 1)
        doc = open(path).read()
        if strip:
            doc = strip_pom(doc)
        sites.append((code.strip(), os.path.basename(path), prepare(doc)))
    name = os.path.basename(out)
    title = title or os.path.splitext(name)[0]
    client = label or parent_label(title.split(' Website Maintenance')[0])
    bar = ''.join(f'<li><button type="button" data-site="{c.lower()}">{html.escape(c)}</button></li>' for c, _, _ in sites)
    frames = ''.join(
        f'<iframe data-site="{c.lower()}" data-file="{html.escape(f)}" title="{html.escape(c)} maintenance record" '
        f'srcdoc="{html.escape(d, quote=True)}"></iframe>\n' for c, f, d in sites)
    page = (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{html.escape(title)}</title>\n'
            f'<!-- Built by claude-config templates/client-report/combine.py; split a returned copy with `combine.py split`. -->\n'
            f'<style>{WRAPPER_CSS}</style>\n<script>{HEAD_JS.replace("name:null", "name:" + json.dumps(name))}</script>\n</head>\n<body data-file="{html.escape(name)}">\n'
            f'<nav class="site-bar" aria-label="Sites"><span class="client">{html.escape(client)}</span><ul>{bar}</ul></nav>\n'
            f'<div class="frames">\n{frames}</div>\n<script>{WRAPPER_JS}</script>\n</body>\n</html>\n')
    open(out, 'w').write(page)
    print(f'wrote {out}: {len(sites)} sites, {len(page):,} bytes')


def split(path, outdir):
    t = open(path).read()
    os.makedirs(outdir, exist_ok=True)
    for m in re.finditer(r'<iframe data-site="([^"]+)" data-file="([^"]+)"[^>]*?srcdoc="([^"]*)"', t, re.S):
        doc = html.unescape(m.group(3))
        # The bridge comes back with each saved record; the name patch stays (it falls back outside a frame).
        doc = re.sub(r'\s*<script>\s*/\* combine\.py bridge:.*?</script>', '', doc, flags=re.S)
        doc = doc.replace(' class="in-combined"', '').replace(' in-combined', '')
        doc = doc.replace(BASE, '')  # standalone, '#section' links must resolve against the record
        d = os.path.join(outdir, m.group(1))  # per site: two records can share a file name
        os.makedirs(d, exist_ok=True)
        f = os.path.join(d, html.unescape(m.group(2)))
        open(f, 'w').write(doc)
        print('wrote', f)


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0] not in ('build', 'split'):
        sys.exit(__doc__)
    if a[0] == 'split':
        split(a[1], a[2])
    else:
        strip = '--strip-pom' in a
        a = [x for x in a if x != '--strip-pom']
        title = label = None
        if '--title' in a:
            i = a.index('--title'); title = a[i + 1]; del a[i:i + 2]
        if '--label' in a:
            i = a.index('--label'); label = a[i + 1]; del a[i:i + 2]
        build(a[1], a[2:], title, strip, label)
