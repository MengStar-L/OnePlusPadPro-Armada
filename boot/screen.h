/* SPDX-License-Identifier: GPL-3.0-or-later
 * OPD2404 only. SM8650 register and pixel format reference:
 * lich-wang/tb710fu-hyperos-steamos @5e99ee13, kshim/0001.
 * Nothing here programs the display engine or changes its clocks.
 */
#define MDP 0xae00000ULL
#define START 0xd5100000ULL
#define LIMIT 0xd7c00000ULL
typedef struct {uint32_t size,xy,out,dst,addr,stride,fmt,unpack,op;} Pipe;
typedef struct {uint32_t ctl; Pipe p[10];} Scan;
typedef struct {U start;unsigned row;bool swap;} Screen;
static const uint32_t offsets[]={0x5000,0x7000,0x9000,0xb000,0x25000,0x27000,0x29000,0x2b000,0x2d000,0x2f000};
static bool cells(const void *dt,int n,const char *name,const uint32_t *a,int count){
    int len;const fdt32_t *v=fdt_getprop(dt,n,name,&len);
    if(!v||len!=count*4)return false;
    for(int i=0;i<count;i++)if(fdt32_to_cpu(v[i])!=a[i])return false;
    return true;
}
static bool layout(const void *dt,Range fw,Range *r,int nr){
    int n=fdt_path_offset(dt,"/soc/qcom,mdss_mdp@ae00000");
    int s=fdt_path_offset(dt,"/reserved-memory/splash_region");
    static const uint32_t regs[]={MDP,0x84000,0xaeb0000,0x2008,0xaf80000,0x7000,0x400000,0x2000};
    static const uint32_t ctls[]={0x16000,0x17000,0x18000,0x19000,0x1a000,0x1b000};
    static const uint32_t reserved[]={0,START,0,LIMIT-START};
    if(n<0||s<0||!streq(dt,n,"compatible","qcom,sde-kms")||
        (fdt_getprop(dt,n,"status",NULL)&&!streq(dt,n,"status","okay"))||
        !streq(dt,s,"label","cont_splash_region")||!cells(dt,s,"reg",reserved,4)||
        !cells(dt,n,"reg",regs,8)||fdt_stringlist_search(dt,n,"reg-names","mdp_phys")!=0||
        !cells(dt,n,"qcom,sde-sspp-off",offsets,10)||!cells(dt,n,"qcom,sde-ctl-off",ctls,6))return false;
    Range region={START,LIMIT};
    if(hit(fw,region))return false;
    int matches=0;
    for(int i=0;i<nr;i++)if(hit(region,r[i])){
        if(r[i].lo!=START||r[i].hi!=LIMIT)return false;
        matches++;
    }
    return matches==1;
}
static void sample(Scan *a){
    a->ctl=read32(MDP+0x160f4);
    if(!a->ctl||a->ctl==UINT32_MAX)return;
    for(unsigned i=0;i<10;i++){
        U b=MDP+offsets[i];
        a->p[i]=(Pipe){read32(b),read32(b+8),read32(b+12),read32(b+16),
            read32(b+20),read32(b+36),read32(b+48),read32(b+52),read32(b+56)};
    }
}
static const char *validate_scan(const Scan *a,Screen *fb){
    if(!a->ctl||a->ctl==UINT32_MAX)return "noctl";
    const Pipe *ref=NULL;
    unsigned count=0;
    for(int i=0;i<10;i++){
        const Pipe *p=&a->p[i];
        if(!p->size&&!p->addr)continue;
        if(!ref)ref=p;
        if(!p->addr||p->addr!=ref->addr||p->fmt!=ref->fmt||p->unpack!=ref->unpack||
            p->stride!=ref->stride||p->op!=ref->op)return "mixed";
        /* Source must always use absolute x. Destination can be relative to
         * one mixer, a dual-DSI half, or the whole surface. No scaling. */
        if(p->size!=0x084802ee||p->out!=p->size||
            (p->dst && p->dst!=p->xy && p->dst!=p->xy%1500))return "scale";
        if(i>=4||p->xy!=750U*i)return "split";
        ++count;
    }
    if(!ref||count!=4)return "pipes";
    unsigned end=0;
    for(unsigned j=0;j<count;j++){
        int idx=-1;
        for(int i=0;i<10;i++)if(a->p[i].size && a->p[i].xy==end){
            if(idx>=0)return "split";
            idx=i;
        }
        if(idx<0)return "split";
        end+=a->p[idx].size&65535;
    }
    if(end!=3000)return "width";
    if((ref->fmt&~0x100U)!=0x236ffU||(ref->unpack!=0x03020001&&ref->unpack!=0x03010002)||
        (ref->op&~0x80000010U))return "pixel";
    unsigned stride=ref->stride&65535;
    if(ref->addr!=START||ref->stride!=12000||
        (U)ref->addr+2120ULL*stride>LIMIT)return "bound";
    *fb=(Screen){ref->addr,stride/4,ref->unpack==0x03010002};
    return NULL;
}
#ifdef PROBE
/* Replace only an exact, fixed-length placeholder in the volatile Android DT. */
static void report(const void *dt,char *token,const Scan *a){
    int len;const char *arg=fdt_getprop(dt,fdt_path_offset(dt,"/chosen"),"bootargs",&len);
    char *p=token+5;
    if(!arg||p+1>arg+len||arg+len-p<158||memcmp(p," opdmenu.info=",14))return;
    p+=14;
    for(int i=0;i<144;i++)if(p[i]!='z')return;
    unsigned idx=0;
    for(int i=0;i<10;i++)if(a->p[i].size&&a->p[i].addr){idx=i;break;}
    Pipe s=a->p[idx];
    uint32_t data[18]={a->ctl,idx,s.size,s.out,s.dst,s.addr,s.stride,s.fmt,s.unpack,s.op};
    for(int i=0;i<4;i++){data[10+i*2]=a->p[i].size;data[11+i*2]=a->p[i].xy;}
    for(int i=0;i<18;i++)for(int j=28;j>=0;j-=4)*p++="0123456789abcdef"[(data[i]>>j)&15];
}
#else
#include "menu.h"
#endif
static const char *choose(const void *dt,char *token,Range fw,Range *r,int nr){
    if(!layout(dt,fw,r,nr))return "dtmap";
    Scan a={0},b={0};
    sample(&a);
    sample(&b);
    if(memcmp(&a,&b,sizeof a))return "drift";
    Screen fb;
    const char *err=validate_scan(&a,&fb);
#ifdef PROBE
    report(dt,token,&a);
    return err?err:"scan1";
#else
    if(err)return err;
    return menu(dt,&fb,&a);
#endif
}
