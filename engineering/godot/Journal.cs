using System;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
namespace Needle {
// The wire format contains only fields. Preview pixels travel as packed image strings.
public static class Json {
 static readonly System.Text.Json.JsonSerializerOptions Settings=Options();
 static System.Text.Json.JsonSerializerOptions Options(){
  var resolver=new System.Text.Json.Serialization.Metadata.DefaultJsonTypeInfoResolver();
  resolver.Modifiers.Add(t=>{
   for(int i=t.Properties.Count-1;i>=0;i--){
    var f=t.Properties[i].AttributeProvider as System.Reflection.FieldInfo;
    if(f==null||Attribute.IsDefined(f,typeof(NonSerializedAttribute)))t.Properties.RemoveAt(i);
   }
  });
  return new System.Text.Json.JsonSerializerOptions{
    IncludeFields=true, IgnoreReadOnlyProperties=true, TypeInfoResolver=resolver,
    Encoder=System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping
  };
 }
 public static string Put(object a){return System.Text.Json.JsonSerializer.Serialize(a,Settings);}
 public static T Get<T>(string raw){return System.Text.Json.JsonSerializer.Deserialize<T>(raw,Settings);}
}
// A segment is closed every 5 simulated seconds and on pause. Files never enter the host's data tree.
public sealed class Journal:IDisposable {
 public readonly string dir;
 public bool enabled;
 StreamWriter states,drives;
 BinaryWriter samples,poses;
 int start=-1,known=-1;
 string[] status;
 int previous=-1,segment,lastEvent=-1;
 string prefix;
 public long frames,bytes;
 public Journal(string root,Run run,bool record){
  dir=Path.Combine(root,"run-"+Guid.NewGuid().ToString("N"));
  enabled=record;
  Directory.CreateDirectory(dir);
  File.WriteAllText(Path.Combine(dir,"config.json"),Json.Put(run.cfg),new UTF8Encoding(false));
  File.WriteAllText(Path.Combine(root,"current.txt"),Path.GetFileName(dir),new UTF8Encoding(false));
  if(enabled){
   foreach(var signal in run.judge.history)Emit(signal);
   run.judge.emitted=Emit;Start();Write(run);
  }
 }
 void Emit(Signal e){
   File.AppendAllText(Path.Combine(dir,"events.ndjson"),Json.Put(e)+"\n",new UTF8Encoding(false));
 }
 Stream Compressed(string name) {
  var f=new FileStream(Path.Combine(dir,prefix+name+".gz"),FileMode.CreateNew,FileAccess.Write,FileShare.Read,65536);
  return new GZipStream(f,CompressionLevel.Fastest,false);
 }
 void Start() {
   prefix=(segment++).ToString("D5")+".";
   states=new StreamWriter(Compressed("frames"),new UTF8Encoding(false),32768);
   drives=new StreamWriter(Compressed("vehicle"),new UTF8Encoding(false),65536);
   samples=new BinaryWriter(new BufferedStream(Compressed("samples"),65536));
   poses=new BinaryWriter(new BufferedStream(Compressed("poses"),65536));
   start=-1;
   drives.WriteLine("tick,t_s,x_m,y_m,yaw_rad,speed_m_s,velocity_cmd_m_s,steer_cmd_deg,left_rad,right_rad,fan,suction_N,mesh_frac,intake_m,underbody_m,skid_m,pitch_rad,roll_rad,contact,passes,penalty_s");
 }
 void SaveState(Run run) {
   Frame view=run.Snapshot(lastEvent,false,false);
   // Full-rate unmodified image samples are in NMF1. The seek index keeps 80x60 PAL or full CCD.
   var sources=view.sensors;
   Observation image1=null,image2=null;
   string base1=null,base2=null,rgb1=null,rgb2=null;
   try{
    for(int i=0;i<sources.Length;i++){
     var z=sources[i];if(z.kind!="camera"||z.pixels==null)continue;
     if(image1==null){image1=z;base1=z.image;rgb1=z.rgb;}else{image2=z;base2=z.image;rgb2=z.rgb;}
     if(z.raw!=null&&z.wave.Length==0)z.wave=Convert.ToBase64String(z.raw);
     if(z.preview!=null){
      if(z.tiny.Length==0)z.tiny=Convert.ToBase64String(z.preview);
      z.image="";
     }else if(z.image.Length==0)z.image=Convert.ToBase64String(z.pixels);
     z.rgb="";
    }
    states.WriteLine(Json.Put(view));
   }finally{
    if(image1!=null){image1.image=base1;image1.rgb=rgb1;}
    if(image2!=null){image2.image=base2;image2.rgb=rgb2;}
   }
   lastEvent=run.tick;known=run.judge.history.Count;frames++;
 }
 static string F(double v){return v.ToString("0.#########",CultureInfo.InvariantCulture);}
 public void Write(Run run) {
   if(!enabled||run.tick==previous)return;
   if(states==null)Start();
   int t=run.tick;
   bool events=run.judge.history.Count>0&&run.judge.history[run.judge.history.Count-1].tick==t;
   bool first=start<0;
   if(first){start=t;status=new string[run.bank.latest.Length];}
   bool change=false;
   for(int k=0;k<status.Length;k++){
     var z=run.bank.latest[k];
     if(z.status!=status[k]&&!z.fresh)change=true;
     status[k]=z.status;
   }
   Wire.Write(samples,run.bank.latest,t,!(events||first||change));
   Car c=run.drive.car;Input u=run.command;Race r=run.judge.state;
   poses.Write(t);
   foreach(double v in new[]{c.x,c.y,c.yaw,c.vx,c.vy,c.w,c.pitch,c.roll,c.pitchRate,c.rollRate,c.z,c.vz,c.ax,c.ay,c.az,c.speed,c.servo,c.fan,c.suction,c.mesh,c.gap,c.floorGap,c.skid,c.dist,
     u.speed,u.steer,u.fan}) poses.Write((float)v);
   poses.Write(c.contact);
   foreach(var wheel in c.wheels){
      foreach(double v in new[]{wheel.v,wheel.spin,wheel.theta,wheel.angle,wheel.slip,wheel.load,wheel.grip,wheel.fx,wheel.fy})poses.Write((float)v);
      poses.Write(wheel.grid?1:0);
   }
   foreach(var p in run.field.posts){
     foreach(double v in new[]{p.x,p.y,p.vx,p.vy,p.spin,p.phase,p.peak,p.move})poses.Write((float)v);
     poses.Write(p.charged?1:0);
     foreach(double v in new[]{p.z,p.vz,p.qx,p.qy,p.qz,p.qw,p.tilt,p.peakTilt,p.wx,p.wy})poses.Write((float)v);
     poses.Write(p.fallen?1:0);
   }
   drives.WriteLine(string.Join(",",new[]{F(t),F(run.time),F(c.x),F(c.y),F(c.yaw),F(c.speed),F(u.speed),F(u.steer),F(c.wheels[0].angle),F(c.wheels[1].angle),
     F(c.fan),F(c.suction),F(c.mesh),F(c.gap),F(c.floorGap),F(c.skid),F(c.pitch),F(c.roll),F(c.contact),F(r.completed),F(r.penalty)}));
   if(t%10==0||events||run.complete||first)SaveState(run);
   previous=t;
   if(t>0&&t%1000==0)Flush();
 }
 public void Bookmark(Run run){
   if(!enabled)return;
   if(known!=run.judge.history.Count&&previous==run.tick&&states==null){previous=-1;Write(run);}
   if(lastEvent!=run.tick||known!=run.judge.history.Count){
    if(states==null)Start();SaveState(run);
   }
   Flush();
 }
 public void Flush(){
   if(states==null)return;
   samples.Dispose();poses.Dispose();drives.Dispose();states.Dispose();states=null;
   File.WriteAllText(Path.Combine(dir,prefix+"range"),start+","+previous,new UTF8Encoding(false));
   foreach(string file in Directory.GetFiles(dir,prefix+"*.gz"))bytes+=new FileInfo(file).Length;
 }
 public void Dispose(){Flush();}
}
}
