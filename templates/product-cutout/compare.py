"""Build a review page for cutouts: every variant side by side, background switchable.

Usage: python3 compare.py PAGE_DIR [--originals SRC_DIR] VARIANT_DIR [VARIANT_DIR ...]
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
.stage{cursor:zoom-in}.stage img{display:block;width:100%}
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
<span style="margin-left:auto;opacity:.7">Click an image for full size; click again to close</span>
</header><main id="main"></main><div id="zoom" class="stage"><img></div>
<script>
const D=__DATA__, main=document.getElementById('main'), zoom=document.getElementById('zoom');
for(const img of D.images){
  const orig=D.originals[img]?`<figure><div class="stage orig"><img loading="lazy" src="original/${D.originals[img]}"></div><figcaption><b>original</b></figcaption></figure>`:'';
  main.insertAdjacentHTML('beforeend',`<h2>${img}</h2><div class="row">${orig}${D.variants.filter(v=>D.has[v].includes(img)).map(v=>
    `<figure><div class="stage"><img loading="lazy" src="${v}/${img}.png"></div><figcaption><b>${v}</b></figcaption></figure>`).join('')}</div>`);
}
document.addEventListener('click',e=>{const s=e.target.closest('.stage');
  if(s===zoom){zoom.style.display='none';return}
  if(s){zoom.querySelector('img').src=s.querySelector('img').src;zoom.style.display='block'}});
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
                       "originals": originals})
    (page_dir / "compare.html").write_text(PAGE.replace("__DATA__", data))
    print(page_dir / "compare.html")


if __name__ == "__main__":
    main()
