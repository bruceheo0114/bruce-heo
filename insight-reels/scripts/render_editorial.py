"""Bruce Insight editorial reels: Pillow motion graphics + FFmpeg, local assets only.

No image/video/TTS generation service is called. Supply the actual ElevenLabs
voice track; --preview produces cover/contact sheet only and never a fake reel.
Usage: python render_editorial.py spec.json --out-dir out [--preview]
"""
import argparse
import bisect
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
BG, INK, GREEN = '#F3F1EB', '#17251F', '#23744C'
DEEP, MINT, LIGHT, WHITE = '#123D2B', '#B6E6B9', '#E4E9DE', '#FFFFFF'
MUTED, BORDER = '#58665C', '#D3DACF'
LAYOUTS = {'hook', 'compare', 'flow', 'stat', 'quote', 'question', 'point'}


def font_path(bold):
    env = os.getenv('BRUCE_FONT_BOLD' if bold else 'BRUCE_FONT_REGULAR')
    windows = Path(os.getenv('WINDIR', 'C:/Windows')) / 'Fonts'
    candidates = [env, '/home/user/fonts/Pretendard-' + ('ExtraBold' if bold else 'Bold') + '.otf',
                  '/usr/share/fonts/opentype/noto/NotoSansCJK-' + ('Bold' if bold else 'Regular') + '.ttc',
                  '/usr/share/fonts/truetype/nanum/NanumGothic' + ('Bold' if bold else '') + '.ttf',
                  str(windows / ('malgunbd.ttf' if bold else 'malgun.ttf'))]
    for p in candidates:
        if p and Path(p).is_file():
            return p
    raise RuntimeError('Korean font unavailable: set BRUCE_FONT_BOLD and BRUCE_FONT_REGULAR')


FONTS = {}
def font(size, bold=True):
    k = (int(size), bold)
    if k not in FONTS:
        FONTS[k] = ImageFont.truetype(font_path(bold), k[0])
    return FONTS[k]


def wrap(draw, text, f, width):
    lines = []
    for para in str(text or '').split('\n'):
        cur = ''
        for word in para.split():
            cand = (cur + ' ' + word).strip()
            if draw.textlength(cand, font=f) <= width:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            cur = ''
            for ch in word:
                if cur and draw.textlength(cur + ch, font=f) > width:
                    lines.append(cur)
                    cur = ch
                else:
                    cur += ch
        lines.append(cur)
    return [s for s in lines if s]


def fitted(draw, text, width, height, maximum, minimum=28, bold=True):
    for size in range(maximum, minimum - 1, -2):
        f = font(size, bold)
        lines = wrap(draw, text, f, width)
        step = round(size * 1.36)
        if step * len(lines) <= height:
            return f, lines, step
    raise ValueError(f'Text does not fit: {str(text)[:80]}')


def block(draw, text, x, y, width, height, maximum, color=INK, bold=True,
          minimum=28, center=False):
    if not text:
        return y
    f, lines, step = fitted(draw, text, width, height, maximum, minimum, bold)
    for line in lines:
        left = x + (width - draw.textlength(line, font=f)) / 2 if center else x
        draw.text((left, y), line, fill=color, font=f, anchor='lt')
        y += step
    return y


