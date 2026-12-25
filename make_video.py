"""~2 min narrated explainer: problem -> project -> why anti-sway fails -> steps 1-5 -> proposed solution.

    .venv/bin/python make_video.py            # -> results/explainer.mp4

Voice: Piper TTS (offline), model en_US-lessac-medium in ~/.local/share/piper-voices
(.venv/bin/python -m piper.download_voices en_US-lessac-medium --data-dir ~/.local/share/piper-voices).
Inputs: results/clip_plain_swing.mp4 (render_clip.py --plain --rope 4.5 --sling 2.5),
results/clip_rope4.5_sling2.5_load0.5t_speed100.mp4 (render_clip.py), results/mujoco_demo.mp4, results/closed_loop.mp4,
docs/img/crane_scene.jpg, figures/*.png,
docs/img/real/*.jpg (credits in docs/img/real/CREDITS.md).
"""
import math
import os
import subprocess
import sys
import tempfile
import wave

import imageio.v2 as iio
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1280, 720, 30
VOICE = os.path.expanduser('~/.local/share/piper-voices/en_US-lessac-medium.onnx')
BG, PANEL, INK, GREY = (16, 24, 40), (34, 46, 66), (236, 241, 246), (150, 164, 182)
TEAL, ORANGE, GOLD, SKY = (32, 170, 170), (232, 120, 50), (236, 190, 60), (90, 190, 240)
LEAD, TAIL = 0.3, 0.5   # silence before / after each scene's narration (s)
STRIP = 92              # caption strip height at the bottom
AH = H - STRIP          # picture area
XF = 15                 # crossfade frames between shots (0.5 s)
SPEED = 1.0             # final playback speed; atempo keeps the voice pitch


def font(size, bold=False):
    return ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf', size)


def p(*parts): return os.path.join(ROOT, *parts)


def fit(img, w, h):
    s = min(w / img.width, h / img.height); return img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)


# ---------- visuals: f(t_in_visual, duration) -> RGB image W x H ----------

