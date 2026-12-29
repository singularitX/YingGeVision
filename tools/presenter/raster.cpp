#include <algorithm>
#include <cmath>
#include <cstdint>
struct Vertex {float x,y,z,u,v;};
static inline float edge(Vertex a, Vertex b, float x, float y) {
 return (b.x-a.x)*(y-a.y)-(b.y-a.y)*(x-a.x);
}
extern "C" void render(float* map, const Vertex *grid, int nx,int ny, int w,int h){
 auto triangle=[&](Vertex a,Vertex b,Vertex c) {
  const float det=edge(a,b,c.x,c.y);
  if (det<.01f)return;
  int l=std::max(0,(int)std::floor(std::min({a.x,b.x,c.x})));
  int r=std::min(w-1,(int)std::ceil(std::max({a.x,b.x,c.x})));
  int t=std::max(0,(int)std::floor(std::min({a.y,b.y,c.y})));
  int d=std::min(h-1,(int)std::ceil(std::max({a.y,b.y,c.y})));
  for(int y=t;y<=d;y++)for(int x=l;x<=r;x++){
   float f=edge(b,c,x,y)/det,g=edge(c,a,x,y)/det,k=1-f-g;
   if(std::min({f,g,k})<-.0001f)continue;
   f/=a.z;g/=b.z;k/=c.z;
   float* p=map+2*(w*y+x);
   p[0]=(a.u*f+b.u*g+c.u*k)/(f+g+k);
   p[1]=(a.v*f+b.v*g+c.v*k)/(f+g+k);
  }
 };
 for(int i=0;i<ny-1;i++)for(int j=0;j<nx-1;j++){
  int a=i*nx+j,b=a+1,c=a+nx,d=c+1;
  triangle(grid[a],grid[b],grid[c]);triangle(grid[c],grid[b],grid[d]);
 }
}
