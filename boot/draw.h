/* SPDX-License-Identifier: GPL-3.0-or-later
 * caihong, 3000 x 2120. Only validated linear buffers. No hardware setup.
 * Armada mark by Rax, armada-os/armada .github/assets/armada-mark-white.svg.
 */
#include "font.h"
#define WHITE 0xffffffU
#define QUIET 0x98999fU
#define TIMER 0xb3b4baU
enum {CY=890, LEFT=1080, RIGHT=1920, SIDE=512};
static inline uint32_t pixel(const Screen *s,uint32_t c){
    if(s->swap)c=(c>>16)|(c&0xff00)|((c&255)<<16);
    return c|0xff000000U;
}
static inline void line(const Screen *s,int x,int y,int w,uint32_t rgb){
    if((unsigned)x>=3000||(unsigned)y>=2120||(unsigned)w>3000U-x)return;
    volatile uint32_t *p=(volatile uint32_t *)s->start+y*s->row+x;
    uint32_t c=pixel(s,rgb);
    if((x&1)&&w){*p++=c;--w;}
    U pair=((U)c<<32)|c;
    for(;w>=2;w-=2,p+=2)*(volatile U *)p=pair;
    if(w)*p=c;
}
static inline uint32_t blend(unsigned a,unsigned b,unsigned t){
    unsigned k=256-t;
    return ((((a&0xff00ff)*k+(b&0xff00ff)*t)>>8)&0xff00ff)|
           ((((a&0xff00)*k+(b&0xff00)*t)>>8)&0xff00);
}
static void text(const Screen *s,int cx,int cy,unsigned color,const B *run,int w,int h){
    unsigned palette[]={0,blend(0,color,85),blend(0,color,171),color};
    for(int y=0;y<h;y++){
        for(int x=0;x<w;){
            unsigned v=*run++,n=(v&63)+1;
            if(v>>6)line(s,cx-w/2+x,cy-h/2+y,n,palette[v>>6]);
            x+=n;
        }
    }
}
static int root(int n){
    int x=0;
    for(int b=256;b;b>>=1)if((x+b)*(x+b)<=n)x+=b;
    return x;
}
static int edge(int dy,int radius){
    int d=dy-(256-112);
    return (256-112)+(d<=0?radius:root(radius*radius-d*d));
}
static void border(const Screen *s,int cx,unsigned color){
    for(int dy=0;dy<286;dy++){
        int outer=edge(dy,142),inner=dy>=278?0:edge(dy,134);
        for(int j=0;j<2;j++){
            int y=j?CY+dy:CY-1-dy;
            line(s,cx-outer,y,outer-inner,color);
            line(s,cx+inner,y,outer-inner,color);
        }
    }
}
/* Cool enamel ring. Interpolate across the two arcs one scanline at a time. */
static void color_icon(const Screen *s){
    for(int y=-256;y<256;y++){
        int v=y<0?-y-1:y,half=edge(v,112);
        line(s,LEFT-half,CY+y,2*half,blend(0xffffff,0xeceef4,(y+256)/2));
        int out=root(170*170-y*y);
        if(out<1)continue;
        int inner=root(105*105-(y+8)*(y+8));
        unsigned t=(y+170)*256/340;
        unsigned l=blend(0x45ebd3,0x0051ef,t),r=blend(0xb4ef46,0x00b1fc,t);
        volatile uint32_t *row=(volatile uint32_t *)s->start+(CY+y)*s->row+LEFT;
        for(int x=-out;x<out;x++){
            if(inner && x>=10-inner && x<10+inner)continue;
            row[x]=pixel(s,blend(l,r,(x+170)*256/340));
        }
    }
}
static void armada_icon(const Screen *s){
    for(int y=0;y<512;y++){
        int half=edge(y<256?255-y:y-256,112);
        unsigned c=y<240?blend(0x3730ac,0x8657e7,y*256/240):
            y<404?blend(0x8657e7,0xf27592,(y-240)*256/164):
            blend(0xf27592,0xffb36b,(y-404)*256/108);
        line(s,RIGHT-half,CY-256+y,half*2,c);
    }
    for(int y=0;y<322;y++){
        for(int i=0;i<2;i++){
            unsigned a=sail[y*4+i*2],b=sail[y*4+i*2+1];
            line(s,RIGHT-136+a,CY-164+y,b-a,WHITE);
        }
    }
}
static void choices(const Screen *s,unsigned choice){
    border(s,LEFT,choice?0:WHITE);
    border(s,RIGHT,choice?WHITE:0);
    text(s,LEFT,1285,choice?QUIET:WHITE,COLOR);
    text(s,RIGHT,1285,choice?WHITE:QUIET,ARMADA);
}
static void digit(const Screen *s,int x,unsigned d){
#define NUM(n) case n:text(s,x,1550,TIMER,D##n);break
    switch(d){NUM(0);NUM(1);NUM(2);NUM(3);NUM(4);NUM(5);NUM(6);NUM(7);NUM(8);NUM(9);}
#undef NUM
}
static void timer(const Screen *s,unsigned sec){
    for(int y=1515;y<1585;y++)line(s,1220,y,560,0);
    int x=sec==10?1540:1524;
    if(sec==10)digit(s,1264,1);
    digit(s,x-243,sec%10);
    text(s,x,1550,TIMER,SECONDS);
    __asm__ volatile("dsb sy":::"memory");
}
static void intro(const Screen *s){
    for(int y=0;y<2120;y++)line(s,0,y,3000,0);
    color_icon(s);
    armada_icon(s);
    choices(s,0);
    timer(s,10);
}
