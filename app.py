"""Serve the local, browser-only chat demo with Streamlit."""
import base64
from pathlib import Path

import streamlit as st


DEMO = Path(__file__).resolve().parent / "demo"
st.set_page_config(page_title="PC RESCUE · 업그레이드 채팅", layout="wide")


@st.cache_data
def demo_html(html, css, snapshot, javascript, artwork):
    image = base64.b64encode(artwork).decode("ascii")
    css = css.replace("gpu-hero.webp", f"data:image/webp;base64,{image}")
    html = html.replace('<link rel="stylesheet" href="style.css">', f"<style>{css}</style>")
    for filename, contents in (("snapshot.js", snapshot), ("app.js", javascript)):
        contents = contents.replace("</script", r"<\/script")
        html = html.replace(f'<script src="{filename}"></script>', f"<script>{contents}</script>")
    return html


st.html("""<style>
[data-testid="stHeader"] {display:none}
[data-testid="stMainBlockContainer"] {padding:0;max-width:none}
iframe[title="PC RESCUE 채팅 데모"] {height:100dvh!important;display:block}
</style>""")
st.iframe(demo_html(*[(DEMO / f).read_text(encoding="utf-8")
                      for f in ("index.html", "style.css", "snapshot.js", "app.js")],
                   (DEMO / "gpu-hero.webp").read_bytes()),
          height="stretch", alt="PC RESCUE 채팅 데모")
