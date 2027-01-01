/* SPDX-License-Identifier: GPL-3.0-or-later
 * OPD2404, same-slot dual boot. Keep the ABL tree for Android. Prepare a separate
 * private Linux FDT from the verified Caihong tree and live memory banks.
 */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <libfdt.h>
#include "manifest.h"
typedef uint64_t U;
typedef unsigned char B;
static int dt_validate(const void *p,size_t n){
    if(!p||((uintptr_t)p&7)||n<56||n>2097152||fdt_check_header(p)||fdt_totalsize(p)>n)return -1;
    return fdt_check_full(p,fdt_totalsize(p));
}
#include "upstream-parser.inc"
static unsigned get32(const void *f,int node,const char *name){
    int len;const fdt32_t *p=fdt_getprop(f,node,name,&len);
    return p&&len==4?fdt32_ld(p):UINT32_MAX;
}
static U get64(const void *f,int node,const char *name){
    int len;const fdt64_t *p=fdt_getprop(f,node,name,&len);
    return p&&len==8?fdt64_ld(p):0;
}
static bool streq(const void *d,int n,const char*k,const char *want){
    int len;const char *v=fdt_getprop(d,n,k,&len);
    return v && len==(int)strlen(want)+1 && !memcmp(v,want,len);
}
#include "keys.h"
typedef struct {U lo,hi;} Range;
typedef struct {U addr,tree;} Target;
static const Target back={0,0};
static bool hit(Range x,Range y){return x.lo<y.hi && y.lo<x.hi;}
static bool inside(const Range *list,int count,Range v){
    if(!v.lo||v.lo>=v.hi)return false;
    for(int j=0;j<count;j++)if(list[j].lo<=v.lo&&v.hi<=list[j].hi)return true;
    return false;
}
static bool banks(const void *d, Range *m,int *nr){
    if(fdt_address_cells(d,0)!=2||fdt_size_cells(d,0)!=2)return false;
    int n=fdt_path_offset(d,"/memory"),len;
    if(n<0||!streq(d,n,"device_type","memory"))return false;
    const fdt64_t *p=fdt_getprop(d,n,"reg",&len);
    if(!p||len<16||len>32*16||len%16)return false;
    *nr=0;
    for(int i=0;i<len/8;i+=2){
        U x=fdt64_ld(p+i),z=fdt64_ld(p+i+1);
        if(!z)continue;
        if(!x||x>UINT64_MAX-z||((x|z)&4095))return false;
        Range r={x,x+z};
        for(int j=0;j<*nr;j++)if(hit(r,m[j]))return false;
        m[(*nr)++]=r;
    }
    return *nr>0;
}
static bool regions(const void *d, Range *r,int *count){
    int root=fdt_path_offset(d,"/reserved-memory"),child,n;
    if(root<0||fdt_address_cells(d,root)!=2||fdt_size_cells(d,root)!=2)return false;
    *count=0;
    fdt_for_each_subnode(child,d,root){
        const fdt64_t *p=fdt_getprop(d,child,"reg",&n);
        if(!p)continue; /* size-only allocations belong to the receiving OS */
        if(n<=0||n%16)return false;
        for(int i=0;i<n/8;i+=2){
            U lo=fdt64_ld(p+i),z=fdt64_ld(p+i+1);
            if(!z)continue;
            if(!lo||lo>UINT64_MAX-z||*count>=64)return false;
            r[(*count)++]=(Range){lo,lo+z};
        }
    }
    if(child!=-FDT_ERR_NOTFOUND)return false;
    int c=fdt_num_mem_rsv(d);
    if(c<0||c>16)return false;
    for(int i=0;i<c;i++){
        U lo,z;
        if(fdt_get_mem_rsv(d,i,&lo,&z)||!lo||!z||lo>UINT64_MAX-z||*count>=64)return false;
        r[(*count)++]=(Range){lo,lo+z};
    }
    return *count>0;
}
static bool cut(Range *m,int *nr,Range r){
    if(r.hi>UINT64_MAX-4095)return false;
    r.lo&=~4095ULL;r.hi=(r.hi+4095)&~4095ULL;
    for(int i=0;i<*nr;i++)if(hit(m[i],r)){
        Range old=m[i];
        if(r.lo<=old.lo&&r.hi>=old.hi){m[i]=m[--(*nr)];--i;continue;}
        if(r.lo>old.lo && r.hi<old.hi){
            if(*nr>=64)return false;
            m[(*nr)++]=(Range){r.hi,old.hi};m[i].hi=r.lo;
        }else if(r.lo>old.lo)m[i].hi=r.lo;
        else m[i].lo=r.hi;
    }
    return *nr>0;
}
static char *locate(const void *d,int n){
    int size;char *s=(char*)fdt_getprop(d,n,"bootargs",&size);
    if(!s||size<16||size>8192||s[size-1])return NULL;
    char *token=NULL;
    for(int i=0;i+15<size;i++)
        if((i==0||s[i-1]==' ') && !memcmp(s+i,"opdshim.v=wait4",15) && (s[i+15]==' '||!s[i+15])){
            if(token)return NULL;
            token=s+i+10;
        }
    return token;
}
static Target exit_a(char *token,const char *code){if(token)memcpy(token,code,5);return back;}
#ifdef OPD_COMPARE_R4
/* Reproduce the original A-only binary for byte comparison, never for installation. */
static char slot(Range init){
    if(init.hi-init.lo<24)return 'x';
    const B *end=(const B*)init.hi;
    for(int i=0;i<4;i++){
        const B *footer=end-i-20;
        if(memcmp(footer+8,"#BOOTCONFIG\n",12))continue;
        unsigned n=0,sum=0,actual=0;
        memcpy(&n,footer,4);memcpy(&sum,footer+4,4);
        if(n<25||n>32768||n>(U)footer-init.lo)return 'x';
        const B *p=footer-n;
        for(unsigned j=0;j<n;j++)actual+=p[j];
        if(sum!=actual)return 'x';
        char found='x';
        for(unsigned j=0;j+24<=n;j++){
            if((j&&p[j-1]!='\n')||memcmp(p+j,"androidboot.slot_suffix",23))continue;
            unsigned a=j+23;
            while(a<n&&(p[a]==' '||p[a]=='\t'))a++;
            if(a>=n||p[a++]!='=')continue;
            while(a<n&&(p[a]==' '||p[a]=='\t'||p[a]=='"'||p[a]=='_'))a++;
            if(a>=n||(p[a]!='a'&&p[a]!='b')||(found!='x'&&found!=p[a]))return '!';
            found=p[a];
        }
        return found;
    }
    return 'x';
}
#else
/* Resolve the running slot again on each boot. Copy only the suffix into Linux. */
static bool space(B c){return c==' '||c=='\t';}
static bool endline(B c){return !c||c=='\n'||c=='\r';}
static char read_slot(const B *p,unsigned n,bool cmdline){
    const char key[]="androidboot.slot_suffix";
    char found='x';
    for(unsigned i=0;i<n;){
        while(i<n&&(space(p[i])||endline(p[i])))i++;
        if(i==n)break;
        if(n-i<sizeof(key)-1||memcmp(p+i,key,sizeof(key)-1)){
            while(i<n&&!endline(p[i])&&!(cmdline&&space(p[i])))i++;
            continue;
        }
        i+=sizeof(key)-1;
        while(i<n&&space(p[i]))i++;
        if(found!='x'||i>=n||p[i++]!='=')return '!';
        while(i<n&&space(p[i]))i++;
        bool quoted=i<n&&p[i]=='"';
        if(quoted)i++;
        if(i+2>n||p[i++]!='_'||(p[i]!='a'&&p[i]!='b'))return '!';
        found=p[i++];
        if(quoted&&(i>=n||p[i++]!='"'))return '!';
        if(!cmdline)while(i<n&&space(p[i]))i++;
        if(i<n&&!endline(p[i])&&!(cmdline&&space(p[i])))return '!';
    }
    return found;
}
static char config_slot(Range init){
    if(init.hi-init.lo<24)return 'x';
    for(int i=0;i<4;i++){
        const B *footer=(const B*)init.hi-i-20;
        if(memcmp(footer+8,"#BOOTCONFIG\n",12))continue;
        unsigned n=0,sum=0,actual=0;
        memcpy(&n,footer,4);memcpy(&sum,footer+4,4);
        if(n>32768||n>(U)footer-init.lo)return '!';
        const B *p=footer-n;
        for(unsigned j=0;j<n;j++)actual+=p[j];
        if(sum!=actual)return '!';
        return read_slot(p,n,false);
    }
    return 'x';
}
static char running_slot(Range init,const void *dt,int chosen){
    char result=config_slot(init);
    int len;
    const B *args=fdt_getprop(dt,chosen,"bootargs",&len);
    if(!args||len<1||len>8192||args[len-1])return '!';
    char other=read_slot(args,len,true);
    if(other!='x'){
        if(result!='x'&&result!=other)return '!';
        result=other;
    }
    int node=fdt_path_offset(dt,"/firmware/android");
    if(node>=0){
        const B *s=fdt_getprop(dt,node,"slot_suffix",&len);
        if(s){
            if(len!=3||s[0]!='_'||s[2]||(s[1]!='a'&&s[1]!='b')||
               (result!='x'&&result!=s[1]))return '!';
            result=s[1];
        }
    }
    return result;
}
#endif
static bool tree_patch(void *out,int cap,Range *mem,int nr,char suffix){
    if(fdt_node_check_compatible(out,0,"oneplus,caihong")||fdt_node_check_compatible(out,0,"qcom,sm8650")||
       !streq(out,fdt_path_offset(out,"/soc@0/ufshc@1d84000"),"status","okay")||
       !streq(out,fdt_path_offset(out,"/soc@0/phy@1d80000"),"status","okay")||
       !streq(out,fdt_path_offset(out,"/soc@0/usb@a600000"),"dr_mode","otg")||
       get32(out,fdt_path_offset(out,"/reboot-mode"),"mode-bootloader")!=2)return false;
    if(fdt_open_into(out,out,cap))return false;
    fdt64_t cells[128];
    for(int i=0;i<nr;i++){
        cells[i*2]=cpu_to_fdt64(mem[i].lo);
        cells[i*2+1]=cpu_to_fdt64(mem[i].hi-mem[i].lo);
    }
    int m=fdt_path_offset(out,"/memory@a0000000");
    if(m<0||fdt_setprop(out,m,"reg",cells,nr*16))return false;
    int chosen=fdt_path_offset(out,"/chosen");
    if(chosen<0||fdt_getprop(out,chosen,"linux,initrd-start",NULL)||fdt_getprop(out,chosen,"linux,initrd-end",NULL))return false;
    const char *cmd="console=tty0 fbcon=nodefer consoleblank=0 rw root=PARTUUID=" OPD_UUID " rootfstype=ext4 rootwait=30 loglevel=5 ufshcd_core.use_mcq_mode=0 efi=noruntime pstore.backend=none systemd.mask=caihong-hw-report.service panic=15 opdshim.v=steam"
#ifdef OPD_V02
        " clk_ignore_unused pd_ignore_unused regulator_ignore_unused"
#endif
        ;
    char args[384];unsigned n=strlen(cmd);
#ifdef OPD_COMPARE_R4
    if(n+sizeof(" androidboot.slot_suffix=_a")>sizeof(args))return false;
    memcpy(args,cmd,n+1);
    if(suffix=='a')memcpy(args+n," androidboot.slot_suffix=_a",sizeof(" androidboot.slot_suffix=_a"));
#else
    const char key[]=" androidboot.slot_suffix=_";
    if(n+sizeof(key)+1>sizeof(args)||(suffix!='a'&&suffix!='b'))return false;
    memcpy(args,cmd,n);
    memcpy(args+n,key,sizeof(key)-1);
    args[n+sizeof(key)-1]=suffix;
    args[n+sizeof(key)]=0;
#endif
    if(fdt_setprop_string(out,chosen,"bootargs",args)||fdt_pack(out)||dt_validate(out,cap))return false;
    Range readback[64];int count;
    return banks(out,readback,&count)&&count==nr&&!memcmp(mem,readback,nr*sizeof(Range));
}
#include "screen.h"
Target opd_route(U base,void *dt,U self){
    if(dt_validate(dt,2097152))return back;
    int chosen=fdt_path_offset(dt,"/chosen");
    char *token=locate(dt,chosen);
    if(!token)return back;
    if(!streq(dt,0,"model","Qualcomm Technologies, Inc. Pineapple MTP,caihong")||
       fdt_node_check_compatible(dt,0,"qcom,pineapple"))return exit_a(token,"model");
    const U *h=(const U*)base;
    if((base&0x1fffff)||self<=base||self-base>=0x8000000||self-base!=h[6]||
       h[2]>0xc000000||h[4]>=h[2]||h[5]<284||h[5]>1024||h[5]>h[2]-h[4]||
       base>UINT64_MAX-h[2])return exit_a(token,"hdr02");
    MANIFEST_VIEW v;
    if(!get_manifest(base,base+h[4],h[5],&v)||v.manifest->header.entry_count!=4||
       v.manifest->header.default_entry!=0||v.entries[0]->size>self-base||
       v.manifest->header.base_image.image_size>self-base||v.entries[0]->flags!=5||
       v.entries[3]->size!=65536)return exit_a(token,"man02");
    const MANIFEST_ENTRY *k=v.entries[1],*d=v.entries[2];
    if(k->type!=1||k->flags!=12||k->entry_offset||k->device_tree_blob_entry!=2||
       k->offset%2097152||k->offset<self-base+65536||k->size!=OPD_KSIZE||
       d->offset<k->offset+k->size||d->offset%65536||d->type!=5||
       d->size!=262144||d->offset+d->size>h[4])return exit_a(token,"load2");
    const U *kh=(const U*)(base+k->offset);
    if(kh[1]||kh[2]!=OPD_KRUNTIME||kh[2]>d->offset-k->offset||(uint32_t)kh[7]!=0x644d5241U)return exit_a(token,"image");
    void *ld=(void*)(base+d->offset);
    Range pack={base,base+h[2]},fw={(U)dt,(U)dt+fdt_totalsize(dt)};
    Range init={get64(dt,chosen,"linux,initrd-start"),get64(dt,chosen,"linux,initrd-end")};
    if(hit(pack,fw)||hit(pack,init)||hit(fw,init))return exit_a(token,"clash");
    Range mem[64],vendor[64],linuxr[64];int nm,nv,nl;
    if(!banks(dt,mem,&nm)||!inside(mem,nm,pack)||!inside(mem,nm,init)||init.hi-init.lo>128*1024*1024)return exit_a(token,"banks");
    if(!regions(dt,vendor,&nv)||!regions(ld,linuxr,&nl))return exit_a(token,"rsrvd");
    for(int j=0;j<nl;j++)if(hit(pack,linuxr[j])||hit(init,linuxr[j]))return exit_a(token,"lnxrg");
    for(int j=0;j<nv;j++){
        if(hit(pack,vendor[j])||hit(init,vendor[j]))return exit_a(token,"oemrg");
        if(!inside(linuxr,nl,vendor[j])&&!cut(mem,&nm,vendor[j]))return exit_a(token,"cut02");
    }
    if(!inside(mem,nm,pack))return exit_a(token,"range");
#ifdef OPD_COMPARE_R4
    char suffix=slot(init);
    if(suffix=='b'||suffix=='!')return exit_a(token,"slot2");
#else
    char suffix=running_slot(init,dt,chosen);
    if(suffix!='a'&&suffix!='b')return exit_a(token,"slot2");
#endif
    if(!tree_patch(ld,d->size,mem,nm,suffix))return exit_a(token,"dtb02");
    const char *decision=choose(dt,token,fw,vendor,nv);
    if(decision[0]!='v')return exit_a(token,decision);
    __asm__ volatile("dsb sy; isb":::"memory");
    return (Target){base+k->offset,(U)ld};
}
