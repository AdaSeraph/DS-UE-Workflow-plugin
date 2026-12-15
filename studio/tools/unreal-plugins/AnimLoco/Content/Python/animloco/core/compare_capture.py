"""Side-by-side contact sheets of two transition captures (pie_test.py --capture): for every action switch, the
reference character's frames in the top row and the built character's in the bottom row, at the same offsets.

python compare_capture.py <reference capture dir> <built capture dir> <out dir>
Frames are paired by name: t<time>_<k> for scripted switches, <event><n>_<k> for detected ones (takeoff1, turn_start2...).
An event one side has and the other lacks is listed, not dropped: that difference is itself a finding.
"""
import os, re, sys
from PIL import Image, ImageDraw

W, H = 300, 400  # a crop around the character (the capture camera centres on the pawn)


def frames(d):
    out = {}
    for f in os.listdir(d):
        m = re.match(r"(.+)_(\d+)\.png$", f)
        if m:
            out.setdefault(m.group(1), {})[int(m.group(2))] = os.path.join(d, f)
    return out


def main():
    ref, built, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    a, b = frames(ref), frames(built)
    events = sorted(set(a) | set(b))
    for ev in events:
        ks = sorted(set(a.get(ev, {})) | set(b.get(ev, {})))
        sheet = Image.new("RGB", (W * len(ks), 2 * H + 40), "white")
        d = ImageDraw.Draw(sheet)
        for i, k in enumerate(ks):
            for row, src in ((0, a), (1, b)):
                p = src.get(ev, {}).get(k)
                if p:
                    im = Image.open(p).convert("RGB")
                    w_, h_ = im.size
                    crop = im.crop((int(w_ * 0.36), int(h_ * 0.12), int(w_ * 0.64), int(h_ * 0.82)))
                    sheet.paste(crop.resize((W, H)), (i * W, 20 + row * H))
                else:
                    d.text((i * W + 10, 20 + row * H + 10), "no frame", fill="red")
            d.text((i * W + 5, 4), f"{ev} frame {k}", fill="black")
        d.text((5, 2 * H + 24), "top: reference   bottom: built", fill="black")
        sheet.save(os.path.join(out, f"{ev}.png"))
    only_a = sorted(set(a) - set(b))
    only_b = sorted(set(b) - set(a))
    print(f"{len(events)} sheets in {out}; only in the reference: {only_a or 'none'}; only in the build: {only_b or 'none'}")


if __name__ == "__main__":
    main()
