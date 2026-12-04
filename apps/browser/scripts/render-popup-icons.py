"""Export stable Chrome toolbar and install icons from vault-popup.svg (ImageMagick 7)."""
import re
import subprocess
from pathlib import Path

images = Path(__file__).resolve().parents[1] / "src/images"
source = (images / "vault-popup.svg").read_text()
lock = '<rect x="36" y="40" width="26" height="22" rx="5" fill="#15254b" stroke="white" stroke-width="3"/><path d="M42 40v-4a7 7 0 0 1 14 0v4" fill="none" stroke="white" stroke-width="4"/>'
for file in sorted(images.glob("icon*.png")):
    match = re.fullmatch(r"icon(\d+)(_gray|_locked)?\.png", file.name)
    if not match:
        continue
    size = int(match[1]); state = match[2]
    svg = source
    if state == "_gray":
        svg = svg.replace("#3f4e93", "#656b79")
    elif state == "_locked":
        svg = svg.replace("</svg>", lock + "</svg>")
    subprocess.run(["magick", "-background", "none", "-size", f"{size*4}x{size*4}", "svg:-", "-resize", f"{size}x{size}", "-strip", "PNG32:"+str(file)], input=svg.encode(), check=True)
