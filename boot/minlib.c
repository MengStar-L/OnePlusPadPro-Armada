// SPDX-License-Identifier: GPL-3.0-or-later
#include "string.h"
typedef unsigned char byte;
void *memcpy(void *d,const void *s,size_t n){for(size_t j=0;j<n;j++)((byte*)d)[j]=((const byte*)s)[j];return d;}
void *memmove(void *d,const void *s,size_t n){if(d<s)return memcpy(d,s,n);while(n){--n;((byte*)d)[n]=((const byte*)s)[n];}return d;}
void *memset(void *d,int c,size_t n){for(size_t j=0;j<n;j++)((byte*)d)[j]=c;return d;}
int memcmp(const void *a,const void *b,size_t n){for(size_t j=0;j<n;j++){int v=((const byte*)a)[j]-((const byte*)b)[j];if(v)return v;}return 0;}
void *memchr(const void *a,int c,size_t n){for(size_t j=0;j<n;j++)if(((const byte*)a)[j]==(byte)c)return (byte*)a+j;return 0;}
size_t strlen(const char *s){size_t j=0;while(s[j])j++;return j;}
size_t strnlen(const char *s,size_t n){size_t j=0;while(j<n&&s[j])j++;return j;}
char *strrchr(const char *s,int c){const char *p=0;do{if(*s==(char)c)p=s;}while(*s++);return (char*)p;}
char *strchr(const char *s,int c){do{if(*s==(char)c)return (char*)s;}while(*s++);return 0;}
int strcmp(const char *a,const char*b){while(*a&&*a==*b){a++;b++;}return (byte)*a-(byte)*b;}
