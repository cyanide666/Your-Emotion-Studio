// Your Emotion | CPU 3D scene renderer, 24 fps.
// Scene time and output frame are independent so each shot can be retimed.
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <cstdint>
#include <utility>
#include <initializer_list>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif

using namespace std;
const float pi=3.14159265;
float sat(float v){return min(1.f,max(0.f,v));}
float smooth(float a,float b,float t){float u=sat((t-a)/(b-a));return u*u*(3-2*u);}
float bump(float x,float w){return expf(-x*x/(w*w));}
float sq(float x){return x*x;}
struct V{
 float x,y,z;
 V(float a=0,float b=0,float c=0):x(a),y(b),z(c){}
 V operator+(V b)const{return V(x+b.x,y+b.y,z+b.z);}
 V operator-(V b)const{return V(x-b.x,y-b.y,z-b.z);}
 V operator-()const{return {-x,-y,-z};}
 V operator*(float s)const{return V(x*s,y*s,z*s);}
 V operator*(V b)const{return V(x*b.x,y*b.y,z*b.z);}
 V operator/(float s)const{return (*this)*(1/s);}
 float dot(V b)const{return x*b.x+y*b.y+z*b.z;}
 V cross(V b)const{return {y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
 float len()const{return sqrtf(dot(*this));}
 V unit()const{return *this/(len()+1e-10f);}
};
V mix(V a,V b,float f){return a+(b-a)*f;}
V rgb(int a){return V((a>>16)&255,(a>>8)&255,a&255);}
struct M{V o,x,y,z;
 M(V p={},V i={1},V j={0,1},V k={0,0,1}):o(p),x(i),y(j),z(k){}
 V vec(V p)const{return x*p.x+y*p.y+z*p.z;}
 V operator()(V p)const{return o+vec(p);}
 M operator*(M b)const{return {(*this)(b.o),vec(b.x),vec(b.y),vec(b.z)};}
 M at(V p)const{return {(*this)(p),x,y,z};}
 M rz(float a)const{float s=sin(a),c=cos(a);return {o,x*c+y*s,y*c-x*s,z};}
 M ry(float a)const{float s=sin(a),c=cos(a);return {o,x*c-z*s,y,z*c+x*s};}
 M rx(float a)const{float s=sin(a),c=cos(a);return {o,x,y*c+z*s,z*c-y*s};}
 M zoom(float a){return {o,x*a,y*a,z*a};}
};
int W,H,frame,mode;
int freshOutfit=-1;
float jaw=0,roundness=0,teeth=0; // speech pose derived from the current clip
float F,T,focus,blur=1,roll=0;
V eye,cx,cy,cz,keylight;
struct P{float x,y,z; V n;};
struct Pixel{V n;float z;int mat;};
constexpr int CAP=1080*1920;
static Pixel buf[CAP];
static V color[CAP];
static unsigned char out[CAP*3];
const int BLACK=0x21142b,IVORY=0xffecbb,HONEY=0xffb936,WOOD=0x844139,TEAL=0x168e89,SKIN=0xffa46c,HAIR=0x655475,WHITE=0xfff8df;
const int GLOW=1<<24,GOLD=2<<24,FLAT=4<<24,DARK=8<<24;
float noise(float i){float f=sin(i*5.723)*28361.65;return f-floorf(f);}
void cam(V c,V tgt,float wid,float aperture=1,float rot=0){
 eye=c;cz=(eye-tgt).unit();V xx=V(0,1).cross(cz).unit(),yy=cz.cross(xx);
 cx=xx*cos(rot)+yy*sin(rot);cy=cz.cross(cx);focus=(eye-tgt).len();F=W*focus/wid;blur=aperture;
 keylight=V(-.67,.72,.68).unit();
}
P project(V v,V n={}){
 V q=v-eye;float z=-cz.dot(q);float f=F/z;
 return {W*.5f+q.dot(cx)*f,H*.5f-q.dot(cy)*f,z,n};
}
void tri(P a,P b,P c,int mat){
 if(min({a.z,b.z,c.z})<.08f)return;
 int x1=max(0,(int)ceil(min({a.x,b.x,c.x}))),x2=min(W-1,(int)floor(max({a.x,b.x,c.x})));
 int y1=max(0,(int)ceil(min({a.y,b.y,c.y}))),y2=min(H-1,(int)floor(max({a.y,b.y,c.y})));
 if(x1>x2||y1>y2)return;
 float bx=b.x-a.x,by=b.y-a.y,cx=c.x-a.x,cy=c.y-a.y,det=bx*cy-by*cx;
 if(abs(det)<1.e-7)return;
 float u=cy/det,v=-cx/det,m=-by/det,n=bx/det;
 V d=b.n-a.n,e=c.n-a.n;
 const float ia=1.f/a.z, ib=1.f/b.z, ic=1.f/c.z;
 for(int y=y1;y<=y2;y++){
  float l=(y-a.y)*v,k=(y-a.y)*n;
  for(int x=x1;x<=x2;x++){
   float s=(x-a.x)*u+l, t=(x-a.x)*m+k;
   if(s<-.00002||t<-.00002||s+t>1.00002)continue;
   float z=1.f/((1.f-s-t)*ia+s*ib+t*ic);
   Pixel &p=buf[y*W+x];if(z<p.z)p={a.n+d*s+e*t,z,mat};
  }
 }
}
void quad(P a,P b,P c,P d,int col){tri(a,b,c,col);tri(a,c,d,col);}
void ball(M m,V p,V s,int col,int N=24){
 M o=m.at(p);P ar[80],br[80];P *a=ar,*b=br;
 float r=max({s.x,s.y,s.z})*m.x.len();
 P mid=project(o.o);float g=F*r/max(.1f,mid.z-r);
 if(mid.z+r<.1||mid.x<-2*g||mid.x>W+2*g||mid.y< -2*g||mid.y>H+2*g)return;
 if(g<9)N=8;else if(g<25)N=12;else if(g>100)N=max(N,36);
 for(int j=0;j<=N/2;j++){float angle=2*pi*j/N-pi/2;
  for(int i=0;i<N;i++){float t=2*pi*i/N;V h(cosf(t)*cosf(angle),sinf(angle),sinf(t)*cosf(angle));
   a[i]=project(o(h*s),o.vec({h.x/s.x,h.y/s.y,h.z/s.z}).unit());}
  if(j)for(int i=0;i<N;i++){int k=(i+1)%N;quad(a[i],a[k],b[k],b[i],col);}
  swap(a,b);
 }
}
void dot(M m,V p,float r,int c){ball(m,p,{r,r,r},c,14);}
void tube(M m,V p,V q,float r,float R,int col,int N=16,bool caps=true){
 V ax=(q-p).unit(),right=ax.cross(abs(ax.z)<.93f?V(0,0,1):V(1)).unit(),up=right.cross(ax),dir=ax*((r-R)/(q-p).len());
 P pa,pb,pc=project(m(p),-m.vec(ax)),pd=project(m(q),m.vec(ax));
 for(int i=0;i<=N;i++){float t=2*pi*i/N;V n=right*cos(t)+up*sin(t),nn=m.vec((n+dir).unit());
  P a=project(m(p+n*r),nn),b=project(m(q+n*R),nn);
  if(i){quad(pa,pb,b,a,col);if(caps){P c=a,d=b;c.n=pa.n=pc.n;d.n=pb.n=pd.n;tri(pa,c,pc,col);tri(pb,d,pd,col);}}
  pa=a;pb=b;
 }
}
void rod(M m,V p,V q,float r,int col){tube(m,p,q,r,r,col,12,false);dot(m,p,r,col);dot(m,q,r,col);}
void arc(M m,V a,V b,V c,float r,int col,int n=10){
 V p=a;for(int i=1;i<=n;i++){float t=i*1.f/n;V q=mix(mix(a,b,t),mix(b,c,t),t);rod(m,p,q,r,col);p=q;}
}
void ring(M o,float rad,float r,int c,int cnt=40){
 P ar[14],br[14];P *a=ar,*b=br;for(int j=0;j<=cnt;j++){float t=2*pi*j/cnt;V d(cosf(t),sinf(t),0);
 for(int i=0;i<10;i++){float k=2*pi*i/10;V n=d*cos(k)+V(0,0,sin(k));a[i]=project(o(d*rad+n*r),o.vec(n));}
 if(j)for(int i=0;i<10;i++){int k=(i+1)%10;quad(a[i],a[k],b[k],b[i],c);}swap(a,b);}
}
void box(M m,V p,V s,int col){
 m=m.at(p);s=s*.5;
 for(int i=0;i<3;i++)for(float sign:{-1.f,1.f}){
 V u=(i==0?V(s.x):i==1?V(0,s.y):V(0,0,s.z))*sign,v=i==0?V(0,s.y):V(s.x),w=i==2?V(0,s.y):V(0,0,s.z);V n=m.vec(u).unit();
 quad(project(m(u+v+w),n),project(m(u+v-w),n),project(m(u-v-w),n),project(m(u-v+w),n),col);}
}
void disk(M m,V p,float r,float h,int col,int N=48){tube(m,p-V(0,0,h/2),p+V(0,0,h/2),r,r,col,N);}
void star(M m,float r,int c){
 V n=m.z; for(int i=0;i<8;i++){float a=i*pi/4,b=a+pi/4,ra=i%2?r*.26:r,rb=i%2?r:r*.26;
 tri(project(m.o,n),project(m({ra*cosf(a),ra*sinf(a)*1.28f}),n),project(m({rb*cosf(b),rb*sinf(b)*1.28f}),n),c);}
}
// Precompute per-sample constants once per engine instance.
float ax[8],ay[8],bx_[16],by_[16];
static float xVig[1080],yVig[1920],xGlow[1080],yGlow[1920];
void precalc(){
 for(int j=0;j<8;j++){ax[j]=cosf(j*2.39996f);ay[j]=sinf(j*2.39996f);}
 for(int j=0;j<16;j++){float a=j*2.39996f;float d=sqrtf((j+1)/16.f);bx_[j]=d*cosf(a);by_[j]=d*sinf(a);}
}
extern int dynSky,dynWorld,dynGround;
void light(){
 float scale=W/600.f;
 
 for(int y=0;y<H;y++)for(int x=0;x<W;x++){
 int i=y*W+x;Pixel &p=buf[i];V col=rgb(p.mat);float z=p.z;
 if(z>=1000&&mode>=200){
   float mixv=sat(.15f+.72f*y/H);
   V sky=rgb(dynSky);
   color[i]=mix(sky,sky*.78f+V(35,36,30),mixv);continue;
 }
 if(z>=1000&&mode>=92&&mode<=97){color[i]=V(17,25,44);continue;}
 if(z>=1000&&mode>=20){
   float t=sat(.34f-(cx.y*(x-W*.5f)+cy.y*(H*.5f-y)-cz.y*F)/F);
   color[i]=mode>=32&&mode<=38?mix({22,25,65},{125,107,168},t):mix({32,121,207},{255,192,149},t);
   if(mode==30)color[i]=mix({21,41,91},{67,159,192},sat(y/(float)H));
   if(t>.34f&&mode!=30)color[i]=mode>=32&&mode<=38?V(111,149,199):V(211,236,255);
   continue;
 }
 if(z>=1000){color[i]=mix({23,36,96},{255,130,86},sat((y/(float)H-.15)*1.2));continue;}
 V n=p.n.unit(),view=(cz*F+cx*(W*.5-x)+cy*(y-H*.5)).unit();
 if(n.dot(view)<0)n=-n;
 float ln=n.dot(keylight),nv=n.dot(view);
 float lit=.25*sat(ln+.45)+.56*smooth(-.24,.62,ln)+.19*sat(.5f+.5f*n.y);
 float rim=powf(1-sat(nv),2.8)*sat(.45+1.15*n.x+.8*n.y);
 float spec=sat(n.dot((view+keylight).unit()));
 V c=col*mix({.54,.41,.62},{1.09,1.02,.92},lit)+V(10,4,17)*(1-lit);
 if(p.mat&GOLD)c=c+V(102,70,16)*powf(spec,13)+V(80,57,28)*bump(n.y-.45,.1)+V(40,22,12)*rim;
 else c=c+V(15,11,12)*powf(spec,26);
 if(p.mat&DARK)c=c*V(.61,.77,.93);
 c=c+V(228,128,52)*rim+col*V(.18,.15,.21)*(sat(-n.y)*.65);
 if(p.mat&GLOW)c=col*1.19f;
 if(p.mat&FLAT)c=col;
 float ao=0,outline=0;float rng=F*.13/z;
 for(int j=0;j<8;j++){
   float u=ax[j],v=ay[j],d=1.1f+(j%4)*(j%4)*rng*.067f;
   int lx=x+roundf(d*u),ly=y+roundf(d*v);
   if(lx<0||ly<0||lx>=W||ly>=H)continue;
   float gap=z-buf[ly*W+lx].z;
   if(gap>0 && gap<.2f)ao+=sat((gap-.0025f)/max(.005f,d*z/F))*(1-gap*5);
 }
 if(!(p.mat&(GLOW|FLAT)))c=c*(1-ao*.04125f);
 int d=max(1,int(roundf(2.66f*scale*min(1.f,focus/z))));
 if(x>=d&&y>=d&&x<W-d&&y<H-d){
 for(int k:{i-d,i+d,i-W*d,i+W*d}){
  float gap=z-buf[k].z;if(gap>.0125f&&abs(buf[k].z-focus)<4.5f)if(!(buf[k].mat==0x9ab2ea))outline=max(outline,sat((gap-.0125)*19));}
 }
 c=mix(c,{31,20,41},outline*(mode<20?.91f:((p.mat&0xffffff)>0x90aaca?.42f:.65f)));
 V loc=eye-view*(z/view.dot(cz));
 if(mode>=120&&mode<200&&loc.y<.04f&&loc.y>-.04f&&abs(n.y)>.75){
   float a=.38f*bump(hypotf(loc.x+.73f,loc.z-.12f),.54f);
   float b=.38f*bump(hypotf(loc.x-.78f,loc.z-.12f),.54f);
   c=c*(1-min(.6f,a+b));
 }
 if(mode>=200){
    if(dynWorld==5||dynWorld==6)c=c*V(.65,.74,.98)+V(7,7,17);
    if(dynWorld==7)c=c*V(1.05,.88,.79);
    if(!(p.mat&(GLOW|FLAT))&&loc.y<.055f&&loc.y>-.055f&&abs(n.y)>.80f){
     // Subtle ambient occlusion around scene objects (nearby pixel samples already computed).
     c=c*(1-min(.48f,.18f*ao));
    }
    if(p.mat&GLOW)c=col*1.18f;
 }else if(mode>=20){
    if(mode>=32&&mode<=38&&!(p.mat&(GLOW|FLAT)))c=c*V(.695,.766,1.04)+V(2,4,16);
    if(mode<40&&!(p.mat&(FLAT|GLOW)))c=mix(c,c*V(.79,.99,1.136)+V(13,25,36),.55f);
    if(z>focus+2.3f)c=mix(c,mode>=32&&mode<=38?V(81,86,154):V(155,192,238),sat(.034f*(z-focus-2.3f))*.71f);
 }else if((mode>=9&&mode<=12)||T<3.208||T>=6.364){
 if(loc.y>.9f&&loc.y<.93f&&abs(n.y)>.7){
 float occl=0;
 if(mode>=5 && mode<=8){
   float beat=sin(pi*sat(T/3.165f));
   int side=(mode==5||mode==7)?1:-1;
   float k=side*(.199f-.06f*smooth(0,1,sat(T/3.165f)))*.29f;
   for(int j:{-1,1}){
     float reach=j==side?beat*beat:.119f*beat;
     float px=j*(.37f-.138f*reach),pz=.744f-.236f*reach;
     float vx=loc.x-px*cos(k)-pz*sin(k),vz=loc.z+px*sin(k)-pz*cos(k);
     occl+=.48f*expf(-(vx*vx+vz*vz)/(.021f+.045f*reach))/(1+5*reach);
   }
   occl+=.4f*bump(hypotf(loc.x+.888f,loc.z-.67f),.213f)+.46f*bump(hypotf(loc.x-1.045f,loc.z-.874f),.35f);
 }
 else if(mode==1 || mode==3){
  float reach = smooth(1.76,2.97,T);
  float lift = smooth(.48,1.75,T);
  float x=mode==1?.071f-.093f*lift:.059f-.093f*lift;
  float z=mode==1?.833f+.361f*reach:.912f-.157f*lift;
  float h=mode==1?.178f*lift-.103f*reach:.13f+.331f*lift;
  occl+=.52f*expf(-sq((loc.x-x)/(.467f+h*.53f))-sq((loc.z-z)/(.322f+h*.48f)))/(1.f+3.f*h);
  if(mode==1)occl+=.26f*expf(-sq((loc.x-x)/.33f)-sq((loc.z-z)/.23f))/(1.f+8.f*h);
  occl+=.4f*bump(hypotf(loc.x+.888f,loc.z-.67f),.213f)+.46f*bump(hypotf(loc.x-1.045f,loc.z-.874f),.35f);
 }
 else if(mode>=9&&mode<=12){
    if(mode==9||mode==12){
       occl+=.36f*expf(-sq(sq((loc.x-.029f)/.382f))-sq(sq((loc.z-1.038f)/(mode==9?.27f:.429f))));
    }else{
       float reach=smooth(.04f,.94f,T/4.f);
       for(int side:{-1,1}){
         float x=side*(.226f-.093f*reach);
         occl+=.44f*bump(hypotf(loc.x-x,loc.z-.727f),.143f)+.32f*bump(hypotf(loc.x-.763f*side,loc.z-.431f),.129f);
       }
       occl+=.59f*bump(hypotf(loc.x-.012f,loc.z-1.04f),.132f);
    }
    occl+=.4f*bump(hypotf(loc.x+.888f,loc.z-.67f),.213f)+.46f*bump(hypotf(loc.x-1.045f,loc.z-.874f),.35f);
 }
 else for(V v:{V(.091,1.06,.37),V(-.888,.67,.17),V(1.045,.874,.31),V(-.391,.912,.085)}){
 float len=hypotf(loc.x-v.x,loc.z-v.y);
 occl+=.60f*sat((1.32f*v.z-len)/(.4f*v.z))+.24f*bump(len,v.z*1.69f);}
 c=c*(1-min(.78f,occl));}
 float d=hypotf(loc.x+.1,loc.y-2.11);
 if(loc.z<.76 && loc.z>-.83 && d<.69)c=c+V(24,14,7)*bump(d-.51,.062)*sat(n.y+.21);
 if(loc.z<-.77)c=c*V(.82,.79,.91);
 if(loc.z<-.92 && loc.x<.4)c=c*V(.69,.87,1.16);
 if(loc.z<.49)c=c*(1-.20f*bump(loc.y-1.603,.107f)*(1-sat(abs(loc.x)*2)));
 }else{
 if(loc.y<.008f&&abs(n.y)>.71f){
 float st=T-3.2f,ph=st/.519f,dark=0;
 for(int k:{-1,1}){
 float u=(ph-(k>0?1:0))*.5f,v=floorf(u),h=sat((u-v)*2-.986f);
 float zp=-1.02f+.798f*.519f*(v*2+(k>0?1:0)+.50f+2*smooth(0,1,h));
 float dx=loc.x-k*.172f,dz=loc.z-zp-.039f;
 dark+=.684f*expf(-sq(dx/.169f)-sq(dz/.274f))*(1-.6f*sinf(pi*h));
 }
 float radius=expf(-sq(loc.x/.48)-sq((loc.z+1.02-.798*st)/.40));
 c=c*(1.f-min(.88f,.237f*radius+dark));}
 float rim2=sat(.29f-n.x*.64f+n.y*.28f)*powf(1.f-sat(nv),1.67f);
 c=c+V(56,95,207)*rim2;
 if(abs(loc.x)<.94f && z<focus+.66f && loc.y>.17)c=c*(.94f+.09f*lit);
 }
 float haze=sat((z-focus-1)*.033);
 color[i]=mix(c,V(98,87,146),haze*.6);
 }
}
void finish(unsigned char *res){
 float ratio=W/600.f;
 bool warmth=mode>=9||T<3.208f||T>=6.364f;
 V glow=warmth?V(44,21,3):V(119,54,9);
 for(int x=0;x<W;x++){
   float nx=x*1.f/W-.5f;
   xVig[x]=.52f*nx*nx;
   xGlow[x]=expf(-sq(warmth?(nx+.402f)/.284f:(nx-.457f)/.22f));
 }
 for(int y=0;y<H;y++){
   float ny=y*1.f/H-.5f;
   yVig[y]=.52f*ny*ny;
   yGlow[y]=expf(-sq(warmth?(ny+.32f)/.28f:(ny+.294f)/.326f));
 }
 for(int y=0;y<H;y++)for(int x=0;x<W;x++){
 int i=y*W+x; V c=color[i];float z=buf[i].z;
 float r=min(12.f,abs(1.f-focus/z)*blur*10)*ratio;
 if(r>.61f){V add={};float cnt=0;
 for(int j=0;j<16;j++){
 int u=clamp(x+int(roundf(r*bx_[j])),0,W-1),v=clamp(y+int(roundf(r*by_[j])),0,H-1);
 if(buf[v*W+u].z>z-.24f || z<focus){add=add+color[v*W+u];cnt++;}
 }
 c=mix(c,add/max(1.f,cnt),.96f*sat(r-.61f));}
 float vig=1.045f-xVig[x]-yVig[y];
 unsigned h=x*198491317u+y*6542989u+frame*137u;h=(h^(h>>15))*14847573u; float g=((h>>16)/65536.f-.5f)*4;
 V add=glow*(xGlow[x]*yGlow[y]);
 c=c*vig+V(1,1,1)*g+add*(mode>=32&&mode<=38?.175f:1.f);
 c=(c-V(114,110,108))*1.097f+V(114,110,108);
 res[3*i]=clamp(c.x,0.f,255.f);res[3*i+1]=clamp(c.y,0.f,255.f);res[3*i+2]=clamp(c.z,0.f,255.f);
 }}
const int grey=0x9891ac,navy=0x283565,rose=0xb13750,jade=0x138281,CHOC=0x492334;
int skin=0xffba82;
int smartStyle=-1;
void head(M face,bool mom,float blink,float ex,float ey,float concern,float smile){
 bool grandpa=mode==7, sister=mode==6;
 int hair=grandpa?0xb4a6a6:(sister?0x6c2932:(mom?0x88758a:0x57293b));
 if(smartStyle>=0){
   const int darker[]={0x392a37,0x50353f,0x674438,0x332d36,0x694448};
   const int silver[]={0xaca1b4,0xa99c98,0x9291a3,0xc9bfb9,0x85828b};
   hair=(mom||grandpa?silver:darker)[smartStyle%5];
 }
 if(sister){
   ball(face,{0,-.02,-.17},{.67,.75,.514},0x4b2034,44);
   for(int k:{-1,1}){
      M curl=face.at({k*.54f,-.092,-.126}).rz(-k*.125f);
      ball(curl,{},{.164,smartStyle>=0?.43f+.075f*(smartStyle%3):.575f,.242},hair,34);
      ball(curl,{.022f*k,-.401f,-.009f},{.202,.288,.23},0x5d2435);
      ball(curl,{.087f*k,-.227f,-.04f},{.113,.29,.214},0x813240);
   }
 }

 float r=.558f+(smartStyle>=0?.011f*(smartStyle%3-1):0);
 ball(face,{},{r,.564,.508},skin,56);
 for(int k:{-1,1}){
  ball(face,{k*.538f,-.048f,-.014f},{.092,.13,.07},skin);
  ball(face,{k*.567f,-.05f,.049f},{.041,.059,.015},0xc36454);
  if(mom||sister){dot(face,{k*.565f,-.157f,.034f},.048,HONEY|GOLD);}
 }
 if(grandpa){
   ball(face,{0,.134,-.202},{.613,.517,.473},0x8a7982,44);
   for(int k:{-1,1}){
     ball(face.at({k*.491f,.165f,.019f}).rz(-.322f*k),{},{.12,.263,.162},hair,32);
     ball(face.at({k*.32f,.369f,.114f}).rz(-.52f*k),{},{.251,.138,.165},0xe2cdc0,32);
   }
   M lock=face.at({-.097f,.471,.179}).rz(.17);
   ball(lock,{},{.355,.147,.197},0xefe0d2,38);
   ball(lock,{-.131f,.025f,.012f},{.222,.139,.172},0xdac6bf,32);
 }else if(sister){
   ball(face,{0,.24,-.08},{.616,.456,.52},hair,36);
   for(int k:{-1,1}){
     M b=face.at({k*.326f,.362f,.224f}).rz(-k*.616f);
     ball(b,{},{.341,.171,.224},k>0?0x682337:0x803039,36);
     ball(b,{k*.228f,-.109f,-.072f},{.093,.245,.153},hair,32);
     arc(b,{-.19f,.07,.205},{0,.184,.177},{.15,.085,.196},.01,0xab4750);
   }
   M pin=face.at({.422f,.291f,.431f}).rz(-.546f);
   rod(pin,{-.078f,0,0},{.078,0,0},.017f,0xffce77|GOLD);
   star(pin.at({0,0,.022f}),.056,0xffe693|GOLD);
 }else if(mom){
 ball(face,{0,.112,-.175},{.62,.559,.494},hair,44);
 ball(face,{.20,.535,-.326},{.28f,smartStyle>=0?.21f+.04f*(smartStyle%3):.297f,.316},hair,36);
 
 M top=face.at({.155,.54,-.18}).rz(-.36);ball(top,{0,-.107,0},{.335,.08,.251},TEAL);
 for(int k:{-1,1}){
 M side=face.at({k*.267f,.323,.165}).rz(-k*.51).ry(k*.36);
 ball(side,{0,0,0},{.368,.195,.23},hair,36);
 ball(side,{.022f*k,.059,.044},{.305,.157,.214},0xb4a0ac,32);
 ball(side,{.219f*k,-.081f,-.048f},{.106,.235,.135},hair,28);
 arc(side,{k*-.205f,.08,.23},{k*.06f,.203,.224},{k*.23f,.046,.21},.012,0xe7c7ae);
 }
 }else{
 ball(face,{0,.191,-.164},{.601,.484,.489},hair,42);
 for(int i=0;i<5;i++){
 float x=-.41+.19*i;M o=face.at({x,.423f-.44f*x*x,.254f-.6f*x*x}).rz(.3+i*.055);
 ball(o,{},{.248,smartStyle>=0?.14f+.025f*(smartStyle%3):.184f,.22},smartStyle>=0?hair:(i==2?0x673142:hair),32);
 }
 for(int k:{-1,1})ball(face,{k*.49f,.175,.046},{.099,.215,.16},hair);
 arc(face,{-.04,.55,.05},{-.12,.8,.08},{-.31,.69,.095},.043,hair); 
 }
 for(int k:{-1,1}){
 M e=face.ry(.349f*k).at({0,0,.472});
 ball(e,{k*.102f,-.114f,-.041f},{.098,.045,.024},0xf38263);
 if(blink>.12f){
 ball(e,{0,-.012f,.026f},{.102,.123f*blink,.033},0xffefe0,28);
 M pu=e.at({ex*.049f,-.009f+ey*.05f,.055});
 ball(pu,{},{.06,.086f*blink,.022},CHOC);
 ball(pu,{0,-.009f,.014f},{.051,.069f*blink,.019},BLACK);
 ball(pu,{-.019f,.025f*blink,.032f},{.018,.019f*blink,.008},WHITE|GLOW,18);}
 float h=.115f*blink-.014f;
 arc(e,{-.106f,h*.53f-.024f,.057f},{0,h*1.42f+.025f,.087f},{.106f,.53f*h-.024f,.057f},.013,BLACK,8);
 if(sister)rod(e,{k*.076f,.59f*h-.011f,.039f},{k*.133f,h*.74f,.037f},.012,BLACK);
 if(mom||grandpa){
 rod(e,{k*.102f,.52f*h-.025f,.039f},{k*.133f,h*.62f,.037f},.01,BLACK);
 M glasses=e.at({0,-.015,.097});
 ring(glasses,.158,.0125,0x3a2130,40);
 arc(glasses,{-.131,.055,.01},{-.11,.115,.01},{-.055,.13,.01},.0085,IVORY);
 rod(glasses,{k*.156f,.004,.006},{k*.354f,.023,-.216},.011,0xa86a36|GOLD);
 }
 M brow=e.at({0,.174f+.029f*concern,-.011f}).rz(-k*(.02f+.43f*concern));
 arc(brow,{-.084,0,.028},{0,.039,.043},{.084,0,.028},.019,grandpa?0x79636a:(mom?0x634254:0x432437),8);
 for(int j=0;j<3;j++)dot(e,{k*(.084f+.035f*j),-.14f+.02f*(j%2),-.001f-.012f*j},.009,0x954338);
 }
 if(mom||grandpa)arc(face,{-.056,.01,.555},{0,.063,.601},{.056,.01,.555},.012,CHOC);
 ball(face,{0,-.078,.499},{.047,.032,.04},0xfb9264);
 if(grandpa){
   for(int k:{-1,1}){
     M whisk=face.at({k*.091f,-.137f,.507f}).rz(-k*.22f);
     ball(whisk,{},{.105f,.034f,.04f},0xc4a398,24);
   }
 }
 M lips=face.at({0,-.203,.467}).rx(.38);
 if(jaw>.02f){
   float open=.009f+.062f*jaw,half=.096f+.023f*smile-.044f*roundness;
   M center=lips.at({0,-open*.51f,.008f});
   ball(center,{},{half+.006f,open+.008f,.017f},mom||sister?0x8f3034:0x512234,26);
   ball(center,{0,0,.008f},{half,open,.013f},0x400f28,24);
   if(jaw>.26f)ball(center,{0,-open*.53f,.018f},{half*.63f,open*.283f,.004f},0xe87171,20);
   if(teeth>.09f)ball(center,{0,open*.51f,.019f},{half*.83f,open*.31f*teeth,.005f},0xfff0c7,20);
   return;
 }

 arc(lips,{-.091f-.036f*smile,.023f*smile,-.008f},{0,-.105f*smile,.014f},{.091f+.036f*smile,.023f*smile,-.008f},.014f,mom?0x982239:BLACK);
 if(smile>.58f)ball(lips,{0,-.017f,.012f},{.087f*smile,.022f*smile,.008},0x8f3034);
}
void seam(M m,V a,V b,float r,int c){tube(m,a,b,r,r,c,24);}
int freshCoat(bool mom,bool light){
 const int coats[]={0x338d68,0x457f8e,0xa76d51,0x786c9d,0x9b675f,0x486e9c,0x977444,0x648768,0xa4637f,0x647789};
 int c=coats[(freshOutfit+(mom?0:3))%10];
 if(light)c+=0x1e201b;
 return c;
}
void body(M root,bool mom){
 int coat=mom?0x137e80:0x263d69, light=mom?0x4bb6a6:0x375582;
 if(mode==6){coat=0xa83e5d;light=0xe47b85;}
 if(mode==7){coat=0x396156;light=0x71997e;}
 if(freshOutfit>=0){coat=freshCoat(mom,false);light=freshCoat(mom,true);}
 rod(root,{0,1.53},{0,1.802},.115,skin);
 tube(root,{0,.884},{0,1.582},.363,.262,coat,40);
 ball(root,{0,1.55},{.318,.135,.256},coat,32);
 tube(root,{0,.91},{0,1.01},.365,.352,light,40);
 for(int j=0;j<4;j++){float y=1.09f+.124f*j;dot(root,{0,y,.34f-(y-1.09f)*.145f},.0265,HONEY|GOLD);}
 if(mode==6||mode==7){
    for(int k:{-1,1}){
       ball(root.at({k*.14f,1.54f,.21f}).rz(-.58f*k),{},{.159f,.102f,.07f},mode==6?0xffc8a1:0xeee5d0);
    }
    if(mode==7)tube(root,{0,1.37,.30},{0,1.594,.278},.065,.04,0x9b3947);
    else dot(root,{0,1.51,.29},.049,HONEY|GOLD);
 }else if(mom){
 ball(root,{0,1.643,0},{.339,.112,.32},0xb03250);
 ball(root,{-.02,1.596,.032},{.34,.074,.329},0xee654b);
 M scarf=root.at({-.162,1.518,.26}).rz(-.26);ball(scarf,{0,-.139,0},{.087,.209,.056},0xb03250);ball(scarf,{-.046,-.084,.026},{.061,.155,.048},0xe34d45);
 dot(root,{.128,1.542,.281},.039,0xffbf42|GOLD);
 }else{
 for(int k:{-1,1}){
  M s=root.at({k*.152f,1.532,.209}).rz(k*-.45f);
  box(s,{0,0,0},{.21,.157,.081},0x456b91);
  rod(root,{k*.232f,1.559,.174},{k*.26f,1.203,.215},.046,0xa9622c);
  box(root,{k*.258f,1.29,.258},{.101,.072,.035},HONEY|GOLD);
 }
 box(root,{0,1.32,-.385},{.632,.689,.316},0x904833);
 }
}
void sleeve(M m,V a,V b,V c,bool mom){
 int col=mom?0x147d7a:0x2f4975;
 if(mode==6)col=0xa83e5d;
 if(mode==7)col=0x396156;
 if(freshOutfit>=0)col=freshCoat(mom,false);
 dot(m,a,.113,col);tube(m,a,b,.117,.097,col);dot(m,b,.098,col);tube(m,b,c,.103,.081,col);
 tube(m,mix(b,c,.67),mix(b,c,.94),.105,.095,mode==6?0xf98196:(mode==7?0x759482:(mom?0x60beaa:0x466689)));
 tube(m,mix(b,c,.75),mix(b,c,.81),.106,.103,mom?0xffce69:0x8ec4c7);
}
void coin(M m,float rad){
 m=m.zoom(rad);disk(m,{},1,.152,0xe67a13|GOLD,60);
 for(int k:{-1,1}){
 M f=k<0?m.ry(pi):m;
 disk(f,{0,0,.077},.92,.021,0xf0a92b|GOLD,48);
 ring(f.at({0,0,.096}),.889,.05,0xffe27e|GOLD);
 for(int j=0;j<22;j++)dot(f.rz(j*pi/11),{.732,0,.111},.027,0xffe483|GOLD);
 rod(f,{.024,-.435,.128},{.024,.482,.128},.087f,0xffed90|GOLD);
 rod(f,{-.243,.27,.128},{.024,.482,.128},.087f,0xffed90|GOLD);
 rod(f,{-.201,-.435,.128},{.239,-.435,.128},.084f,0xffed90|GOLD);
 }
}
void tin(M m){
 tube(m,{0,.01},{0,.44},.395,.39,0x225b67|GOLD,64,false);
 tube(m,{0,.44},{0,.005},.381,.381,0x422332,64,false);
 seam(m,{0,0},{0,.025},.39,0x3d1926);
 for(float h:{.026f,.437f})ring(m.at({0,h}).rx(pi*.5),.391,.019,0xffad47|GOLD,64);
 for(float h:{.071f,.391f})ring(m.at({0,h}).rx(pi*.5),.392,.006f,0xffda8a|GOLD,64);
 for(int j=0;j<20;j++){
 M a=m.ry(j*pi*.1);star(a.at({0,.223,.399}),j%2?.035:.075,0xffcf75|GOLD);}
 for(int j=0;j<7;j++){
 float u=pi*2*j/7;coin(m.at({.216f*cosf(u),.204f+.014f*(j%3),.216f*sinf(u)}).rx(-1.44f).ry(.26*sin(j)),.113);}
 coin(m.at({0,.236f,0}).rx(-1.46f),.115);
}
void hand(M m,float spread){
 ball(m,{.086,.047,-.029},{.103,.088,.091},skin);
 for(int j=0;j<3;j++){
 float x=.042f*j,y=.033-j*.03;
 rod(m,{x+.038f,y,-.054f},{x-.008f-spread*.069f,y-.01f+spread*.024f,-.048f-spread*.047f},.033,skin);}
 rod(m,{.112,.081,.0},{.022f+.063f*spread,-.009f+spread*.046f,.048f+spread*.041f},.044,skin);
}
void kitchen(){
 M m;
 box(m,{0,2,-2.35},{10,6,.15},0x61404c);
 for(int k=-10;k<11;k++)box(m,{k*.444f,2,-2.267},{.437,6,.033},k%3?0x8c5152:0x8a4a48);
 // night window
 M w=m.at({-.68,2.35,-2.19});
 box(w,{},{2.79,3.0,.123},0x40283c);box(w,{0,0,.07},{2.6,2.81,.054},0x373f84|FLAT);
 disk(w,{-.51,.89,.126},.289,.032,0xffda89|GLOW);
 for(int j=0;j<57;j++)dot(w,{(noise(j+2)-.5f)*2.39f,(noise(j+12)-.5f)*2.63f,.126},.009+.011*noise(j+21),0xc3c1f9|GLOW);
 for(int j=0;j<13;j++){
 float a=noise(j+4)*.58f;box(w,{(j-6)*.19f,-1.32f+a,.112f},{.21f,1.06f,.056f},0x202753|FLAT);
 for(int l=0;l<4;l++)if(noise(j*6+l)<.65f)box(w,{(j-6)*.19f-.029f,-1.14f+a-l*.136f,.149f},{.046,.06,.02},0xff8153|GLOW);
 }
 for(int j=-1;j<=1;j++)box(w,{j*1.26f,0,.191f},{.074,2.83,.116},0x5c2e33);
 box(w,{0,.245,.186},{2.6,.077,.13},0x632f33);
 box(w,{0,-1.391,.164},{3,.141,.43},0xbe6142);
 for(int k:{-1,1})for(int a=0;a<5;a++)tube(w,{k*(1.34f-.076f*a),-1.45,.21},{k*(1.25f-.118f*a),1.666,.21},.103,.131,a%2?0x8f2341:0xc53546,16);
 for(int k=0;k<2;k++){
 M s=m.at({1.52f,1.596f+1.105f*k,-1.874f});box(s,{},{1.793,.112,.625},0xb77245);
 for(int j=0;j<4;j++){
 M jar=s.at({-.621f+j*.421f,.055,0});float h=.26+.244*noise(j+k);
 tube(jar,{},{0,h},.163,.15,j%2?0xffab59:0x459799,24);tube(jar,{0,h},{0,h+.052f},.157,.157,0xa44a31,24);
 box(jar,{0,h*.5f,.15f},{.148,.108,.013},0xffdd9f);}
 }
 for(int i=0;i<21;i++){
 float x=i*.20f-2.37f;float h=3.18+.145*x*x;
 rod(m,{x,h,-1.535f},{x+.2f,3.18f+.145f*sq(x+.2f),-1.535f},.009,BLACK);
 dot(m,{x,h-.036f,-1.535f},.046,0xffb632|GLOW);}
 for(int j=-4;j<=4;j++)box(m,{0,.86f,.897f+j*.336f},{7,.127,.333},j%2?0xc06b43:0xc97746);
 // tea & books
 M s=m.at({-.888,.93,.67});
 tube(s,{0,0,0},{0,.374,0},.166,.203,0xe8613a,28);
 ring(s.at({-.186,.195,0}),.105,.035,0xe8613a);
 ring(s.at({0,.375,0}).rx(1.57),.204,.018,IVORY,40);tube(s,{0,.374,0},{0,.377,0},.184,.184,0x4f1b1b);
 for(int k=0;k<3;k++){
 M b=m.at({1.084f,.93f+k*.11f,.81f}).ry(.33*k);
 box(b,{0,.066,0},{.53,.095,.62},0xf4b570);
 for(float y:{.012f,.116f})box(b,{0,y,.0},{.56,.018,.66},k==1?0x15677b:0xab3734);
 }
}

// A separate piece of acting for the gift and letter scenes.
void ribbon(M w,float f) {
 int cream=0xffc955|GOLD;
 for(int side:{-1,1}){
   M q=w.rz(side*.33f);
   arc(q,{0,0,0},{.26f*side,.17f+.019f*f,0},{.242f*side,.041f,0},.024f,cream);
   arc(q,{.242f*side,.041f,0},{.203f*side,-.02f,0},{0,0,0},.024f,cream);
   arc(w,{0,0,0},{.135f*side,0,.092f},{.153f*side,-.051f,.207f},.018f,cream);
 }
 ball(w,{},{.064,.053,.061},0xffdf74|GOLD);
}
void surprise(float t){
 bool note=mode==3;
 float s=t/3.2f, u=smooth(.48,1.75,t),v=smooth(1.76,2.97,t),a=sin(3.1*t);
 float angle=note?-.21+.32*u:.25-.44*u+.15*v;
 M mom=M(V{-.01f,.019f*a,0}).ry(.016);
 body(mom,true);
 M n=mom.at({0,2.20,.033}).ry(angle).rx(.234-.193*v+.018*a).rz(-.08+.154*u-.121*v);
 float blink=1-.99*bump(t-1.203,.073)-.95*bump(t-2.49,.086);
 head(n,true,blink,.39f*angle,-.659f+.52f*v,.68f-.50f*u,-.24f+.81f*u+.32f*v);
 V loc=note?V(.059f-.093f*u,1.235f+.331f*u+.035f*v,.912f-.157f*u):V(.071f-.093f*u,1.15f+.178f*u-.103f*v,.833f+.361f*v);
 M boxFrame=M(loc).ry(-.216f+.341f*u).rx(note?-.26f+.176f*v:.026f*u);
 for(int k:{-1,1}){
    V end=boxFrame({k*(note?.315f:.433f),-.038f,note?.017f:.257f});
    sleeve(M(),mom({k*.274f,1.536f,0}),{k*.584f,1.15f,.331f},end,true);
    ball(M(end),{},{.095f,.094f,.107f},skin);
    for(int j=-1;j<2;j++){
       V d=end+boxFrame.vec({-.013f*k,.04f*j,.059f});
       rod(M(),d,d+boxFrame.vec({-.062f*k,.016f,.014f}),.026f,skin);
    }
 }
 if(note){
    box(boxFrame,{},{.658,.427,.034},0xffe6b8);
    for(int k:{-1,1})rod(boxFrame,{k*.308f,.194f,.024f},{0,-.005f,.024f},.009f,0xc57956);
    for(int k:{-1,1}){
        ball(boxFrame.at({.037f*k,.014f,.044f}).rz(-k*.688f),{},{.048,.08,.019},0xb32646);
    }
    for(int i=0;i<3;i++)box(boxFrame,{-.172f,-.098f-.028f*i,.02f},{.182f-.032f*i,.009,.011},0xc58d69);
 } else {
    box(boxFrame,{},{.818,.427,.591},0xc02944);
    box(boxFrame,{0,.16,0},{.872,.119,.625},0xf04a4b);
    box(boxFrame,{0,.004,0},{.138,.447,.636},0xffb72a|GOLD);
    box(boxFrame,{0,.218,0},{.875,.018,.122},0xffd352|GOLD);
    ribbon(boxFrame.at({0,.237,0}),a);
 }
 for(int j=0;j<3;j++){
   float r=sat((t-1.38-.38*j)/.7);
   if(r>0&&r<1)star(boxFrame.at({j%2?.352f:-.384f,.207f+.222f*r,.212f}).rz(.72f*r),.052f*sin(pi*r),0xffdb80|GLOW);
 }
}
void mother(float t){
 M mom=M(V{-.024f,0,0}).ry(.014);
 float breath=.018*sin(4*t),reach=smooth(.65,1.12,t),hide=smooth(1.66,2.42,t),change=smooth(6.87,7.54,t);
 float dropT=sat((t-7.68)/.396);
 V grip(.351f+.084f*reach,1.88f-.041f*reach+.066f*sin(3.1f*t),.805f);
 grip=mix(grip,{.543f,1.072f,.188f},hide);
 grip=mix(grip,{.184f,1.968f,1.018f},smooth(5.95,6.95,t));
 grip=grip+V(-.09f,-.058f,.05f)*change+V(.129f,.184f,-.068f)*smooth(7.77,8.24,t)+V(.205f,-.983f,-.297f)*smooth(8.14,8.876,t);
 float look=smooth(.61,1.38,t)-1.96f*smooth(1.51,1.98,t)+1.04f*smooth(5.95,6.62,t);
 float ee=smooth(6.94,7.46,t)-smooth(8.3,9.02,t);
 float blink=1-.96*bump(t-1.69,.067)-.99*bump(t-2.91,.072)-.98*bump(t-7.06,.074)-.98*bump(t-8.61,.074);
 M top=mom.at({0,breath,.044f*ee}).rz(-.03*look);
 body(top,true);
 M neck=top.at({0,2.195f,0}).ry(.34*look).rx(.058+.182*reach-.12*hide+.206*ee).rz(.085*look+.028*sin(3*t));
 head(neck,true,blink,look*.645f,-.19-.227*ee,.44+.36*hide-.54*smooth(8.62,9.32,t),.63-.88*reach+1.035*smooth(8.47,9.36,t));
 sleeve(M(),top({.278f,1.537f,0}),mix({.683f,1.426f,.277f},{.646f,1.183f,.15f},hide-change),grip+V(.14,.052,-.039),true);
 float opening=smooth(7.58,7.78,t);
 hand(M(grip),opening);
 V rest(-.402f,1.02f,.895f);
 sleeve(M(),top({-.278f,1.537f,0}),{-.541f,1.178f,.258f},rest,true);
 ball(M(rest),{},{.117,.094,.107},skin);
 for(int i=0;i<3;i++)ball(M(rest),{(i-1)*.057f,-.032f,.066f},{.041,.057,.087},skin);
 M bank=M(V{.091,.924,1.061}).ry(.1);
 tin(bank);
 V cp=grip-V(0,.084,0);
 if(t>=7.68)cp=V(.094+.014*dropT,1.826-.631*dropT*dropT,1.068-.004*dropT);
 if(t>=8.076){
 float h=t-8.076f;
 cp=V(.108f+.054f*smooth(0,.36,h),1.195f+.131f*abs(sin(21*h))*exp(-h*5.6f),1.064f+.098f*smooth(0,.26,h));}
 M cash=M(cp).ry(-.159f+.29f*sin(3*t)+.349f*dropT).rx(-dropT*1.78f+.24f*smooth(8.076,8.287,t)+.086f*sin(5.1*t));
 coin(cash,.122);
 for(float tt:{1.19f,7.59f,8.178f}){
 float u=(t-tt)/.46f;
 if(u>0&&u<1){for(int i=0;i<3;i++){float a=(i+.12f)*2*pi/3;
 V b=(tt>8?V(.11,1.441,1.11):cp)+V(cosf(a),sinf(a),.29f)*(.132f+.149f*u);
 star(M(b).rz(.638*u),(.037f+i*.004f)*sin(u*pi),0xffda78|GLOW);}}}
}
void boots(M m,bool broken){
 ball(m,{0,.15,.047},{.156,.136,.234},mode==2?0xa53529:0x87402c,32);
 tube(m,{0,.13,0},{0,.379,0},.137,.154,0x974a2f,28);tube(m,{0,.345,0},{0,.409,0},.162,.169,0x4d2830,28);
 ball(m,{0,.074,.058},{.177,.064,.25},0x311c2d);
 for(int i=-2;i<4;i++)box(m,{0,.045f,.076f*i},{.239,.05,.058},0x3c2232);
 if(broken){
 for(int k:{-1,1}){
 M tape=m.at({0,0,.126f+k*.021f}).rz(.036*k).ry(k*.18f);
 ball(tape,{0,.142,.0},{.163,.14,.043},k>0?0xabb6bc:0xd0c2a8);
 }
 }
 for(int i=0;i<3;i++)rod(m,{-.069f,.276f+.031f*i,.141f},{.069f,.276f+.031f*i,.141f},.013,0xf9ac4c);
}
void street(float t){
 bool happy=mode==2||mode==4;
 M w;
 box(w,{0,-.119,0},{19,.21,18},0x485287);
 for(int i=-8;i<9;i++){
 box(w,{0,-.045f,i*.58f},{4.76,.081,.567},(i%3)?0x686497:0x636195);
 for(int k:{-1,1}){
 box(w,{k*2.158f,.015f,i*.58f},{.246,.11,.572},0x9884a2);
 if(i%3==0){
 M h=M(V{k*3.254f,0,i*.58f}).ry(-k*1.571);box(h,{0,1.899,0},{1.7,4,1.71},i%2?0x58365d:0x424173);box(h,{0,1.396,.878},{1.203,1.17,.061},0x261f46);
 for(int n:{-1,1})for(int a:{-1,1})box(h,{n*.266f,1.391f+a*.251f,.92},{.46,.443,.025},i%2?0xf89d5a|GLOW:0x6580c9);}}
 }
 for(int i=-6;i<=6;i++){
 float x=i*1.349f,hh=1.62+3.4*noise(i+11);M b=M(V{x,0,-5.221f});box(b,{0,hh*.5f,0},{1.339f,hh,1},0x292957);
 for(int k=0;k<3;k++)for(float y=.4;y<hh-.2;y+=.407f)if(noise(i*51+k*7+int(y*57))<.63)
 box(b,{k*.374f-.374f,y,.52f},{.19f,.242f,.066},k==1?0x727aca|FLAT:0xf59d64|GLOW);}
 for(int k:{-1,1})for(int j=0;j<2;j++){
 M l=M(V{k*1.602f,0,-2.94f+3.3f*j+(k==1?.707f:0.f)});
 seam(l,{},{0,2.729},.046,0x261e41);seam(l,{0,2.55},{0,2.635},.214,BLACK);
 tube(l,{0,2.612},{0,3.061},.133,.19,0xffc36a|GLOW,6);
 tube(l,{0,3.05},{0,3.255},.264,.042,BLACK,6);
 for(int i:{-1,1})rod(l,{i*.14f,2.58,.086},{i*.171f,3.06,.092},.016,BLACK);
 dot(l,{0,3.264},.043,HONEY);}
 for(int i=0;i<28;i++){
 float x=(noise(i+26)-.5)*3.6,z=(noise(i*7+28)-.5)*7.8;
 ball(w,{x,-.005f,z},{.085f+.428f*noise(i+1),.007f,.026f+noise(i)*.05f},(i%4)?0x726b9c:0xc395a2,18);}
 if(!happy)for(int i=0;i<192;i++){
 float x=(noise(i*7+1)-.5f)*6,y=fmodf(noise(i+27)*5+500-3.656*t,5),z=(noise(i+87)-.5)*7.5;
 if(z>eye.z-.53f||(abs(x)<.49f&&z>-.6))continue;
 tube(w,{x,y,z},{x+.017f,y+.1f,z},.0015,.0007,0x9ab2ea,4);}
 float st=t-3.20f,step=.519f,ph=st/step;
 float z0=-1.02+.798*st;
 float sag=happy?0:bump(fmodf(ph+2,2)-1.39f,.301f);
 M root=M(V{.058f*cosf(ph*pi),-.063f*sag+.038f*abs(sinf(ph*pi))-.042f,z0}).rz(-.092f*sag+.037f*cosf(ph*pi));
 
 body(root,false);
 M hm=root.at({0,2.15,.111}).rx(.28+.158*sag-.184*smooth(3.8,4.54,t)).ry(-.11+.237*sin(4*t)).rz(-.13+.031*cos(4*t));
 if(happy)hm=root.at({0,2.15,.111}).rx(.09-.142*smooth(3.34,4.42,t)).ry(.24*sin(4*t)).rz(.08*cos(3*t));
 head(hm,false,1-.94*bump(t-3.74,.057)-.98*bump(t-4.529,.078),-.23f,-.29f+.26*smooth(3.76,4.45,t),happy?.13f:1.27f,happy?.86f:-.612f);
 for(int k:{-1,1}){
 float u=(ph-(k>0?1:0))*.5f,n=floor(u),f=(u-n)*2,h=sat(f-.986f);
 float z=-1.02f+.798f*step*(n*2+(k>0?1:0)+.50f+2*smooth(0,1,h));
 float lift=(.5f-.5f*cosf(2*pi*h))*(happy?.19f:(k==1?.089f:.181f));
 V toe={k*.172f,lift-.018f,z};
 M foot=M(toe).ry(k*.132f).rx(.207f*sin(h*2*pi));
 V hip=root({k*.157f,.964f,0}),ankle=foot({0,.256,0});
 V knee=mix(hip,ankle,.5)+V(k*.033f,0,.094f+.58f*lift);
 rod(w,hip,knee,.102,0x24243e);rod(w,knee,ankle,.095,0x313156);
 boots(foot,!happy&&k>0);
 float arm=(happy?.267:.175)*k*cosf(ph*pi);
 V handp=root({k*.414f,.868f+.031f*sag,arm+.151f});
 sleeve(w,root({k*.258f,1.525,0}),root({k*.436f,1.156f,arm*.32f}),handp,false);
 dot(w,handp,.097,skin);dot(w,handp+V(-.052f*k,.025,.063),.047,skin);}
}

// Four matching 3D portrait shots for dialogue. Heads and mouths use the same local transform.
void dialogue(float t){
 bool motherRole=mode==8;
 int side=(mode==5||mode==7)?1:-1;
 float u=sat(t/3.165f),a=smooth(0,1,u),beat=sin(pi*u);
 float k=side*(.199f-.06f*a);
 V camera=V(-.278f*side+.188f*side*a,2.079f+.035f*a,3.136f);
 V target=V(.086f*side,1.962f+.052f*a,.136f);
 cam(camera,target,1.77f-.259f*a,1.27f,.015f*side*(1-2*a));
 kitchen();
 M root=M(V{0,.014f*sin(5*t),0}).ry(k*.29f);
 body(root,motherRole);
 float joy=mode==6?.63f:mode==7?.52f:mode==8?.45f:.31f;
 float blink=1-.98f*bump(u-(mode-5)*.095f-.226f,.019f)-.96f*bump(u-.854f,.017f);
 M face=root.at({0,2.178f,.034f*beat}).ry(k-.158f*side*beat+.034f*sin(3*t))
             .rx(.089f-.047f*a+.048f*sin(6*t)+.031f*jaw).rz(.071f*side*sin(2*t));
 head(face,motherRole,blink,side*(.33f+.159f*a),-.11f+.191f*beat,.57f-.454f*a,
     -.186f+joy*smooth(.06f,.63f,u)+.172f*beat);
 for(int j:{-1,1}){
    float reach=j==side?beat*beat:.119f*beat;
    V elbow(j*.46f,1.163f,.249f);
    V wrist(j*(.37f-.138f*reach),1.027f+.39f*reach,.744f-.236f*reach);
    sleeve(root,{j*.263f,1.528f,0},elbow,wrist,motherRole);
    ball(root,wrist,{.105f,.098f,.092f},skin);
    dot(root,wrist+V(-j*.057f,.027f,.049f),.052f,skin);
 }
}
// Snow pass and railway miniatures. +Y up. The road runs along X under the slope.
const int SNOW=0xe3f6ff, ICE=0x9dcefc, STEEL=0x334568, TYRE=0x17142e, SIGNAL=0xff3827, GLASS=0x195a83;
float alpineHeight(float z){return max(0.f,(-z-1.88f)*.88f);}
void fir(float x,float z,float s){
 M t=M(V{x,alpineHeight(z)-.065f,z}).zoom(s);
 tube(t,{},{0,.79},.115,.064,0x472f49,7);
 for(int j=0;j<3;j++){
    float r=.69f-.123f*j,y=.39f+.51f*j;
    tube(t,{0,y},{0,y+1.08f},r,.014,j%2?0x166470:0x1b596a,9);
    tube(t,{0,y+.143f},{0,y+1.112f},r*.928f,.009,SNOW,9);
 }
}
void alps(bool night){
 M w;
 for(int i=-5;i<=5;i++){
   float x=i*6.76f, h=10.7f+8*noise(i+271);
   M peak=w.at({x,-.1,-21.6f-3.1f*noise(i+73)}).ry(.617f*i);
   tube(peak,{},{0,h},8.91,.022,night?0x3d5189:0x598dbe,7);
   tube(peak,{0,h*.54f},{0,h+.07f},4.29,.018,night?0x899fce:SNOW,7);
 }
 for(int i=-3;i<=3;i++){
    float x=i*7.45f, z=-14.12f;
    for(int k=0;k<4;k++)ball(w,{x+k*1.23f,11+noise(i+47)*3.34f+.133f*(k%2),z},{1.32f, .38f+.32f*noise(k+4),1.09f},(night?0x404680:0xffcfb7)|FLAT,14);
 }
 for(int i=0;i<13;i++)for(int j=-22;j<=22;j++)box(w,{1.06f*j,-.247f,-1.65f+.68f*i},{1.064,.45,.686},night?0x7594da:SNOW);
 M slope=w.at({0,-.173,-1.88}).rx(.72165);
 for(int i=-9;i<=9;i++){
    box(slope,{i*2.66f,0,-8.6},{2.67,.34,17.2},night?0x749edc:0xb4d3fa);
    if(abs(i)>1)for(int k=0;k<7;k++){
     float z=-1.96f-k*1.339f-.69f*noise(9*i+k);
     float x=i*2.66f+1.22f*noise(233*i+k);
     ball(w,{x,alpineHeight(z)-.081f,z},{1.74,.49,1.16},night?0x769fca:0xe8f6ff,12);
     if(k%2)fir(x-.513f,z,.49f+.45f*noise(k+i));
    }
 }
 for(int j=-8;j<=8;j++){
    float x=j*2.56f;
    if(abs(j)>1)fir(x+.355,-1.85f,.514f+.361f*noise(j+312));
    if(abs(j)>3)fir(x-.89f,2.633f,.412f+.59f*noise(j+92));
 }
 for(int k:{-1,1})for(int j=-9;j<=9;j++){
    if(k==-1&&abs(j)<2)continue;
    ball(w,{j*2.086f,.011f,k*1.74f},{1.398f,.221f+.113f*noise(55+j),.51f},night?0x97bce2:SNOW,12);
 }
}
void flakes(float u,bool cloud=false){
 M w;
 for(int i=0;i<(cloud?260:103);i++){
    V p=eye-cz*(1.39f+noise(i+153)*min(15.f,focus*1.41f));
    float span=-cz.dot(p-eye)*W/F;
    float x=(noise(33+i)-.5f)*1.54f+.061f*sin(i*5+u*5)+.114f*u;
    float y=1.11f-fmodf(noise(i+362)*2.23f+u*(.47f+.643f*noise(519+i)),2.23f);
    float r=span*(.0009f+.0032f*noise(i+83));
    ball(w,p+cx*(x*span)+cy*(y*span),{r,r*1.25f,r},0xecfaff|GLOW,6);
 }
}
void asphalt(){
 M w;
 for(int i=-12;i<=12;i++){
    box(w,{2.f*i,.007f,0},{2.009,.062,2.64},0x414666);
    box(w,{2.f*i,.043f,0},{1.17,.01,.043},0xffca67);
    for(int k:{-1,1}){
       box(w,{2.f*i,.043f,k*1.137f},{2,.01,.045},0xe9eefb);
       if(abs(i)>1){
          box(w,{2.f*i,.228f,k*1.348f},{.06,.41,.069},0xc0d4e5);
          box(w,{2.f*i,.393f,k*1.348f},{.072,.113,.072},0xff693b);
       }
    }
 }
}
void rolling(M m,float x,float z,float rad,float angle){
 M wheel=m.at({x,rad+.034f,z}).rz(angle);
 disk(wheel,{},rad,.127,TYRE,18);
 for(int k:{-1,1}){
   disk(wheel,{0,0,.069f*k},rad*.62f,.024,0xdbe9fc,14);
   disk(wheel,{0,0,.083f*k},rad*.307f,.013,STEEL,12);
   for(int j=0;j<3;j++){
    M slot=wheel.rz(j*2.095f);
    box(slot,{rad*.421f,0,k*.084f},{rad*.19f,rad*.112f,.012},TYRE);
   }
 }
}
void motor(M m,int paint,float pos,bool plow=false){
 ball(m,{0,.049,0},{.944,.018,.492},0x28233d,16);
 if(!plow){
    box(m,{0,.326,0},{1.556,.342,.756},paint);
    box(m,{-.078,.635,0},{.924,.342,.69},paint);
    box(m,{-.078,.807,0},{.978,.048,.742},paint);
    box(m,{.394,.641,0},{.031,.261,.633},GLASS);
    for(int k:{-1,1}){
       for(int i:{-1,1}){
          box(m,{-.08f+.21f*i,.644f,.35f*k},{.365,.245,.02},GLASS);
          box(m,{-.08f+.21f*i,.543f,.366f*k},{.355,.012,.017},0x66bbca);
          rolling(m,i*.501f,k*.365f,.175f,-pos/.175f);
       }
       box(m,{.78f,.375f,.262f*k},{.037,.118,.179},0xffdc77|GLOW);
       box(m,{-.785f,.351f,.264f*k},{.031,.104,.148},0xff4233|GLOW);
       box(m,{.36,.558,.407f*k},{.09,.073,.099},STEEL);
       tube(m,{-.248,.864,.013f},{-.198,1.005,.013f},.05,.048,0x603e46,8);
    }
    box(m,{0,.856,0},{1.066,.089,.55},STEEL);
    box(m,{-.138,.966,0},{.835,.176,.456},0x2994a6);
    for(int k:{-1,1})box(m,{-.138f+.26f*k,.969,0},{.054,.195,.483},0xffbd4f);
    box(m,{.793,.245,0},{.067,.074,.755},STEEL);
    box(m,{.79,.38,0},{.028,.084,.304},TYRE);
 } else {
    box(m,{0,.365,0},{2.27,.245,.861},STEEL);
    box(m,{.48,.884,0},{.804,.82,.896},0xff7616);
    box(m,{.89,1.017,0},{.029,.39,.803},GLASS);
    box(m,{-.618,.732,0},{1.246,.56,.921},0xf24b1a);
    for(int k:{-1,1}){
       box(m,{.476,1.009,k*.454f},{.673,.379,.024},GLASS);
       box(m,{.937,.691,k*.317f},{.082,.136,.21},0xffea99|GLOW);
       for(float v:{-.925f,-.405f,.674f})rolling(m,v,k*.419f,.251f,-pos/.251f);
       box(m,{-.621,.693,k*.463f},{1.21,.088,.022},0xffcf41);
       rod(m,{.765,.41,k*.35f},{1.359,.19,k*.42f},.049,STEEL);
    }
    box(m,{.48,1.291,0},{.901,.091,.973},0xffa225);
    tube(m,{.48,1.331,0},{.48,1.47,0},.092,.071,(sin(pos*6)>0?0xffca34:0xfe5723)|GLOW,10);
    M blade=m.at({1.41,.323,0}).ry(.42).rz(.16);
    box(blade,{},{.102,.552,1.577},0xff9b20);
    box(blade,{0,-.214,0},{.13,.081,1.58},0x24233d);
    for(int j=0;j<5;j++)box(blade,{.059,.08,-.588f+.289f*j},{.025,.197,.125},0xda3e1a);
 }
}
void gate(float lift,bool green){
 M w=M(V{-2.65,.05,-1.18});
 box(w,{0,.49,0},{.378,.978,.296},0xffa51c);
 box(w,{0,.856,0},{.407,.21,.32},BLACK);
 M arm=w.at({0,.85,0}).rx(-lift*pi*.496);
 box(arm,{0,0,1.1},{.137,.178,2.26},0xfff1c9);
 for(int i=0;i<5;i++)box(arm,{0,0,.134f+.457f*i},{.142,.187,.231},0xe7362b);
 tube(w,{0,0,-.071},{0,2.162,-.071},.068,.068,STEEL,10);
 box(w,{0,1.843,-.061},{.274,.793,.397},0x262138);
 for(int k:{-1,1})disk(w.ry(-1.57),{0,1.843f+.167f*k,.149},.139,.065,
                   (k>0?(!green?0xff3420|GLOW:0x6e344f):(green?0x29ffb2|GLOW:0x286454)),16);
}
void slide(float time,bool rollingNow){
 M w;
 float f=sat(time), lead=-9.36f+11.85f*(f*f*(1.9f-.9f*f));
 for(int j=0;j<104;j++){
   float shift=noise(j+275);
   float z=lead-5.68f*shift+.323f*cos(7*j+f*9);
   float x=sin(3.46f*j+f*.7f)*(.947f+.93f*f)+.318f*noise(j+93);
   float rad=.431f+.485f*noise(599+j);
   float rise=rollingNow?.22f*sin(9*f+2*j):0.f;
   float y=alpineHeight(z)+.113f+rise+.34f*noise(137+j);
   M snow=w.at({x,y,z}).rx(f*6.48+j);
   ball(snow,{},{rad,rad*.766f,rad*.93f},j%4?0xdcf3ff:0x93caff,10);
 }
 if(rollingNow)for(int j=0;j<82;j++){
    float q=fmodf(f*2+noise(j+23),1);
    float z=lead+1.4f*q-1.16f;
    dot(w,{(noise(j+1)-.5f)*(4+2*q),alpineHeight(z)+.385f+7*q*(1-q),z},
            (.064f+.053f*noise(j+57))*(1-.75f*q),0xfffaff|GLOW);
 }
}
void piled(float from){
 M w;
 for(int i=0;i<73;i++){
   float x=4.02f*(noise(i+72)-.5f),z=2.26f*(noise(i+9)-.5f);
   float r=.251+.288*noise(i+18);
   if(x<from&&abs(z-.51f)<.877f)continue;
   ball(w,{x,.14f+.22f*noise(i+67),z},{r,r*.74f,r},SNOW,12);
 }
}
void castOff(M blade,float u){
 for(int i=0;i<44;i++){
    float d=fmod(4*u+noise(i+186),1.f);
    float r=.03+.111*noise(i+46);
    ball(blade,{.224f-.64f*d,.096f+4.57f*d*(1-d),.26f+1.269f*d},{r,r*.79f,r},SNOW,10);
 }
}
void winterShot(float u){
 M w;
 float p=smooth(0,1,u);
 if(mode==20||mode==21||mode==22){
    float t=mode==20?.323f+.639f*u:(mode==21?.02f+.314f*u:.465f+.535f*u);
    float z=-9.36f+11.85f*(t*t*(1.9f-.9f*t));
    if(mode==20)cam({5.91f-2.752f*p,4.65f+.544f*p,5.93f-1.513f*p},{0,2.7f-1.67f*p,-3.71f+3.41f*p},7.3f-1.94f*p,.47,-.021f+.056f*p);
    if(mode==21)cam({-2.5f+2.68f*p,7.67f,1.89f},{0,5.395f,-8.047f},5.12f-1.18f*p,.42);
    if(mode==22)cam({-3.557f,alpineHeight(z)+3.687f,z+5.38f},{0,alpineHeight(z)+.196f,z},5.791f,.46,.056f-.09f*p);
    alps(false);asphalt();slide(t,true);
 }else if(mode==23||mode==24){
    bool open=mode==24;
    float x=open?-4.41f+4.332f*smooth(.28,.938,u):-5.821f+1.763f*smooth(-.2,.624,u);
    float lift=open?smooth(.01,.473,u):1-smooth(.02,.706,u);
    cam({-7.48f+1.32f*p,2.41f-.755f*p,3.442f-.294f*p},{-3.12f+.97f*p,1.031f,-.137f},4.35f-.733f*p,.814f,-.046f+.04f*p);
    alps(false);asphalt();gate(lift,open&&u>.35f);
    motor(M(V{x,.0,.517}),0xf34532,x);
 }else if(mode==25||mode==26){
    float x=-9.21f+13.344f*u;
    if(mode==25)cam({x+3.251f,2.31f-1.032f*p,4.528f},{x+.321f,.648f,.367f},3.685f-.553f*p,.69f,-.037f);
    else cam({5.016f,9.166f,3.652f},{0,1.413f,-1.074f},9.689f-1.952f*p,.17f,.048f);
    alps(false);asphalt();
    motor(M(V{x,0,.513}),0xf34532,x); motor(M(V{x-3.57f,0,.513}),0x159c97,x);
    motor(M(V{-x-4.475f,0,-.513}).ry(pi),0xfcb41c,-x);
 }else if(mode==27){
    cam({-4.517f+3.141f*p,2.341f+.786f*p,5.542f},{.041f,.461f,-.163f},6.201f-1.263f*p,.51f);
    alps(false);asphalt();piled(-3);
 }else if(mode==28){
    float x=-3.307f+4.726f*u;
    cam({x+3.292f,2.17f-.664f*p,4.199f},{x+.459f,.673f,.563f},4.215f-.336f*p,.68f);
    alps(false);asphalt();piled(x+1.513f);
    motor(M(V{x,0,.511}),0xffa834,x,true);
    if(x<.88f)castOff(M(V{x+1.395f,.167,.527}),u);
 }else if(mode==29){
    cam({-1.71f+3.266f*p,3.493f,3.315f},{1.21f+1.7f*p,2.719f+3.1f*p,-5.023f-3.342f*p},7.151f-1.374f*p,.457f,.014f);
    alps(false);asphalt();
 }else if(mode==30){
    cam({-.767f+.54f*p,1.48f,3.663f},{-.174f,.812f,1.14f},2.851f-.617f*p,.697f);
    for(int i=0;i<4;i++){
       float h=.196f*i+.165f;
       box(w,{0,h,0},{4.47,.19,2.62},i==0?0x3a4e71:(i==1?0x6296ce:(i==2?0xa4d4ff:SNOW)));
    }
    M ruler=w.at({-.418f,.326f+.631f*(1-p),1.366f});
    box(ruler,{0,.639,0},{.15,1.393,.048},0xffb719);
    for(int j=0;j<13;j++)box(ruler,{-.035f,.03f+.096f*j,.032f},{j%2?.064f:.103f,.017,.014},TYRE);
 }else if(mode==31){
    cam({-5.85f+1.886f*p,1.23f+.31f*p,2.02f},{-2.77f,1.481f,-1.001f},2.151f-.92f*p,1.01f);
    alps(false);asphalt();gate(0,false);
 }
 flakes(u,mode==29);
}

// Electric passenger train and alpine railway for winter operations.
void coaches(float x,bool day){
 for(int j=0;j<4;j++){
   M m=M(V{x-2.62f-j*5.281f,mode>=40?.164f:.074f,0});
   bool cab=j==0;
   box(m,{0,.441,0},{5.032,.263,1.01},0x242744);
   box(m,{0,.881,0},{5.103,.797,1.318},0xe33e41);
   box(m,{0,1.316,0},{5.045,.474,1.296},0xfbd5a4);
   box(m,{0,1.579,0},{5.107,.122,1.357},0x1e416b);
   box(m,{-.066,1.658,0},{4.791,.054,1.241},day?0xdef8ff:0xa7cfeb);
   box(m,{-2.594,1.04,0},{.21,.967,1.13},0x272440);
   for(int k:{-1,1}){
     box(m,{0,.803,.664f*k},{5.07,.066,.016},0xffd742);
     for(int i=0;i<6;i++){
        float z=.664f*k, cx=-1.871f+.73f*i;
        box(m,{cx,1.25,z},{.649,.431,.044},0x233351);
        box(m,{cx,1.25,z*1.041f},{.576,.372,.02},0xffbb64|GLOW);
        box(m,{cx,1.397,z*1.057f},{.522,.03,.016},0xfff1bc|GLOW);
        for(int s:{-1,1}){
           float y=cx+.157f*s;
           box(m,{y,1.141,z*1.059f},{.187,.162,.021},0x2f5475);
           box(m,{y,1.213,z*1.063f},{.18,.042,.023},0x72c3c1);
        }
     }
     box(m,{2.21,1.031,.665f*k},{.414,1.004,.029},0xecaa32);
     box(m,{2.21,1.243,.689f*k},{.285,.364,.021},GLASS);
     for(float x0:{-2.05f,-1.504f,1.441f,1.999f})
        rolling(m,x0,.42f*k,.208f,-x/.208f);
     for(int e:{-1,1})box(m,{1.78f*e,.361,.497f*k},{.847,.089,.07},0x7d8eac);
   }
   if(cab){
     box(m,{2.572,.951,0},{.107,.861,1.299},0xf99b22);
     box(m.at({2.553,1.307,0}).rz(.195),{},{.138,.39,1.198},0x174064);
     box(m,{2.601,1.313,0},{.135,.433,.049},0xff9d25);
     for(int k:{-1,1})disk(m.ry(1.57f),{.418f*k,.822,2.631},.092,.038,0xffec96|GLOW);
     box(m,{2.554,.456,0},{.193,.162,1.22},0x263650);
     box(m,{2.563,1.521,0},{.076,.077,.495},0xffb239|GLOW);
   }
 }
}
void railway(bool day,float u,float pos){
 M w;
 alps(!day);
 for(int i=-49;i<=49;i++){
    float x=i*.491f;
    box(w,{x,.014f,0},{.217,.083,1.382},0x624459);
    for(int k:{-1,1}){
       box(w,{x,.075f,.42f*k},{.496,.083,.077},0x719fb8);
       box(w,{x,.121f,.42f*k},{.496,.016,.093},0xebf8ff);
       if((x>pos||mode==36)&&!day){
          float z=.441f*k+noise(53+i)*.062f;
          ball(w,{x,.114,z},{.338f,.019f+(.022f+.115f*noise(i+733))*(mode==36?u:1),.112f},0xc8edff,9);
       }
    }
 }
 for(int j=-4;j<=4;j++){
    M post=w.at({j*5.011f,0,-1.47});
    tube(post,{},{0,2.91},.067,.043,STEEL,8);
    box(post,{0,2.91,.134},{.086,.087,.492},STEEL);
    box(post,{0,2.81,.326},{.269,.161,.277},0xffb958|GLOW);
    box(post,{0,2.918,.328},{.32,.071,.332},0x394065);
 }
 if(mode!=36)coaches(pos,day);
}
void railShot(float u){
 float p=smooth(0,1,u), x=-6.624f+u*11.417f;
 bool day=mode==39;
 if(mode==32)cam({x+4.086f,2.219f-.97f*p,3.72f},{x-.763f,.991f,.151f},3.903f-.89f*p,.683f,.048f-.096f*p);
 if(mode==33)cam({x-3.54f+p*1.181f,1.192f,2.541f},{x-2.991f+.751f*p,1.235f,.68f},1.872f-.792f*p,.64);
 if(mode==34)cam({x-6.41f,2.166f,3.686f},{x-3.91f+u*1.391f,1.012f,.34f},3.331f,.716f,.043f);
 if(mode==35){
    x=-5.811f+u*17.439f;
    cam({5.7f-3.8f*p,3.317f,5.181f},{-.154f,1.251f,.058f},6.404f,.46f,-.067f);
 }
 if(mode==36)cam({2.461f-1.33f*p,1.437f-.767f*p,1.153f},{.22f,.139f,.18f},2.03f-1.028f*p,.77f);
 if(mode==37)cam({x+1.442f-.659f*p,.433f,2.673f},{x-1.401f,.373f,.51f},2.754f-.58f*p,.652f,.04f);
 if(mode==38){
    x=-4.39f+u*14.117f;
    cam({5.872f,8.711f-.541f*p,3.283f},{-.61f,.365f,0},8.731f-1.2f*p,.31f,.053f);
 }
 if(day)cam({x+4.651f,1.692f+1.866f*p,3.349f+1.341f*p},{x-1.288f,1.141f,.017f},3.318f+2.435f*p,.41f);
 railway(day,u,x);
 if(!day)flakes(u,mode!=33);
}

// Early summer near the railway. Model coordinates follow the existing passenger train.
// The rescue trough crosses below both rails and stops short of the points.
void shelly(M base, float phase,float walk,float lift){
  const int olive=0x70993e,grass=0x9dcc57,shell=0x287358;
  float lean=sin(phase)*.058f*walk;
  M m=base.at({0,.009f*sin(phase*2)*walk,0}).rz(.02f+.019f*walk*cos(phase)).rx(lean);
  ball(m,{-.015,.139,0},{.286,.151,.224},shell,32);
  ball(m,{-.014,.096,0},{.294,.071,.23},0xffcb67,32);
  ball(m,{-.013,.132,0},{.298,.032,.239},0x468740,28);
  for(int j=-1;j<=1;j++){
    for(int k:{-1,1}){
      M tile=m.at({-.012f+j*.139f,.22f-.018f*abs(j),k*.124f}).rx(k*.536f).rz(-j*.288f);
      ball(tile,{},{.067,.033,.081},j==0?0x91c948:0x60ae55,16);
      ball(tile,{0,.023,0},{.042,.016,.051},0xc4dc58,14);
    }
    ball(m.at({-.015f+j*.148f,.282f-.024f*abs(j),0}).rz(-j*.321f),{},{.075,.027,.085},j==0?0x73c34a:0x88be43,16);
  }
  tube(m,{-.248,.102,0},{-.36,.077,0},.035,.004,olive,9);
  for(int a:{-1,1})for(int k:{-1,1}){
    float t=phase+((k*a>0)?pi:0);
    V hip(.136f*a,.111,.115f*k);
    V knee(.177f*a+.026f*walk*cos(t),.064f+.021f*walk*max(0.f,sin(t)),.192f*k);
    V foot(.185f*a+.068f*walk*cos(t),.032f+.05f*walk*max(0.f,sin(t)),.219f*k);
    rod(base,hip,knee,.048,olive);rod(base,knee,foot,.035,grass);
    ball(base,foot,{.065,.032,.049},grass,16);
    for(int n:{-1,1})dot(base,foot+V(.055,-.01,.019f*n),.011,IVORY);
  }
  V skull(.305f+.017f*lift,.201f+.061f*lift+.009f*sin(phase),.009f*sin(phase*.51f));
  rod(m,{.19,.142,0},skull,.066,grass);
  M h=m.at(skull).ry(-.12f-.156f*lift).rz(.123f*lift);
  ball(h,{},{.128,.101,.106},grass,24);
  ball(h,{.055,-.042,0},{.088,.053,.096},0xffe793,24);
  float blink=1-.968f*bump(T-1.42f,.074f)-.946f*bump(T-3.32f,.06f);
  for(int k:{-1,1}){
    V p(.059,.032,.079f*k);
    M e=h.at(p).ry(k==1?.51f:2.63f);
    ball(e,{},{.046,.053f*blink,.026},IVORY,22);
    ball(e,{0,0,.016},{.035,.043f*blink,.02},BLACK,20);
    if(blink>.5f)dot(e,{.008,.013,.035},.011,WHITE|GLOW);
    dot(h,{.133,-.008,.027f*k},.006,0x546622);
    ball(h,{-.005,-.012,.102f*k},{.024,.012,.006},0xff9750,12);
  }
  arc(h,{.112,-.043,-.074},{.18,-.082,0},{.112,-.043,.074},.006,0x5c3a32);
}
void summer(float u,bool drain,bool points){
 M w;
 for(int i=-19;i<=19;i++){
    float x=i*.49f;
    bool gap=drain&&(i==0);
    for(int k=-4;k<=6;k++){
       if(gap&&abs(k)<2)continue;
       box(w,{x,-.16f,1.44f*k},{.491,.32,1.442},k==0?0x887671:(k==-1?0x92ba57:0x96c34d));
    }
    if(!gap){
       box(w,{x,.018,0},{.189,.047,1.382},0x845240);
       for(int k=0;k<13;k++){
           float r=.021f+.032f*noise(213*i+k);
           float z=(noise(29*i-k)-.5f)*1.32f;
           ball(w,{x+.182f+.04f*sin(k*127.f),.015f,z},{r*1.48f,r*.68f,r},k%2?0xb3a59e:0x5e5d6b,8);
       }
    }
    for(int k:{-1,1}){
       box(w,{x,.114f,.42f*k},{.493,.151,.053},0x65596a);
       box(w,{x,.195f,.42f*k},{.493,.035,.088},0xa5baca);
       box(w,{x,.042f,.42f*k},{.493,.04,.134},0x564660);
       if(!gap)for(int j:{-1,1})box(w,{x,.069f,.42f*k+.092f*j},{.09,.043,.055},0x353454);
    }
    if(abs(i)%3==0){
       for(int n=0;n<4;n++){
        float z=-1.69f-.37f*n;
        M tree=w.at({x+.37f*n,0,z-1.65f}).zoom(.75f+.51f*noise(12*n+i));
        tube(tree,{},{0,1.65},.095,.054,0x774536,10);
        for(int k=0;k<4;k++)ball(tree,{.33f*sin(3.7f*k),1.09f+k*.29f,.33f*cos(k*2.56f)},{.63,.554,.601},k%2?0x66ad6d:0x2f8671,14);
       }
    }
    for(int k:{-1,1}){
      if(gap)continue;
      float z=k*(.82f+.44f*noise(97+i*k));
      for(int j=-2;j<=2;j++){
        tube(w,{x,0,z},{x+.049f*j,.106f+.071f*noise(i*j+139),z+.025f*j},.025,.001,0x49924e,6);
      }
      if(i%2)dot(w,{x,.153f,z},.041,i%3?0xffcf3f:0xff6b76);
    }
 }
 for(int j=-3;j<=3;j++){
   ball(w,{j*4.31f,-1.2f,-10.1f},{4,4.f+noise(j+6)*2,3.4f},0x4c9290,18);
   ball(w,{j*4.13f,4.f+.937f*sinf(j*81),-8.16f},{1.77,.265,.53},0xffe1b9|FLAT,14);
 }
 if(drain){
    box(w,{0,-.372,0},{.49,.082,4.31},0x49688b);
    for(int k:{-1,1})box(w,{.214f*k,-.17,0},{.062,.374,4.31},0xc6cfda);
    for(int k:{-1,1})box(w,{0,-.168,2.121f*k},{.489,.335,.067},0x8698af);
 }
 if(points){
    for(int k:{-1,1}){
     M p=w.at({1.02f,.127f,.354f*k}).ry(k*.148f);
     box(p,{.91f,0,0},{1.822,.113,.041},0x51566a);
     box(p,{.91f,.063,0},{1.822,.029,.061},0xf0bd70);
    }
 }
}
void signalPost(bool green){
 M m=M(V{1.376f,0,-.866f});
 box(m,{0,.118,0},{.26,.236,.244},STEEL);
 tube(m,{},{0,1.951},.053,.052,0x404765,9);
 M face=m.at({0,1.7,0}).ry(mode==44?-.98f:.206f);
 box(face,{},{.424,.942,.189},TYRE);
 for(int j:{-1,1}){
    disk(face,{0,j*.212f,.086},.172,.06,0x2d263e,22);
    bool on=green?j<0:j>0;
    disk(face,{0,j*.212f,.135},.145,.044,on?((green?0x32ffa9:0xff3213)|GLOW):0x524967,26);
 }
}
void tortoiseShot(float u){
 float e=smooth(0,1,u);
 float x=-.892f+.669f*u;
 M w;
 if(mode==40)cam({x+.761f,.32f+.12f*e,.388f},{x+.05f,.136f,0},.66f-.186f*e,.61f,.04f-.053f*e);
 if(mode==41)cam({4.772f+1.07f*e,2.14f-.56f*e,4.16f},{.107f,1.065f,0},4.388f-.217f*e,.45f);
 if(mode==42)cam({x-.854f,1.925f-.368f*e,1.067f},{x+.124f,.091f,0},1.57f-.506f*e,.44f,-.041);
 if(mode==43)cam({-.98f+.52f*e,1.786f,.445f},{1.113f,.117f,.068f},1.57f-.45f*e,.39f);
 if(mode==44)cam({-.278f+.761f*e,1.391f+.108f*e,.298f},{1.361f,1.735f,-.879f},.963f-.325f*e,.726f);
 if(mode==45)cam({-1.601f+1.83f*e,2.686f,2.661f},{0,.046f,.085f},2.637f-.989f*e,.49f,.02f);
 if(mode==46)cam({.044f+.18f*e,1.117f,.564f},{-.178f+.17f*e,-.088f,0},.908f-.211f*e,.47f,.026f);
 if(mode==47)cam({.32f-.54f*e,1.732f-.49f*e,.591f},{0,-.134f+.361f*e,0},.961f-.195f*e,.457f);
 if(mode==48)cam({2.963f+.62f*e,1.43f+.99f*e,3.639f},{-.254f,.938f,0},3.373f+.633f*e,.476f,-.027);
 if(mode==49)cam({.698f-.21f*e,.512f,.473f},{.066f,.239f,.198f},.504f-.06f*e,.61f,-.03);
 bool ditch=mode>=45&&mode<=48;
 summer(u,ditch,mode==43||mode==45);
 if(mode==41||mode==44||mode==48)signalPost(mode==48);
 if(mode==41||mode==48)coaches(mode==41?-.63f+1.19f*smooth(-.33f,.68f,u):-3.1f+9.62f*u,true);
 if(mode==40||mode==42||mode==43||mode==46||mode==47||mode==49){
    float y=.043f, z=0,turn=.0f;
    float scale=.461f,move=1,up=.4f,tilt=.0f;
    if(mode==43){x=.332f+.386f*e;move=.59f;}
    if(mode==46){
       x=-.406f+.406f*smooth(-.148f,.715f,u);
       float drop=smooth(.39f,.736f,u);
       y=.042f-.376f*drop+.031f*bump(u-.75f,.064f);
       tilt=-.55f*bump(u-.524f,.142f);
       move=1-drop;
    }
    if(mode==47||mode==49){
       float h=mode==49?1:smooth(.208f,.856f,u);
       x=0.f;y=-.326f+.49f*h;move=.06f;up=1;
       z=mode==49?.181f:.036f*h;
       turn=mode==49?-.66f:-.817f*h;
       M hand=w.at({0,y,z}).ry(turn);
       for(int k:{-1,1}){
         float side=k*(.143f-.035f*(mode==47?smooth(.04f,.31f,u):1));
         M finger=hand.at({0,0,side});
         rod(finger,{-.066,.047,0},{.064,.051,0},.033,0xffb137);
         rod(finger,{-.066,.047,0},{-.16,.176,0},.033,0xffa321);
         for(int f=0;f<3;f++)box(finger,{.018f-.024f*f,.081,0},{.012,.005,.026},0xffde8c);
       }
       ball(hand,{-.184,.208,0},{.107,.078,.161},0xf9a83a,20);
       rod(hand,{-.212,.232,0},{-.681,.689,-.2},.099,0x12687f);
    }
    M turtle=w.at({x,y,z}).ry(turn).rz(tilt).zoom(scale);
    if(mode<47)ball(turtle,{0,-.006,0},{.291,.014,.241},0x403648,14);
    shelly(turtle,12.566f*u,move,up+.28f*sin(4*u));
 }
}

// A keepsake changing hands. The close-up, two-shot and insert share the same table.
void sundayPeople(float u,bool insert){
 M w;
 float p=smooth(.04,.94,u);
 for(int side:{-1,1}){
   bool mother=side>0;
   float t=mother?u:u+.16f;
   M seat=w.at({.682f*side,.016f*sin(7*t),0}).ry(-side*(.402f+.126f*p));
   body(seat,mother);
   float close=1-.961f*bump(u-(mother?.49f:.24f),.025f)-.94f*bump(u-(mother?.91f:.78f),.023f);
   M face=seat.at({0,2.18f,.016f+.035f*p}).ry(-side*(.162f+.39f*p)).rx(.24f-.239f*p).rz(.038f*side+.073f*sin(5*t));
   head(face,mother,close,-side*.619f,-.541f+.62f*p,.62f-.421f*p,-.048f+.72f*p);
   for(int s:{-1,1}){
      bool inner=s!=side;
      V a=seat({.254f*s,1.52f,0});
      V b=inner?V(.373f*side,1.184,.41):V(1.04f*side,1.143f,.239);
      V c=inner?V(side*(.226f-.093f*p),1.011f,.728f+.023f*side):V(.763f*side,1.014,.432);
      sleeve(w,a,b,c,mother);
      ball(w,c,{.116,.079,.109},skin);
      if(inner)for(int i=-1;i<2;i++){
         rod(w,c+V(-side*.045f,.013f,.056f*i),c+V(-side*.116f,.003f,.044f*i),.028,skin);
      }
   }
 }
 coin(w.at({.012,.941,1.04}).rx(-pi*.5f),.127);
}
void momShot(float u){
 M w;
 float p=smooth(.02,.955,u);
 if(mode==9){
    cam({.343f-.806f*p,2.148f-.153f*p,2.652f},{.054f,1.014f,1.046f},1.131f-.484f*p,1.13f,.08f-.146f*p);
    kitchen();
    M page=w.at({.048,.942,1.056}).ry(-.12);
    box(page,{},{.717,.02,.504},0xffdf9b);
    for(int k:{-1,1}){
       rod(page,{k*.346f,.015f,-.247},{0,.015,.009},.007,0xb16055);
       ball(page.at({-.212f+.028f*k,.017f,.09}).rx(-1.571).rz(-k*.71f),{},{.036,.061,.008},0xb81d45,20);
    }
    coin(page.at({.075,.030f,.021}).rx(-pi*.5f).rz(.421f-.3f*p),.149);
    star(page.at({.15,.068,-.063}).rx(-1.42).rz(p),.026f+.021f*sin(pi*u),0xffdf77|GLOW);
 } else if(mode==10){
    cam({-.03f+.116f*p,2.047f,3.566f-.521f*p},{0,1.831f-.193f*p,.314f},2.93f-.282f*p,.827f);
    kitchen();sundayPeople(u,false);
 } else {
    cam({.35f-.688f*p,1.975f,2.328f},{0,1.037f,.829f},1.684f-.784f*p,1.24f,.021f);
    kitchen();sundayPeople(u,true);
 }
}

// A six-year-old's drawing inside the old note, seen from above.
void letterInside(float u) {
 float p=smooth(0,.95,u);
 cam({-.13f+.244f*p,2.81f-.37f*p,1.529f},{.008f,.942f,1.01f-.038f*p},1.129f-.32f*p,1.7f,-.03f+.07f*p);
 kitchen();
 M a=M(V{0,.935f,1.036f}).ry(.13f-.12f*p).rx(-pi*.5f);
 box(a,{},{.65,.83,.017},0xffe4ab);
 for(int i=0;i<3;i++){
   int n=24-i*4;
   for(int j=0;j<n;j++){
     if(j==7||j==14) continue;
     float x=-.25f+.021f*j,y=.305f-i*.071f;
     rod(a,{x,y+.018f*noise(41+j+30*i),.013},{x+.021f,y+.018f*noise(42+j+30*i),.013},.004f,0x5b5470);
     if(j%3!=1)rod(a,{x,y+.005f,.014},{x+.005f,y+.023f+.02f*noise(j*i+2),.014},.004f,0x5b5470);
   }
 }
 for(int i:{-1,1}){
   float x=i*.120f,y=i>0?.012f:-.091f,r=i>0?.065f:.046f;
   int ink=i>0?0x146663:0x2057b0;
   ring(a.at({x,y,.018f}),r,.005,ink,22);
   for(int k:{-1,1}){
     dot(a,{x+.34f*r*k,y+.16f*r,.017f},.007,ink);
     rod(a,{x,y-r*1.62f,.017f},{x+.12f*k,k==-i?-.196f:y-r*.89f,.017f},.006,ink);
     rod(a,{x,-.241f,.017f},{x+.058f*k,-.326f,.017f},.006,ink);
     if(i>0)rod(a,{x,y-r,.017f},{x+.067f*k,-.241f,.017f},.006,ink);
   }
   arc(a,{x-r*.39f,y-.2f*r,.017},{x,y-.7f*r,.017},{x+r*.39f,y-.2f*r,.017},.004,ink);
   if(i>0)rod(a,{x-.067f,-.241f,.017f},{x+.067f,-.241f,.017f},.006,ink);
   else rod(a,{x,y-r,.017},{x,-.241f,.017},.006,ink);
 }
 for(int k:{-1,1})ball(a.at({-.064f+.02f*k,.063f,.017}).rz(-k*.688f),{},{.027,.048,.006},0xc0273d);
}

// New original miniatures. Existing modes 0–49 remain byte-for-byte in legacy renderer.
// World units use +Y up and +Z toward viewer.
void freshPlane(float y,float width,float depth,int col,float zc=0){
 // Small quads avoid near-plane rejection on large floors.
 for(float z=zc-depth*.5f;z<zc+depth*.5f;z+=1.5f)
 for(float x=-width*.5f;x<width*.5f;x+=1.5f){
  float xx=min(x+1.5f,width*.5f),zz=min(z+1.5f,zc+depth*.5f);
  quad(project({x,y,z},{0,1,0}),project({xx,y,z},{0,1,0}),
       project({xx,y,zz},{0,1,0}),project({x,y,zz},{0,1,0}),col);
 }
}
void freshGround(int c){freshPlane(-.012f,36,32,c);}
void freshStrip(float y,float x0,float x1,float z0,float z1,int c){
 for(float z=z0;z<z1;z+=1.2f)
 for(float x=x0;x<x1;x+=1.2f){
  float xx=min(x+1.2f,x1),zz=min(z+1.2f,z1);
  quad(project({x,y,z},{0,1,0}),project({xx,y,z},{0,1,0}),project({xx,y,zz},{0,1,0}),project({x,y,zz},{0,1,0}),c);
 }
}
void freshPlant(M m,float s,int leaf=0x358b58){
 M a=m.zoom(s);
 tube(a,{0,0,0},{0,.72,0},.022,.013,0x436a42);
 for(int k=0;k<7;k++){
  float an=k*2.39f,y=.21f+.071f*k;
  V p={.22f*cos(an),y+.14f,.22f*sin(an)};
  rod(a,{0,y,0},p,.015,0x466d36);
  ball(a.at(p).ry(an).rz(.7),{},{.18,.069,.077},leaf+k*0x000300,16);
 }
}
void freshPot(M m,float s=1,bool dry=false){
 M a=m.zoom(s);
 tube(a,{0,0,0},{0,.33,0},.22,.30,0xb56b45,32);
 disk(a.rx(-pi*.5f),{0,0,.32},.31,.065,0x713d30,28);
 freshPlant(a.at({0,.36,0}).rz(dry?.95:0),.72,dry?0xa6a149:0x48a269);
}
void freshMaple(M m,float scale){
 M a=m.zoom(scale);
 rod(a,{0,0,0},{0,2.0,0},.145,0x795139);
 for(int i=0;i<7;i++){
  float an=i*2.39f;
  V p={.64f*cos(an),1.3f+.13f*i,.62f*sin(an)};
  rod(a,{0,.85f+.10f*i,0},p,.059,0x7e593f);
  for(int j:{-1,1}){
   V v=p+V(.22f*cos(an+j*.75f),.25f+.04f*j,.22f*sin(an+j*.75f));
   rod(a,p,v,.023,0x89634b);
   ball(a,v,{.031,.045,.033},0x93654d,10);
  }
 }
}
void freshTree(M m,float scale,int leaf=0x42865c){
 M a=m.zoom(scale);
 tube(a,{0,0,0},{0,1.9,0},.16,.095,0x754f39);
 for(int i=0;i<5;i++){
  float an=i*2.4f;
  V p={.58f*cos(an),1.33f+.15f*i,.56f*sin(an)};
  rod(a,{0,.8f+i*.15f,0},p,.071,0x76513d);
  ball(a,p+V(0,.32,0),{.62,.56,.57},leaf+0x000300*i,18);
 }
}
void freshHouse(M m,int wall,int roof){
 box(m,{0,.58,0},{1.30,1.16,1.26},wall);
 for(int k:{-1,1}){
  M r=m.at({k*.35f,1.24,0}).rz(-k*.58f);
  box(r,{},{.86,.11,1.43},roof);
 }
 box(m,{0,.34,.639},{.32,.68,.04},0x774b38);
 for(int k:{-1,1}){
  box(m,{k*.42f,.74,.645},{.29,.34,.045},0x225575);
  rod(m,{k*.42f-.14f,.74,.673},{k*.42f+.14f,.74,.673},.012,IVORY);
 }
}
void freshMill(M m,float u){
 tube(m,{0,0,0},{0,1.75,0},.58,.37,0xc39a6b,20);
 tube(m,{0,1.68,0},{0,2.24,0},.44,.06,0x573e36,24);
 box(m,{0,.32,.46},{.29,.64,.11},0x4f302b);
 box(m,{0,1.07,.475},{.22,.28,.04},0x304555);
 M sails=m.at({0,1.87,.55}).rz(u*1.35f+.32f);
 for(int j=0;j<4;j++){
  M a=sails.rz(j*pi/2);
  box(a,{0,.71,0},{.074,1.49,.074},0x603d2d);
  box(a,{.15,.95,0},{.29,.89,.06},0xf6dfad);
  for(int k=0;k<7;k++)box(a,{.14,.57f+k*.12f,.04},{.27,.025,.026},0x8c6446);
 }
 dot(sails,{},.13,WOOD);
}
void freshWater(float y,float deep,float span,int c,float u){
 freshPlane(y-.005f,span,deep,c);
 for(int i=0;i<28;i++){
  float x=(noise(i*2+67)-.5f)*span*.92f,z=(noise(i*5+16)-.5f)*deep*.92f;
  float l=.3f+noise(i*8)*.6f;
  rod(M(),{x,y,z},{x+l,y,z+.021f*sin(i+u*6)},.012,0x7fc4ce);
 }
}
void freshReeds(M m,float scale){
 M a=m.zoom(scale);
 for(int j=0;j<11;j++){
  float x=(noise(j+22)-.5f)*.7f,z=(noise(j+88)-.5f)*.6f,h=.55f+.52f*noise(j+8);
  rod(a,{x,0,z},{x+.06f,h,z+.06f},.021,0xa59846);
  ball(a,{x+.06f,h,z+.06f},{.037,.14,.039},0xb79750,12);
 }
}
void freshBoat(M m,int col){
 ball(m,{0,.15,0},{.74,.17,.27},col,30);
 for(int k:{-1,1})rod(m,{0,.26,k*.16f},{k*.80f,.29,0},.057,col);
 box(m,{0,.28,0},{.55,.035,.37},0x8a5f37);
}
void butterfly(M m,float u,float size){
 M a=m.zoom(size);float flap=.62f+.60f*sin(u*16);
 ball(a,{0,0,0},{.044,.15,.045},0x241927,16);
 for(int s:{-1,1}){
  M w=a.at({s*.03f,0,0}).ry(s*flap);
  ball(w,{s*.16f,.054,0},{.19,.184,.022},0x41263a,18);
  ball(w,{s*.16f,.052,.022},{.164,.155,.019},0xef8738,18);
  ball(w,{s*.10f,-.104,0},{.11,.114,.022},0x462636,16);
  ball(w,{s*.10f,-.105,.021},{.091,.092,.02},0xe4a13b,16);
  rod(w,{0,0,.045},{s*.27f,.132,.037},.009,0x4c282e);
  dot(w,{s*.24f,.136,.04},.021,0xffe4b3);
 }
}
void freshBlock(M m,float height,int col,bool garden){
 box(m,{0,height*.5f,0},{1.4,height,1.27},col);
 for(int r=0;r<int(height/.4f);r++)for(int k:{-1,0,1})
  box(m,{k*.41f,.24f+.40f*r,.64},{.29,.23,.026},0x32667e);
 if(garden){
  box(m,{0,height+.06f,0},{1.48,.12,1.35},0x456e46);
  for(int k=0;k<5;k++)freshPlant(m.at({(k-2)*.25f,height+.13f,.16f}),.58);
 }
}
void radiator(M m){
 for(int j=0;j<9;j++)box(m,{(j-4)*.12f,.24,0},{.10,.48,.16},0xe9ded1);
 rod(m,{-.55,.44,0},{.55,.44,0},.059,0xe5e0d5);
 rod(m,{-.55,.035,0},{.55,.035,0},.058,0xcca9a1);
}
void freshPipe(M m,V a,V b,float u,int col=0xe07045){
 rod(m,a,b,.095,col);
 for(int i=0;i<4;i++){float t=fmodf(i*.24f+u*.43f,1);dot(m,mix(a,b,t),.10,0xffbf61|GLOW);}
}
void seedPacket(M m){
 box(m,{0,0,0},{.42,.075,.31},0xd8aa6a);
 box(m,{0,.041,0},{.22,.01,.15},0xf2e5c1);
 for(int i=0;i<5;i++)ball(m,{-.14f+i*.065f,.050,.09},{.023,.013,.032},0x94622b,10);
}
void freshShelf(M m,int count){
 for(int i=0;i<4;i++){
  float y=.18f+i*.45f;
  box(m,{0,y,0},{1.4,.065,.47},0x6a6259);
  for(int j=0;j<count;j++){
   M a=m.at({(j-(count-1)*.5f)*.34f,y+.145f,0});
   box(a,{},{.30,.22,.35},j%2?0xbb8b53:0xd5b174);
   box(a,{0,.018,.178},{.16,.085,.008},0xe9dfc7);
  }
 }
 for(int k:{-1,1})box(m,{k*.67f,.89,0},{.05,1.76,.49},0x515d60);
}
void freshGreenhouse(M m,bool inside){
 int c=0xe5e8d3;
 if(!inside){
  box(m,{0,.45,0},{1.34,.9,1.61},0xcee0d5);
  for(int k:{-1,1})box(m.at({k*.36f,1.00,0}).rz(-k*.34f),{},{.78,.068,1.67},c);
 }
 for(int i=0;i<5;i++){
  float z=-.75f+i*.375f;
  for(int k:{-1,1})
   rod(m,{k*.64f,0,z},{k*.64f,.9,z},.027,0x708b87);
  rod(m,{-.64,.9,z},{0,1.21,z},.022,0x98a9a0);
  rod(m,{.64,.9,z},{0,1.21,z},.022,0x98a9a0);
 }
}
void tomato(M m,float u){
 tube(m,{0,0,0},{0,.8,0},.026,.015,0x4c7339);
 for(int i=0;i<5;i++){
  float y=.26f+i*.105f;int k=i%2?1:-1;
  ball(m.at({k*.14f,y,.02}).rz(k*.4),{},{.16,.06,.11},0x398a45,16);
  ball(m,{k*.12f,y-.055f,.12f+.018f*sin(u+i)},{.079,.078,.075},i<3?0xe05836:0xe89b32,18);
 }
}
void freshFacts(int n,int sh,float u){
 M w;float p=smooth(0,1,u);
 // Camera targets per stage preserve scene geography while adding genuine reveals.
 V aim(0,1,0),c(3.0,2.9,6.0);float wid=3.4;
 if(n==0){
  V a[6]={{0,1.0,0},{-.9,.36,.1},{0,1.86,.60},{-1.21,.36,.5},{1.7,.35,-.1},{0,.8,0}};
  float widths[]={4.8,2.8,1.85,1.85,3.1,5.2};aim=a[sh];wid=widths[sh];
  c=aim+V(sh==2?.2f:2.0f,sh==2?.18f:2.4f,5);
  cam(c+V(-.4f*p,.08f*p,0),aim,wid*(1-.06f*p),.72);
  freshGround(0x7b9d53);
  freshStrip(.031f,-2.13f,-.57f,-9,9,0x388fa8);
  for(int j=0;j<12;j++){box(w,{-2.22,.14,j*1.5f-8.25f},{.16,.32,1.5},0x8e9c55);box(w,{-.49,.14,j*1.5f-8.25f},{.16,.32,1.5},0x6c9147);}
  freshMill(w.at({0,0,0}),u);
  freshMill(w.at({.5,0,-3.8}).zoom(.83),u+.35);
  for(int j=0;j<12;j++)rod(w,{-1.95f,.065f,-2+.39f*j},{-1.18f+.22f*sin(u*5+j),.065f,-2+.39f*j},.018,0x91cbd1);
  for(int i=0;i<6;i++)freshTree(w.at({2.5f,0,1-i*1.1f}),.46f);
  if(sh==3){ // illustrative raised channel and moving water highlights
   box(w,{-1.45,.39,-.1},{.65,.16,1.55},0x4a9eb5);
   for(int i=0;i<5;i++)dot(w,{-1.45f,.49f,-.65f+fmodf(u*.7f+i*.3f,1.3f)},.043,0xb5e3e2);
  }
 }else if(n==1){
  V a[6]={{0,.55,0},{-1.65,.39,.7},{-.40,.22,1.05},{1.45,.36,.8},{.15,.95,-.32},{0,.5,0}};
  float widths[]={4.8,1.42,1.75,1.9,2.1,5.4};aim=a[sh];wid=widths[sh];cam(aim+V(2.7f-.5f*p,2.5,5),aim,wid,.74);
  freshWater(.01,30,30,0x286e95,u);
  for(int i=0;i<5;i++)ball(w.at({-2.8f+i*1.7f,-.1,-8-i%2}).rz(i*.2),{},{4.1,1.4,2.7},0x7594a5,18);
  ball(w,{0,.11,0},{1.62,.19,1.23},0xbfa05b,36);
  for(int j=0;j<18;j++)rod(w,{-1.38f+.15f*j,.22f,-.72f+.13f*noise(j)},{-1.28f+.15f*j,.24f,.91f-.12f*noise(j+8)},.034,0xddbd6d);
  freshHouse(w.at({0,.27,-.31}).zoom(.66),0xd7a451,0xa18146);
  freshHouse(w.at({-.83,.25,-.50}).zoom(.40),0xcaa35d,0xab873e);
  freshBoat(w.at({1.66f,.035f+.015f*sin(u*7),.71f}).ry(.14f+.08f*sin(u*3)),0xd3aa56);
  freshReeds(w.at({-1.7,.02,.65}),.78);
  freshReeds(w.at({-1.52,.02,1.1}),.49);
 }else if(n==2){
  V a[6]={{0,1.55,0},{0,1.5,-1},{-.34f,1.56,.7},{.46f,1.66,.15},{.4,1.9,.7},{0,1.1,0}};
  float widths[]={3.4,5.9,1.1,1.72,2.8,6};aim=a[sh];wid=widths[sh];cam(aim+V(1.5-.7*p,1.05,4.3),aim,wid,.72);
  freshGround(0x5a8051);
  for(int i=0;i<11;i++)if(i!=5){
    M t=w.at({(i%5-2)*1.5f,0,-1.2f-(i/5)*2.6f}).zoom(.82f+.28f*noise(i+7));
    rod(t,{0,0,0},{0,1.8,0},.10,0x75513d);
    for(int j=0;j<4;j++)tube(t,{0,.35f+j*.39f,0},{0,1.22f+j*.39f,0},.63f-.12f*j,.014,0x235d43+j*0x000600,12);
  }
  rod(w,{0,0,0},{0,2.55,0},.18,0x644332);
  for(int i=0;i<7;i++){
   float y=.8+i*.23f;
   for(int k:{-1,1}){
    V a={0,y,0},b={k*(1.03f-i*.07f),y+.18f,.09f};
    rod(w,a,b,.065,0x624934);
    for(int j=0;j<5;j++){
     V pos=mix(a,b,.25f+j*.14f)+V(0,-.09f,.07f+noise(i+j)*.1f);
     if(sh==4)pos=pos+V(k*p*.57f,p*noise(j+i),p*.25f);
     butterfly(w.at(pos).ry(k*.3f+j*.44f).rz(k*.4f),u+i+j,.48);
    }
   }
  }
  butterfly(w.at({-.32,1.56,.8}).rz(.22),u,.93);
 }else if(n==3){
  V a[6]={{0,2.2,0},{0,.92,0},{-.45,2.02,.08},{0,1.8,0},{.45,1.99,.18},{0,2.1,0}};
  float widths[]={3.8,3.4,1.55,3.7,2,5.7};aim=a[sh];wid=widths[sh];cam(aim+V(3.1-.45*p,sh==1?1.1:2.3,5),aim,wid,.67);
  freshGround(0x9ca9a3);
  for(int j=0;j<8;j++)freshBlock(w.at({(j%4-1.5f)*1.75f,0,-2.4f-(j/4)*1.9f}),1.4f+1.65f*noise(j+9),0xabb9bf,false);
  freshBlock(w,1.83,0xd2e0d1,true);
  for(int k:{-1,1}){
   box(w,{k*.43f,1.92,.12},{.30,.18,.7},0x9d835c);
   for(int j=0;j<3;j++)freshPlant(w.at({k*.43f,2.02,-.15f+j*.26f}),.76);
   for(int j=0;j<3;j++)freshPlant(w.at({k*.56f,.54f+j*.36f,.66}),.45);
  }
  freshTree(w.at({.34,1.94,-.22}),.35);
  for(int i=0;i<4;i++)rod(w,{-.20f,1.94,-.39f+i*.19f},{.20f,1.94,-.39f+i*.19f},.018,0xd3bb97);
 }else if(n==4){
  V a[6]={{0,.7,0},{-.9,.15,.25},{.45,.28,.6},{-.45,.16,.56},{.65,.62,.83},{0,.84,0}};
  float widths[]={3.8,2.05,1.6,2.5,1.5,4.8};aim=a[sh];wid=widths[sh];cam(aim+V(2.0f-.65f*p,2.0,5),aim,wid,.7);
  freshGround(0xd8eaf5);
  for(int i=0;i<5;i++)ball(w,{(i-2)*2.9f,.03,-4.5},{2.3,1.5+noise(i+8),2.2},0x908ba6,18);
  if(sh==4){
    box(w,{.65,.83,.39},{1.6,1.64,.12},0xffebcc);
    box(w,{.65,.065,.70},{1.6,.10,1.28},0xae8468);
    radiator(w.at({.65,.37,.62}));
    freshPipe(w,{.10,.35,.6},{.10,.05,.6},u);
  }else{
    freshHouse(w.at({.65,.03,-.15}),0xe4b48e,0x9a5748);
    freshHouse(w.at({2.05,.03,-1.2}).zoom(.64),0xaac1ce,0x5c7889);
    box(w,{-.87,.12,.46},{.76,.26,.78},0x85766c);
    tube(w,{-.87,.18,.46},{-.87,.50,.46},.17,.17,0x878b92);
    freshPipe(w,{-.87,.53,.46},{-.87,.31,1.0},u);
    freshPipe(w,{-.87,.31,1.0},{.70,.31,1.0},u);
    freshPipe(w,{.70,.31,1.0},{.70,.31,.41},u);
    if(sh==1||sh==3){box(w,{-.87,.025,.47},{.91,.08,.94},0xc36e47);for(int j=0;j<5;j++)dot(w,{-.87,.47+j*.12f,.46},.042+u*.01,0xf5dbc0);}
  }
 }else if(n==5){
  V a[6]={{0,.92,.1},{0,.67,.68},{0,.7,.85},{0,1.0,0},{0,1.0,.2},{0,1.0,0}};
  float widths[]={4.5,2.8,1.3,2.65,1.65,5.3};aim=a[sh];wid=widths[sh];cam(aim+V(sh==3?.2:1.6-.4*p,1.4,5),aim,wid,.66);
  if(sh==2||sh==3||sh==4){
   box(w,{0,.03,.1},{5,.12,5},0x909b9e);
   box(w,{0,1.5,-1.15},{5,3,.24},0xa2afb3);
   freshShelf(w.at({-.85,0,-.32}),4);freshShelf(w.at({.85,0,-.32}),4);
   if(sh==2){box(w,{0,.32,.62},{1.15,.64,.82},0x60777d);seedPacket(w.at({0,.66,.79}).ry(.17));}
  }else{
   freshGround(0xddeaf3);
   ball(w,{0,.65,-1.9},{3.7,2.1,2.8},0x9297a8,24);
   ball(w,{0,1.76,-2.3},{2.1,.99,1.7},0xcce3ee,24);
   M a=w.at({0,.02,.55});
   box(a,{0,.55,0},{1.04,1.10,1.14},0x788b92);
   box(a.at({0,1.08,0}).rx(-.27),{},{1.08,.12,1.23},0xc9d8da);
   box(a,{0,.43,.58},{.43,.86,.055},0x45565a);
   box(a,{0,.94,.60},{.81,.14,.035},0x73d5e7|GLOW);
   rod(w,{0,.025,1.1},{0,.025,4},.38,0xb7c4ce);
  }
 }else if(n==6){
  V a[6]={{0,.5,0},{0,.5,-1},{.13,1.04,0},{0,.53,.25},{.20,.65,.36},{0,.7,-1.1}};
  float widths[]={6.1,5.3,2.3,1.8,1.3,6.7};aim=a[sh];wid=widths[sh];cam(aim+V(sh==0?1.4f:2.4f-.5f*p,sh==0||sh==5?5.6:1.65,4.5),aim,wid,.72);
  freshGround(0xc6ad77);
  for(int i=0;i<5;i++)ball(w,{(i-2)*2.2f,.25,-6.2},{2.2,1.35f+noise(i),1.4},0xb99d76,20);
  if(sh==3||sh==4){
   freshGreenhouse(w,true);
   for(int k:{-1,1})for(int j=0;j<4;j++)tomato(w.at({k*.31f,.03,-.54f+j*.40f}),u);
  }else{
   for(int i=0;i<4;i++)for(int j=0;j<4;j++)
    freshGreenhouse(w.at({(i-1.5f)*1.48f,.03,-j*1.82f}),false);
  }
 }else if(n==7){
  V a[6]={{0,1.15,0},{0,.35,.1},{.14,1.75,.06},{0,1.82,-.25},{0,.36,.5},{0,1.13,0}};
  float widths[]={3.4,3.5,1.25,2.1,2.2,3.8};aim=a[sh];wid=widths[sh];cam(aim+V(.7-.45*p,sh==2?.0:.35,4),aim,wid,.69);
  box(w,{0,2.2,-1.7},{12,4.5,.25},0x24314b|DARK);
  freshStrip(3.1f,-6,6,-5,4,0x24314b|DARK);
  freshWater(.025,9,8,0x153e57,u);
  for(int j=0;j<12;j++){
   float x=(j%6-2.5f)*.7f,z=-1.28f+(j/6)*1.05f;
   ball(w,{x,2.42,z},{.61,.61,.71},0x3c4257|DARK,20);
   ball(w,{x,2.03f-.2f*noise(j),z},{.14,.58f*noise(j)+.14f,.22},0x41435e|DARK,16);
  }
  for(int j=0;j<78;j++){
   float x=(noise(j*2+20)-.5f)*3.15f,z=-1.3f+noise(j*3+6)*1.75f,y=1.88f+.28f*noise(j+4);
   rod(w,{x,y,z},{x+.02f*sin(u*4+j),y-.15f-.14f*noise(j*7),z},.006,0x659da2);
   dot(w,{x,y-.035f,z},.022f+.011f*noise(j),0x5edff4|GLOW);
  }
  if(sh==2){ball(w,{.14,1.75,.14},{.045,.038,.12},0x739a89,20);dot(w,{.14,1.75,.26},.047,0x80ffff|GLOW);}
  freshBoat(w.at({.05f+.17f*p,.05,.72}).ry(-.2),0x8a6552);
 }else if(n==8){
  V a[6]={{0,1,0},{-.68,.92,.1},{-.65,.72,.43},{.6,.43,.55},{.6,.62,.56},{0,.85,0}};
  float widths[]={3.6,2.0,1.15,1.8,1.25,4.4};aim=a[sh];wid=widths[sh];cam(aim+V(1.9-.55*p,1.5,4.8),aim,wid,.73);
  freshGround(0x999b76);
  for(int j=0;j<6;j++)freshMaple(w.at({(j%3-1)*1.6f,0,-1.5f-(j/3)*1.8f}),.9);
  freshMaple(w.at({-.69,0,0}),1.06);
  for(int j=0;j<9;j++){float x=(noise(j+33)-.5f)*4.2f,z=-.4f-noise(j+72)*3;
   ball(w,{x,.002,z},{.29,.02,.24},0xdde6dd,16);
  }
  freshPipe(w,{-.61,.91,.13},{-.49,.66,.52},u,0x6389ba);
  freshPipe(w,{-.49,.66,.52},{.48,.30,.52},u,0x6389ba);
  box(w,{.6,.23,.53},{.76,.44,.58},0x56676d);
  box(w,{.6,.48,.53},{.67,.09,.49},0xb1bcc3);
  if(sh==3)for(int j=0;j<6;j++)ball(w,{.38f+j*.075f,.57f+fmodf(u*.45f+j*.14f,.65f),.53},{.07,.11,.075},0xe6e7da,12);
  if(sh==4||sh==5){
   tube(w,{.6,.54,.56},{.6,.93,.56},.16,.15,0xb96a2c,36);
   disk(w.rx(-pi/2),{.6,-.56,.94},.16,.056,0xbea06a);
   box(w,{.6,.72,.71},{.20,.16,.015},0xffdfa1);
  }
 }else{
  V a[6]={{0,1.1,0},{0,1.0,-1.0},{-.08,.42,.49},{0,1.0,0},{.04,1.51,.43},{0,1.25,0}};
  float widths[]={4.2,5.6,1.35,2.5,1.43,6};aim=a[sh];wid=widths[sh];cam(aim+V(2.4-.6*p,1.5,5),aim,wid,.74);
  freshGround(0xc9a675);
  if(sh==3){
   box(w,{0,.07,0},{5,.14,5},0xb59773);box(w,{0,1.3,-1.1},{4,2.6,.3},0xb58f68);
   for(int j=0;j<3;j++){float x=(j-1)*1.25f;box(w,{x,.82,-.92},{.79,1.62,.1},0x594235);ball(w,{x,1.52,-.855},{.40,.4,.08},0x594235,18);}
   for(int j=0;j<4;j++)box(w,{.87,.10+j*.13f,.35-j*.16f},{.66,.20,.29},0xcabb92);
  }else{
   for(int j=0;j<8;j++){
    float x=j==0?0:(j%4-1.5f)*1.55f,z=j==0?0:-1.6f-(j/4)*1.5f, s=j==0?1:.65f+.35f*noise(j);
    M a=w.at({x,0,z}).zoom(s);
    tube(a,{0,0,0},{0,1.65,0},.72,.35,0xcda277,14);
    ball(a,{0,1.66,0},{.42,.37,.41},0x9c795c,16);
    box(a,{0,.32,.61},{.28,.64,.085},0x5c4338);
    box(a,{0,1.15,.45},{.26,.27,.065},0x6c4436);
   }
  }
 }
}
void freshRoom(int col,int floor){
 freshPlane(-.012f,26,22,floor);
 box(M(),{0,3.3,-1.65},{24,6.7,.25},col);
}
void freshBench(M m,int c){
 box(m,{0,.52,0},{1.4,.13,.48},c);
 for(int k:{-1,1})box(m,{k*.52f,.26,0},{.12,.52,.41},0x88674e);
 box(m,{0,.89,-.20},{1.4,.47,.09},c);
}
void freshTable(M m,int color){
 box(m,{0,.84,0},{1.40,.10,.68},color);
 for(int x:{-1,1})for(int z:{-1,1})
  box(m,{x*.59f,.39f,z*.25f},{.085,.79,.085},0x966e4d);
}
void freshActor(M m,int role,float u,float intent,bool speaks,int set,float concern,float smile,bool seated,bool walking,bool together){
 int keep=mode;float mouth=jaw,rr=roundness,tt=teeth;freshOutfit=set;
 mode=role; if(!speaks){jaw=roundness=teeth=0;}
 bool mom=role==8;
 M torso=m.at({0,seated?-.40f:0,0});
 body(torso,mom);
 // Existing individual faces, with coherent shoulders, hips and full shoes.
 for(int k:{-1,1}){
  float swing=walking?.30f*k*sin(u*2*pi):0;
  float step=walking?.11f*max(0.f,k*sin(u*2*pi)):0;
  int pants=role==6?0x65425c:0x35415b;
  if(seated){
   rod(m,{k*.16f,.58,0},{k*.18f,.49,.29},.115,pants);
   rod(m,{k*.18f,.49,.29},{k*.18f,.24,.30},.112,pants);
   boots(m.at({k*.18f,0,.30}).zoom(.70),false);
  }else{
   rod(m,{k*.15f,.96,0},{k*.17f,.60,.55f*swing},.116,pants);
   rod(m,{k*.17f,.60,.55f*swing},{k*.17f,.38f+step,swing},.11,pants);
   boots(m.at({k*.17f,step,swing}).zoom(.84),false);
  }
  bool inner=mom?k==1:k==-1;
  float reach=inner?intent:.13f;
  V el={k*.43f,1.20f,.17f+.14f*reach};
  V wrist={k*(together&&inner?.43f+.17f*reach:.42f-.16f*reach),1.02f+.18f*reach,.31f+.34f*reach};
  if(set==4&&mom&&inner){wrist={.35,1.65,.43};el={.49,1.28,.27};}
  sleeve(torso,{k*.26f,1.53,0},el,wrist,mom);
  ball(torso,wrist,{.106,.093,.094},skin);
 }
 float blink=1-.96f*bump(u-(mom?.32:.69),.026f);
 M face=torso.at({0,2.178f,.017f*sin(u*9)}).ry(.07f*sin(u*3)).rx(.06f*cos(u*4)).rz(.025f*sin(u*6));
 head(face,mom,blink,.12*sin(u*3),-.07,concern,smile);
 mode=keep;jaw=mouth;roundness=rr;teeth=tt;freshOutfit=-1;
}
void freshMoms(int n,int sh,float u){
 M w;float p=smooth(0,1,u);int child=n%2?5:6;
 float propY=.95f,propZ=.74f;
 bool outdoor=n==0||n==4||n==8;
 V left(-.73,0,.0),right(.78,0,.0);
 if(n==1){left=V(-1.04,.0,-.15);right=V(.66,0,.08);propY=.62f;propZ=.66f;}
 if(n==4||n==8){propY=n==4?2.94f:.12f;propZ=n==4?.26f:1.03f;}
 if(n==5){propY=1.16;propZ=.69;}
 if(n==6){propY=1.04;propZ=.68;}
 if(n==7){propY=1.32;propZ=.69;}
 V a[8]={{0,1.44,0},{-.69,1.9,.06},{0,propY,propZ},{.74,1.90,.06},{0,1.27,.48},{0,1.59,0},{-.73,2.16,.12},{.78,2.16,.12}};
 float widths[]={3.3,1.76,1.35,1.76,2.1,2.85,1.29,1.29};
 V aim=a[sh];float wid=widths[sh];
 float side=n%3==0?.60f:n%3==1?-.65f:0;
 V c=aim+V((sh==1||sh==6?-.22f:sh==3||sh==7?.26f:.10f-.24f*p)+side,sh==2?1.05:.18f,4.0f);
 if(sh==5){c.x+=n%2?.63f:-.63f;c.y+=.22f;}
 if(n==1&&(sh==1||sh==6)){aim=left+V(0,1.85,.10);c=aim+V(-.25,.18,4);}
 if(n==1&&sh==2){aim=V(.66,.70,.34);c=aim+V(.16,.9,4);}
 if(n==6&&sh==0){aim=V(.68,1.56,.0);c=aim+V(.35,.22,4);wid=2.7;}
 cam(c,aim,wid*(1-.05f*p),sh==2?1.05:.76);
 if(n==0){
  freshGround(0x7b9d5e);
  for(int j=0;j<8;j++){
   box(w,{(j-3.5f)*.55f,.53,-1.2},{.49,1.06,.10},0xbd9869);
   freshPlant(w.at({(j-3.5f)*.56f,0,-.96f}),.84);
  }
  freshTree(w.at({-1.7,0,-.9}),1.0);
  freshTable(w,0xbd9568);freshPot(w.at({-.22,.89,.64}),.42,sh<4);
  M a=w.at({.28,.91,.70}).rz(-.10f*p);
  tube(a,{0,0,0},{0,.25,0},.16,.13,0x4f9c83,24);
  rod(a,{.10,.13,0},{.32,.30,0},.046,0x4f9c83);
  ring(a.at({-.12,.16,0}),.15,.025,0x296c65,22);
  if(sh>=4&&sh<=5)for(int j=0;j<5;j++)dot(w,{.25f-j*.08f,.98f+fmodf(u*2+j*.14f,.24f),.72},.018,0x8fe0e9);
 }else if(n==1){
  freshRoom(0xc9dfde,0xb3c5cd);
  box(w,{0,1.75,-1.49},{1.55,1.4,.065},0xd2ebf2);
  for(int k:{-1,1})box(w,{k*.4f,1.75,-1.43},{.05,1.4,.05},0xefeee4);
  box(w,{-1.04,.40,-.75},{.89,.63,1.44},0x768e98);
  box(w,{-1.04,.76,-.72},{.86,.18,1.4},0xf1eee4);
  box(w,{-1.04,.90,-1.13},{.68,.13,.37},0xfffae9);
  box(w,{-1.04,.86,-.44},{.82,.09,.86},0x75adbe);
  freshBench(w.at({.66f,0,.08f}).zoom(.77),0x8eafbd);
  box(w,{1.55,1.0,-.64},{.40,.06,.37},0xc8d6d8);
  rod(w,{1.54,.02,-.65},{1.54,1.52,-.65},.025,0x81939c);
 }else if(n==2){
  freshRoom(0xf0c79f,0xc18c61);
  box(w,{0,.51,-1.19},{4.0,1.02,.54},0xa15a41);
  box(w,{0,1.06,-1.19},{4.0,.10,.61},0xf0d8ab);
  for(int i=0;i<4;i++)box(w,{(i-1.5f)*.93f,1.94,-1.25},{.87,.69,.43},0xd5a568);
  freshTable(w,0xc88d55);
  tube(w,{0,.89,.70},{0,1.09,.70},.16,.28,0xecc16f,32);
  ball(w,{0,1.09,.70},{.24,.045,.24},0xe7d09d,24);
  for(int j=0;j<3;j++)ball(w,{-.45f+j*.15f,.91,.58},{.07,.035+.018f*(sh>=4),.08},0xbd8247,18);
 }else if(n==3){
  freshRoom(0xc2b09b,0x9e8069);
  for(int j=0;j<3;j++)box(w,{0,1.36+j*.30f,-1.48},{2.7,.085,.25},0xb38354);
  for(int j=0;j<7;j++)box(w,{(j-3)*.34f,1.49+(j%2)*.3f,-1.35},{.23,.2,.22},0x85786d+j*0x030200);
  freshTable(w,0x94603e);
  M a=w.at({0,1.08,.68});
  ball(a,{0,0,0},{.32,.32,.095},0x664b3b,32);ball(a,{0,0,.09},{.28,.28,.022},0xeeddb4,32);
  for(int i=0;i<12;i++)dot(a,{.24f*sin(i*pi/6),.24f*cos(i*pi/6),.116},.018,0x51413c);
  rod(a,{0,0,.13},{.13,.06,.13},.019,0x52433c);
  rod(a,{0,0,.13},{.18f*sin(sh>=4?u*2:.6),.18f*cos(sh>=4?u*2:.6),.13},.013,0x60534b);
 }else if(n==4){
  freshGround(0x778995);
  box(w,{0,.015,-.55},{13,.07,2.3},0xa9b0b2);
  for(int k:{-1,1}){
   box(w,{k*1.66f,1.3,-1.0},{.12,2.6,.12},0x4e6f76);
   freshTree(w.at({k*2.4f,0,-2.0}),1.05,0x678c72);
  }
  box(w,{0,2.6,-1.0},{3.5,.13,.72},0x54767d);
  M a=w.at({-.25f+.24f*p,2.76f,.25f});
  ball(a,{0,0,0},{.97,.20f,.66},0xc64d58,30);
  rod(a,{0,.03,0},{0,-1.48,0},.039,0x674b52);
  for(int j=0;j<40;j++){
   float x=(noise(j+22)-.5f)*4.2,z=.4f+noise(j*3)*.85f,y=fmodf(u*3+noise(j*4)*2.9f,2.9f);
   if(y>2.8||abs(x)>.98f)rod(w,{x,y,z},{x+.04f,y-.19f,z},.0085,0xacd5dd);
  }
 }else if(n==5){
  freshRoom(0x897fa1,0xad8265);
  box(w,{0,1.72,-1.48},{2.2,1.73,.08},0x5c5675);
  box(w,{0,.98,.22},{1.44,.34,.85},0x48323b);
  box(w,{0,.68,.02},{1.42,.36,.37},0x4c3338);
  for(int k:{-1,1})box(w,{k*.62f,.38,.24},{.13,.76,.52},0x45323a);
  for(int j=0;j<15;j++){
   float x=(j-7)*.088f;
   box(w,{x,1.16,.65},{.084,.055,.31},0xf6e8cf);
   if(j%7!=2&&j%7!=6)box(w,{x+.04f,1.21,.58},{.046,.07,.16},0x362934);
  }
 }else if(n==6){
  freshRoom(0x8c6e7e,0x9a7258);
  box(w,{0,.12,-.99},{4,.24,1.13},0xb1855d);
  for(int k:{-1,1})for(int j=0;j<2;j++)freshBench(w.at({k*1.72f,0,-.38f-j*.85f}).zoom(.7),0x88534f);
  freshTable(w,0x9b7252);
  M a=w.at({0,.95,.68}).rz(.1).ry(-.15);
  tube(a,{-.31,0,0},{.31,0,0},.087,.085,0xf1e4b8,24);
  tube(a,{-.025,0,0},{.025,0,0},.094,.094,0xc44e62,24);
  box(w,{0,1.91,-1.46},{2.6,.72,.07},0x624d65);
  for(int k:{-1,1})star(w.at({k*.8f,1.91,-1.35}),.2,HONEY|GOLD);
 }else if(n==7){
  freshRoom(0xb9c5be,0xb89c8a);
  for(int j=0;j<3;j++){
   float x=(j-1)*1.12f;
   box(w,{x,2.14,-1.5},{.91,.72,.055},0xa17a54);
   box(w,{x,2.14,-1.462},{.79,.60,.022},0xd9ccb1);
   ball(w,{x,2.22,-1.438},{.21,.15,.013},0x8dafa0,16);
  }
  for(int k:{-1,1})rod(w,{k*.32f,.05,.47},{k*.22f,1.77,.56},.044,0xa17b53);
  rod(w,{0,.05,.12},{0,1.78,.56},.04,0x986e4b);
  box(w,{0,1.35,.66},{.85,.83,.055},0xffe7b5);
  ball(w,{-.13,1.42,.695},{.18,.20,.012},0x7aabc1,18);
  ball(w,{.06,1.19,.695},{.22,.12,.013},0x65895f,18);
  if(sh>=4)ball(w,{.23,1.48,.695},{.12,.16,.013},0xe3a046,18);
  rod(w,{.44,1.03,.81},{.18,1.25+.14f*p,.73},.025,0x7b523d);
 }else if(n==8){
  freshGround(0xe4c48a);
  freshStrip(.04f,-10,10,-5.2f,-1.0f,0x438fbc);
  for(int j=0;j<7;j++)rod(w,{-4.0f,.075f,-1.03f-j*.47f},{4,.075f,-1.05f-j*.47f+.05f*sin(u*4+j)},.024,0xaee0db);
  freshBench(w.at({0,0,0}).zoom(1.45),0xb18b56);
  M a=w.at({0,.09,1.02f});
  for(int i=0;i<8;i++)ball(a.rz((i-3.5f)*.19f),{0,.045,.04},{.083,.11,.035},0xe6b2a0-i*0x020100,18);
 }else{
  freshRoom(0xcaa984,0x895f4b);
  for(int k:{-1,1}){
   float x=k*1.55f;
   box(w,{x,1.27,-1.25},{1.36,2.54,.43},0x72523f);
   for(int r=0;r<5;r++){
    box(w,{x,.24f+r*.46f,-1.0},{1.38,.07,.42},0xae8156);
    for(int i=0;i<8;i++)box(w,{x+(i-3.5f)*.15f,.43f+r*.46f,-1.0},{.12,.25+.07f*noise(i+r),.23},i%3==0?0x597e86:i%3==1?0xa85d57:0xd7bf86);
   }
  }
  freshTable(w,0xa16e45);
  for(int k:{-1,1}){
   M a=w.at({k*.18f,.93,.69}).rz(k*.10f);
   box(a,{},{.36,.065,.45},0xf3e2af);
   for(int j=0;j<4;j++)rod(a,{-.13,.04,-.13f+j*.072f},{.12,.04,-.13f+j*.072f},.008,0x967d70);
  }
 }
 // Staging: actors retain their own expressions and mouth cues, and gesture toward one another.
 if(sh>=4&&sh<=5){left.x+=.07f+.06f*p;right.x-=.07f+.06f*p;}
 bool walk=(n==4||n==6||n==8)&&(sh==0||sh==3);
 if(walk)right.z=.13f+.29f*p;
 bool seated=n==8&&sh>=4&&sh<=5;
 bool motherSeated=n==1;
 bool childSeated=n==1&&sh>=4&&sh<=5;
 if(n==1)left.y=.30;
 if(n==6&&sh==0)left.x=-2.2f+.30f*p;
 if(n==4&&sh<4)right.x+=.32f;
 if(n==8&&seated){left.y=.24f;right.y=.24f;}
 if(n==1&&sh==0)right.z=.25f+.16f*p;
 float concern=sh<4?.36f:.10f,smile=sh<4?.12f:.65f;
 if(n==2||n==7)smile=.45f+.26f*p;
 if(sh==6||sh==7)smile=.22f+.35f*p;
 freshActor(w.at(left).ry(.13f+.22f*p),8,u,.27f+.68f*p,sh==6,n,concern,smile,motherSeated||seated,false,sh>=4&&sh<=5);
 freshActor(w.at(right).ry(-.15f-.30f*p),child,u,.38f+.51f*p,sh==7,n,concern,smile,childSeated||seated,walk,sh>=4&&sh<=5);
}

// General compositional miniature renderer. Model never emits code.
// Frozen numeric scene-data ABI: 15 header, 12 floats per object, 10 per actor.
static float dynamicData[15+16*12+3*10];
static int dynamicLen=0;
int dynSky=0x85bad9,dynWorld=0,dynGround=0x8e9868;
extern "C" float* scene_buffer(){return dynamicData;}
extern "C" int scene_set(int n){
 dynamicLen=0;
 if(n<39||n>237)return 0;
 for(int i=0;i<n;i++)if(!(dynamicData[i]>=-16777215.f&&dynamicData[i]<=16777215.f))return 0;
 int objs=(int)dynamicData[12],acts=(int)dynamicData[13];
 if(objs<2||objs>16||acts<0||acts>3||n!=15+12*objs+10*acts)return 0;
 dynamicLen=n;return 1;
}
int tint(int c,float scale){
 int r=(c>>16)&255,g=(c>>8)&255,b=c&255;
 return ((int)min(255.f,r*scale)<<16)|((int)min(255.f,g*scale)<<8)|(int)min(255.f,b*scale);
}
void dynArch(M m,int c){
 for(int k:{-1,1})box(m,{k*.39f,.38,0},{.19,.76,.26},c);
 for(int j=0;j<11;j++){float a=j*pi/10;M r=m.at({.39f*cos(a),.76f+.39f*sin(a),0}).rz(a-pi/2);box(r,{},{.19,.15,.26},c);}
}
void dynSeat(M m,int c,bool back){
 box(m,{0,.54,0},{.60,.10,.51},c);
 for(int x:{-1,1})for(int z:{-1,1})box(m,{x*.235f,.265f,z*.19f},{.075,.53,.075},tint(c,.68));
 if(back){for(int x:{-1,1})box(m,{x*.235f,.82,-.22f},{.07,.6,.07},tint(c,.7));box(m,{0,1.03,-.22},{.58,.38,.09},c);}
}
void dynBed(M m,int c,bool hosp){
 box(m,{0,.33,0},{1,.30,1.85},tint(c,.75));
 box(m,{0,.53,0},{.98,.16,1.83},0xf3e6d4);
 box(m,{0,.64,-.62},{.71,.16,.42},0xfff6e3);
 box(m,{0,.63,.32},{.92,.10,1.03},c);
 box(m,{0,.66,-.94},{1.03,.73,.07},hosp?0x9dbac7:tint(c,.8));
 for(int x:{-1,1})for(int z:{-1,1})rod(m,{x*.37f,0,z*.77f},{x*.37f,.27,z*.77f},.055,0x6f777a);
}
void dynCar(M m,int c,bool bus,bool truck,float u){
 float L=bus?1.65f:1.12f;
 ball(m,{0,.36,0},{.43,.30,L*.5f},c,24);
 box(m,{0,.45,0},{.73,.38,L},c);
 if(bus){box(m,{0,.77,-.05},{.72,.48,L*.88f},c);for(int j=0;j<4;j++)for(int k:{-1,1})box(m,{k*.37f,.81,(j-1.5f)*.34f},{.024,.24,.26},0x386580);}
 else {
  box(m,{0,.66,-.12},{.59,.32,.56},0x325572);
  box(m,{0,.845,-.12},{.64,.08,.60},c);
  if(truck)box(m,{0,.65,-.46},{.73,.65,.51},tint(c,.8));
 }
 for(int k:{-1,1})for(int j:{-1,1}){
  M w=m.at({k*.39f,.19,j*L*.32f}).ry(pi*.5f).rz(u*6);
  disk(w,{},.19,.13,0x2c2633,22);disk(w,{0,0,k*.074f},.095,.012,0xadb9b8,16);
 }
 for(int k:{-1,1})box(m,{k*.23f,.45,L*.51f},{.18,.12,.024},0xffdc9e|GLOW);
}
void dynBook(M m,int c,bool open){
 if(open){
  for(int k:{-1,1}){
   M a=m.at({k*.18f,.055f,0}).rz(k*.14f);
   box(a,{},{.35,.084,.46},c);box(a,{0,.048,0},{.335,.06,.43},0xf2e1b8);
   for(int j=0;j<4;j++)rod(a,{-.13,.085,-.14f+j*.08f},{.12,.085,-.14f+j*.08f},.006,0x9b8c78);
  }
 }else{
   box(m,{0,.07,0},{.42,.14,.54},c);
   box(m,{0,.07,.263},{.36,.103,.018},0xeedeb7);
 }
}
void dynPet(M m,int kind,int c,float u){
 float scale=kind==53?1.25f:1.f;
 M a=m.zoom(scale);
 ball(a,{0,.47,0},{.24,.28,.46},c,20);
 for(int x:{-1,1})for(int z:{-1,1}){
  float f=.07f*sin(u*9+x*z);
  rod(a,{x*.16f,.4,z*.30f},{x*.16f,.13,z*.30f+f},.076,c);
  ball(a,{x*.16f,.09,z*.30f+f},{.092,.072,.10},tint(c,.78),16);
 }
 float y=kind==53?.90f:.63f;
 ball(a,{0,y,.42},{.235,.24,.22},c,24);
 ball(a,{0,y-.08,.59},{.16,.12,.16},tint(c,1.15),18);
 for(int k:{-1,1}){
  if(kind==51)ball(a.at({k*.18f,y+.07,.42}).rz(k*.42f),{},{.085,.21,.10},tint(c,.65),18);
  else tube(a,{k*.14f,y+.13,.43},{k*.20f,y+.34,.43},.09,.006,c,12);
  dot(a,{k*.096f,y+.015,.61},.027,0x362633);
 }
 dot(a,{0,y-.075,.735},.047,0x3d2f3b);
 rod(a,{0,.49,-.40},{.14f*sin(u*5),.67,-.73},.057,tint(c,.77));
}
void dynObject(int k,M m,int c,int accent,float t,int motion,float amount){
 int dark=tint(c,.59),pale=tint(c,1.23);
 float u=sat(t);
 if(k==0||k==6||k==7){box(m,{},{1,1,1},c);return;}
 if(k==1){ball(m,{},{.5,.5,.5},c,24);return;}
 if(k==2||k==3){tube(m,{0,-.5,0},{0,.5,0},.5,k==3?.012f:.5f,c,24);return;}
 if(k==4){ring(m,.38,.12,c,28);return;}
 if(k==5){dynArch(m,c);return;}
 if(k==8){V n={0,0,1};P a=project(m({-.5f,-.5f,.5f}),n),b=project(m({.5f,-.5f,.5f}),n),d=project(m({-.5f,.5f,.5f}),n);tri(a,b,d,c);n={0,0,-1};tri(project(m({-.5f,-.5f,-.5f}),n),project(m({.5f,-.5f,-.5f}),n),project(m({-.5f,.5f,-.5f}),n),c);box(m.at({-.26f,-.25f,0}).rz(-.78),{},{.71,.045,1},c);return;}
 switch(k){
 case 9:freshTree(m,1,c);break;
 case 10:rod(m,{0,0,0},{0,1.9,0},.10,0x73543d);for(int j=0;j<4;j++)tube(m,{0,.30f+j*.40f,0},{0,1.23f+j*.40f,0},.61f-.12f*j,.012,c,16);break;
 case 11:freshPot(m,.85);break;
 case 12:rod(m,{0,0,0},{0,.55,0},.025,0x478451);for(int j=0;j<6;j++)ball(m.at({0,.58,.01}).rz(j*pi/3),{0,.11,0},{.075,.15,.06},c,16);dot(m,{0,.58,.065},.075,0xf3c65d);break;
 case 13:freshHouse(m,c,accent);break;
 case 14:freshBlock(m,2.35,c,false);break;
 case 15:freshMill(m,t*max(.2f,amount));break;
 case 16:freshBoat(m,c);break;
 case 17:dynCar(m,c,false,false,t);break;
 case 18:dynCar(m,c,true,false,t);break;
 case 19:for(int j:{-1,1}){ring(m.at({j*.43f,.28,0}),.28,.038,0x332b38,30);ring(m.at({j*.43f,.28,.005}),.24,.012,0xabab9d,26);}rod(m,{-.43,.28,0},{-.06,.70,0},.042,c);rod(m,{-.06,.70,0},{.43,.28,0},.042,c);rod(m,{-.43,.28,0},{.43,.28,0},.035,c);rod(m,{.31,.38,0},{.31,.81,0},.027,0xc0b4a4);box(m,{-.07,.74,0},{.25,.06,.18},0x382d3a);break;
 case 20:box(m,{0,.56,0},{2.1,.16,.66},c);for(int j:{-1,1})box(m,{j*.71f,.25,0},{.28,.50,.59},dark);for(int j=0;j<7;j++)for(int k:{-1,1})rod(m,{(j-3)*.3f,.64,k*.30f},{(j-3)*.3f,.95,k*.30f},.027,dark);for(int k:{-1,1})rod(m,{-1,.95,k*.30f},{1,.95,k*.30f},.035,c);break;
 case 21:freshBench(m,c);break;
 case 22:dynSeat(m,c,true);break;
 case 23:freshTable(m,c);break;
 case 24:dynBed(m,c,false);break;
 case 25:freshShelf(m,4);break;
 case 26:dynBook(m,c,motion==8||amount>.4f);break;
 case 27:box(m,{0,.07,0},{.30,.09,.53},dark);box(m,{0,.12,0},{.27,.012,.45},0x82c4d5);dot(m,{0,.128,.212},.018,0xe5eee3);break;
 case 28:{M a=m.at({0,.43,0});ball(a,{},{.40,.40,.08},c,32);ball(a,{0,0,.08},{.35,.35,.023},0xf2dfb5,24);for(int j=0;j<12;j++)dot(a,{.30f*sin(j*pi/6),.30f*cos(j*pi/6),.109},.018,dark);rod(a,{0,0,.118},{.16,.11,.118},.019,0x49383c);rod(a,{0,0,.122},{.235f*sin(t*4),.235f*cos(t*4),.122},.013,0x49383c);break;}
 case 29:case 59:case 79:box(m,{0,.34,0},{.70,.63,.38},c);rod(m,{-.19,.65,0},{-.19,.81,0},.043,dark);rod(m,{.19,.65,0},{.19,.81,0},.043,dark);rod(m,{-.19,.81,0},{.19,.81,0},.043,dark);if(k==79||k==59)box(m,{0,.50,.197},{.10,.10,.023},0xbba66c);break;
 case 30:box(m,{0,.35,0},{.64,.65,.63},c);box(m,{0,.70+(motion==8?u*.31f:0),0},{.68,.12,.66},pale);box(m,{0,.35,.324},{.12,.66,.016},accent);box(m,{0,.35,-.324},{.12,.66,.016},accent);box(m,{0,.762+(motion==8?u*.31f:0),0},{.12,.017,.63},accent);break;
 case 31:box(m,{0,.025,0},{.64,.05,.41},c);rod(m,{-.31,.056,-.20},{0,.056,.025},.009,dark);rod(m,{.31,.056,-.20},{0,.056,.025},.009,dark);break;
 case 32:tube(m,{0,0,0},{0,.25,0},.25,.39,c,28);disk(m.rx(-pi/2),{0,0,.255},.34,.035,accent,26);break;
 case 33:tube(m,{0,0,0},{0,.40,0},.19,.23,c,28);ring(m.at({.22,.21,0}),.12,.032,c,20);disk(m.rx(-pi/2),{0,0,.407},.19,.025,0x805746);break;
 case 34:tube(m,{0,0,0},{0,.62,0},.17,.17,c,22);tube(m,{0,.62,0},{0,.79,0},.17,.069,pale);tube(m,{0,.79,0},{0,.85,0},.075,.075,accent);break;
 case 35:ball(m,{0,1.35,0},{.72,.15,.72},c,28);rod(m,{0,.04,0},{0,1.42,0},.032,0x594b45);break;
 case 36:case 83:rod(m,{0,.04,0},{0,1.0,0},.047,dark);disk(m.rx(-pi/2),{},.20,.08,dark);tube(m,{0,.95,0},{0,1.33,0},.30,.16,c,22);dot(m,{0,1.01,0},.16,0xffcf81|GLOW);break;
 case 37:for(int j=0;j<5;j++)box(m,{(j-2)*.30f,.37,0},{.10,.74,.10},c);for(int i:{-1,1})box(m,{0,.39f+i*.18f,0},{1.45,.10,.07},dark);break;
 case 38:for(int j=0;j<5;j++)box(m,{0,.10f*(j+1),-.40f+j*.20f},{.87,.20f*(j+1),.20},c);break;
 case 39:box(m,{0,.78,0},{.72,1.56,.12},dark);box(m,{0,.78,.08},{.61,1.47,.08},c);dot(m,{.21,.75,.13},.044,accent);break;
 case 40:box(m,{0,.50,0},{.95,.92,.08},c);box(m,{0,.50,.06},{.80,.76,.025},0x8ec1d5);box(m,{0,.50,.08},{.055,.78,.035},c);box(m,{0,.50,.08},{.81,.055,.035},c);break;
 case 41:tube(m,{0,-.05,0},{0,2.4,0},1.12,.09,c,10);tube(m,{0,1.65,0},{0,2.42,0},.38,.07,pale,10);break;
 case 42:ball(m,{0,.27,0},{.51,.39,.41},c,12);break;
 case 43:for(int j=0;j<4;j++)ball(m,{(j-1.5f)*.23f,.18f+.10f*noise(j),0},{.30,.22,.23},c,16);break;
 case 44:for(int j=0;j<8;j++){float x=(j-3.5f)*.11f;rod(m,{x,1.7,0},{x+.045f*sin(t*7+j),.08,.09},.045,c);dot(m,{x,fmodf(t*1.7f+j*.19f,1.7f),.08},.042,0xc4e7ec);}break;
 case 45:for(int j=0;j<5;j++)ball(m,{(j-2)*.18f,.28+.11f*noise(j),.03},{.29,.29,.29},c,18);break;
 case 46:for(int j=0;j<11;j++){float x=(noise(j)-.5)*.8,z=(noise(j+19)-.5)*.7;rod(m,{x,0,z},{x+.10f*sin(t*5+j),.18+.26f*noise(j+7),z},.022,c);}break;
 case 47:ball(m,{0,.29,0},{.39,.22,.13},c,20);ball(m.at({-.34,.29,0}).rz(.30f*sin(t*8)),{-.11,0,0},{.15,.19,.046},accent,18);dot(m,{.25,.35,.11},.033,0x272533);break;
 case 48:ball(m,{0,.22,0},{.20,.22,.29},c,20);ball(m,{0,.40,.20},{.14,.14,.14},c,20);tube(m,{0,.40,.32},{0,.39,.49},.062,.008,accent,14);for(int j:{-1,1})ball(m.at({j*.13f,.25,0}).rz(j*.55f*sin(t*10)),{j*.17f,.012,0},{.23,.076,.18},dark,16);break;
 case 49:butterfly(m.at({0,.32,0}),t,1.2);break;
 case 50:ball(m,{0,.23,0},{.31,.24,.43},c,22);ball(m,{0,.11,.43},{.10,.09,.17},accent,16);for(int j:{-1,1})for(int x:{-1,1})rod(m,{x*.21,.12,j*.23},{x*.36,.06,j*.29},.067,accent);break;
 case 51:case 52:case 53:dynPet(m,k,c,t);break;
 case 54:ball(m,{0,.40,0},{.4,.4,.4},c,24);break;
 case 55:disk(m.at({0,.47,0}),{},.47,.18,0x343038,28);disk(m.at({0,.47,.11}),{},.285,.025,c,24);break;
 case 56:case 72:tube(m,{0,0,0},{0,.46,0},.25,.33,c,24);ring(m.at({0,.48,0}),.33,.028,dark,24);if(k==56)for(int j=0;j<6;j++)tube(m,{0,j*.073f,0},{0,j*.073f+.02f,0},.25f+.013f*j,.25f+.013f*j,dark,20);break;
 case 57:box(m,{0,.25,0},{.63,.44,.28},c);disk(m.at({0,.25,.18}),{},.18,.15,dark);disk(m.at({0,.25,.27}),{},.12,.02,0x598998|GOLD);break;
 case 58:box(m,{0,.06,0},{.75,.12,.51},c);box(m.at({0,.29,-.23}).rx(-.17),{},{.74,.49,.06},dark);box(m.at({0,.29,-.19}).rx(-.17),{},{.66,.40,.018},0x72b4c6);break;
 case 60:rod(m,{0,0,0},{0,1.15,0},.044,dark);box(m,{0,.98,0},{.83,.44,.075},c);box(m,{0,.98,.044},{.68,.28,.013},accent);break;
 case 61:dynBed(m,c,true);break;
 case 62:box(m,{0,.97,0},{1.4,.38,.69},c);for(int i=0;i<13;i++){float x=(i-6)*.10f;box(m,{x,1.18,.30},{.095,.055,.25},0xffefce);if(i%7!=2&&i%7!=6)box(m,{x+.046f,1.23,.23},{.04,.07,.13},0x31262f);}for(int k2:{-1,1})box(m,{k2*.59f,.43,0},{.13,.86,.54},c);break;
 case 63:for(int j:{-1,1})rod(m,{j*.32f,0,0},{j*.19f,1.65,0},.045,dark);rod(m,{0,0,-.38},{0,1.59,0},.045,dark);box(m,{0,1.14,.07},{.86,.75,.055},0xf0dfbe);ball(m,{-.13,1.23,.106},{.18,.17,.011},c,16);ball(m,{.12,1.01,.106},{.24,.11,.011},accent,16);break;
 case 64:freshGreenhouse(m,motion==8);break;
 case 65:freshReeds(m,1);break;
 case 66:ball(m,{0,.08,0},{.16,.08,.23},c,18);break;
 case 67:case 68:ball(m,{0,.26,0},{.25,.24,.23},c,24);rod(m,{0,.45,0},{.04,.59,0},.029,0x437044);ball(m.at({.13,.52,0}).rz(.47),{},{.15,.045,.07},0x518d48,14);break;
 case 69:rod(m,{0,0,0},{0,.65,0},.13,c);rod(m,{0,.65,0},{.52,.65,0},.13,c);if(motion==7)for(int j=0;j<4;j++)dot(m,{fmodf(t*.52f+j*.14f,.54f),.65,0},.139,accent|GLOW);break;
 case 70:rod(m,{-.3,0,0},{-.3,.40,0},.046,dark);rod(m,{.3,0,0},{.3,.40,0},.046,dark);{M a=m.at({0,.48,0}).rx(-.55);box(a,{},{1.10,.075,.72},0x254c82);for(int j=-3;j<=3;j++)rod(a,{j*.15f,.047,-.35},{j*.15f,.047,.35},.008,0x9abac7);for(int j=-2;j<=2;j++)rod(a,{-.54,.047,j*.14f},{.54,.047,j*.14f},.008,0x9abac7);}break;
 case 71:rod(m,{0,0,0},{0,2.0,0},.07,c);{M a=m.at({0,1.99,.11}).rz(t*1.7f);for(int j=0;j<3;j++)box(a.rz(j*pi*2/3),{0,.41,0},{.10,.83,.06},pale);dot(a,{},.1,accent);}break;
 case 73:for(int i=0;i<16;i++){float a=i*.34f,b=(i+1)*.34f;rod(m,{.28f*cos(a),.065,.28f*sin(a)},{.28f*cos(b),.065,.28f*sin(b)},.049,c);}break;
 case 74:box(m,{0,.018,0},{1.2,.036,.85},c);for(int k2:{-1,1})box(m,{0,.043,k2*.37f},{1.18,.016,.035},accent);break;
 case 75:dynSeat(m,c,false);break;
 case 76:ball(m,{0,.16,0},{.42,.19,.27},c,24);for(int i=0;i<3;i++)rod(m,{-.23f+i*.23f,.27,.19},{-.29f+i*.23f,.31,-.10},.016,pale);break;
 case 77:tube(m,{0,0,0},{0,.34,0},.40,.40,c,28);tube(m,{0,.34,0},{0,.41,0},.41,.39,pale,28);for(int j=0;j<5;j++)dot(m,{.23f*cos(j*2*pi/5),.44,.23f*sin(j*2*pi/5)},.052,accent);break;
 case 78:ball(m,{0,.12,.08},{.22,.12,.37},c,22);ball(m,{0,.22,-.13},{.21,.22,.20},dark,20);box(m,{0,.05,.07},{.43,.08,.65},dark);break;
 case 80:dynCar(m,c,false,true,t);break;
 case 81:freshBoat(m,c);rod(m,{0,.25,0},{0,1.25,0},.036,dark);{V n={0,0,1};tri(project(m({0,1.24,0}),n),project(m({0,.32,0}),n),project(m({.64,.33,0}),n),accent);}break;
 case 82:{V n={0,0,1};tri(project(m({-.65,0,.55}),n),project(m({.65,0,.55}),n),project(m({0,1.02,.55}),n),c);for(int j:{-1,1})box(m.at({j*.32f,.5,0}).rz(-j*.57),{},{.045,1.2,1.10},c);break;}
 case 84:radiator(m);break;
 case 85:box(m,{0,.16,0},{.60,.32,.54},dark);tube(m,{0,.32,0},{0,1.10,0},.25,.19,c);ball(m,{0,1.30,0},{.24,.27,.22},c,22);for(int j:{-1,1})rod(m,{j*.19f,.96,0},{j*.27f,.59,.06},.079,c);break;
 case 86:box(m,{0,.7,0},{1.65,1.4,1.15},c);for(int x:{-1,1})for(int z:{-1,1}){tube(m,{x*.76,0,z*.49},{x*.76,1.72,z*.49},.29,.29,dark,16);tube(m,{x*.76,1.72,z*.49},{x*.76,2.17,z*.49},.35,.02,accent,20);}box(m,{0,.36,.59},{.31,.73,.04},dark);break;
 case 87:tube(m,{0,0,0},{0,2.2,0},.45,.32,c,16);tube(m,{0,2.15,0},{0,2.52,0},.40,.035,accent,24);for(int i=0;i<4;i++)box(m,{0,.45f+i*.43f,.38f-.024f*i},{.19,.22,.06},dark);break;
 }
}
void dynPerson(M m,int role,int pose,int mood,int outfit,float amount,float u,bool speak){
 int saved=mode,oldSkin=skin,oldStyle=smartStyle;
 const int tones[]={0xffba82,0xeaa575,0xc78b68,0xd99b75,0xf8c19a};
 smartStyle=(outfit+role*3)%10; skin=tones[smartStyle%5];
 float j=jaw,r=roundness,t=teeth;
 mode=role+4;freshOutfit=outfit;bool mom=role==4;
 if(!speak)jaw=roundness=teeth=0;
 if(pose==1)m=m.at({0,.017f*sin(u*4*pi),.34f*amount*(u-.5f)});
 bool sit=pose==2,kneel=pose==11;
 M torso=m.at({0,sit?-.43f:kneel?-.30f:0,0});
 body(torso,mom);
 for(int k:{-1,1}){
  float step=pose==1?k*.24f*sin(u*4*pi)*amount:0;
  float lift=pose==1?max(0.f,k*sin(u*4*pi))*.095f*amount:0;
  int pants=role==2?0x62475b:0x394a60;
  if(sit||kneel){
   rod(m,{k*.17,.56,0},{k*.19,.47,kneel?.11f:.36f},.12,pants);
   rod(m,{k*.19,.47,kneel?.11f:.36f},{k*.19,.20,kneel?.03f:.35f},.115,pants);
   boots(m.at({k*.19f,0,kneel?.03f:.35f}).zoom(.72),false);
  }else{
   rod(m,{k*.16,.96,0},{k*.17,.62,.38f*step},.116,pants);
   rod(m,{k*.17,.62,.38f*step},{k*.17,.38+lift,step},.111,pants);
   boots(m.at({k*.17f,lift,step}).zoom(.85),false);
  }
  V a={k*.26,1.53,0},b={k*.44,1.21,.16},c={k*.39,1.0,.35};
  float q=(.32f+.67f*sin(pi*u))*amount;
  if(pose==3||pose==8){b={k*.40,1.23,.25+.13f*q};c={k*.30,1.17+.13f*q,.50+.18f*q};}
  if((pose==4&&k==1)||pose==10){b={k*.49,1.48,.20};c={k*.54+.075f*sin(u*16),1.79+.16f*q,.35};}
  if(pose==7){b={k*.44,1.35,.25};c={k*.24,1.55+.10f*q,.50};}
  if(pose==9){b={k*.44,1.20,.20};c={k*(.39-.14f*q),1.08+.20f*q,.36+.19f*q};}
  if(pose==1){b.z-=step*.58f;c.z-=step*1.12f;}
  sleeve(torso,a,b,c,mom);
  ball(torso,c,{.105,.094,.095},skin);
 }
 float worry=mood==2?.51f:mood==3?.70f:mood==4?.32f:.08f;
 float smile=mood==1?.73f:mood==5?.6f:mood==2?-.31f:mood==3?-.16f:.17f;
 float tilt=(pose==5?.13f*sin(u*2*pi):pose==6?.29f:0)+(mood==2?.10f:mood==3?.055f:mood==4?-.09f:0);
 float blink=1-.97f*bump(u-(role%2?.36f:.72f),.025f);
 M f=torso.at({0,2.178,.015*sin(u*8)}).rx(tilt+.035f*sin(u*4)).ry(.058f*sin(u*5));
 head(f,mom,blink,.14f*sin(u*3),pose==6?-.37f:mood==2?-.22f:mood==4?.18f:0,worry,smile);
 mode=saved;freshOutfit=-1;skin=oldSkin;smartStyle=oldStyle;jaw=j;roundness=r;teeth=t;
}
void dynamicScene(float u){
 if(!dynamicLen){cam({0,3,5},{0,1,0},3);return;}
 const float* d=dynamicData;
 dynWorld=(int)d[0];dynGround=(int)d[1];dynSky=(int)d[2];int accent=(int)d[3];
 V target={d[4],d[5],d[6]};
 float a=d[7]*pi/180,ht=d[8],dist=d[9],wid=d[10],p=smooth(0,1,u);
 int movement=(int)d[11];
 if(movement==0)wid*=1-.15f*p;
 if(movement==1)wid*=.87f+.13f*p;
 if(movement==2)a+=.24f*(p-.5f);
 if(movement==3)a-=.24f*(p-.5f);
 if(movement==5)ht+=.46f*(p-.5f);
 if(movement==6)ht-=.46f*(p-.5f);
 if(movement==7)target.x-=.45f*p;
 if(movement==8)target.x+=.45f*p;
 V eye=target+V(sin(a)*dist,max(.13f,ht),cos(a)*dist);
 cam(eye,target,wid,.8);
 if(dynWorld==5||dynWorld==6)keylight=V(-.38f,.64f,.7f).unit();
 freshPlane(-.012f,36,30,dynGround);
 if(dynWorld==1||dynWorld==6){
  box(M(),{0,3.1,-5.7},{23,6.3,.23},tint(dynSky,.93));
  // A detailed but subtle baseboard and small floor seams make the set grounded.
  box(M(),{0,.13,-5.54},{23,.25,.09},tint(dynSky,.75));
  if(dynWorld==1)for(int i=-5;i<=5;i++)rod(M(),{i*.75f,.003f,-5.6f},{i*.75f,.003f,5.8f},.009,tint(dynGround,.90));
 }
 if(dynWorld==2)for(int i=0;i<28;i++){
   float x=(noise(i*2+67)-.5f)*24,z=(noise(i*5+16)-.5f)*22;
   rod(M(),{x,.002,z},{x+.32f+noise(i*8)*.55f,.004,z+.023f*sin(i+u*6)},.010,tint(dynGround,1.42));
 }
 if(dynWorld==4||dynWorld==3)for(int i=0;i<6;i++){
  ball(M(),{(i-2.5f)*3.3f,-.05,-8.5f},{2.6,1.05f+noise(i)*.9f,2.25},tint(dynGround,.82f),16);
 }
 int no=(int)d[12],na=(int)d[13],voice=(int)d[14];d+=15;
 for(int i=0;i<no;i++,d+=12){
  int k=(int)d[0],motion=(int)d[10],c=(int)d[9];float amount=d[11];
  V pos={d[1],d[2],d[3]},scale={d[4],d[5],d[6]};float yaw=d[7]*pi/180,pitch=d[8]*pi/180;
  if(motion==1&&k!=15&&k!=71)yaw+=u*2*pi*amount;
  if(motion==2)pitch+=.24f*sin(u*2*pi)*amount;
  if(motion==3)pos.x+=amount*(p-.5f);
  if(motion==4)pos.y+=amount*p;
  if(motion==5)pos.y+=amount*.25f*abs(sin(u*2*pi));
  if(motion==6)scale=scale*(1+.10f*amount*sin(u*2*pi));
  if(motion==7&&k!=69&&k!=44)pos.z+=amount*(p-.5f);
  M m=M(pos).ry(yaw).rx(pitch)*M({},V(scale.x,0,0),V(0,scale.y,0),V(0,0,scale.z));
  dynObject(k,m,c,accent,u,motion,amount);
 }
 for(int i=0;i<na;i++,d+=10){
  int role=(int)d[0],pose=(int)d[6],mood=(int)d[7],outfit=(int)d[8];
  M m=M(V(d[1],d[2],d[3])).ry(d[5]*pi/180).zoom(d[4]);
  dynPerson(m,role,pose,mood,outfit,d[9],u,role==voice);
 }
}

void freshScene(float u){
 if(mode>=200){dynamicScene(u);return;}
 if(mode>=120&&mode<200){int n=(mode-120)/8,sh=(mode-120)%8;freshMoms(n,sh,u);}
 else if(mode>=50&&mode<110)freshFacts((mode-50)/6,(mode-50)%6,u);
}

void scene(){
 if(mode>=50){freshScene(sat(T/4));return;}
 if(mode>=40&&mode<=49){tortoiseShot(sat(T/4));return;}
 if(mode==12){letterInside(sat(T/4));return;}
 if(mode==9||mode==10||mode==11){momShot(sat(T/4));return;}

 if(mode>=20&&mode<=31){winterShot(sat(T/4));return;}
 if(mode>=32){railShot(sat(T/4));return;}

 float t=T;
 if(mode>=5&&mode<=8){dialogue(t);return;}
 if(mode==1||mode==3){
 float a=smooth(-.38,2.41,t),v=smooth(1.81,3.19,t);
 V camera=mix({-.931,1.66,2.989},{.647,2.25,3.61},a);
 V aim=mix({.041,1.46,.672},{0,1.908,.324},a);
 cam(camera,aim,1.56+.38*a-.182*v,1.48,-.044+.08*a);
 kitchen();surprise(t);return;
 }
 if(t<3.208f){
 float a=smooth(-.689,1.77,t),b=smooth(1.39,2.89,t);
 V c=mix({.715,2.183,2.329},{-.199,2.08,3.632},a)+V(-.72,.10,.19)*b;
 V tg=mix({.342,1.795,.74},{.12,2.052,.23},a)+V(-.151,-.124,0)*b;
 cam(c,tg,.68+1.061*a+.344*b+.162*(1-a),1.42,-.079+.111*a);
 kitchen();mother(t);
 } else if(t<6.364f){
 float z=-1.02+.798*(t-3.2),a=smooth(4.23,5.593,t),b=smooth(3.24,4.63,t),c=smooth(5.12,6.693,t);
 V aim=mix({0,1.489f+.327f*b,z+.12f},{.065,.407f-.095f*c,z+.075f},a);
 V camera=mix({-1.44f+1.62f*b,2.427f,z+4.75f-.932f*b},{.376f+1.16f*c,.459f+.276f*c,z+1.997f},a);
 if(mode==4){camera=V(1.56f*cosf(t*1.21f),1.699f,z+4.431f);aim=V(0,1.561f,z+.11f);cam(camera,aim,2.277f-.504f*smooth(3.26,6.32,t),1.37,.013);street(t);return;}
 cam(camera,aim,2.04f-.517f*b-.494f*a-.207f*c,1.64,.03-.121*a+.155*c);street(t);
 }else{
 float a=smooth(6.283,7.33,t),b=smooth(7.42,8.28,t),c=smooth(8.24,9.676,t);
 V aim=mix({.10,1.76,.259},{.121,1.594,.98},a)+V(0,-.353,.083)*b+V(-.051,.667,-.741)*c;
 V camera=mix({-1.117,1.93,3.89},{.512,2.398,2.857},a)+V(.475,.327,-.408)*b+V(-.597,-.938,1.609)*c;
 cam(camera,aim,1.999-1.213*a+.249*b+.453*c,1.151,.032-.112*a+.191*b-.104*c);
 kitchen();mother(t);
 }
}


extern "C" unsigned char *draw(int width,int index,float source,int variant,float open,float rounded,float visibleTeeth){
 if(width<144 || width>1080 || width%18!=0 || !(source>=0 && source<=231))return nullptr;
 jaw=sat(open);roundness=sat(rounded);teeth=sat(visibleTeeth);
 mode=variant;W=width;H=width*16/9;frame=index;T=source/24.f;
 precalc();
 fill(buf,buf+W*H,Pixel{V(),2000,0});
 scene();light();finish(out);return out;
}
