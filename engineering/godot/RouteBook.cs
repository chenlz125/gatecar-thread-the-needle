using System;
using System.Linq;
using System.Collections.Generic;
namespace Needle {
// Routes address gates by ID, never by array position in a user file.
public static class RouteBook {
 const double Eps=1e-8;
 static double Reach(Element g,V2 axis){
   return Gate.Run*Math.Abs(g.F.Dot(axis))+(g.width*.5+Gate.Side)*Math.Abs(g.F.P.Dot(axis));
 }
 static void CheckField(Course field){
   var gates=field.objects.Where(x=>x.type=="gate").ToArray();
   var posts=field.objects.Where(x=>x.type=="cylinder").ToArray();
   V2 east=new V2(1,0),north=new V2(0,1);
   foreach(var g in gates){
     Num.Require((Math.Abs(g.width-.27)<Eps||Math.Abs(g.width-.36)<Eps)&&Math.Abs(g.height-g.width)<Eps,"R22 square opening "+g.id);
     double clearance=Math.Min(Math.Min(g.x,field.width-g.x)-Reach(g,east),Math.Min(g.y,field.height-g.y)-Reach(g,north));
     Num.Require(clearance>=.5-Eps,"Gate clearance <500 mm: "+g.id);
     foreach(var p in posts)Num.Require((p.Pos-g.Pos).Len-p.radius>=.5-Eps,"Cylinder <500 mm from "+g.id);
   }
   for(int j=0;j<gates.Length;j++)for(int i=0;i<j;i++){
     var a=gates[i];var b=gates[j];
     Num.Require(new[]{a.F,a.F.P,b.F,b.F.P}.Any(k=>Math.Abs((a.Pos-b.Pos).Dot(k))>Reach(a,k)+Reach(b,k)+Eps),"Overlapping gates");
   }
   for(int j=0;j<posts.Length;j++)for(int i=0;i<j;i++)
     Num.Require((posts[i].Pos-posts[j].Pos).Len>=posts[i].radius+posts[j].radius-Eps,"Overlapping cylinders");
   foreach(var item in field.objects){
     if(item.type=="cylinder")Num.Require(Math.Abs(item.radius-.10)<Eps&&Math.Abs(item.height-.20)<Eps&&Math.Abs(item.leanDeg)<Eps,"Use an upright 200 mm diameter, 200 mm high cylinder: "+item.id);
     if(item.type=="grid")Num.Finite(item.pitch,.004,.010,"Mesh opening");
     if(item.type=="bump")Num.Require(Math.Abs(item.radius-.125)<Eps&&Math.Abs(item.height-.015)<Eps,"Use the nominal 250 x 15 mm practice hill");
     if(item.type=="bump"||item.type=="cylinder"||item.type=="grid"){
       double dx=item.radius,dy=dx;
       if(item.type=="grid"){
         dx=.5*(Math.Abs(item.F.x)*item.length+Math.Abs(item.F.y)*item.width);
         dy=.5*(Math.Abs(item.F.y)*item.length+Math.Abs(item.F.x)*item.width);
       }
       Num.Require(Math.Min(item.x,field.width-item.x)>=dx-Eps&&Math.Min(item.y,field.height-item.y)>=dy-Eps,"Obstacle outside field "+item.id);
     }
   }
 }
 public static void Check(Course course, Policy policy) {
  var ids=course.objects.Where(o=>o.type=="gate").Select(o=>o.id).ToHashSet();
  Num.Finite(ids.Count,3,10,"R22 physical gate count");
  CheckField(course);
  Num.Finite(policy.beamMm,10,course.objects.Where(o=>o.type=="gate").Min(o=>o.height)*1000,"Beam height (mm)");
  var routes=policy.routes;
  Num.Require(routes!=null&&routes.Length<=60,"Route count");
  Num.Finite(policy.visits,0,120,"Number of activations");
  var seen=new HashSet<string>(StringComparer.Ordinal);
  foreach(var route in routes){
    Num.Require(route!=null&&route.Length>=1&&route.Length<=120,"Route length");
    Num.Require(route.Length==routes[0].Length,"Different route lengths");
    Num.Require(route.All(ids.Contains),"Unknown gate in route");
    Num.Require(seen.Add(Json.Put(route)),"Duplicate route");
  }
 }
 // The course, count and hold fraction determine this practice pool. The draw
 // seed is deliberately NOT used here. The published routes are not available.
 sealed class Candidate {
   public int[] steps;
   public double distance,effort;
 }
 static Candidate Evaluate(Field f,int[] row){
   var c=new Candidate{steps=row};V2 here=f.start.Pos,heading=f.start.F;
   Gate last=null;
   foreach(int i in row){
     var next=f.gates[i];var delta=next.pos-here;
     if(next==last){
       // Clear the beam, then return. No invented centre-to-centre distance.
       c.effort+=1;heading=heading*(-1);
     }else if(delta.Len>1e-8){
       var dir=delta.Unit;
       // Sharp changes of direction and oblique approaches carry more effort.
       c.effort+=(1-heading.Dot(dir))*.5+(1-Math.Abs(next.normal.Dot(dir)));
       c.distance+=delta.Len;heading=dir;
     }
     last=next;here=next.pos;
   }
   return c;
 }
 public static double Length(Field f,int[] row){return Evaluate(f,row).distance;}
 static int[][] Generate(Field f,Policy p){
   int n=f.gates.Length,len=p.visits>0?p.visits:3*n;
   int holds=Math.Min(Math.Max(0,len-n),(int)Math.Round((len-1)*p.hold,MidpointRounding.AwayFromZero));
   var pool=new List<Candidate>();
   var seen=new HashSet<string>(StringComparer.Ordinal);
   var random=new Random(221215);
   for(int trial=0;trial<2048;trial++){
     var route=new int[len];int repeats=holds;
     var bag=Enumerable.Range(0,n).ToArray();int rest=n;
     for(int k=0;k<len;k++){
       if(k>0&&repeats>0&&random.Next(len-k)<repeats){
         repeats--;route[k]=route[k-1];continue;
       }
       if(rest==0)rest=n;
       int idx=random.Next(rest);
       if(k>0&&bag[idx]==route[k-1])idx=(idx+1+random.Next(rest-1))%rest;
       route[k]=bag[idx];bag[idx]=bag[--rest];bag[rest]=route[k];
     }
     if(seen.Add(string.Join(",",route)))pool.Add(Evaluate(f,route));
   }
   int mid=pool.Count/2;
   double distance=pool.Select(c=>c.distance).OrderBy(x=>x).ElementAt(mid);
   double effort=pool.Select(c=>c.effort).OrderBy(x=>x).ElementAt(mid);
   // Prefer routes near both medians. The small-pool case may contain fewer
   // than 30 distinct permutations, especially with a short assignment.
   return pool.OrderBy(c=>Math.Abs(c.distance-distance)/Math.Max(.01,distance)
      +.4*Math.Abs(c.effort-effort)/Math.Max(1,effort)).Take(30).Select(c=>c.steps).ToArray();
 }
 public static int[][] Prepare(Field f,Policy p){
   if(p.routes.Length==0)return Generate(f,p);
   var index=Enumerable.Range(0,f.gates.Length).ToDictionary(i=>f.gates[i].id);
   return p.routes.Select(row=>row.Select(id=>index[id]).ToArray()).ToArray();
 }
}
}
