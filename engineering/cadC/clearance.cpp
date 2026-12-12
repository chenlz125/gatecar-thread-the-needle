// Nearest triangles on the two tessellated, moving part surfaces. Units mm.
// This complements (does not replace) SOLIDWORKS interference detection.
#include <algorithm>
#include <vector>
#include <array>
#include <cmath>
#include <memory>
using namespace std;
struct V{
 double x,y,z;
 double operator[](int k)const{return k==0?x:k==1?y:z;}
 V operator+(V b)const{return {x+b.x,y+b.y,z+b.z};}
 V operator-(V b)const{return {x-b.x,y-b.y,z-b.z};}
 V operator*(double k)const{return {x*k,y*k,z*k};}
 double dot(V b)const{return x*b.x+y*b.y+z*b.z;}
 double sq()const{return dot(*this);}
};
using Tri=array<V,3>;
struct Box{
 V lo={1e10,1e10,1e10},hi={-1e10,-1e10,-1e10};
 void add(V p){
  lo={min(p.x,lo.x),min(p.y,lo.y),min(p.z,lo.z)};
  hi={max(p.x,hi.x),max(p.y,hi.y),max(p.z,hi.z)};
 }
 double gap(const Box &b)const{
  V d=b.lo-hi,e=lo-b.hi;
  return V{max(0.,max(d.x,e.x)),max(0.,max(d.y,e.y)),max(0.,max(d.z,e.z))}.sq();
 }
};
struct Node {
 Box box;int n;
 const Tri *p;
 unique_ptr<Node>l,r;
 Node(Tri* b,Tri* e):n(e-b),p(b){
  for(auto i=b;i!=e;i++)for(auto t:*i)box.add(t);
  if(n<=5)return;
  V extent=box.hi-box.lo;
  int k=extent.y>extent.x; if(extent.z>extent[k])k=2;
  auto cmp=[k](const Tri&a,const Tri&b){
    return a[0][k]+a[1][k]+a[2][k]<b[0][k]+b[1][k]+b[2][k];};
  nth_element(b,b+n/2,e,cmp);
  l=make_unique<Node>(b,b+n/2);r=make_unique<Node>(b+n/2,e);
 }
};
inline double sat(double x){return max(0.,min(1.,x));}
double edges(V a,V b,V c,V d){
 V u=b-a,v=d-c,w=a-c;
 double uu=u.sq(),uv=u.dot(v),vv=v.sq(),uw=u.dot(w),vw=v.dot(w);
 if(uu<1e-22||vv<1e-22)return 1e10;
 double det=uu*vv-uv*uv;
 double s=det>1e-18?sat((uv*vw-vv*uw)/det):0;
 double t=(uv*s+vw)/vv;
 if(t<0){t=0;s=sat(-uw/uu);}
 if(t>1){t=1;s=sat((uv-uw)/uu);}
 return (w+u*s-v*t).sq();
}
double interior(V p,const Tri&q){
 V w=p-q[0],u=q[1]-q[0],v=q[2]-q[0];
 double uu=u.sq(),uv=u.dot(v),vv=v.sq(),uw=u.dot(w),vw=v.dot(w);
 double det=uu*vv-uv*uv;
 if(det<=1e-19)return 1e10;
 double s=(vv*uw-uv*vw)/det,t=(uu*vw-uv*uw)/det;
 return s<0||t<0||s+t>1?1e10:(w-u*s-v*t).sq();
}
V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
bool pierces(V start,V end,const Tri& q){
 V e=q[1]-q[0],f=q[2]-q[0],v=end-start,t=start-q[0],h=cross(v,f);
 double det=e.dot(h);
 if(abs(det)<1e-13)return false;
 double x=t.dot(h)/det;
 if(x<0||x>1)return false;
 V s=cross(t,e);
 double y=v.dot(s)/det;
 if(y<0||x+y>1)return false;
 double u=f.dot(s)/det;
 return u>=0&&u<=1;
}
double distanceSq(const Tri& a,const Tri& b,double best){
 for(int i=0;i<3;i++){
   if(pierces(a[i],a[(i+1)%3],b)||pierces(b[i],b[(i+1)%3],a))return 0.0;
   best=min({best,interior(a[i],b),interior(b[i],a)});
   for(int j=0;j<3;j++)
    best=min(best,edges(a[i],a[(i+1)%3],b[j],b[(j+1)%3]));
 }
 return best;
}
double nearest(const Node& a,const Node& b,double best){
 if(a.box.gap(b.box)>=best)return best;
 if(a.n<b.n)return nearest(b,a,best);
 if(!a.l){
  for(int i=0;i<a.n;i++)for(int j=0;j<b.n;j++)best=distanceSq(a.p[i],b.p[j],best);
  return best;
 }
 auto left=a.l.get(),right=a.r.get();
 if(left->box.gap(b.box)>right->box.gap(b.box))swap(left,right);
 best=nearest(*left,b,best);
 return nearest(*right,b,best);
}
struct Volume {
 vector<Tri> t;
 Node root;
 Volume(Tri* src, int n):t(src,src+n),root(t.data(),t.data()+t.size()){}
};
extern "C" {
__declspec(dllexport) Volume* mesh_make(Tri* data,int n){return new Volume(data,n);}
__declspec(dllexport) void mesh_free(Volume* m){delete m;}
__declspec(dllexport) double mesh_gap(Volume* m,Volume* other,double cutoff){
 return sqrt(nearest(m->root,other->root,cutoff*cutoff));
}
}
