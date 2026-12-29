"""Generate docs/assets/demo.gif — a terminal animation of a real Commitron session.

Re-run after changing the recorded output:

    python scripts/make-demo-gif.py

Requires Pillow and a Windows/macOS/Linux monospace font (see FONT_DIR).
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 900, 392
PAD = 28
SCALE = 2  # supersample, then downscale for crisp text

BG = (13, 17, 23)
BAR = (22, 27, 34)
BORDER = (48, 54, 61)
TEXT = (201, 209, 217)
DIM = (139, 148, 158)
GREEN = (63, 185, 80)
CYAN = (121, 192, 255)
AMBER = (210, 153, 34)

FONT_CANDIDATES = [
    (r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\consolab.ttf"),
    ("/System/Library/Fonts/Menlo.ttc",) * 2,
    ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",) * 2,
]


def _font_paths():
    for regular, bold in FONT_CANDIDATES:
        if os.path.exists(regular):
            return regular, bold if os.path.exists(bold) else regular
    return None, None


REG_PATH, BOLD_PATH = _font_paths()


def font(size, bold=False):
    path = BOLD_PATH if bold else REG_PATH
    if path:
        try:
            return ImageFont.truetype(path, size * SCALE)
        except OSError:
            pass
    return ImageFont.load_default()


F_MONO = font(15)
F_MONO_B = font(15, True)
F_SMALL = font(13)

PROMPT_PATH = "~/project  main"
COMMAND = "commitron commit --yes"
OPTIONS = [
    "feat(auth): add JWT refresh token support",
    "feat(auth): renew expired tokens automatically",
    "fix(auth): handle malformed refresh response",
]
QUESTION = "Choose a number, e to edit, or c to cancel (1): "
SUCCESS = "Commit created successfully."
GIT_OUT = "[main 3f2a1c9] feat(auth): add JWT refresh token support"
GIT_STAT = " 2 files changed, 48 insertions(+), 3 deletions(-)"


def s(v):
    return int(v * SCALE)


def base_canvas():
    img = Image.new("RGB", (W * SCALE, H * SCALE), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W * SCALE, s(34)], fill=BAR)
    for i, colour in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        cx = s(PAD - 8) + i * s(20)
        d.ellipse([cx, s(12), cx + s(10), s(22)], fill=colour)
    d.text((s(W / 2 - 28), s(9)), "commitron", font=F_SMALL, fill=DIM)
    d.line([0, s(34), W * SCALE, s(34)], fill=BORDER, width=max(1, s(1)))
    return img, d


def cursor(d, x, y):
    d.rectangle([x, y + s(1), x + s(9), y + s(17)], fill=TEXT)


def panel(d, x, y, w, h, title):
    d.rounded_rectangle([x, y, x + w, y + h], radius=s(6), outline=BORDER, width=max(1, s(1)))
    tw = d.textlength(title, font=F_SMALL)
    d.rectangle([x + s(14), y - s(9), x + s(22) + tw, y + s(9)], fill=BG)
    d.text((x + s(18), y - s(8)), title, font=F_SMALL, fill=DIM)


def draw_options(d, x, y):
    box_w = s(W - 2 * PAD)
    box_h = s(24 + 26 * len(OPTIONS) + 10)
    panel(d, x, y, box_w, box_h, "Suggested commit messages")
    ty = y + s(20)
    for i, opt in enumerate(OPTIONS, 1):
        d.text((x + s(16), ty), "%d." % i, font=F_MONO_B, fill=CYAN)
        d.text((x + s(40), ty), opt, font=F_MONO, fill=TEXT)
        ty += s(26)
    return y + box_h


def frame(typed, phase, dots=0, cursor_on=True, answer=None):
    """Render one frame. phase: prompt | generating | panel | choosing | done."""
    img, d = base_canvas()
    x0 = s(PAD)
    y = s(58)

    d.text((x0, y), PROMPT_PATH, font=F_SMALL, fill=DIM)
    y += s(26)

    d.text((x0, y), "$ ", font=F_MONO_B, fill=GREEN)
    d.text((x0 + s(18), y), typed, font=F_MONO, fill=TEXT)
    if phase == "prompt":
        cursor(d, x0 + s(18) + d.textlength(typed, font=F_MONO), y)
    y += s(30)

    if phase == "generating":
        d.text((x0, y), "Generating commit messages" + "." * (dots % 4), font=F_MONO, fill=AMBER)
    elif phase in ("panel", "choosing", "done"):
        y = draw_options(d, x0, y) + s(18)
        if phase in ("choosing", "done"):
            line = QUESTION + (answer or "")
            d.text((x0, y), line, font=F_MONO, fill=TEXT)
            if phase == "choosing":
                cursor(d, x0 + d.textlength(line, font=F_MONO), y)
            y += s(28)
        if phase == "done":
            d.text((x0, y), SUCCESS, font=F_MONO_B, fill=GREEN)
            y += s(24)
            d.text((x0, y), GIT_OUT, font=F_MONO, fill=TEXT)
            y += s(20)
            d.text((x0, y), GIT_STAT, font=F_MONO, fill=DIM)

    return img.resize((W, H), Image.LANCZOS)


def build_frames():
    frames, durations = [], []

    def add(img, ms):
        frames.append(img)
        durations.append(ms)

    for i in range(8):
        add(frame("", "prompt", cursor_on=(i % 2 == 0)), 220)

    for i in range(1, len(COMMAND) + 1):
        add(frame(COMMAND[:i], "prompt"), 45 + (i % 3) * 8)
    add(frame(COMMAND, "prompt"), 260)

    for i in range(1, 9):
        add(frame(COMMAND, "generating", dots=i), 130)

    add(frame(COMMAND, "panel"), 900)

    for _ in range(2):
        add(frame(COMMAND, "choosing", answer=""), 150)
    add(frame(COMMAND, "choosing", answer="1"), 220)

    add(frame(COMMAND, "done", answer="1"), 2400)
    return frames, durations


def main():
    frames, durations = build_frames()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "docs", "assets", "demo.gif")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    frames[0].save(
        out, save_all=True, append_images=frames[1:],
        duration=durations, loop=0, optimize=True, disposal=2,
    )
    size = os.path.getsize(out)
    print("wrote %s (%d bytes, %d frames)" % (out, size, len(frames)))
    if size > 900_000:
        print("warning: GIF is large; consider trimming frames", file=sys.stderr)


if __name__ == "__main__":
    main()
