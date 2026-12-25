"""On-device Tk regression. Uses solid colors only, no camera or visitor data."""
import tkinter as tk
from types import SimpleNamespace

from PIL import Image
from app import App


def test_present():
    root = tk.Tk()
    root.withdraw()
    try:
        app = SimpleNamespace(pic=None, pad=tk.Label(root))
        App.present(app, Image.new("RGB", (480, 320), "black"))
        original = app.pic
        for color in [(15, 42, 78), (255, 0, 0), (0, 0, 0)] * 10:
            App.present(app, Image.new("RGB", (480, 320), color))
            assert app.pic is original, "recreating Tk images triggers X11 color churn"
            assert str(app.pad["image"]) == str(original)
            pixel = root.tk.call(str(original), "get", 479, 319)
            assert tuple(map(int, root.tk.splitlist(pixel))) == color
    finally:
        root.destroy()


if __name__ == "__main__":
    test_present()
    print("PASS: a single Tk image displays every frame")
