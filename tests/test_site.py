"""The public website is built from the app's own pages, so a change there must not break it."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_site  # noqa: E402


def test_pages_use_the_site_path_and_the_browser_stand_in(tmp_path):
    build_site.pages(tmp_path)  # Also fails if the app wording it replaces has changed.
    html = list(tmp_path.glob("*.html"))
    assert len(html) == len(list(build_site.STATIC.glob("*.html")))
    for page in html:
        text = page.read_text(encoding="utf-8")
        assert text.index(f'src="{build_site.BASE}/demo.js"') < text.index('type="module"')
        for target in re.findall(r'(?:href|src)="(/[^"#?]*)', text):
            assert target.startswith(build_site.BASE + "/"), (page.name, target)
            path = target.removeprefix(build_site.BASE + "/")
            assert (tmp_path / (path or "index.html")).is_file(), (page.name, target)
    assert not (tmp_path / "sw.js").exists()
    assert "'serviceWorker' in navigator" not in "".join(p.read_text(encoding="utf-8") for p in tmp_path.glob("*.js"))


def test_menu_keeps_the_controls_other_scripts_use():
    shell = (build_site.STATIC / "shell.js").read_text(encoding="utf-8")
    assert "[mode,logout]" in shell
