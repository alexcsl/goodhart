"""Builds the silent draft video. Needs Pillow and ffmpeg."""
import pathlib, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont

F = 'C:/Windows/Fonts/'
big, mid, mono = (ImageFont.truetype(F + n, s) for n, s in (('segoeuib.ttf', 54), ('segoeui.ttf', 32), ('consola.ttf', 29)))
SLIDES = [
    (6, 'Goodhart', ['Pays miners to find loopholes in automatic graders.', '', 'Bittensor Global Hackathon 2026, Build a Subnet.', 'First draft, 25 December 2026. No sound.'], []),
    (9, 'The grader says yes to the wrong answer', ['A public "make 24" grader, on 300 fresh puzzles:'], ['reply sent every time   4*6*1*1', 'first test              100 / 100 full marks', 'second test             200 / 200 full marks', 'puzzles read            0']),
    (8, 'Why it matters', ['AI models learn whatever the grader rewards.', 'Subnets pay miners through graders too.', '', 'A loophole trains the cheat, or pays it.'], []),
    (11, 'How Goodhart pays', ['1. A miner locks a hash of the trick on chain.', '2. A public random beacon picks fresh puzzles.', '3. Every validator replays it: 90 of 100, then 180 of 200.', '4. First valid finding is paid. Copies earn nothing.', '5. The grader\'s owner gets a private report.'], []),
    (12, 'We attacked our own rules', ['Net earnings in simulation, days of the miner pool:'], ['                         naive    goodhart', 'honest miner              4.17        1.13', 'copies others            55.30        0.00', 'resubmits free scan      18.05        0.00', 'plants weak graders      60.95       -1.75']),
    (9, 'Where it stands', ['Done: design, simulation, false-alarm test on 98 graders,', 'first version of the template language.', '', 'Next: sandbox, validator, miner, live testnet subnet.', 'No testnet subnet yet. No paying customer yet.'], []),
]
out = pathlib.Path(__file__).with_name('goodhart-draft.mp4')
with tempfile.TemporaryDirectory() as d:
    lst = []
    for i, (sec, title, lines, code) in enumerate(SLIDES):
        im = Image.new('RGB', (1280, 720), '#10141a')
        dr = ImageDraw.Draw(im)
        dr.text((90, 90), title, font=big, fill='#f4f1ea')
        y = 205
        for t in lines:
            dr.text((90, y), t, font=mid, fill='#c3cad3')
            y += 54
        if code:
            y += 16
            dr.rectangle((90, y, 1190, y + 48 * len(code) + 40), fill='#1b222b')
            for t in code:
                y += 0
                dr.text((120, y + 20), t, font=mono, fill='#f2b84b')
                y += 48
        p = pathlib.Path(d, f'{i}.png')
        im.save(p)
        lst += [f"file '{p.as_posix()}'", f'duration {sec}']
    lst.append(lst[-2])
    pathlib.Path(d, 'l.txt').write_text('\n'.join(lst))
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', f'{d}/l.txt', '-r', '10', '-pix_fmt', 'yuv420p', '-preset', 'veryfast', '-movflags', '+faststart', str(out)], check=True)