def still(path, zoom=0.05, cover=False):
    img = Image.open(path).convert('RGB')
    if cover:                                                              # photo fills the picture area
        s = max(W / img.width, AH / img.height); img = img.resize((int(img.width * s) + 1, int(img.height * s) + 1), Image.LANCZOS)
        img = img.crop(((img.width - W) // 2, (img.height - AH) // 2, (img.width - W) // 2 + W, (img.height - AH) // 2 + AH))
    else:
        img = fit(img, W - 80, AH - 40)

    def f(t, dur):
        z = 1 + zoom * t / max(dur, 1e-6)                                  # slow push-in
        im = img.resize((int(img.width * z), int(img.height * z)), Image.BILINEAR)
        out = Image.new('RGB', (W, H), BG); out.paste(im, ((W - im.width) // 2, (AH - im.height) // 2)); return out
    return f


def clip(path, start=0.0, speed=1.0):
    st = {}

    def f(t, dur):
        if 'it' not in st:
            r = iio.get_reader(path); st.update(it=iter(r), i=-1, fps=r.get_meta_data()['fps'], last=None)
        want = int((start + speed * t) * st['fps'])
        while st['i'] < want:                                              # read forward only; hold last frame at the end
            try: st['last'] = next(st['it']); st['i'] += 1
            except StopIteration: break
        fr = fit(Image.fromarray(st['last']), W, AH)
        out = Image.new('RGB', (W, H), BG); out.paste(fr, ((W - fr.width) // 2, (AH - fr.height) // 2)); return out
    return f


def card(draw_fn):
    def f(t, dur):
        im = Image.new('RGB', (W, H), BG); draw_fn(im, ImageDraw.Draw(im), t, dur); return im
    return f


def centered(d, y, text, fnt, fill):
    d.text(((W - d.textlength(text, font=fnt)) / 2, y), text, font=fnt, fill=fill)


def photo_lines(path, title, lines):
    """Reference-video opening: photo left, a title and lines that appear one by one on the right."""
    ph = Image.open(path).convert('RGB'); s = AH / ph.height; ph = ph.resize((int(ph.width * s), AH), Image.LANCZOS)
    ph = ph.crop(((ph.width - 640) // 2, 0, (ph.width - 640) // 2 + 640, AH))

    def draw(im, d, t, dur):
        im.paste(ph, (40, 0)); d.text((720, 150), title, font=font(42, True), fill=INK)
        for i, (txt, col) in enumerate(lines):
            if t > dur * (0.12 + 0.28 * i):
                for k, ln in enumerate(txt.split('\n')): d.text((720, 230 + 92 * i + 30 * k), ln, font=font(24), fill=col)
    return card(draw)


def title_card(im, d, t, dur):
    centered(d, 210, 'Can a table steady a crane?', font(60, True), INK)
    centered(d, 305, "Predicting a crane's load swing with TabPFN,", font(28), GREY)
    centered(d, 343, "from the crane's own sensors", font(28), GREY)
    centered(d, 420, 'MuJoCo simulation  ·  real lab-crane data', font(22), GOLD)


def pendulum_card(im, d, t, dur):
    rail_y, x0 = 110, 420
    d.line((120, rail_y, 820, rail_y), fill=GREY, width=6)
    d.rectangle((x0 - 40, rail_y - 22, x0 + 40, rail_y + 22), fill=(90, 104, 124))
    ang = 0.28 * math.sin(2 * math.pi * t / 2.6)
    hx, hy = x0 + 200 * math.sin(ang), rail_y + 22 + 200 * math.cos(ang)
    bx, by = hx + 190 * math.sin(ang * 1.3), hy + 190 * math.cos(ang * 1.3)
    d.line((x0, rail_y + 22, hx, hy), fill=INK, width=3)
    d.rectangle((hx - 9, hy - 9, hx + 9, hy + 9), fill=GOLD)
    d.line((hx, hy, bx - 70, by), fill=ORANGE, width=4); d.line((hx, hy, bx + 70, by), fill=ORANGE, width=4)
    d.rectangle((bx - 110, by, bx + 110, by + 22), fill=TEAL)
    f, fb = font(24), font(24, True)
    d.text((60, 210), 'rope: measured', font=f, fill=INK)
    d.text((60, 400), 'sling: typed in', font=fb, fill=ORANGE); d.text((60, 432), 'by hand', font=fb, fill=ORANGE)
    d.text((870, 140), 'One swing takes', font=f, fill=GREY)
    d.text((870, 180), 'T = 2π √(L / g)', font=font(40, True), fill=INK)
    d.text((870, 240), 'L = rope + hook + sling', font=f, fill=GREY)
    if t > dur * 0.4:
        d.rounded_rectangle((850, 320, 1230, 500), 14, fill=PANEL)
        d.text((875, 340), 'typed:  0.5 m', font=f, fill=GREY); d.text((875, 380), 'real:    2.0 m', font=f, fill=INK)
        d.text((875, 430), 'timing wrong', font=fb, fill=ORANGE); d.text((875, 462), '→ 10 cm swing left', font=fb, fill=ORANGE)


COLS = ['swing', 'rate', 'trolley x', 'speed', 'rope', 'load', 'plan 1 s']


def table_card(im, d, t, dur):
    f, fs, fb = font(22), font(18), font(24, True)
    d.text((40, 40), 'Sensors the crane already has', font=fb, fill=INK)
    for i, s in enumerate(['rope angle', 'trolley encoder', 'hoist encoder', 'load cell', 'planned move']):
        d.text((50, 88 + 34 * i), '• ' + s, font=f, fill=GREY)
    d.text((40, 290), 'one row every 0.1 s', font=fb, fill=GOLD)
    x, y, cw = 40, 335, 90
    for j, c in enumerate(COLS): d.text((x + j * cw, y), c, font=fs, fill=TEAL)
    rng = np.random.default_rng(1); n = min(7, 1 + int(10 * t / dur))  # illustrative values; rows appear over time
    for i in range(n):
        for j, v in enumerate(rng.normal(0, 1, len(COLS))): d.text((x + j * cw, y + 32 + 28 * i), f'{v:+.2f}', font=fs, fill=INK)
    d.line((690, 440, 780, 440), fill=INK, width=4); d.polygon([(780, 428), (800, 440), (780, 452)], fill=INK)
    d.rounded_rectangle((810, 380, 980, 500), 16, fill=TEAL); d.text((838, 422), 'TabPFN', font=fb, fill=(255, 255, 255))
    if t > dur * 0.5:
        d.line((990, 440, 1030, 440), fill=INK, width=4); d.polygon([(1030, 428), (1050, 440), (1030, 452)], fill=INK)
        d.text((1060, 380), 'load in 1 s', font=fb, fill=INK)
        d.text((1060, 416), '+0.48 m', font=font(30, True), fill=TEAL); d.text((1060, 458), '90%: 0.44 – 0.52', font=fs, fill=GREY)


RESULTS = [('Industry anti-sway, wrong sling', 432, ORANGE), ('Slow and safe (40% speed)', 331, GREY),
           ('TabPFN chooses the anti-sway', 264, TEAL), ('Robust shaper (ZVD)', 205, SKY), ('Adaptive shaper, measured period', 187, SKY)]


def bench_card(im, d, t, dur):
    d.text((60, 36), 'Fair benchmark: 12 new loads, 5 seeds, all collision-free', font=font(28, True), fill=INK)
    d.text((60, 78), 'time to move all 12 loads (lower is better)', font=font(20), fill=GREY)
    grow = min(1, t / (dur * 0.4))
    for i, (name, s, col) in enumerate(RESULTS):
        y = 140 + 82 * i; bw = int(grow * s * 1.5)
        d.text((60, y + 10), name, font=font(22), fill=INK)
        d.rectangle((470, y, 470 + bw, y + 46), fill=col); d.text((482 + bw, y + 10), f'{s} s', font=font(22, True), fill=col)


def system_card(im, d, t, dur):
    """Proposed solution: physics controls the swing, TabPFN forecasts it and guards the set-down."""
    fb, f, fs = font(24, True), font(21), font(18)
    d.text((40, 30), 'Proposed system', font=font(30, True), fill=INK)

    def box(x, y, w, h, title, sub, col, show):
        if not show: return
        d.rounded_rectangle((x, y, x + w, y + h), 16, fill=PANEL, outline=col, width=3)
        d.text((x + 18, y + 16), title, font=fb, fill=col)
        for k, ln in enumerate(sub.split('\n')): d.text((x + 18, y + 54 + 26 * k), ln, font=fs, fill=GREY)

    def arrow(x0, y0, x1, y1, show):
        if not show: return
        d.line((x0, y0, x1, y1), fill=INK, width=3)
        a = math.atan2(y1 - y0, x1 - x0)
        d.polygon([(x1, y1), (x1 - 14 * math.cos(a - 0.4), y1 - 14 * math.sin(a - 0.4)), (x1 - 14 * math.cos(a + 0.4), y1 - 14 * math.sin(a + 0.4))], fill=INK)

    k = t / dur
    box(40, 230, 250, 150, 'Crane sensors', 'rope angle, encoders,\nload cell, planned move', SKY, True)
    box(400, 110, 360, 150, 'Adaptive anti-sway', 'physics, tuned to the\nmeasured swing period', INK, k > 0.12)
    box(400, 360, 360, 150, 'TabPFN forecast', 'load position in 1 s\nwith a 90% range', TEAL, k > 0.3)
    box(870, 110, 330, 150, 'Crane motion', 'smooth, swing cancelled', INK, k > 0.2)
    box(870, 360, 330, 150, 'Safety check', 'forecast outside the safe\nzone: warn or hold', GOLD, k > 0.45)
    arrow(290, 280, 400, 190, k > 0.12); arrow(760, 185, 870, 185, k > 0.2)
    arrow(290, 330, 400, 430, k > 0.3); arrow(760, 435, 870, 435, k > 0.45)
    if k > 0.6:
        d.text((40, 540), 'Physics controls the swing.  TabPFN predicts it and flags when the prediction is unsafe.', font=f, fill=INK)


def final_card(im, d, t, dur):
    centered(d, 200, 'TabPFN  →  predicts the swing, with a range', font(40, True), TEAL)
    centered(d, 270, 'Physics  →  controls it', font(40, True), INK)
    centered(d, 380, 'Limits: real data from a lab-scale crane; full-size results are simulation', font(21), GREY)
    centered(d, 414, 'Next: test the forecast and safety check on a full-size crane', font(21), GOLD)


TAKE = [('Observed', TEAL, 0.05, ['Forecast 1 s ahead', 'with a 90% range', '', 'followed the swing on', 'lab-crane data and', 'in simulation', '', 'new load: rows added,', 'no retraining']),
        ('What did not work', ORANGE, 0.33, ['Choosing the anti-sway', 'setting with TabPFN', '', 'a classical adaptive', 'controller is faster', '', 'so physics keeps', 'control']),
        ('What comes next', GOLD, 0.6, ['Test forecast + safety', 'check on a full-size', 'crane', '', 'Limits today: real data', 'is lab-scale; full-size', 'results are simulation'])]


def takeaways_card(im, d, t, dur):
    for i, (head, col, at, lines) in enumerate(TAKE):
        if t < dur * at: continue
        x = 60 + 400 * i
        d.rounded_rectangle((x, 60, x + 360, 560), 18, fill=PANEL, outline=col, width=3)
        d.text((x + 26, 86), head, font=font(30, True), fill=col)
        for k, ln in enumerate(lines): d.text((x + 26, 160 + 40 * k), ln, font=font(23), fill=INK)


def end_card(im, d, t, dur):
    centered(d, 170, 'Can a table steady a crane?', font(44, True), INK)
    centered(d, 240, 'github.com/Piranish/tabpfn-crane-antisway', font(26), GOLD)
    for i, s in enumerate(['Photos: Sclaferriere (2022), Alox (2021), CC BY-SA 4.0, Wikimedia Commons',
                           'Real lab-crane data: Nazarbayev University tower crane dataset, CC BY 4.0',
                           'TabPFN 3.5 by Prior Labs (non-commercial licence)  ·  simulation: MuJoCo  ·  voice: Piper TTS']):
        centered(d, 340 + 34 * i, s, font(19), GREY)


def dim(path, a=0.25):
    """Darkened full-frame photo as a background for a card."""
    bg = still(path, zoom=0.0, cover=True)
    def f(t, dur): return Image.blend(Image.new('RGB', (W, H), BG), bg(t, dur), a)
    return f


def over(base, draw_fn):
    def f(t, dur):
        im = base(t, dur); draw_fn(im, ImageDraw.Draw(im), t, dur); return im
    return f


# ---------- scenes: (strip label, strip line, narration, [(visual, share)], seconds if no narration) ----------

SCENES = [
    ('THE PROBLEM', 'Every start and stop makes a crane load swing like a pendulum',
     'In factories, overhead cranes carry heavy loads on ropes and slings. '
     'Every start and stop makes the load swing like a pendulum. '
     'Operators have to wait for it to settle, or risk hitting people and racks.',
     [(photo_lines(p('docs/img/real/crane_load_test.jpg'), 'Overhead cranes',
                   [('Heavy loads hang on a rope and slings', INK),
                    ('Every start and stop:\nthe load swings like a pendulum', GOLD),
                    ('Operators wait for it to settle,\nor it hits people and racks', ORANGE)]), 0.55),
      (still(p('docs/img/real/cranes_container_lift.jpg'), zoom=0.015, cover=True), 0.45)], None),
    ('THE PROJECT', 'A proposed forecast layer for crane anti-sway, using data the crane already records',
     "This project explores a proposed forecast layer for crane anti-sway. Can the crane's own sensor data predict the swing before it happens?",
     [(over(dim(p('docs/img/crane_scene.jpg'), 0.22), title_card), 1)], None),
    ('WHY ANTI-SWAY FAILS', 'Anti-sway needs the pendulum length, and the sling part is typed in by hand',
     'Anti-sway control can cancel the swing, but only if it knows the rope and sling length. '
     'The sling is typed in by hand. Get it wrong, and the load keeps swinging. '
     'Even on a real lab crane, the textbook pendulum is off in every run.',
     [(clip(p('results/clip_plain_swing.mp4'), start=1.5), 0.22), (card(pendulum_card), 0.33), (still(p('figures/antisway.png'), zoom=0.015), 0.25),
      (still(p('figures/real_crane_period.png'), zoom=0.015), 0.2)], None),
    ('STEP 1 · SENSE', "Every 0.1 s the crane's sensors become one row in a table",
     "Step one: every tenth of a second, the crane's sensors become one row in a table.",
     [(card(table_card), 1)], None),
    ('STEP 2 · PREDICT', 'TabPFN predicts the load 1 s ahead with a 90% range: no training, no sling length typed in',
     'Step two: TabPFN, an AI model that learns from the examples it is shown, predicts where the load will be '
     'one second ahead. Teal is TabPFN with its uncertainty range; orange is physics with the typed-in sling.',
     [(clip(p('results/clip_rope4.5_sling2.5_load0.5t_speed100.mp4'), start=1.0), 1)], None),
    ('STEP 3 · TEST IN SIMULATION', 'Right sling typed in: physics is slightly closer · wrong sling: physics drifts, TabPFN stays close',
     'Step three: the forecast was tested on a simulated crane across 81 settings. When the typed-in sling is right, physics is slightly closer. '
     'When it is wrong, the physics error grows to several centimetres, while TabPFN stays below one.',
     [(clip(p('results/mujoco_demo.mp4'), start=8.0, speed=1.6), 0.5), (still(p('figures/forecast_by_sling.png'), zoom=0.02), 0.5)], None),
    ('STEP 4 · TEST ON A REAL CRANE', 'Recorded lab-crane data: an unseen cable length · a new load added from 5 s of rows',
     'Step four: it was checked on recorded data from a real lab crane, on a cable length it had not seen. '
     'As rows of a new load were added to its table, its error kept falling, with no retraining.',
     [(still(p('figures/real_crane_adaptation.png'), zoom=0.03), 1)], None),
    ('STEP 5 · CLOSED LOOP', 'TabPFN choosing the anti-sway: a classical adaptive controller did better',
     'Step five: TabPFN was given the anti-sway choice in closed loop. It did better than a wrongly set controller, '
     'but a classical adaptive controller was faster. So TabPFN should not replace the controller.',
     [(clip(p('results/closed_loop.mp4'), start=0, speed=2.5), 0.35), (card(bench_card), 0.65)], None),
    ('THE PROPOSED SOLUTION', 'Physics controls the swing · TabPFN forecasts it and guards the set-down',
     'The proposed solution: an adaptive anti-sway controls the swing, and TabPFN runs alongside it, '
     'predicting the load one second ahead with an uncertainty range, to warn the operator or hold a set-down when the swing is not safe. '
     'Next, this needs testing on a full-size crane.',
     [(card(system_card), 0.72), (card(final_card), 0.28)], None),
    ('TAKEAWAYS', 'What was observed, what did not work, and what comes next',
     'In short: the forecast looks promising on simulation and on lab-crane data, choosing the anti-sway is better left to physics, and this is still work in progress.',
     [(card(takeaways_card), 1)], None),
    ('', '', '', [(card(end_card), 1)], 6.0),
]


def strip(img, label, line):
    if not label: return img
    d = ImageDraw.Draw(img); d.rectangle((0, AH, W, H), fill=(10, 16, 28))
    d.text((32, AH + 16), label, font=font(17, True), fill=SKY); d.text((32, AH + 44), line, font=font(24), fill=INK)
    return img


def tts(text, path):
    subprocess.run([sys.executable, '-m', 'piper', '-m', VOICE, '-f', path, '--length-scale', '0.92'],
                   input=text.encode(), check=True, capture_output=True)
    with wave.open(path) as w: return w.getnframes() / w.getframerate(), w.getparams(), w.readframes(w.getnframes())


def main():
    tmp = tempfile.mkdtemp(); ff = imageio_ffmpeg.get_ffmpeg_exe()
    silent, voice, out = os.path.join(tmp, 'video.mp4'), os.path.join(tmp, 'voice.wav'), p('results/explainer.mp4')
    plan, params, audio = [], None, []
    for i, (lab, line, text, vis, fixed) in enumerate(SCENES):
        if text:
            secs, prm, frames = tts(text, os.path.join(tmp, f's{i}.wav')); params = params or prm
            audio.append((LEAD, frames, TAIL)); dur = LEAD + secs + TAIL
        else:
            dur = fixed; audio.append((dur, b'', 0.0))
        plan.append((lab, line, vis, dur))
    rate, width = params.framerate, params.sampwidth * params.nchannels
    with wave.open(voice, 'wb') as w:
        w.setparams(params)
        for lead, frames, tail in audio:
            w.writeframes(b'\0' * (int(lead * rate) * width) + frames + b'\0' * (int(tail * rate) * width))

    wr = iio.get_writer(silent, fps=FPS, codec='libx264', quality=None, macro_block_size=8, ffmpeg_params=['-crf', '26', '-preset', 'medium'])
    total, prev, key, since = 0, None, None, 0
    for si, (lab, line, vis, dur) in enumerate(plan):
        n = round(dur * FPS); bounds = np.cumsum([0] + [sh for _, sh in vis]) / sum(sh for _, sh in vis)
        for k in range(n):
            frac = k / n; j = min(int(np.searchsorted(bounds, frac, side='right')) - 1, len(vis) - 1)
            img = strip(vis[j][0]((frac - bounds[j]) * dur, (bounds[j + 1] - bounds[j]) * dur), lab, line)
            if (si, j) != key: key, since, src = (si, j), 0, prev   # new shot: crossfade from the last frame shown
            if src is not None and since < XF: img = Image.blend(src, img, (since + 1) / XF)
            if si == len(plan) - 1 and n - k <= FPS: img = Image.blend(Image.new('RGB', (W, H)), img, (n - k) / FPS)  # fade out
            since += 1; prev = img; wr.append_data(np.asarray(img))
        total += n
    wr.close()
    with wave.open(voice) as w: asecs = w.getnframes() / w.getframerate()
    assert abs(asecs - total / FPS) < 0.2, (asecs, total / FPS)        # audio and video line up
    subprocess.run([ff, '-y', '-v', 'error', '-i', silent, '-i', voice,
                    '-filter_complex', f'[0:v]setpts=PTS/{SPEED}[v];[1:a]atempo={SPEED}[a]', '-map', '[v]', '-map', '[a]',
                    '-r', str(FPS), '-c:v', 'libx264', '-crf', '26', '-preset', 'medium', '-pix_fmt', 'yuv420p',
                    '-c:a', 'aac', '-b:a', '96k', '-shortest', '-movflags', '+faststart', out], check=True)
    print(f'wrote {out}  {total / FPS / SPEED:.1f} s  {os.path.getsize(out) / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
