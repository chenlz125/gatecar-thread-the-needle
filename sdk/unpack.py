"""Decode a measurements ZIP into a long CSV and optional PGM/PPM frames. Python 3.9+."""
import argparse,csv,gzip,hashlib,json,re,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from needle import frames

def decode(archive,out,images=False,channel=None):
    out=Path(out)
    with zipfile.ZipFile(archive) as z:
        files=sorted(n for n in z.namelist() if re.fullmatch(r'\d{5,}\.samples\.gz',n))
        if not files:raise ValueError('Missing NMF1 sample streams')
        out.mkdir(parents=True,exist_ok=False)
        with (out/'channels.csv').open('w',newline='',encoding='utf-8-sig') as dest:
            table=csv.writer(dest)
            table.writerow(['tick','t_s','device','kind','seq','fresh','valid','status','age_ms','sample_s','delivery_s','n_x','n_y','values','quality','aux','image','sha256','wave'])
            previous={}
            count=0
            for entry in files:
                with z.open(entry) as raw,gzip.GzipFile(fileobj=raw) as stream:
                    for f in frames(stream):
                        for k,s in f['ports'].items():
                            if channel and k!=channel:continue
                            if not re.fullmatch('[A-Za-z0-9_-]{1,48}',k):raise ValueError('Invalid channel ID')
                            label=(s['seq'],s['valid'],s['status'])
                            if previous.get(k)==label:continue
                            previous[k]=label
                            def save(suffix,data):
                                name=f"images/{k}_{f['tick']:07d}{suffix}"
                                if images:
                                    (out/'images').mkdir(exist_ok=True)
                                    (out/name).write_bytes(data)
                                    return name
                                return ''
                            path=sha=wave=''
                            if s['image'] and s['fresh']:
                                rgb=bool(s['rgb'])
                                pixels=s['rgb'] if rgb else s['image']
                                if len(pixels)!=s['width']*s['height']*(3 if rgb else 1):raise ValueError('Raster size')
                                header="P6" if rgb else "P5"
                                buf=f"{header}\n{s['width']} {s['height']}\n255\n".encode()+pixels
                                path=save('.ppm' if rgb else '.pgm',buf)
                                sha=hashlib.sha256(buf).hexdigest()
                                if rgb:save('-gray.pgm',f"P5\n{s['width']} {s['height']}\n255\n".encode()+s['image'])
                                if s['wave']:wave=save('.wave.bin',s['wave'])
                                if s['tiny']:save('-80x60.pgm',b'P5\n80 60\n255\n'+s['tiny'])
                            table.writerow([f['tick'],f['time_s'],k,s['kind'],s['seq'],int(s['fresh']),int(s['valid']),s['status'],s['age_ms'],
                                s['sample_s'],s['delivery_s'],s['width'],s['height']]+[json.dumps(s[q],separators=(',',':')) for q in ('data','quality','aux')]+[path,sha,wave])
                            count+=1
        print(count,'delivered samples or validity transitions ->',out/'channels.csv')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('output',type=Path,help='new output directory')
    parser.add_argument('--images',action='store_true',help='save image and waveform files (may require significant disk space)')
    parser.add_argument('--id',help='decode a specific device')
    args=parser.parse_args()
    decode(args.archive,args.output,args.images,args.id)

