using System;
using System.Threading.Tasks;
namespace Needle {
// Samples use the same occluding surfaces as the distance sensors. No renderer labels or race state.
public sealed class Vision {
 readonly CameraSpec spec;
 readonly Device device;
 readonly BodySpec body;
 readonly Optics scene;
 readonly Rand rand;
 readonly int w,h;
 readonly double[] dirsX,dirsY,idir;
 readonly Optics.Exposure[][] buffers;
 readonly int[] bright;
 readonly int workers;
 readonly double[] jitter;
 readonly ParallelOptions options;
 public int fields,lines,completed;
 public int saturation;
 public byte[] image,rgb;
 public double first=-1;
 public bool hasFirst=false;
 public const int Lead=32,Active=1500,Trail=14,LineTotal=1546,PalLength=1728,PalStart=284,PalVideo=1404;
 public Vision(Config c,Device d,Optics optics,Rand rng) {
  spec=c.camera;scene=optics;device=d;body=c.car;rand=rng;
  w=spec.Line?(spec.shortLine?128:Active):320;h=spec.Line?1:240;
  dirsX=new double[w*h];dirsY=new double[w*h];idir=new double[w*h];workers=spec.Line?1:Math.Min(8,Math.Max(1,Environment.ProcessorCount/2));
  buffers=new Optics.Exposure[workers][];bright=new int[workers];jitter=new double[w*h];
  for(int k=0;k<workers;k++){
   buffers[k]=new Optics.Exposure[5];
   for(int j=0;j<5;j++)buffers[k][j]=new Optics.Exposure();
  }
  options=new ParallelOptions{MaxDegreeOfParallelism=workers};
  double focal=.5*w/Math.Tan(spec.fov*Num.Rad*.5);
  for(int i=0;i<w*h;i++){
    double dx=(i%w+.5-w*.5)/focal,dy=(h*.5-.5-(i/w))/focal;
    double k=1+spec.distort*(dx*dx+dy*dy);
    dirsX[i]=-dx*k;dirsY[i]=dy*k;idir[i]=1/Math.Sqrt(1+k*k*(dx*dx+dy*dy));
  }
 }
 public void Reset(){hasFirst=false;first=-1;image=null;rgb=null;}
 // Decimate the paired fields, so field timing, field of view, waveform and
 // the legacy thumbnail remain independent of the controller's output size.
 static byte[] Raster(byte[] input,int width,int channels){
  if(input==null||width==320)return input;
  int factor=320/width,area=factor*factor,height=240/factor;
  byte[] t=new byte[width*height*channels];
  int dest=0;
  for(int y=0;y<height;y++)for(int x=0;x<width;x++)for(int c=0;c<channels;c++){
   int sum=0,start=(y*320+x)*factor*channels+c;
   for(int j=0;j<factor;j++,start+=320*channels)
     for(int i=0;i<factor;i++)sum+=input[start+i*channels];
   t[dest++]=(byte)((sum+area/2)/area);
  }
  return t;
 }
 static byte B(double value){return value>=254.5?(byte)255:value<=.5?(byte)0:(byte)(value+.5);}
 static int Luma(int r,int g,int b){return (77*r+150*g+29*b+128)>>8;}
 public static double[] SyncClock(int field){
   // Field offset relative to start of frame, line duration, sync pulse, rear blank,
   // active window, front porch, half-line vertical equalizing/broad/equalizing counts.
   return new[]{field==0?0:540000.0,1728,127,157,1404,40,5,5,5};
 }
 public static byte[] PalSync(int half) {
   int period=half<15?864:1728;
   int low=half<5||half>=10&&half<15?64:half<10?737:127;
   byte[] b=new byte[period];for(int i=low;i<period;i++)b[i]=76;
   return b;
 }
 // Representative 64 us composite scan at the capture clock (0-1 V -> 0-255).
 // Other lines use an equivalent sampled Y/C transfer, not a transistor-level TV decoder.
 byte[] PalWave(int row) {
  byte[] trace=PalSync(16);
  const double omega=2*Math.PI*4433618.75/27000000;
  for(int i=152;i<213;i++)trace[i]=B(76+36*Math.Sin(omega*i+Math.PI*.75));
  for(int i=0;i<PalVideo;i++){
    int ix=i*w/PalVideo+w*row;
    double y=image[ix],signal=76+.7*y;
    if(rgb!=null){
      double u=(rgb[ix*3+2]-y)*.492,v=(rgb[ix*3]-y)*.877;
      signal+=.7*(u*Math.Sin(omega*(i+PalStart))+v*(row%2==0?1:-1)*Math.Cos(omega*(i+PalStart)));
    }
    trace[i+PalStart]=B(signal);
   }
   return trace;
 }
 double Shutter {get{return spec.Integration*spec.blur;}}
 int Taps {get{return Shutter<=1e-10?1:spec.Line||Shutter>.002?5:3;}}
 int RenderRow(Car car,int row,double gain,double offset,double noise,double center,Optics.Exposure[] moments){
   int clipped=0,index=row*w,steps=Taps;
   double span=Shutter;
   // Midpoint quadrature of a box shutter. Integrate light before ADC saturation
   // and read noise. The reference sample is the midpoint of the exposure.
   center=Math.Min(center,-span*.5);
   for(int k=0;k<steps;k++){
     double dt=center+((k+.5)/steps-.5)*span;
     scene.At(moments[k],car,body,device,dt);
   }
   for(int i=0;i<w;i++){
    double a=dirsX[i+index],b=dirsY[i+index],c=idir[i+index];
    double R=0,G=0,Bb=0;
    for(int k=0;k<steps;k++){
     var pose=moments[k];
     var m=pose.camera;
     var f=m.axes.x;var l=m.axes.y;var u=m.axes.z;
     V3 dir=new V3((f.x+a*l.x+b*u.x)*c,(f.y+a*l.y+b*u.y)*c,(f.z+a*l.z+b*u.z)*c);
     Hit hit=scene.Cast(m.origin,dir,8,pose.posts);
     double shade=hit.surface==Surface.Column||hit.surface==Surface.Gate?.72+.28*hit.cos:1;
     int rgb0=hit.color;
     R+=(rgb0>>16)*shade;G+=((rgb0>>8)&255)*shade;Bb+=(rgb0&255)*shade;
    }
    double factor=gain/steps,delta=offset+(noise>0?jitter[index+i]:0);
    int red=B(R*factor+delta),green=B(G*factor+delta),blue=B(Bb*factor+delta);
    if(red==255||green==255||blue==255)clipped++;
    int y=Luma(red,green,blue);
    if(rgb!=null){
      int q=(index+i)*3;
      int u8=B(128+.564*(blue-y)),v8=B(128+.713*(red-y));
      rgb[q]=B(y+1.403*(v8-128));rgb[q+1]=B(y-.344*(u8-128)-.714*(v8-128));rgb[q+2]=B(y+1.773*(u8-128));
    }
    // Luminance transfer through black clamp, unsigned ADC and sync separation.
    image[index+i]=spec.Line?(byte)y:B((B(76+.7*y)-76)/.7);
   }
   return clipped;
 }
 public Observation Acquire(Car car,double now,double light,double drift,bool fault){
   bool line=spec.Line;
   int parity=line?0:(int)Math.Round(now*50-1)&1;
   if(!line)fields++;
   if(fault){Reset();return null;}
   if(parity==0){
      image=new byte[w*h];rgb=spec.rgb&&!line?new byte[3*w*h]:null;first=now;
      saturation=0;
   }else if(!hasFirst||Math.Abs(now-first-.02)>.00001){Reset();return null;}
   double gain=spec.exposure*light*spec.contrast*device.gain;
   double offset=128*(1-spec.contrast)+device.bias+drift;
   // Precompute noise in sensor row order so parallelism cannot change the seed stream.
   if(device.noise>0)for(int row=parity;row<h;row+=2)
    for(int i=0;i<w;i++)jitter[row*w+i]=device.noise*rand.N();
   if(line){
     double dt=-.5*spec.Integration;
     if(spec.shortLine)gain*=spec.Integration/.005;
     saturation=RenderRow(car,0,gain,offset,device.noise,dt,buffers[0]);lines++;
   }else{
     // Only pure value snapshots and sensor buffers are touched on these workers.
     // Interleaved rows share the load on frames that show mostly floor or sky.
     Parallel.For(0,workers,options,k=>{
      int clipped=0;
      for(int row=parity+2*k;row<h;row+=2*workers){
       double dt=-.020+.0016+row/240.0*.01664;
       clipped+=RenderRow(car,row,gain,offset,device.noise,dt,buffers[k]);
      }
      bright[k]=clipped;
     });
     for(int k=0;k<workers;k++)saturation+=bright[k];
     lines+=h/2;
   }

   if(!line&&parity==0){hasFirst=true;return null;}
   byte[] raw;
   if(line){
    raw=new byte[spec.shortLine?128:LineTotal];
    Array.Copy(image,0,raw,spec.shortLine?0:Lead,w); // dark reference and dummy clocks are outside the effective line
   }else raw=PalWave(120);
   completed++;
   int width=line?w:spec.palWidth,height=line?h:width*3/4;
   byte[] tiny=line?null:Raster(image,80,1);
   var z=new Observation{width=width,height=height,pixels=line?image:width==80?tiny:Raster(image,width,1),
    colors=line?null:Raster(rgb,width,3),raw=raw,preview=tiny,
    palSource=line?null:image,palColorSource=line?null:rgb,
    encoding=line?(spec.shortLine?"TSL_Y8":"CCD_Y8"):"PAL_Y8",valid=true,status="ok",
    data=new double[]{width,height,saturation,completed,fields},
    aux=line?new double[]{spec.clockHz,spec.driveHz,now-spec.Integration,now,now+spec.ReadClocks/spec.clockHz,spec.shortLine?0:Lead,w,spec.shortLine?0:Trail,spec.shortLine?2.0:1.0,Shutter,Taps}:
      new double[]{spec.clockHz,spec.driveHz,first-.02,first,now,625,50,25,PalLength,PalStart,PalVideo,0,1,Shutter,Taps},
    quality=new[]{saturation>0?1:0}};
   Reset();return z;
 }
 // Reuse the same delivered field pair. Never enlarge an already decimated frame.
 public static void ResizePal(Observation o,int width){
   if(o==null||o.palSource==null||o.width==width)return;
   o.pixels=width==80?o.preview:Raster(o.palSource,width,1);
   o.colors=Raster(o.palColorSource,width,3);
   o.data[0]=o.width=width;o.data[1]=o.height=width*3/4;
   o.image=o.rgb="";
 }
 public static void Pack(Observation o,bool full){
   if(o.pixels==null)return;
   if(o.image.Length==0)o.image=Convert.ToBase64String(o.pixels);
   if(o.preview!=null&&o.tiny.Length==0)o.tiny=Convert.ToBase64String(o.preview);
   if(o.raw!=null&&o.wave.Length==0)o.wave=Convert.ToBase64String(o.raw);
   if(full&&o.colors!=null&&o.rgb.Length==0)o.rgb=Convert.ToBase64String(o.colors);
 }
}
}
