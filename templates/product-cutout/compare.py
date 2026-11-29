"""Build a review page for cutouts: every variant side by side, background switchable.

Usage: python3 compare.py PAGE_DIR [--originals SRC_DIR] [--rotate] VARIANT_DIR [VARIANT_DIR ...]

--rotate: each cutout can be turned by dragging (Shift = fine) or with +-0.1/1 deg
buttons, over optional level guides. Angles (CSS degrees, clockwise) save to
PAGE_DIR/angles.json through serve.py, or via the Export button; apply them with
level.py --angles.
Each VARIANT_DIR holds <name>.png files; PAGE_DIR/compare.html shows them per image,
with white / black / grey / checker / custom-colour backgrounds and click-to-zoom.
A halo can vanish on one ground and glare on another, so always judge on several.
Copies each variant into PAGE_DIR/<variant>/ so the page is portable. With
--originals, the source photo leads each row, so the owner judges the cutout
against what was shot. Show the original and the newest version only: older
iterations side by side just add noise to the review.
"""
import json
import shutil
import sys
from pathlib import Path

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Cutout comparison</title>
<style>
body{margin:0;font:14px system-ui,sans-serif;background:#1d1d1f;color:#eee}
header{position:sticky;top:0;z-index:2;background:#1d1d1f;padding:12px 16px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;border-bottom:1px solid #333}
header button{border:1px solid #555;border-radius:6px;padding:6px 10px;cursor:pointer;color:#111}
header button.on{outline:3px solid #4da3ff}
h2{margin:24px 16px 8px;font-size:16px}
.row{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:12px;padding:0 16px}
figure{margin:0;background:#2a2a2c;border-radius:8px;overflow:hidden}
figcaption{padding:8px 10px}
.stage{cursor:zoom-in;position:relative;overflow:hidden}.stage img{display:block;width:100%}
.stage.rot{cursor:grab}.stage.rot.dragging{cursor:grabbing}
.stage.rot img{transform-origin:50% 50%;user-select:none;-webkit-user-drag:none}
body.guides .stage.rot::after{content:"";position:absolute;inset:0;pointer-events:none;
  background:repeating-linear-gradient(0deg,rgba(0,150,255,.55) 0 1px,transparent 1px 40px),
             repeating-linear-gradient(90deg,rgba(0,150,255,.55) 0 1px,transparent 1px 40px)}
.rotbar{display:flex;gap:4px;align-items:center;padding:0 10px 8px}
.rotbar button{border:1px solid #555;border-radius:5px;background:#3a3a3d;color:#eee;padding:2px 7px;cursor:pointer}
.rotbar .deg{min-width:64px;font-variant-numeric:tabular-nums;color:#ffd75e}
#status{opacity:.75;margin-left:8px}
.checker{background:repeating-conic-gradient(#ccc 0 25%,#fff 0 50%) 0 0/24px 24px}
#zoom{position:fixed;inset:0;z-index:3;overflow:auto;display:none}
#zoom img{display:block;max-width:none}
</style></head><body>
<header>Background:
<button data-bg="#ffffff" style="background:#fff">White</button>
<button data-bg="#000000" style="background:#000;color:#fff">Black</button>
<button data-bg="#808080" style="background:#808080">Grey</button>
<button data-bg="checker" class="checker">Checker</button>
<input type="color" id="pick" value="#3cb371" title="Custom">
<span id="rotctl" style="display:none">
 <button id="guides">Guides</button><button id="export">Export angles</button><span id="status"></span></span>
<span style="margin-left:auto;opacity:.7" id="hint">Click an image for full size; click again to close</span>
</header><main id="main"></main><div id="zoom" class="stage"><img></div>
<script>
const D=__DATA__, main=document.getElementById('main'), zoom=document.getElementById('zoom');
for(const img of D.images){
  const orig=D.originals[img]?`<figure><div class="stage orig"><img loading="lazy" src="original/${D.originals[img]}"></div><figcaption><b>original</b></figcaption></figure>`:'';
  main.insertAdjacentHTML('beforeend',`<h2>${img}</h2><div class="row">${orig}${D.variants.filter(v=>D.has[v].includes(img)).map(v=>
    `<figure><div class="stage${D.rotate?' rot':''}" data-name="${img}"><img loading="lazy" src="${v}/${img}.png" draggable="false"></div><figcaption><b>${v}</b></figcaption>${D.rotate?`<div class="rotbar" data-name="${img}"><button data-d="-1">-1°</button><button data-d="-0.1">-0.1°</button><span class="deg">0.00°</span><button data-d="0.1">+0.1°</button><button data-d="1">+1°</button><button data-d="0">reset</button></div>`:''}</figure>`).join('')}</div>`);
}
const angles={};
function show(name){const a=angles[name]||0;
  document.querySelectorAll(`.stage.rot[data-name="${CSS.escape(name)}"] img`).forEach(i=>i.style.transform=`rotate(${a}deg)`);
  document.querySelectorAll(`.rotbar[data-name="${CSS.escape(name)}"] .deg`).forEach(d=>d.textContent=(a>=0?'+':'')+a.toFixed(2)+'°');}
let saveT=null;
const LS='cutout-angles:'+location.pathname;
function save(){try{localStorage.setItem(LS,JSON.stringify(angles))}catch(e){}   // survives a reload even if the server can't be reached
  clearTimeout(saveT);saveT=setTimeout(async()=>{const st=document.getElementById('status');
  try{const r=await fetch('angles.json',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(angles)});
      st.textContent=r.ok?'saved':'not saved (use Export)';}catch(e){st.textContent='not saved (use Export)'}},400);}
if(D.rotate){
  document.getElementById('rotctl').style.display='';
  document.getElementById('hint').textContent='Drag an image to turn it (Shift = fine). Double-click for full size.';
  if(location.protocol==='file:'){const st=document.getElementById('status');
    st.innerHTML='<b style="color:#ff8a8a">Opened as a local file: angles cannot reach the server. Use the network link, or Export.</b>';}
  try{Object.assign(angles,JSON.parse(localStorage.getItem(LS)||'{}'))}catch(e){}
  fetch('angles.json',{cache:'no-store'}).then(r=>r.ok?r.json():{}).then(j=>{Object.assign(angles,j)}).catch(()=>{})
    .finally(()=>Object.keys(angles).forEach(show));
  let drag=null;
  document.addEventListener('pointerdown',e=>{const s=e.target.closest('.stage.rot');if(!s)return;e.preventDefault();
    const r=s.getBoundingClientRect(),cx=r.left+r.width/2,cy=r.top+r.height/2;
    drag={s,name:s.dataset.name,cx,cy,a0:Math.atan2(e.clientY-cy,e.clientX-cx),d0:angles[s.dataset.name]||0};
    s.classList.add('dragging');s.setPointerCapture(e.pointerId);});
  document.addEventListener('pointermove',e=>{if(!drag)return;
    let d=(Math.atan2(e.clientY-drag.cy,e.clientX-drag.cx)-drag.a0)*180/Math.PI;
    if(d>180)d-=360;if(d<-180)d+=360;
    angles[drag.name]=Math.round((drag.d0+d*(e.shiftKey?0.2:1))*100)/100;show(drag.name);});
  document.addEventListener('pointerup',()=>{if(!drag)return;drag.s.classList.remove('dragging');drag=null;save();});
  document.addEventListener('click',e=>{const b=e.target.closest('.rotbar button');if(!b)return;
    const n=b.parentElement.dataset.name,d=parseFloat(b.dataset.d);
    angles[n]=d===0?0:Math.round(((angles[n]||0)+d)*100)/100;if(!angles[n])delete angles[n];show(n);save();});
  document.getElementById('guides').onclick=e=>{document.body.classList.toggle('guides');e.target.classList.toggle('on')};
  document.getElementById('export').onclick=()=>{const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([JSON.stringify(angles,null,1)],{type:'application/json'}));a.download='angles.json';a.click();};
}
document.addEventListener(D.rotate?'dblclick':'click',e=>{const s=e.target.closest('.stage');
  if(s===zoom){zoom.style.display='none';return}
  if(s){const i=zoom.querySelector('img');i.src=s.querySelector('img').src;
    i.style.transform=(s.dataset.name&&angles[s.dataset.name])?`rotate(${angles[s.dataset.name]}deg)`:'';zoom.style.display='block'}});
if(D.rotate)zoom.addEventListener('click',()=>zoom.style.display='none');
function setBg(v){document.querySelectorAll('.stage:not(.orig)').forEach(s=>{s.classList.toggle('checker',v==='checker');s.style.background=v==='checker'?'':v});
  document.querySelectorAll('header button').forEach(b=>b.classList.toggle('on',b.dataset.bg===v))}
document.querySelectorAll('header button').forEach(b=>b.onclick=()=>setBg(b.dataset.bg));
document.getElementById('pick').oninput=e=>setBg(e.target.value);
setBg('#ffffff');
</script></body></html>"""


def main() -> None:
    args = sys.argv[1:]
    page_dir = Path(args.pop(0))
    originals_dir = None
    rotate = "--rotate" in args
    args = [x for x in args if x != "--rotate"]
    if args and args[0] == "--originals":
        args.pop(0)
        originals_dir = Path(args.pop(0))
    variants = [Path(p) for p in args]
    page_dir.mkdir(parents=True, exist_ok=True)
    for old in page_dir.iterdir():
        if old.is_dir() and old.name not in {v.name for v in variants} | {"original"}:
            shutil.rmtree(old)  # the page shows exactly what was asked for
    has = {}
    for v in variants:
        dest = page_dir / v.name
        if dest.resolve() != v.resolve():
            shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(v, dest)
        has[v.name] = sorted(p.stem for p in dest.glob("*.png"))
    images = sorted({i for names in has.values() for i in names})
    originals = {}
    if originals_dir:
        (page_dir / "original").mkdir(exist_ok=True)
        for f in originals_dir.iterdir():
            if f.stem in images and f.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
                shutil.copy2(f, page_dir / "original" / f.name)
                originals[f.stem] = f.name
    data = json.dumps({"images": images, "variants": [v.name for v in variants], "has": has,
                       "originals": originals, "rotate": rotate})
    html = PAGE.replace("__DATA__", data)
    (page_dir / "compare.html").write_text(html)
    # A stray apostrophe once broke the whole script and the page rendered empty.
    import re, shutil as _sh, subprocess, tempfile
    if _sh.which("node"):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as t:
            t.write(re.search(r"<script>(.*)</script>", html, re.S).group(1))
        r = subprocess.run(["node", "--check", t.name], capture_output=True, text=True)
        if r.returncode:
            sys.exit("compare.html script has a syntax error:\n" + r.stderr)
    print(page_dir / "compare.html")


if __name__ == "__main__":
    main()
