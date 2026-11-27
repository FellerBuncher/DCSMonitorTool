"""
Makes the logo images shown in the top-left corner of the tool window, from logo_tool_1024.png.
Three heights so the logo stays crisp at 100 %, 150 % and 200 % Windows display scaling.
Run:  python make_header.py      (after render.ps1 -Scale 2)
"""
import os
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
src = Image.open(os.path.join(HERE, "logo_tool_1024.png")).convert("RGBA")
src = src.crop(src.getbbox())                      # trim the transparent margin
for h in (130, 195, 260):
    w = round(src.width * h / src.height)
    src.resize((w, h), Image.LANCZOS).save(os.path.join(HERE, f"header_logo_{h}.png"))
    print(f"header_logo_{h}.png  {w}x{h}")
