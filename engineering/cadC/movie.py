from pathlib import Path
import csv,subprocess,shutil,hashlib
from PIL import Image,ImageDraw,ImageFont
import imageio_ffmpeg
root=Path(__file__).resolve().parent; cap=root/'views_NeedleMini'
out=root.parents[1]/'outputs'/'验收证据'
out.mkdir(parents=True,exist_ok=True)
exe=shutil.which('ffmpeg') or imageio_ffmpeg.get_ffmpeg_exe()
font=lambda n:ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',n)
ff=[font(17),font(23),font(31)]
for key in ['CCD_LINE','ANALOG_VIDEO']:
 rows=list(csv.DictReader((cap/(key+'_scan.csv')).open(encoding='utf-8-sig')))
 assert len(rows)==137 and not any(int(r['interferences']) for r in rows)
 assert max(float(r['ideal_err']) for r in rows)<.45
 shutil.copyfile(cap/(key+'_scan.csv'),out/(key+'-SW联动.csv'))
 shutil.copyfile(root/(key+'_envelope.csv'),out/(key+'-投影.csv'))
 shutil.copyfile(root/(key+'_gap.csv'),out/(key+'-非配合间隙.csv'))
 video=out/(key+'-SW联动.mp4')
 with subprocess.Popen([exe,'-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-r','8','-s','1400x1000','-i','-','-an','-c:v','libx264','-crf','16','-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(video)],stdin=subprocess.PIPE) as proc:
  for row in rows:
   deg=float(row['command_inner_deg'])
   if deg%2:continue
   img=Image.open(cap/(key+'_'+row['index'].zfill(3)+'.bmp')).convert('RGB')
   d=ImageDraw.Draw(img)
   d.rectangle((0,0,1399,78),'#102332')
   d.text((28,18),'NEEDLE MINI   /   机械转向实测',font=ff[2],fill='white')
   d.text((1367,23),key+'    ·    SOLIDWORKS 2026   /   REV C',font=ff[1],anchor='ra',fill='#79e1cc')
   d.rectangle((0,900,1399,999),'#102332')
   for x,title,k in [(30,'舵机输出轴','horn_deg'),(315,'左前轮','wheel_L'),(595,'右前轮','wheel_R'),(880,'外轮理论偏差','ideal_err')]:
    d.text((x,913),title,font=ff[0],fill='#b3c9d4')
    val=float(row[k])
    d.text((x,942),f'{(val if abs(val)>.0001 else 0):.3f}°',font=ff[2],fill='#f4f9ff')
   d.text((1367,913),'实体干涉',font=ff[0],anchor='ra',fill='#b3c9d4')
   d.text((1367,942),row['interferences']+' 处',font=ff[2],anchor='ra',fill='#79e1cc')
   for _ in range(7 if not deg or abs(deg)==32 else 1):proc.stdin.write(img.tobytes())
  proc.stdin.close()
  if proc.wait()!=0:raise RuntimeError(key)
 print(video.name,video.stat().st_size)

