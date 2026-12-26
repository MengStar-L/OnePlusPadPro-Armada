/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "draw.h"
static bool unchanged(const Scan *a){
    Scan now={0};
    sample(&now);
    return !memcmp(a,&now,sizeof now);
}
static const char *menu(const void *dt,const Screen *s,const Scan *scan){
    /* Exactly the mapping checks and PMIC observer IDs used in R3. */
#include "keysetup.inc"
    if(!unchanged(scan))return "drift";
    intro(s);
    U start=ticks(),deadline=start+10*hz,step=hz/100;
    unsigned released=0,key=0,stable=0,up=0,choice=0,last=10;
    for(unsigned i=0;i<3200;i++){
        U from=ticks();
        if(from-start>=30*hz)return "limit";
        int a=obs_read(pon),b=obs_read(gpio);
        if(a<0||b<0)return "spmer";
        unsigned state=((a&QCOM_PON_GEN3_RESIN_N_SET)?1:0)|((b&1)?0:2)|
                       ((a&QCOM_PON_GEN3_KPDPWR_N_SET)?4:0);
        if(state&&(state&(state-1)))return "combo";
        if(released<15)released=state?0:released+1;
        else if(stable<5){
            if(state&&key==state)stable++;
            else{key=state;stable=state?1:0;}
        }else if(state&&state!=key)return "combo";
        else if(state)up=0;
        else if(++up>=5){
            if(key==4)return choice?"vconf":"mconf";
            choice^=1;
            if(!unchanged(scan))return "drift";
            choices(s,choice);
            timer(s,10);
            from=ticks();
            deadline=from+10*hz;
            last=10;
            key=up=stable=0;
        }
        if(from>=deadline){
            if(state||stable||released<15)return "mheld";
            return choice?"vwait":"mwait";
        }
        unsigned seconds=(deadline-from+hz-1)/hz;
        if(seconds!=last){
            if(!unchanged(scan))return "drift";
            timer(s,seconds);
            last=seconds;
        }
        unsigned cap=2000000;
        while(ticks()-from<step)if(--cap==0)return "clock";
    }
    return "clock";
}
