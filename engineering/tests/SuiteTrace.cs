// CSV evidence for the independent component fixtures, never read by the simulated controller.
using System;
using System.IO;
using System.Collections.Generic;
using System.Text;
using System.Linq;
using Needle;
using Culture=System.Globalization.CultureInfo;
partial class Suite {
 static readonly Dictionary<string,StreamWriter> writers=new Dictionary<string,StreamWriter>();
 static string root;
 static string Atom(object a){
    if(a==null)return "";
    if(a is double)return ((double)a).ToString("G15",Culture.InvariantCulture);
    string s=Convert.ToString(a,Culture.InvariantCulture);
    return s.IndexOfAny(new[]{',','"','\r','\n'})<0?s:"\""+s.Replace("\"","\"\"")+"\"";
 }
 static void Trace(string name,string header,params object[] fields){
    StreamWriter w=null;
    if(!writers.TryGetValue(name,out w)){
       w=new StreamWriter(Path.Combine(root,name+".csv"),false,new UTF8Encoding(false));
       w.WriteLine(header);writers.Add(name,w);
    }
    Require(fields.Length==header.Split(',').Length,"columns in "+name);
    w.WriteLine(string.Join(",",fields.Select(Atom)));
 }
 static void BeginLog(){
    root=Path.Combine("work/reports/sensors",mode);Directory.CreateDirectory(root);
 }
 static void EndLog(){foreach(var w in writers.Values)w.Dispose();writers.Clear();}
 static void Capture(string label,Observation o){
    if(o.pixels==null)return;
    string basename=Path.Combine(root,label);
    File.WriteAllBytes(basename+".y8",o.pixels);
    if(o.raw!=null)File.WriteAllBytes(basename+".line",o.raw);
    if(o.preview!=null)File.WriteAllBytes(basename+".80x60",o.preview);
    if(o.colors!=null)File.WriteAllBytes(basename+".rgb",o.colors);
    Trace("images","target,seq,sample_s,delivered_s,width,height,encoding,min,max,mean,aux",label,o.seq,o.time,o.delivered,o.width,o.height,o.encoding,o.pixels.Min(),o.pixels.Max(),o.pixels.Average(x=>(double)x),string.Join(" ",o.aux));
 }
 static void Points(string label,Observation o,int n){
    for(int cell=0;cell<n*n;cell++)Trace("tof_occlusion","target,size,row,col,mm,code,status,valid",label,n,cell/n,cell%n,o.data[cell],o.quality[cell],o.status,o.valid);
 }
 static void Pal(string fault,Sensor sensor,int tick){
    var o=sensor.current;
    Trace("pal_fields","fault,tick,elapsed_s,sample_s,delivered_s,fields,seq,status,valid,fresh",fault,tick,tick*Num.DT,o.time,o.delivered,sensor.camera.fields,o.seq,o.status,o.valid,o.fresh);
 }
 static void Imu(string trial,Device d,Car car,Observation z){
    var vals=z.data.Cast<object>().ToList();
    while(vals.Count<6)vals.Add(null);
    Trace("imu","trial,mount_roll_deg,mount_pitch_deg,mount_yaw_deg,ax_m_s2,ay_m_s2,az_m_s2,rollrate_rad_s,pitchrate_rad_s,yawrate_rad_s,sample_s,gx_deg_s,gy_deg_s,gz_deg_s,ax_g,ay_g,az_g,clip_mask",
      trial,d.roll,d.pitch,d.yaw,car.ax,car.ay,car.az,car.rollRate,car.pitchRate,car.w,z.time,vals[0],vals[1],vals[2],vals[3],vals[4],vals[5],string.Join(" ",z.quality));
 }
 static void WheelLog(Device d,Car car,int tick,string trial,Observation z){
    double turns=car.wheels[d.side+2].theta/(2*Math.PI);
    Trace("encoder","id,tick,case,sample_s,delivered_s,turns,counts_per_turn,reference,observed,delta,direction,rad_s,vehicle_m_s",d.id,tick,trial,z.time,z.delivered,turns,d.counts,turns*d.counts,z.data[0],z.data[1],z.data[2],z.data[3],car.speed);
 }
 static void Opto(string trial,Device d,Config c,Observation z){
    Trace("photo","case,id,sample_s,delivered_s,x_mm,y_mm,z_mm,pitch_deg,yaw_deg,emitter,ambient_scale,threshold,hysteresis,adc,output,ambient_adc,clip",trial,d.id,z.time,z.delivered,1000*d.x,1000*d.y,1000*d.z,d.pitch,d.yaw,d.emitter,c.light,d.threshold,d.hysteresis,z.data[0],z.data[1],z.data[2],z.quality[0]);
 }
 static void Acoustic(string label,Device d,Observation v,double m){
    Trace("sonar","case,id,phase_ms,axis_m,sound_m_s,ref_us,observed_mm,observed_us,seq,sample_s,delivered_s,status,valid",label,d.id,d.phaseMs,m,d.air,m*2e6/d.air,v.data[0],v.data[1],v.seq,v.time,v.delivered,v.status,v.valid);
 }
 static void CoilTrace(int tick,Sensor s,int number){
    var z=s.current;
    Trace("magnet_switch","tick,active_gate,adc,uT,saturation,seq,sample_s,delivered_s,valid",tick,number,z.data[0],z.data[1],z.quality[0],z.seq,z.time,z.delivered,z.valid);
 }
}
