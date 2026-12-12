// Offline glTF 2.0 exporter. SI units, unchanged right-handed SW part coordinates.
// Each branch stores its original occurrence path. Assembly transforms on leaves
// are expressed in the root frame so nested subassemblies are not transformed twice.
using System;
using System.Linq;
using System.Text;
using System.IO;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using Path=System.IO.Path;
using File=System.IO.File;
using Math=System.Math;
public sealed class Glb {
 public static JavaScriptSerializer js=new JavaScriptSerializer{MaxJsonLength=128*1024*1024};
 readonly List<object> mats=new List<object>(),access=new List<object>(),views=new List<object>(),meshes=new List<object>(),nodes=new List<object>();
 readonly List<int> roots=new List<int>();
 readonly Dictionary<int,int> paint=new Dictionary<int,int>();
 readonly Dictionary<string,int> cache=new Dictionary<string,int>();
 readonly MemoryStream bin=new MemoryStream();
 public List<object> instances=new List<object>();
 public List<string> missing=new List<string>(), suppressed=new List<string>();
 public Dictionary<string,string> map=new Dictionary<string,string>();
 public int triangles=0;
 public Action<string> trace=delegate{};
 public static int SRGB(double[] rgb,int otherwise=0x586577) {
   if(rgb==null||rgb.Length<3||rgb.Take(3).Any(v=>v<0||v>1))return otherwise;
   return (int)Math.Round(rgb[0]*255)*65536+(int)Math.Round(rgb[1]*255)*256+(int)Math.Round(rgb[2]*255);
 }
 int Material(int color){
   int ix;
   if(paint.TryGetValue(color,out ix))return ix;
   Func<int,double> channel=s=>Math.Round(Math.Pow(((color>>s)&255)/255.0,2.2),5);
   ix=mats.Count;paint.Add(color,ix);
   double metallic=(color==0xb1bfc8||color==0xda9c42||color==0xc57d36)?.46:.06;
   mats.Add(new{name="SW_"+color.ToString("X6"),doubleSided=true,pbrMetallicRoughness=new{
    baseColorFactor=new[]{channel(16),channel(8),channel(0),1.0},metallicFactor=metallic,roughnessFactor=metallic>.1?.4:.63}});
   return ix;
 }
 int Attribute(List<float> data,bool position) {
   float[] xyz=data.ToArray();
   int n=checked(xyz.Length*4); byte[] buf=new byte[n]; Buffer.BlockCopy(xyz,0,buf,0,n);
   int offset=checked((int)bin.Position);
   if(offset+n>128*1024*1024)throw new InvalidDataException("三角网格超过 128 MiB，请先简化模型");
   bin.Write(buf,0,n);
   int view=views.Count;
   views.Add(new{buffer=0,byteOffset=offset,byteLength=n,target=34962});
   int index=access.Count;
   var a=new Dictionary<string,object>{{"bufferView",view},{"componentType",5126},{"type","VEC3"},{"count",xyz.Length/3}};
   if(position){
    double[] min={1e100,1e100,1e100},max={-1e100,-1e100,-1e100};
    for(int i=0;i<xyz.Length;i++){
     if(float.IsNaN(xyz[i])||Math.Abs(xyz[i])>10000)throw new InvalidDataException("无效的顶点坐标");
     min[i%3]=Math.Min(min[i%3],xyz[i]);max[i%3]=Math.Max(max[i%3],xyz[i]);
    }
    a.Add("min",min);a.Add("max",max);
   }
   access.Add(a);return index;
 }
 sealed class Facets {
   public List<float> p=new List<float>(),n=new List<float>();
   public void Append(float[] xyz,float[] normals){
    for(int i=0;i+8<xyz.Length;i+=9){
     double u=xyz[i+3]-xyz[i],v=xyz[i+4]-xyz[i+1],w=xyz[i+5]-xyz[i+2];
     double a=xyz[i+6]-xyz[i],b=xyz[i+7]-xyz[i+1],c=xyz[i+8]-xyz[i+2];
     double x=v*c-w*b,y=w*a-u*c,z=u*b-v*a,len=Math.Sqrt(x*x+y*y+z*z);
     if(len<1e-17)continue;
     x/=len;y/=len;z/=len;
     bool smooth=normals!=null&&normals.Length==xyz.Length;
     bool reverse=smooth&&normals[i]*x+normals[i+1]*y+normals[i+2]*z<0;
     for(int j=0;j<3;j++){
       int k=i+(reverse&&j>0?3-j:j)*3;
       p.Add(xyz[k]);p.Add(xyz[k+1]);p.Add(xyz[k+2]);
       double dx=x,dy=y,dz=z;
       if(smooth){
         double r=normals[k],s=normals[k+1],t=normals[k+2],l=Math.Sqrt(r*r+s*s+t*t);
         if(l>.01&&l<100){dx=r/l;dy=s/l;dz=t/l;}
       }
       n.Add((float)dx);n.Add((float)dy);n.Add((float)dz);
     }
    }
   }
 }
 int Mesh(string key,string name,object[] bodies,int color) {
   int idx;if(cache.TryGetValue(key,out idx))return idx;
   var groups=new Dictionary<int,Facets>();
   foreach(Body2 body in bodies??new object[0]){
    int baseColor=body.HasMaterialPropertyValues()?SRGB(body.MaterialPropertyValues as double[],color):color;
    foreach(Face2 face in (object[])body.GetFaces()??new object[0]){
      var xyz=face.GetTessTriangles(true) as float[];
      if(xyz==null||xyz.Length==0)continue;
      int rgb=face.HasMaterialPropertyValues()?SRGB(face.MaterialPropertyValues as double[],baseColor):baseColor;
      if(!groups.ContainsKey(rgb))groups.Add(rgb,new Facets());
      groups[rgb].Append(xyz,face.GetTessNorms() as float[]);
    }
   }
   var parts=new List<object>();
   foreach(var g in groups.OrderBy(t=>t.Key)){
    if(g.Value.p.Count==0)continue;
    triangles+=g.Value.p.Count/9;
    parts.Add(new{attributes=new{POSITION=Attribute(g.Value.p,true),NORMAL=Attribute(g.Value.n,false)},material=Material(g.Key),mode=4});
   }
   if(parts.Count==0)throw new InvalidDataException("没有可读取的三角面 "+name);
   idx=meshes.Count;cache.Add(key,idx);
   meshes.Add(new{name=name,primitives=parts});
   trace(name+" → "+parts.Count+" materials, "+groups.Sum(g=>g.Value.p.Count/9)+" triangles");
   return idx;
 }
 static double[] Matrix(double[] p){
   double s=p[12];return new[]{p[0]*s,p[1]*s,p[2]*s,0,p[3]*s,p[4]*s,p[5]*s,0,p[6]*s,p[7]*s,p[8]*s,0,p[9],p[10],p[11],1};
 }
 public void Part(ModelDoc2 doc) {
   var name=Path.GetFileNameWithoutExtension(doc.GetPathName());
   int mesh=Mesh(name,name,(object[])((PartDoc)doc).GetBodies2(0,false),SRGB(doc.MaterialPropertyValues as double[]));
   roots.Add(0);nodes.Add(new{name=name,mesh=mesh});
   instances.Add(new{id=name,name=name,part=name,mesh=mesh});
 }
 public void Assembly(ModelDoc2 doc){
   var root=doc.ConfigurationManager.ActiveConfiguration.GetRootComponent3(true);
   Children(root,roots,0);
 }
 void Children(Component2 parent,List<int> children,int depth){
   if(depth>32)throw new InvalidDataException("装配层级过深");
   foreach(Component2 c in ((object[])parent.GetChildren()??new object[0]).Cast<Component2>().OrderBy(k=>k.Name2,StringComparer.Ordinal)){
     if(nodes.Count>=4096)throw new InvalidDataException("组件过多，请简化装配");
     string name=c.Name2,id=map.ContainsKey(name)?map[name]:name;
     string source=Path.GetFileName(c.GetPathName());
     if(c.IsSuppressed()){suppressed.Add(name);continue;}
     ModelDoc2 model=(ModelDoc2)c.GetModelDoc2();
     if(model==null){missing.Add(source+" / "+name); continue;}
     if(model.GetType()==2){
       var sub=new List<int>();children.Add(nodes.Count);
       nodes.Add(new{name=id,children=sub,extras=new{occurrence=name,part=source}});
       Children(c,sub,depth+1);
       if(sub.Count==0)missing.Add(source+" / "+name+" 空装配");
       continue;
     }
     object info;
     object[] bodies=(object[])c.GetBodies3(0,out info);
     var transform=c.GetTotalTransform(false)??c.Transform2;
     if(transform==null){missing.Add(source+" / "+name+" 未定位");continue;}
     double[] matrix=Matrix((double[])transform.ArrayData);
     int color=SRGB(c.MaterialPropertyValues as double[],SRGB(model.MaterialPropertyValues as double[]));
     string cfg=c.ReferencedConfiguration;
     int mesh=Mesh(c.GetPathName()+"|"+cfg+"|"+color+(map.Count==0?"|"+name:""),source,bodies,color);
     children.Add(nodes.Count);
     nodes.Add(new{name=id,mesh=mesh,matrix=matrix,extras=new{occurrence=name,part=source,configuration=cfg}});
     instances.Add(new{id=id,name=name,part=source,matrix=matrix,mesh=mesh});
   }
 }
 public void Save(string output,object extra){
   if(missing.Count>0)throw new InvalidDataException("缺失或未能解析引用 "+string.Join("、",missing.Distinct().Take(50)));
   if(triangles==0||roots.Count==0)throw new InvalidDataException("没有实体可供预览");
   var obj=new{asset=new{version="2.0",generator="NeedleMini SW Bridge 1.0"},scene=0,scenes=new[]{new{nodes=roots}},nodes=nodes,meshes=meshes,materials=mats,
    accessors=access,bufferViews=views,buffers=new[]{new{byteLength=bin.Length}},extras=extra};
   var data=Encoding.UTF8.GetBytes(js.Serialize(obj)); int n=4*((data.Length+3)/4);
   using(var w=new BinaryWriter(new FileStream(output,FileMode.CreateNew,FileAccess.Write))){
     w.Write(0x46546c67);w.Write(2);w.Write(checked((int)bin.Length+n+28));w.Write(n);w.Write(0x4e4f534a);w.Write(data);
     for(int i=data.Length;i<n;i++)w.Write((byte)32);
     w.Write((int)bin.Length);w.Write(0x004e4942);bin.Position=0;bin.CopyTo(w.BaseStream);
   }
 }
}
