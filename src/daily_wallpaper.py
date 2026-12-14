"""Optional Windows wallpaper client. Run manually or with Task Scheduler."""
import argparse
import ctypes
from io import BytesIO
import os
from pathlib import Path
import sys

from PIL import Image
import requests


def main():
    parser = argparse.ArgumentParser(description="Use Scenary's desktop selection")
    parser.add_argument("--site", required=True)
    parser.add_argument("--apply", action="store_true", help="Set the current user's desktop background")
    args = parser.parse_args()
    response = requests.get(args.site.rstrip("/") + "/daily/desktop.jpg", timeout=45)
    response.raise_for_status()
    root = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Scenary"
    root.mkdir(parents=True, exist_ok=True)
    target = root / "daily.bmp"
    with Image.open(BytesIO(response.content)) as image:
        if image.size != (1920, 1080):
            raise ValueError("Expected a Full HD wallpaper")
        image.convert("RGB").save(target, "BMP")
    print(target)
    if args.apply:
        if sys.platform != "win32":
            parser.error("--apply requires Windows")
        if not ctypes.windll.user32.SystemParametersInfoW(20, 0, str(target), 3):
            raise ctypes.WinError()


if __name__ == "__main__":
    main()
