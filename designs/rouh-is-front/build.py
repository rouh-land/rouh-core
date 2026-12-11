"""Builds a-night/index.html from template.html: the font and the mark inside the file, stars placed
the same way every time. The relay serves the built file as it is (rouh-relay, relay/front/)."""
import base64, pathlib, random, sys

here = pathlib.Path(__file__).parent
font = pathlib.Path(sys.argv[1]).read_bytes()  # rouh.land's bricolage-grotesque.woff2
mark = (here / "mark.svg").read_text().strip()
rnd = random.Random(11)
stars = []
for i in range(90):
    x, y = rnd.uniform(0, 1440), rnd.uniform(0, 600)
    r, o = rnd.choice([0.5, 0.7, 0.8, 1, 1.2, 1.5]), round(rnd.uniform(.25, .9), 2)
    tw = ' class="tw" style="animation-delay:-%.1fs"' % rnd.uniform(0, 6) if i % 9 == 0 else ""
    stars.append(f'<circle{tw} cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="#e3e9ff" opacity="{o}"/>')
out = (here / "template.html").read_text()
out = out.replace("{{FONT_B64}}", base64.b64encode(font).decode())
out = out.replace("{{MARK_B64}}", base64.b64encode(mark.encode()).decode())
out = out.replace("{{MARK}}", mark.replace("<svg ", '<svg aria-hidden="true" focusable="false" ', 1).replace('id="f"', 'id="mf"').replace("url(#f)", "url(#mf)").replace('id="c"', 'id="mc"').replace("url(#c)", "url(#mc)"))
out = out.replace("{{STARS}}", "".join(stars))
(here / "a-night" / "index.html").write_text(out)
print("a-night/index.html", len(out), "bytes")
