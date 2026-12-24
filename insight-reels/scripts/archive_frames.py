"""채널 기존 릴스(media/<D>.mp4)에서 실사 패널(1080x810, y=500)을 꺼내는 도구 — cinematic V2 파일럿용.
외부 호출 없음(로컬 FFmpeg). references/ 폴더(타사 캡처)와 Higgsfield CDN 은 쓰지 않는다.
  python3 archive_frames.py sheet OUT_DIR [--step 2.5]   # 편마다 띠 이미지 + 합본(라벨 없는 시각 찾기용)
  python3 archive_frames.py grab DATE SEC OUT.png        # 패널 정지 프레임
  python3 archive_frames.py clip DATE T0 T1 OUT.mp4      # 패널 구간(원래 움직이는 생성 클립 구간만 '움직임'으로 표기)
"""
import glob, os, subprocess, sys
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); MEDIA = os.path.join(HERE, '..', 'media')
CROP = 'crop=1080:810:0:500'
def ff(*a): subprocess.run(['ffmpeg', '-v', 'error', '-y', *a], check=True)
def src(d): return os.path.join(MEDIA, f'{d}.mp4')
cmd = sys.argv[1] if len(sys.argv) > 1 else ''
if cmd == 'sheet':
    out = sys.argv[2]; step = float(sys.argv[4]) if '--step' in sys.argv else 2.5
    os.makedirs(out, exist_ok=True); strips = []
    for f in sorted(glob.glob(os.path.join(MEDIA, '20??-??-??.mp4'))):
        d = os.path.basename(f)[:-4]; p = os.path.join(out, d + '.jpg')
        ff('-i', f, '-vf', f'fps=1/{step},{CROP},scale=180:-1,tile=18x1', '-frames:v', '1', p); strips.append((d, p))
    for k in range(0, len(strips), 12):
        g = strips[k:k + 12]; ims = [Image.open(p) for _, p in g]
        sheet = Image.new('RGB', (max(i.width for i in ims) + 110, sum(i.height + 4 for i in ims)), 'white')
        dr = ImageDraw.Draw(sheet); y = 0
        for (d, _), im in zip(g, ims):
            dr.text((4, y + 55), d[5:], fill='black'); sheet.paste(im, (110, y)); y += im.height + 4
        sheet.save(os.path.join(out, f'sheet{k // 12}.jpg'), quality=85)
    print(f'칸 = {step}초 간격(0초부터). 라벨 없는 칸의 시각을 grab 으로 꺼낸 뒤 원본 크기로 다시 확인한다.')
elif cmd == 'grab':
    ff('-ss', sys.argv[3], '-i', src(sys.argv[2]), '-frames:v', '1', '-vf', CROP, sys.argv[4])
elif cmd == 'clip':
    t0, t1 = float(sys.argv[3]), float(sys.argv[4])
    ff('-ss', str(t0), '-t', f'{t1 - t0:.2f}', '-i', src(sys.argv[2]), '-an', '-vf', CROP, '-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p', sys.argv[5])
else:
    print(__doc__)
