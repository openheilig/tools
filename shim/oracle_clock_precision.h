/* Authored private oracle correction. The retail object layout is unchanged;
 * only the pause reference loses no precision before interval subtraction.
 */
#ifndef OPENHEILIG_ORACLE_CLOCK_PRECISION_H
#define OPENHEILIG_ORACLE_CLOCK_PRECISION_H
#include <stdint.h>
#include <string.h>
struct oracle_pause_precision {double baseline;};
static inline void oracle_clock_store_float(unsigned char *clock,unsigned offset,float value){memcpy(clock+offset,&value,sizeof(value));}
static inline void oracle_pause_set(struct oracle_pause_precision *state,unsigned char *clock,double now,uint8_t paused){
    if(paused){
        state->baseline=now;
        oracle_clock_store_float(clock,72,(float)now);
        oracle_clock_store_float(clock,76,0.0f);
    }else{
        float duration=(float)(now-state->baseline);
        oracle_clock_store_float(clock,76,duration<0.0f?0.0f:duration);
        memcpy(clock+52,&now,sizeof(now));
    }
    clock[0]=paused;
    memcpy(clock+60,clock+48,4);
}
static inline float oracle_pause_get(struct oracle_pause_precision *state,unsigned char *clock,double now,uint8_t reset){
    float cached;memcpy(&cached,clock+76,sizeof(cached));
    if(reset){state->baseline=now;oracle_clock_store_float(clock,72,(float)now);oracle_clock_store_float(clock,76,0.0f);}
    return cached;
}
#endif
