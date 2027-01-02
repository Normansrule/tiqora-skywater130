#!/usr/bin/env python3
"""build_explorer.py — fill the explorer template with the measured area data.

    python3 docs/tools/build_explorer.py            -> docs/explorer.html (images by path)
    python3 docs/tools/build_explorer.py --inline OUT.html
                                                    -> one self-contained file
    python3 docs/tools/build_explorer.py --check    fail if docs/explorer.html is stale
    python3 docs/tools/build_explorer.py --mutants  show --check catches a stale copy

--check exists because the committed explorer once kept area numbers from an
older docs/area.json and the README example from before it was edited.
"""
import base64, io, json, sys
import html as _html, re as _re


def build(readme, area):
    tpl = open("docs/tools/explorer_template.html").read()
    blocks = json.loads(area)["blocks"]
    blocks.pop("Glue", None)
    html = tpl.replace("{{AREA_JSON}}", json.dumps(blocks))
    # The example program comes from the README itself (the "A minimal
    # program" block), the same text `make readme` compiles and checks at the
    # pins, so the explorer can never show a different, untested copy.
    example = _re.search(r"```c\n(.*?)```", readme[readme.index("A minimal program"):], _re.S).group(1).rstrip("\n")
    return html.replace("{{README_EXAMPLE}}", _html.escape(example, quote=False))


def paths(html):
    return html.replace("{{IMG_BLOCKS}}", "images/layout_blocks.png").replace("{{IMG_ZOOM}}", "images/layout_zoom.png")


README, AREA = open("README.md").read(), open("docs/area.json").read()
if sys.argv[1:] == ["--check"] or sys.argv[1:] == ["--mutants"]:
    def stale(readme, area):
        return paths(build(readme, area)) != open("docs/explorer.html").read()
    if sys.argv[1] == "--check":
        if stale(README, AREA):
            sys.exit("FAIL  docs/explorer.html is stale or hand-edited: run python3 docs/tools/build_explorer.py")
        print("explorer: docs/explorer.html matches README.md and docs/area.json")
        sys.exit(0)
    a = json.loads(AREA); k = next(iter(a["blocks"])); a["blocks"][k] += 1.0
    mutants = [("README example edited", README.replace("int main(void) {", "int main(void) { ", 1), AREA),
               ("one block's measured area changes", README, json.dumps(a))]
    bad = 0
    if stale(README, AREA):
        sys.exit("FAIL  docs/explorer.html is stale before mutating; run --check first")
    for name, r, ar in mutants:
        hit = stale(r, ar)
        bad += not hit
        print(f"  {'caught' if hit else 'MISSED'}  {name}")
    print(f"explorer mutants: {len(mutants) - bad} of {len(mutants)} caught")
    sys.exit(1 if bad else 0)

html = build(README, AREA)
if len(sys.argv) > 2 and sys.argv[1] == "--inline":
    from PIL import Image
    def uri(path, width):
        im = Image.open(path).convert("RGB")
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=84, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    html = html.replace("{{IMG_BLOCKS}}", uri("docs/images/layout_blocks.png", 1600))
    html = html.replace("{{IMG_ZOOM}}", uri("docs/images/layout_zoom.png", 1300))
    out = sys.argv[2]
else:
    html = paths(html)
    out = "docs/explorer.html"
open(out, "w").write(html)
print(f"wrote {out} ({len(html)/1024:.0f} KB)")
