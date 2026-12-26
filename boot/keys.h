/* SPDX-License-Identifier: GPL-3.0-or-later
 * OPD2404 SPMI arbiter v7, observer only. The only MMIO store requests
 * an EXT_READL, length 1 at offset 0x10. No PMIC writes or IRQ changes.
 */
#include <qcom_keys.h>
#define ARB "/soc/qcom,spmi@c42d000"
#define PON ARB "/qcom,pmk8550@0/pon_hlos@1300"
#define GPIO ARB "/qcom,pm8550@1/pinctrl@8800"
#define CORE 0x0c400000UL
#define OBS  0x0c440000UL
static uint32_t read32(uint64_t p){
    uint32_t v=*(volatile uint32_t *)p;
    __asm__ volatile("dsb sy":::"memory");
    return v;
}
static uint64_t ticks(void){
    uint64_t t;__asm__ volatile("isb; mrs %0,cntpct_el0":"=r"(t));return t;
}
static bool mapping(const void *f){
    int bus=fdt_path_offset(f,ARB),pw=fdt_path_offset(f,PON "/pwrkey");
    int rs=fdt_path_offset(f,PON "/resin"),v=fdt_path_offset(f,"/soc/gpio_keys/vol_up");
    int provider=fdt_path_offset(f,GPIO);
    if(bus<0||pw<0||rs<0||v<0||provider<0 ||
       fdt_node_check_compatible(f,bus,"qcom,spmi-pmic-arb")||
       fdt_node_check_compatible(f,provider,"qcom,pm8550-gpio")||
       fdt_node_check_compatible(f,pw,"qcom,pmk8350-pwrkey")||
       fdt_node_check_compatible(f,rs,"qcom,pmk8350-resin"))return false;
    const uint32_t spec[]={0xc42d000,0x4000,CORE,0x3000,0xc500000,0x400000,OBS,0x80000,0xc4c0000,0x10000};
    int n;const fdt32_t *q=fdt_getprop(f,bus,"reg",&n);
    if(!q||n!=sizeof(spec))return false;
    for(unsigned i=0;i<10;i++)if(fdt32_to_cpu(q[i])!=spec[i])return false;
    if(fdt_stringlist_search(f,bus,"reg-names","core")!=1 ||
       fdt_stringlist_search(f,bus,"reg-names","obsrvr")!=3||
       get32(f,bus,"qcom,bus-id") || get32(f,bus,"qcom,ee") ||
       get32(f,bus,"qcom,channel")||get32(f,provider,"reg")!=0x8800||
       get32(f,rs,"linux,code")!=115||get32(f,pw,"linux,code")!=116||
       get32(f,v,"linux,code")!=114)return false;
    q=fdt_getprop(f,v,"gpios",&n);
    if(!q||n!=12||fdt32_to_cpu(q[0])!=fdt_get_phandle(f,provider)||
        fdt32_to_cpu(q[1])!=6||fdt32_to_cpu(q[2])!=1)return false;
    for(int i=0;i<2;i++){
        q=fdt_getprop(f,i?pw:rs,"interrupts",&n);
        if(!q||n!=16||q[0]||fdt32_to_cpu(q[1])!=0x13||fdt32_to_cpu(q[2])!=6U+i)return false;
    }
    return true;
}
static int obs_read(unsigned apid){
    if(apid>=1024)return -1;
    uintptr_t reg=OBS+0x20*apid;
    __asm__ volatile("dsb sy":::"memory");
    *(volatile uint32_t *)reg=(1U<<27)|(0x10<<4);
    __asm__ volatile("dsb sy":::"memory");
    uint64_t start=ticks();
    for(int i=0;i<20000;i++){
        unsigned s=read32(reg+8);
        if(s&1)return (s&14)?-1:(int)(read32(reg+0x18)&255);
        if(ticks()-start>19200)return -1;
    }
    return -1;
}
/* Require all keys released, one stable press and a release. Power cancels. */
static const char *select_key(const void *dt){
    if(!mapping(dt))return "mapdt";
    uint64_t hz;__asm__ volatile("mrs %0,cntfrq_el0":"=r"(hz));
    if(hz<1000000||hz>100000000)return "clock";
    if((read32(CORE)>>28)!=7)return "arbid";
    unsigned n=read32(CORE+4)&2047;
    if(n<22||n>1024)return "busid";
    unsigned pon=1024,gpio=1024;
    for(unsigned i=0;i<n;i++){
        uint32_t d=read32(CORE+0x2000+4*i);
        unsigned type=(d>>8)&4095;
        if(type==0x013 && (pon==1024 || (d&(1<<24))))pon=i;
        if(type==0x18d && (gpio==1024 || (d&(1<<24))))gpio=i;
    }
    if(pon==1024||gpio==1024)return "nokey";
    int released=0,key=0,stable=0,up=0;
    uint64_t start=ticks(),step=hz/100;
    for(unsigned i=0;i<1200;i++){
        uint64_t from=ticks();
        if(from-start>=12*hz)break;
        int a=obs_read(pon),b=obs_read(gpio);
        if(a<0||b<0)return "spmer";
        if(a&QCOM_PON_GEN3_KPDPWR_N_SET)return "power";
        int state=((a&QCOM_PON_GEN3_RESIN_N_SET)?1:0)|((b&1)?0:2);
        if(state==3)return "combo";
        if(released<15)released=state?0:released+1;
        else if(stable<10){
            if(state && state==key)stable++;
            else{key=state;stable=state?1:0;}
        }else if(!state){
            if(++up>=6)return key==1?"vpon1":"vgpi1";
        }else if(state!=key)return "combo";
        else up=0;
        unsigned cap=2000000;
        while(ticks()-from<step)if(--cap==0)return "clock";
    }
    return released<15?"held0":"idle0";
}