def rr(draw, box, fill, radius=32, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def background(spec):
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    d.ellipse((76, 200, 148, 272), fill=INK)
    d.text((111, 236), 'BR', font=font(28), fill=WHITE, anchor='mm')
    d.ellipse((135, 251, 145, 261), fill=MINT)
    d.text((168, 213), '브루스 인사이트', font=font(40), fill=INK, anchor='lt')
    d.line((76, 297, 920, 297), fill=BORDER, width=3)
    d.text((76, 1610), '맥락을 설계하는 일', font=font(30), fill=MUTED, anchor='lt')
    return im


def item_parts(item):
    if isinstance(item, str):
        return item, ''
    return item.get('title', ''), item.get('detail', '')


def scene_image(spec, scene, bg, first=False):
    im = bg.copy()
    d = ImageDraw.Draw(im)
    layout = scene['layout']
    label = scene.get('label', '')
    title = scene.get('headline') or spec.get('title') or ''
    detail = scene.get('detail', '')
    items = scene.get('items') or []
    if layout in ('hook', 'question', 'quote'):
        rr(d, (76, 350, 920, 1280), DEEP, 44)
        x, width = 124, 748
        if label:
            block(d, label, x, 404, width, 90, 37, MINT)
        if layout == 'quote':
            d.text((x, 478), '“', font=font(145), fill=MINT, anchor='lt')
            block(d, title, x, 630, width, 420, 82, WHITE, minimum=40)
            block(d, detail, x, 1120, width, 92, 37, MINT, bold=False)
        else:
            # First frame is also the cover. The complete hook is on screen at t=0.
            block(d, title, x, 540, width, 430, 106, WHITE, minimum=48)
            if detail:
                d.line((x, 1030, x+110, 1030), fill=MINT, width=10)
                block(d, detail, x, 1080, width, 135, 42, MINT, bold=False)
    else:
        if label:
            block(d, label, 76, 337, 844, 64, 34, GREEN)
        block(d, title, 76, 415, 844, 230, 77, INK, minimum=40)
        if layout == 'compare':
            if len(items) != 2:
                raise ValueError('compare requires exactly 2 items')
            for i, item in enumerate(items):
                x = 76 + i * 430
                color = LIGHT if i == 0 else DEEP
                fg = INK if i == 0 else WHITE
                rr(d, (x, 675, x+414, 1185), color, 35)
                t, b = item_parts(item)
                block(d, t, x+28, 724, 358, 188, 58, fg, minimum=32)
                d.line((x+28, 924, x+112, 924), fill=GREEN if i == 0 else MINT, width=7)
                block(d, b, x+28, 964, 358, 165, 39, fg, bold=False, minimum=27)
        elif layout == 'flow':
            if not 2 <= len(items) <= 3:
                raise ValueError('flow requires 2 or 3 items')
            for i, item in enumerate(items):
                y = 650 + i*195
                t, b = item_parts(item)
                rr(d, (76, y, 920, y+166), WHITE, 27, BORDER, 2)
                d.ellipse((110, y+51, 174, y+115), fill=GREEN)
                d.text((142, y+83), str(i+1), font=font(34), fill=WHITE, anchor='mm')
                block(d, t, 202, y+22, 675, 75, 47, INK, minimum=32)
                block(d, b, 202, y+94, 675, 50, 32, MUTED, bold=False, minimum=24)
                if i < len(items)-1:
                    d.line((142, y+166, 142, y+192), fill=GREEN, width=5)
        elif layout == 'stat':
            rr(d, (76, 690, 920, 1185), DEEP, 44)
            value = scene.get('value')
            if value is None or not scene.get('source'):
                raise ValueError('stat requires value and source')
            block(d, value, 126, 768, 744, 245, 165, MINT, minimum=54)
            block(d, detail, 126, 1010, 744, 125, 42, WHITE, minimum=26)
            block(d, scene['source'], 76, 1210, 844, 66, 27, MUTED, bold=False, minimum=21)
        else:  # point: one clear takeaway, no invented evidence or decorative metrics
            rr(d, (76, 675, 920, 1185), GREEN, 44)
            block(d, detail or (item_parts(items[0])[0] if items else ''), 126, 755,
                  744, 350, 76, WHITE, minimum=37)
    return im


def validate(spec):
    scenes = spec.get('scenes') or []
    if not 4 <= len(scenes) <= 8 or scenes[0].get('layout') != 'hook':
        raise ValueError('Use 4–8 scenes beginning with hook')
    prev = 0.0
    for s in scenes:
        start, end = float(s['start']), float(s['end'])
        if abs(start-prev) > 0.03 or end <= start or s.get('layout') not in LAYOUTS:
            raise ValueError('Scenes must be continuous, ordered and valid')
        if not s.get('headline'):
            raise ValueError('Every scene needs a headline')
        prev = end
    if not 15 <= prev <= 45 or float(scenes[0]['end']) > 3.01:
        raise ValueError('Duration 15–45 s; hook max 3 s')
    caps = spec.get('captions') or []
    if not caps or abs(float(caps[0]['start'])) > .03:
        raise ValueError('First caption must start at t=0')
    last = -0.01
    for c in caps:
        a,b = float(c['start']),float(c['end'])
        if a < last-0.01 or b <= a or b > prev+0.01 or not c.get('text'):
            raise ValueError('Invalid caption interval or empty caption')
        last = b
    return scenes, caps, prev


class Renderer:
    def __init__(self, spec):
        self.scenes, self.caps, self.total = validate(spec)
        bg = background(spec)
        self.images = [scene_image(spec,s,bg,i==0) for i,s in enumerate(self.scenes)]
        self.cstarts = [float(c['start']) for c in self.caps]
        self.starts = [float(s['start']) for s in self.scenes]
        self.cimages = []
        for c in self.caps:
            card = Image.new('RGB', (844, 200), INK)
            d = ImageDraw.Draw(card)
            f, lines, step = fitted(d, c['text'], 768, 160, 53, 30)
            y = max(22, (200-len(lines)*step)//2)
            for line in lines:
                d.text(((844-d.textlength(line,font=f))/2,y),line,font=f,fill=WHITE,anchor='lt')
                y += step
            self.cimages.append(card)

    def at(self, t):
        si = max(0, bisect.bisect_right(self.starts, t)-1)
        s = self.scenes[si]
        rel = t - float(s['start'])
        im = self.images[si].copy()
        if si and rel < .22:
            # Quick crossfade; the hook itself always opens without a fade.
            alpha = min(1, max(0, rel/.22))
            im = Image.blend(self.images[si-1], im, alpha)
        d = ImageDraw.Draw(im)
        # Motion has semantic purpose: progression through a sequence, attention
        # shifting across the two alternatives, and the opening focal underline.
        # The actual claims remain readable even if the viewer pauses the clip.
        length = float(s['end'])-float(s['start'])
        if s['layout'] in ('hook','question'):
            grow = 1-(1-min(1,max(0,rel/.85)))**3
            if grow:
                rr(d,(124,1008,124+min(620,160+460*grow),1020),MINT,6)
        elif s['layout']=='compare' and rel>=.25:
            active=0 if rel < length*.47 else 1
            x=76+430*active
            d.rounded_rectangle((x+3,678,x+411,1182),radius=33,outline=GREEN if active==0 else MINT,width=7)
        elif s['layout']=='flow' and rel>=.2:
            n=len(s['items'])
            active=min(n-1,int(max(0,rel-.25)/(max(.5,length-.25)/n)))
            y=650+195*active
            d.rounded_rectangle((79,y+3,917,y+163),radius=26,outline=GREEN,width=6)
        elif s['layout']=='point' and rel>=.2:
            grow=min(1,(rel-.2)/.8)
            if grow:
                rr(d,(126,1128,126+650*grow,1140),MINT,6)
        rr(d, (76, 1308, 920, 1322), BORDER, 7)
        progress = min(1, max(0, t/self.total))
        if progress:
            rr(d, (76, 1308, 76+844*progress, 1322), GREEN, 7)
        ci = bisect.bisect_right(self.cstarts,t)-1
        if ci >= 0 and t < float(self.caps[ci]['end']):
            im.paste(self.cimages[ci],(76,1360))
        return im

    def preview(self, out):
        self.at(0).save(out/'cover.jpg',quality=95)
        samples = sorted(set([0,1,2.99]+[min(self.total-.04,float(s['start'])+.65) for s in self.scenes[1:]]))
        tw,th=216,384
        rows=math.ceil(len(samples)/4)
        sheet=Image.new('RGB',(4*tw,rows*(th+26)),WHITE)
        d=ImageDraw.Draw(sheet)
        for i,t in enumerate(samples):
            x,y=(i%4)*tw,(i//4)*(th+26)
            sheet.paste(self.at(t).resize((tw,th),Image.Resampling.LANCZOS),(x,y))
            d.text((x+7,y+th+4),f'{t:.2f}s',font=font(15,False),fill=INK)
        sheet.save(out/'qa.jpg',quality=94)


def find_ffmpeg():
    path=os.getenv('FFMPEG_BINARY') or shutil.which('ffmpeg')
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise RuntimeError('FFmpeg unavailable; install FFmpeg or imageio-ffmpeg in the execution environment')


def resolve_local(base, path):
    if not path or '://' in str(path):
        raise ValueError('Use a real local audio file; remote URLs are not accepted')
    p=(base/str(path)).resolve()
    if not p.is_file() or not p.stat().st_size:
        raise FileNotFoundError(p)
    return p


def media_duration(ffmpeg, p):
    r=subprocess.run([ffmpeg,'-hide_banner','-i',str(p)],capture_output=True,text=True,encoding='utf-8',errors='replace')
    m=re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)',r.stderr)
    if not m or 'Audio:' not in r.stderr:
        raise ValueError(f'Cannot read audio duration: {p.name}')
    return int(m[1])*3600+int(m[2])*60+float(m[3])


def render_video(spec, renderer, base, out):
    ffmpeg=find_ffmpeg()
    voice=resolve_local(base,spec.get('audio'))
    duration=media_duration(ffmpeg,voice)
    total=renderer.total
    if duration > total+.08 or duration < total-4.0:
        raise ValueError(f'Align scenes to actual narration ({duration:.2f}s) + outro (max 4s)')
    cmd=[ffmpeg,'-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}',
         '-r',str(FPS),'-i','pipe:0','-i',str(voice)]
    if spec.get('bgm'):
        # Existing channel audio only; never generate music or effects here.
        bgm=resolve_local(base,spec['bgm'])
        cmd+=['-stream_loop','-1','-ss',str(float(spec.get('bgm_start',0))),'-i',str(bgm),
              '-filter_complex','[1:a]aresample=48000,loudnorm=I=-14:TP=-1.5:LRA=11,apad[voice];'
              '[2:a]aresample=48000,volume=0.075[bg];[voice][bg]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.9[a]',
              '-map','0:v','-map','[a]']
    else:
        cmd+=['-map','0:v','-map','1:a','-af','loudnorm=I=-14:TP=-1.5:LRA=11,apad']
    tmp=out/'out.partial.mp4'
    cmd+=['-t',f'{total:.3f}','-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p',
          '-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',str(tmp)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for i in range(math.ceil(total*FPS)):
            proc.stdin.write(renderer.at(i/FPS).tobytes())
        proc.stdin.close()
        if proc.wait()!=0 or not tmp.is_file() or not tmp.stat().st_size:
            raise RuntimeError('FFmpeg rendering failed')
        tmp.replace(out/'out.mp4')
    except BaseException:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if tmp.exists():
            tmp.unlink()
        raise


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('spec',type=Path)
    ap.add_argument('--out-dir',type=Path,required=True)
    ap.add_argument('--preview',action='store_true')
    args=ap.parse_args()
    spec=json.loads(args.spec.read_text(encoding='utf-8-sig'))
    args.out_dir.mkdir(parents=True,exist_ok=True)
    renderer=Renderer(spec)
    renderer.preview(args.out_dir)
    if not args.preview:
        render_video(spec,renderer,args.spec.resolve().parent,args.out_dir)
    print('Preview only (no video)' if args.preview else 'Rendered actual narration MP4',args.out_dir)


if __name__=='__main__':
    main()
