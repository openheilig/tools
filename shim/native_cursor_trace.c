/* Private include-only LGP i386 source observer; see .sites.json/.protocol.json.
 * No native calls, getters, UI setters, gameplay writes, RNG or hook allocation.
 * Source-return pressure drains perform I/O: wall-clock noninterference is NOT
 * claimed. Original images/corpus/IDBs are never modified. Admission stays false.
 * Include after native_route read_exact/u32/u16/vector_at/correction_jump.
 */
#include <errno.h>
#include <stddef.h>
#if !defined(__i386__)
#error "cursor observation requires i386"
#endif
#define CUR_CAP 512u
#define CUR_DEPTH 128u
#define CUR_TEXT 256u
/* IDs/order are fixed by the private byte manifest. */
enum cursor_kind {
 CUR_ACTION,CUR_CLEAR,CUR_FULL,CUR_PUSH,CUR_POP,CUR_DRAW,CUR_INV_INPUT,
 CUR_INV_DRAW,CUR_EQUIP_DRAW,CUR_EQUIP_ICON,CUR_TOOLTIP_SELECT,CUR_GRID_HIT,
 CUR_GRID_REF,CUR_GRID_ANCHOR,CUR_DIMENSIONS,CUR_LOOKUP,CUR_SPRITE,
 CUR_TOOLTIP_WIDE,CUR_TOOLTIP_RESOURCE,CUR_TOOLTIP_TEXT,CUR_RESOURCE,
 CUR_WORLD,CUR_GRID_WINDOW,CUR_PICK_RECT,CUR_KINDS
};
struct cursor_function { const char *name; uintptr_t start,end; unsigned argc; };
struct cursor_object {
 uint32_t address,ref,type,family,owner; unsigned available,length,issue;
 unsigned char raw[1280];
};
struct cursor_state {
 uint32_t owner,tuple,image; unsigned available,tuple_available,image_available;
 unsigned char root[108],action[20],sprite[44];
};
struct cursor_event {
 unsigned kind,phase,issues,frame_authority;
 unsigned long serial,call_id,parent_call_id,world_call_id,frame;
 uint32_t caller,args[11],result,aux[8];
 unsigned payload_available,payload_length,text_available,text_length,text_truncated;
 struct cursor_state cursor;
 struct cursor_object object[2];
 unsigned char payload[2428];
 uint32_t text[CUR_TEXT];
};
struct cursor_pending {
 unsigned kind,selected; uint32_t entry_stack,caller,args[11];
 unsigned long call_id,parent_call_id,world_call_id;
 uint32_t picked_address,picked_ref; unsigned picked_seen;
};
static const struct cursor_function cursor_functions[CUR_KINDS];
static FILE *cursor_log;
static char cursor_log_buffer[65536];
static struct cursor_event *cursor_events;
static unsigned cursor_count,cursor_depth;
static struct cursor_pending cursor_pending[CUR_DEPTH];
static int cursor_requested,cursor_installed,cursor_disabled,cursor_frame_fault;
static pid_t cursor_thread;
static unsigned long cursor_presented,cursor_serial,cursor_records,cursor_logged;
static unsigned long cursor_dropped,cursor_refusals,cursor_pressure_drains,cursor_issues[8];
static unsigned long cursor_frame_first,cursor_frame_last,cursor_capture_frame;
/* Only the immutable DRAW return and WORLD return are retained across a drain;
 * each is frame tagged. No previous-frame or changed-owner fallback exists. */
static struct cursor_state cursor_draw_state;
static struct cursor_object cursor_world_objects[2];
static unsigned long cursor_draw_frame,cursor_draw_serial,cursor_draw_world;
static unsigned long cursor_world_frame,cursor_world_serial,cursor_world_call;
static uint32_t cursor_world_aux[8];
static const char *const cursor_issue_names[8]={
 "source_operand_unreadable","instance_identity_changed","bounded_payload_overflow",
 "source_nesting_mismatch","frame_authority_unavailable","nesting_overflow",
 "foreign_thread_refused","event_storage_overflow"
};
static const char *cursor_bool(int x) { return x?"true":"false"; }
static void cursor_bad(unsigned issues) {
 __atomic_fetch_add(&cursor_refusals,1,__ATOMIC_RELAXED);
 for(unsigned i=0;i<8;i++)if(issues&(1u<<i))__atomic_fetch_add(&cursor_issues[i],1,__ATOMIC_RELAXED);
}
static int cursor_read(uintptr_t address,void *dst,size_t n,struct cursor_event *e) {
 if(read_exact(address,dst,n))return 1;
 e->issues|=1;return 0;
}
static void cursor_object_read(struct cursor_object *o,uint32_t address,uint32_t ref) {
 unsigned char head[24],after[24],descriptor[47]; uint32_t root=0,manager=0,joined=0;
 struct vector v;
 memset(o,0,offsetof(struct cursor_object,raw));o->address=address;o->ref=ref;
 if(!address)return;
 if(!read_exact(address,head,sizeof(head))){o->issue=1;return;}
 o->ref=u32(head,12);o->type=u32(head,16);
 if(!o->ref||(ref&&ref!=o->ref)||!read_exact(0x08b89240,&manager,4)||!manager||
    !vector_at(manager+4,&v,4,65536)||o->ref>=(v.end-v.begin)/4||
    !read_exact(v.begin+o->ref*4,&joined,4)||joined!=address){o->issue=2;return;}
 if(o->type>32351||!read_exact(0x08b8ad60,&root,4)||!root||
    !read_exact(root+16+o->type*128,descriptor,sizeof(descriptor))){o->issue=1;return;}
 o->family=descriptor[46];o->length=52;
 if(o->family==2||o->family==3||o->family==32)o->length=1280;
 else switch(o->family){
 case 5:case 6:case 7:case 8:case 9:case 13:case 15:case 16:case 17:case 18:
 case 19:case 20:case 21:case 22:case 23:case 24:case 25:case 26:case 27:
 case 28:case 29:case 30:case 31:case 33:o->length=484;break;
 }
 if(!read_exact(address,o->raw,o->length)||!read_exact(address,after,sizeof(after))){o->issue=1;return;}
 if(memcmp(head,after,sizeof(head))||!read_exact(v.begin+o->ref*4,&joined,4)||joined!=address){o->issue=2;return;}
 if(o->length==484)o->owner=u32(o->raw,480);
 o->available=1;
}
static void cursor_ref_read(struct cursor_object *o,uint32_t ref) {
 uint32_t manager=0,address=0;struct vector v;
 memset(o,0,offsetof(struct cursor_object,raw));o->ref=ref;
 if(!ref)return;
 if(!read_exact(0x08b89240,&manager,4)||!manager||!vector_at(manager+4,&v,4,65536)||
    ref>=(v.end-v.begin)/4||!read_exact(v.begin+ref*4,&address,4)||!address){o->issue=2;return;}
 cursor_object_read(o,address,ref);
}
static void cursor_state_read(struct cursor_state *s,uint32_t owner,struct cursor_event *e) {
 uint32_t singleton=0,after[2];memset(s,0,offsetof(struct cursor_state,root));s->owner=owner;
 if(!owner||!cursor_read(0x08bbd9a0,&singleton,4,e)||singleton!=owner){e->issues|=2;return;}
 if(!cursor_read(owner,s->root,sizeof(s->root),e))return;
 s->image=u32(s->root,100);s->tuple=u32(s->root,104);
 if(s->tuple)s->tuple_available=cursor_read(s->tuple,s->action,sizeof(s->action),e);
 if(s->image)s->image_available=cursor_read(s->image,s->sprite,sizeof(s->sprite),e);
 if(!cursor_read(owner+100,after,8,e)||after[0]!=s->image||after[1]!=s->tuple||
    !cursor_read(0x08bbd9a0,&singleton,4,e)||singleton!=owner){e->issues|=2;s->tuple_available=s->image_available=0;return;}
 s->available=1;
}
static void cursor_payload(struct cursor_event *e,uint32_t address,unsigned n) {
 if(n>sizeof(e->payload)){e->issues|=4;return;}
 e->payload_length=n;e->payload_available=cursor_read(address,e->payload,n,e);
}
static void cursor_text_copy(struct cursor_event *e,uint32_t container) {
 uint32_t pointer=0,header[3],after=0;
 if(!cursor_read(container,&pointer,4,e)||pointer<12||!cursor_read(pointer-12,header,12,e))return;
 if(header[0]>header[1]||header[0]>1048576){e->issues|=4;return;}
 e->text_length=header[0]>CUR_TEXT?CUR_TEXT:header[0];e->text_truncated=header[0]>CUR_TEXT;
 if(e->text_length&&!cursor_read(pointer,e->text,e->text_length*4,e))return;
 if(!cursor_read(container,&after,4,e)||after!=pointer){e->issues|=2;return;}
 e->text_available=1;if(e->text_truncated)e->issues|=4;
}
static void cursor_grid(struct cursor_event *e,uint32_t grid,unsigned index,int cell) {
 unsigned char tail[16];e->aux[0]=grid;e->aux[1]=index;
 if(!cursor_read(grid+4444,tail,sizeof(tail),e))return;
 e->aux[2]=u16(tail,0);e->aux[3]=u16(tail,2);e->aux[4]=u16(tail,8);e->aux[5]=u16(tail,10);
 e->aux[6]=u16(tail,6);e->aux[7]=1;
 if(cell) {
  /* The native accessor reads the fixed 368-cell backing array, including
   * cells outside the configured display dimensions (834119E/8341144). */
  if(index>=368){e->issues|=4;return;}
  cursor_payload(e,grid+24+index*12,12);
 }
}
static void cursor_observe(struct cursor_event *e,const struct cursor_pending *p,const uint32_t *r) {
 unsigned k=e->kind;int returned=e->phase==1;
 if(k<=CUR_DRAW) {
  cursor_state_read(&e->cursor,p->args[0],e);
  if(k==CUR_ACTION&&!returned&&p->args[1])cursor_payload(e,p->args[1],20);
  if(e->cursor.tuple_available&&u16(e->cursor.action,0)==1)cursor_ref_read(&e->object[0],u32(e->cursor.action,4));
 } else if(k==CUR_SPRITE) {
  cursor_payload(e,p->args[0],44);
 } else if(k==CUR_INV_INPUT||k==CUR_INV_DRAW) {
  cursor_payload(e,p->args[0],488);
 } else if(k==CUR_EQUIP_DRAW) {
  cursor_payload(e,p->args[0]+300,1072);
  if(e->payload_available) {
   for(unsigned slot=0;slot<32;slot++) {
    uint32_t child=u32(e->payload,8+slot*4);unsigned char *raw=e->payload+1072+slot*40;
    memset(raw,0,40);
    if(child){e->aux[0]|=1u<<slot;if(cursor_read(child,raw,40,e))e->aux[1]|=1u<<slot;}
   }
   e->payload_length=2352;
   if(cursor_read(p->args[0],e->payload+2352,76,e)) {
    e->aux[2]=1;e->payload_length=2428;
   }
  }
 } else if(k==CUR_EQUIP_ICON) {
  unsigned slot=p->args[1]&65535;e->aux[0]=slot;
  if(slot<=31)cursor_payload(e,p->args[0]+732+slot*20,20);else e->issues|=4;
  cursor_ref_read(&e->object[0],p->args[2]);
 } else if(k==CUR_TOOLTIP_SELECT) {
  cursor_payload(e,p->args[0]+8596,20);cursor_ref_read(&e->object[0],p->args[1]);
 } else if(k==CUR_TOOLTIP_WIDE||k==CUR_TOOLTIP_RESOURCE) {
  if(k==CUR_TOOLTIP_WIDE&&!returned)cursor_text_copy(e,p->args[3]);
  cursor_ref_read(&e->object[0],p->args[4]);
 } else if(k==CUR_TOOLTIP_TEXT) {
  if(!returned)cursor_text_copy(e,p->args[2]);
  cursor_payload(e,p->args[0]+28,12);
 } else if(k==CUR_GRID_HIT) {
  cursor_grid(e,p->args[0],0,0);
  if(returned&&(e->result&255)) {
   uint16_t index=0;if(cursor_read(p->args[3],&index,2,e))cursor_grid(e,p->args[0],index,1);
  }
 } else if(k==CUR_GRID_REF) {
  cursor_grid(e,p->args[0],p->args[1]&65535,1);
  if(returned)cursor_ref_read(&e->object[0],e->result);
 } else if(k==CUR_GRID_ANCHOR) {
  cursor_grid(e,p->args[1],p->args[2]&65535,1);
  if(returned)cursor_payload(e,p->args[0],12);
 } else if(k==CUR_DIMENSIONS&&returned) {
  uint16_t dims[2]={0,0};
  if(cursor_read(p->args[2],&dims[0],2,e)&&cursor_read(p->args[3],&dims[1],2,e)){
   e->aux[0]=dims[0];e->aux[1]=dims[1];e->aux[2]=1;
  }
 } else if(k==CUR_LOOKUP&&returned) {
  cursor_object_read(&e->object[0],e->result,p->args[1]);
 } else if(k==CUR_RESOURCE&&returned&&e->result) {
  cursor_payload(e,e->result,24);
 } else if(k==CUR_WORLD&&returned) {
  uint32_t actor_cast=0,hero=0;
  if(p->picked_seen)cursor_object_read(&e->object[0],p->picked_address,p->picked_ref);
  if(cursor_read(r[2]-212,&actor_cast,4,e))e->aux[4]=actor_cast;
  if(cursor_read(r[2]-208,&hero,4,e))cursor_object_read(&e->object[1],hero,0);
  cursor_read(r[2]-200,&e->aux[0],4,e);cursor_read(r[2]-201,&e->aux[1],1,e);
  e->aux[3]=p->picked_seen;
  e->aux[2]=p->args[2]&255;
 } else if(k==CUR_GRID_WINDOW)cursor_payload(e,p->args[0]+300,16);
 else if(k==CUR_PICK_RECT&&returned) {
  uint32_t bounds[3]={0,0,0};
  if(!cursor_read(p->args[0],bounds,sizeof(bounds),e))return;
  for(unsigned i=0;i<3;i++)e->aux[i]=bounds[i];
  if(p->args[0]<525228u||bounds[0]>bounds[1]||bounds[1]>bounds[2]||
     (bounds[1]-bounds[0])%28u||(bounds[1]-bounds[0])/28u>1000u||
     p->args[1]>=(bounds[1]-bounds[0])/28u||
     e->result!=bounds[0]+p->args[1]*28u){e->issues|=2;return;}
  e->aux[3]=p->args[0]-525228u;
  cursor_payload(e,e->result,28);
 }
 for(unsigned i=0;i<2;i++)e->issues|=e->object[i].issue;
}
static void cursor_hex(FILE *f,const unsigned char *p,unsigned n) {
 static const char h[]="0123456789abcdef";fputc('"',f);
 for(unsigned i=0;i<n;i++){fputc(h[p[i]>>4],f);fputc(h[p[i]&15],f);}fputc('"',f);
}
static void cursor_object_json(FILE *f,const struct cursor_object *o) {
 fprintf(f,"{\"available\":%s,\"address\":%u,\"ref\":%u,\"definition\":%u,\"family\":%u,\"issue\":%u,\"owner_ref\":",
 cursor_bool(o->available),o->address,o->ref,o->type,o->family,o->issue);
 if(o->available&&o->length==484)fprintf(f,"%u",o->owner);else fputs("null",f);
 fputs(",\"worn_tag\":",f);if(o->available&&o->length==484)fputs(cursor_bool(u32(o->raw,20)&0x400),f);else fputs("null",f);
 fputs(",\"source_object_hex\":",f);if(o->available)cursor_hex(f,o->raw,o->length);else fputs("null",f);fputc('}',f);
}
static void cursor_state_json(FILE *f,const struct cursor_state *s) {
 fprintf(f,"{\"available\":%s,\"owner\":%u,\"tuple_pointer104\":%u,\"image_pointer100\":%u,\"root_hex\":",
 cursor_bool(s->available),s->owner,s->tuple,s->image);
 if(s->available)cursor_hex(f,s->root,sizeof(s->root));else fputs("null",f);
 fputs(",\"action_tuple_hex\":",f);if(s->tuple_available)cursor_hex(f,s->action,20);else fputs("null",f);
 fputs(",\"image_hex\":",f);if(s->image_available)cursor_hex(f,s->sprite,44);else fputs("null",f);
 fputs(",\"pointer_xy\":",f);if(s->available)fprintf(f,"[%d,%d]",(int32_t)u32(s->root,4),(int32_t)u32(s->root,8));else fputs("null",f);
 fputs(",\"image_fields\":",f);
 if(s->image_available)fprintf(f,"{\"flags\":%u,\"hotspot\":[%d,%d],\"extent_override\":[%d,%d],\"resource12\":%u,\"geometry_bits\":[%u,%u,%u,%u],\"image_handles\":[%u,%u],\"definition40\":%u}",
 u16(s->sprite,0),(int16_t)u16(s->sprite,2),(int16_t)u16(s->sprite,4),(int16_t)u16(s->sprite,6),(int16_t)u16(s->sprite,8),
 u32(s->sprite,12),u32(s->sprite,16),u32(s->sprite,20),u32(s->sprite,24),u32(s->sprite,28),u32(s->sprite,32),u32(s->sprite,36),u32(s->sprite,40));
 else fputs("null",f);
 fputc('}',f);
}
static void cursor_event_json(FILE *f,const struct cursor_event *e) {
 fprintf(f,"{\"event\":\"source_observation\",\"serial\":%lu,\"frame\":%lu,\"frame_authority\":%s,\"kind\":\"%s\",\"phase\":%u,\"call_id\":%lu,\"parent_call_id\":%lu,\"world_call_id\":%lu,\"caller\":%u,\"issues\":%u,\"args\":[",
 e->serial,e->frame,cursor_bool(e->frame_authority),cursor_functions[e->kind].name,e->phase,e->call_id,e->parent_call_id,e->world_call_id,e->caller,e->issues);
 for(unsigned i=0;i<cursor_functions[e->kind].argc;i++)fprintf(f,"%s%u",i?",":"",e->args[i]);
 fprintf(f,"],\"eax_bits\":%u,\"aux\":[",e->result);for(unsigned i=0;i<8;i++)fprintf(f,"%s%u",i?",":"",e->aux[i]);
 fputs("],\"cursor\":",f);cursor_state_json(f,&e->cursor);fputs(",\"objects\":[",f);
 for(unsigned i=0;i<2;i++){if(i)fputc(',',f);cursor_object_json(f,&e->object[i]);}
 fputs("],\"payload_hex\":",f);if(e->payload_available)cursor_hex(f,e->payload,e->payload_length);else fputs("null",f);
 fprintf(f,",\"text_available\":%s,\"text_truncated\":%s,\"wchar32\":[",cursor_bool(e->text_available),cursor_bool(e->text_truncated));
 if(e->text_available)for(unsigned i=0;i<e->text_length;i++)fprintf(f,"%s%u",i?",":"",e->text[i]);
 fputs("]}",f);
}
static void cursor_drain(void) {
 if(!cursor_log)return;
 for(unsigned i=0;i<cursor_count;i++){cursor_event_json(cursor_log,&cursor_events[i]);fputc('\n',cursor_log);cursor_logged++;}
 cursor_count=0;fflush(cursor_log);
 if(ferror(cursor_log)){cursor_disabled=1;cursor_bad(128);}
}
static int cursor_scoped_kind(unsigned kind) {
 return kind==CUR_LOOKUP||kind==CUR_RESOURCE||kind==CUR_DIMENSIONS||kind==CUR_TOOLTIP_SELECT||kind==CUR_TOOLTIP_TEXT||kind==CUR_SPRITE||kind==CUR_PICK_RECT;
}
static void cursor_copy_object(struct cursor_object *dst,const struct cursor_object *src) {
 memcpy(dst,src,offsetof(struct cursor_object,raw));if(src->available)memcpy(dst->raw,src->raw,src->length);
}
/* Font's include precedes this module. Forward the shared original resource
 * invocation even outside cursor-selected chains; font gates its own context. */
static void font_texture_observe(unsigned phase,const uint32_t *r,const unsigned char *fx);
static void font_inventory_observe(unsigned phase,const uint32_t *r,const unsigned char *fx);
__attribute__((cdecl,noinline,used)) static void cursor_hook_event(unsigned kind,unsigned phase,const uint32_t *r,const unsigned char *fx) {
 int saved_errno=errno;struct cursor_pending *p;
 if(kind==CUR_RESOURCE&&phase<=1)font_texture_observe(phase,r,fx);
 if(kind==CUR_INV_DRAW&&phase<=1)font_inventory_observe(phase,r,fx);
 if(!cursor_installed||cursor_disabled)goto out;
 if((pid_t)syscall(SYS_gettid)!=cursor_thread){cursor_bad(64);goto out;}
 if(!phase) {
  if(cursor_depth==CUR_DEPTH){cursor_bad(32);cursor_disabled=1;goto out;}
  p=&cursor_pending[cursor_depth];memset(p,0,sizeof(*p));p->kind=kind;p->entry_stack=r[3];
  if(!read_exact(r[3]+4,&p->caller,4)||!read_exact(r[3]+8,p->args,cursor_functions[kind].argc*4)){cursor_bad(1);cursor_disabled=1;goto out;}
  p->selected=!cursor_scoped_kind(kind);
  if(cursor_depth){
   const struct cursor_pending *parent=&cursor_pending[cursor_depth-1];
   p->parent_call_id=parent->call_id;p->world_call_id=parent->world_call_id;
   for(unsigned i=0;i<cursor_depth;i++)if(cursor_pending[i].selected){p->selected=1;break;}
  }
  if(kind==CUR_PICK_RECT)p->selected=p->selected&&p->world_call_id&&
   p->caller>=0x080dc29au&&p->caller<0x080dc817u;
  cursor_depth++;
 } else {
  if(!cursor_depth){cursor_bad(8);cursor_disabled=1;goto out;}
  p=&cursor_pending[cursor_depth-1];
  /* PUSHFD precedes PUSHAD, so saved r[3] is original entry ESP-4.
   * Original PUSH EBP / MOV EBP,ESP establishes that SAME address as EBP;
   * the return/point frame anchor is not r[3]+4 (the return-address slot). */
  if(p->kind!=kind||p->entry_stack!=r[2]){cursor_bad(8);cursor_disabled=1;goto out;}
  if(phase==1)cursor_depth--;
 }
 if(!p->selected)goto out;
 if(cursor_count==CUR_CAP){cursor_bad(128);cursor_dropped++;cursor_disabled=1;goto out;}
 struct cursor_event *e=&cursor_events[cursor_count++];
 memset(e,0,offsetof(struct cursor_event,cursor));memset(&e->cursor,0,offsetof(struct cursor_state,root));
 for(unsigned i=0;i<2;i++)memset(&e->object[i],0,offsetof(struct cursor_object,raw));
 e->kind=kind;e->phase=phase;e->serial=++cursor_serial;e->frame=cursor_presented+1;
 e->frame_authority=cursor_presented&&!cursor_frame_fault;if(!e->frame_authority)e->issues|=16;
 if(!phase){p->call_id=e->serial;if(kind==CUR_WORLD)p->world_call_id=p->call_id;}
 e->call_id=p->call_id;e->parent_call_id=p->parent_call_id;e->world_call_id=p->world_call_id;
 e->caller=p->caller;memcpy(e->args,p->args,sizeof(e->args));e->result=r[7];
 if(phase==1&&kind==CUR_LOOKUP&&p->caller==0x080bd85au) {
  for(unsigned i=cursor_depth;i>0;i--)if(cursor_pending[i-1].kind==CUR_WORLD) {
   cursor_pending[i-1].picked_address=e->result;cursor_pending[i-1].picked_ref=p->args[1];
   cursor_pending[i-1].picked_seen=1;break;
  }
 }
 if(phase==2)cursor_grid(e,p->args[0],e->result&65535,1);
 else cursor_observe(e,p,r);
 if(phase==1&&kind==CUR_DRAW) {
  cursor_draw_state=e->cursor;cursor_draw_frame=e->frame_authority?e->frame:0;cursor_draw_serial=e->serial;cursor_draw_world=e->world_call_id;
 }
 if(phase==1&&kind==CUR_WORLD) {
  for(unsigned i=0;i<2;i++)cursor_copy_object(&cursor_world_objects[i],&e->object[i]);
  memcpy(cursor_world_aux,e->aux,sizeof(cursor_world_aux));cursor_world_frame=e->frame_authority?e->frame:0;
  cursor_world_serial=e->serial;cursor_world_call=e->call_id;
 }
 cursor_records++;if(e->issues)cursor_bad(e->issues);
 if(phase==1&&cursor_count>=CUR_CAP/2){cursor_pressure_drains++;cursor_drain();}
 out:errno=saved_errno;
}
static void cursor_context_json(FILE *f) {
 fprintf(f,"{\"schema\":1,\"requested\":%s,\"installed\":%s,\"disabled\":%s,\"source_gate_qualified\":false,\"native_route_qualified\":false,\"native_getter_calls\":false,\"extra_SDK_queries\":false,\"forced_data_state\":false,\"RNG_calls\":false,\"original_file_mutated\":false,\"event_capacity\":%u,\"nesting_capacity\":%u,\"records\":%lu,\"logged\":%lu,\"dropped\":%lu,\"refusals\":%lu}",
 cursor_bool(cursor_requested),cursor_bool(cursor_installed),cursor_bool(cursor_disabled),CUR_CAP,CUR_DEPTH,cursor_records,cursor_logged,cursor_dropped,cursor_refusals);
}
__attribute__((visibility("default"))) void sacred_route_cursor_frame(unsigned long frame) {
 int saved_errno=errno;
 if(cursor_installed) {
  if((pid_t)syscall(SYS_gettid)!=cursor_thread){cursor_bad(64);goto out;}
  if(!frame||frame!=cursor_presented+1){cursor_bad(16);cursor_frame_fault=cursor_disabled=1;}
  cursor_frame_first=cursor_frame_last+1;cursor_frame_last=cursor_serial;
  cursor_presented=frame;cursor_drain();
 }
 out:errno=saved_errno;
}
static void cursor_capture_body(FILE *f,unsigned long frame) {
 int exact=cursor_installed&&!cursor_disabled&&!cursor_frame_fault&&frame&&frame==cursor_presented;
 fprintf(f,"{\"context\":");cursor_context_json(f);
 fprintf(f,",\"frame\":%lu,\"exactframe\":%s,\"source_serial_range\":[%lu,%lu],\"pending_records\":%u,\"unfinished_calls\":%u,\"draw_available\":%s,\"draw_serial\":%lu,\"draw_world_call_id\":%lu,\"draw\":",
 frame,cursor_bool(exact),cursor_frame_first,cursor_frame_last,cursor_count,cursor_depth,
 cursor_bool(exact&&cursor_draw_frame==frame&&cursor_draw_state.available),exact&&cursor_draw_frame==frame?cursor_draw_serial:0,exact&&cursor_draw_frame==frame?cursor_draw_world:0);
 if(exact&&cursor_draw_frame==frame)cursor_state_json(f,&cursor_draw_state);else fputs("null",f);
 int joined=exact&&cursor_world_frame==frame&&cursor_draw_frame==frame&&cursor_draw_world&&cursor_draw_world==cursor_world_call;
 fprintf(f,",\"world_selection_joined\":%s,\"world_source_serial\":%lu,\"world_selection\":",cursor_bool(joined),joined?cursor_world_serial:0);
 if(joined){fprintf(f,"{\"selected_resource\":%u,\"admission_byte\":%u,\"draw_requested\":%u,\"picked_lookup_reached\":%s,\"actor_cast_pointer\":%u,\"target\":",cursor_world_aux[0],cursor_world_aux[1],cursor_world_aux[2],cursor_bool(cursor_world_aux[3]),cursor_world_aux[4]);
 cursor_object_json(f,&cursor_world_objects[0]);fputs(",\"hero\":",f);cursor_object_json(f,&cursor_world_objects[1]);fputc('}',f);}
 else fputs("null",f);
 fputs(",\"semantic_context_labels\":null,\"external_same_instance_census_join_required\":true}",f);
}
static void cursor_capture_json(FILE *f,unsigned long frame) {
 int saved_errno=errno;
 if(cursor_installed&&(pid_t)syscall(SYS_gettid)!=cursor_thread){cursor_bad(64);fputs("{\"available\":false,\"reason\":\"foreign_thread_refused\"}",f);errno=saved_errno;return;}
 cursor_capture_body(f,frame);
 if(cursor_log&&frame!=cursor_capture_frame) {
  cursor_drain();fprintf(cursor_log,"{\"event\":\"ordered_capture\",\"capture\":");cursor_capture_body(cursor_log,frame);fputs("}\n",cursor_log);fflush(cursor_log);cursor_capture_frame=frame;
 }
 errno=saved_errno;
}
/* Generated literal instruction spans follow; no guessed x87 C ABI. */

#define CUR_STR_(x) #x
#define CUR_STR(x) CUR_STR_(x)
#define CUR_SAVE "pushfl; pushal; cld; movl %esp,%eax; subl $528,%esp; andl $-16,%esp; movl %eax,512(%esp); fxsave (%esp); fninit; movl $0x1f80,516(%esp); ldmxcsr 516(%esp);"
#define CUR_RESTORE "fxrstor (%esp); movl 512(%esp),%esp; popal; popfl;"
#define CUR_HOOK(N,K,P,PREFIX,REPLAY) __attribute__((naked,used)) static void cursor_hook_##N(void) { __asm__ volatile(PREFIX CUR_SAVE "movl %esp,%edx; pushl %edx; pushl %eax; pushl $" CUR_STR(P) "; pushl $" CUR_STR(K) "; call cursor_hook_event; addl $16,%esp;" CUR_RESTORE REPLAY); }
CUR_HOOK(0,0,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83c258f; ret;")
CUR_HOOK(1,0,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(2,1,0,"",".byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x04; pushl $0x83c2649; ret;")
CUR_HOOK(3,1,1,"",".byte 0x8b,0x5d,0xfc,0xc9,0xc3; ")
CUR_HOOK(4,2,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83c2253; ret;")
CUR_HOOK(5,2,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(6,3,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83c21b5; ret;")
CUR_HOOK(7,3,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(8,4,0,"",".byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x83c22b9; ret;")
CUR_HOOK(9,4,1,"",".byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ")
CUR_HOOK(10,5,0,"",".byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x10; pushl $0x83c2461; ret;")
CUR_HOOK(11,5,1,"",".byte 0x8b,0x5d,0xfc,0xc9,0xc3; ")
CUR_HOOK(12,6,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x856795f; ret;")
CUR_HOOK(13,6,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(14,7,0,"",".byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x8569477; ret;")
CUR_HOOK(15,7,1,"",".byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ")
CUR_HOOK(16,8,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8560d5b; ret;")
CUR_HOOK(17,8,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(18,9,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8560bf7; ret;")
CUR_HOOK(19,9,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(20,10,0,"",".byte 0x55,0x89,0xe5,0x83,0xec,0x08; pushl $0x85eeac8; ret;")
CUR_HOOK(21,10,1,"subl $8,%esp; pushl $1; pushl %edx; call 1f; jmp 2f; 1: pushl $0x085eeb04; ret; 2: ",".byte 0xc9,0xc3; ")
CUR_HOOK(22,11,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83406f1; ret;")
CUR_HOOK(23,11,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(24,12,0,"",".byte 0x55,0x89,0xe5,0x53,0x8b,0x5d,0x08; pushl $0x83411a5; ret;")
CUR_HOOK(25,12,1,"",".byte 0x8b,0x5d,0xfc,0xc9,0xc3; ")
CUR_HOOK(26,13,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8345b01; ret;")
CUR_HOOK(27,13,1,"",".byte 0x5f,0x5d,0xc2,0x04,0x00; ")
CUR_HOOK(28,14,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x81390f5; ret;")
CUR_HOOK(29,14,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(30,15,0,"",".byte 0x55,0x89,0xe5,0x56,0x53; pushl $0x8116d0d; ret;")
CUR_HOOK(31,15,1,"",".byte 0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3; ")
CUR_HOOK(32,16,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83c14cd; ret;")
CUR_HOOK(33,16,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(34,17,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x84fc143; ret;")
CUR_HOOK(35,17,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(36,18,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x84fc203; ret;")
CUR_HOOK(37,18,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(38,19,0,"",".byte 0x55,0x89,0xe5,0x53,0x83,0xec,0x04; pushl $0x85ed5e3; ret;")
CUR_HOOK(39,19,1,"",".byte 0x8b,0x5d,0xfc,0xc9,0xc3; ")
CUR_HOOK(40,20,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x83d0831; ret;")
CUR_HOOK(41,20,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(42,21,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x80bd659; ret;")
CUR_HOOK(43,21,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(44,22,0,"",".byte 0x55,0x89,0xe5,0x57,0x56; pushl $0x8534845; ret;")
CUR_HOOK(45,22,1,"",".byte 0x5b,0x5e,0x5f,0x5d,0xc3; ")
CUR_HOOK(46,12,2,"",".byte 0x83,0xc4,0x08,0x25,0xff,0xff,0x00,0x00; pushl $0x83411c2; ret;")
CUR_HOOK(47,23,0,"",".byte 0x55,0x89,0xe5,0x8b,0x55,0x0c; pushl $0x864e864; ret;")
CUR_HOOK(48,23,1,".byte 0x8b,0x12,0x8d,0x04,0x82; ",".byte 0x5d,0xc3; ")

static const struct cursor_function cursor_functions[CUR_KINDS]={
 {"cursor_action",0x83c258au,0x83c2641u,9},
 {"cursor_clear",0x83c2642u,0x83c2673u,1},
 {"image_full",0x83c224eu,0x83c22b4u,11},
 {"image_push",0x83c21b0u,0x83c224du,5},
 {"image_pop",0x83c22b4u,0x83c2343u,1},
 {"cursor_draw",0x83c245au,0x83c24c5u,3},
 {"inventory_input",0x856795au,0x8569239u,2},
 {"inventory_draw",0x8569472u,0x856953au,2},
 {"equipment_draw",0x8560d56u,0x8561dadu,2},
 {"equipment_icon",0x8560bf2u,0x8560ce4u,3},
 {"tooltip_select",0x85eeac2u,0x85eeaefu,2},
 {"grid_hit",0x83406ecu,0x83407adu,4},
 {"grid_ref",0x834119eu,0x83411dcu,3},
 {"grid_anchor",0x8345afcu,0x8345b76u,3},
 {"definition_dimensions",0x81390f0u,0x81392e1u,4},
 {"object_lookup",0x8116d08u,0x8116d6cu,2},
 {"sprite_draw",0x83c14c8u,0x83c1a35u,7},
 {"tooltip_wide",0x84fc13eu,0x84fc1fdu,7},
 {"tooltip_resource",0x84fc1feu,0x84fc2bdu,7},
 {"tooltip_text",0x85ed5dcu,0x85ed698u,4},
 {"resource_lookup",0x83d082cu,0x83d08bcu,2},
 {"world_cursor",0x80bd654u,0x80bed2eu,3},
 {"grid_window",0x8534840u,0x85358f4u,2},
 {"pick_rectangle",0x864e85eu,0x864e877u,2},
};
struct cursor_site { uintptr_t address; unsigned length; unsigned char signature[13]; void *hook; };
static const struct cursor_site cursor_sites[]={
 {0x83c258au,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_0},
 {0x83c263cu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_1},
 {0x83c2642u,7,{0x55,0x89,0xe5,0x53,0x83,0xec,0x04},(void*)cursor_hook_2},
 {0x83c266eu,5,{0x8b,0x5d,0xfc,0xc9,0xc3},(void*)cursor_hook_3},
 {0x83c224eu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_4},
 {0x83c22afu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_5},
 {0x83c21b0u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_6},
 {0x83c2248u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_7},
 {0x83c22b4u,5,{0x55,0x89,0xe5,0x56,0x53},(void*)cursor_hook_8},
 {0x83c233cu,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)cursor_hook_9},
 {0x83c245au,7,{0x55,0x89,0xe5,0x53,0x83,0xec,0x10},(void*)cursor_hook_10},
 {0x83c24c0u,5,{0x8b,0x5d,0xfc,0xc9,0xc3},(void*)cursor_hook_11},
 {0x856795au,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_12},
 {0x8569234u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_13},
 {0x8569472u,5,{0x55,0x89,0xe5,0x56,0x53},(void*)cursor_hook_14},
 {0x8569533u,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)cursor_hook_15},
 {0x8560d56u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_16},
 {0x8561da8u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_17},
 {0x8560bf2u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_18},
 {0x8560cdfu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_19},
 {0x85eeac2u,6,{0x55,0x89,0xe5,0x83,0xec,0x08},(void*)cursor_hook_20},
 {0x85eeae2u,13,{0x83,0xec,0x08,0x6a,0x01,0x52,0xe8,0x17,0x00,0x00,0x00,0xc9,0xc3},(void*)cursor_hook_21},
 {0x83406ecu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_22},
 {0x83407a8u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_23},
 {0x834119eu,7,{0x55,0x89,0xe5,0x53,0x8b,0x5d,0x08},(void*)cursor_hook_24},
 {0x83411d7u,5,{0x8b,0x5d,0xfc,0xc9,0xc3},(void*)cursor_hook_25},
 {0x8345afcu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_26},
 {0x8345b71u,5,{0x5f,0x5d,0xc2,0x04,0x00},(void*)cursor_hook_27},
 {0x81390f0u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_28},
 {0x81392dcu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_29},
 {0x8116d08u,5,{0x55,0x89,0xe5,0x56,0x53},(void*)cursor_hook_30},
 {0x8116d65u,7,{0x8d,0x65,0xf8,0x5b,0x5e,0x5d,0xc3},(void*)cursor_hook_31},
 {0x83c14c8u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_32},
 {0x83c1a30u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_33},
 {0x84fc13eu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_34},
 {0x84fc1f8u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_35},
 {0x84fc1feu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_36},
 {0x84fc2b8u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_37},
 {0x85ed5dcu,7,{0x55,0x89,0xe5,0x53,0x83,0xec,0x04},(void*)cursor_hook_38},
 {0x85ed693u,5,{0x8b,0x5d,0xfc,0xc9,0xc3},(void*)cursor_hook_39},
 {0x83d082cu,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_40},
 {0x83d08b7u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_41},
 {0x80bd654u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_42},
 {0x80bed29u,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_43},
 {0x8534840u,5,{0x55,0x89,0xe5,0x57,0x56},(void*)cursor_hook_44},
 {0x85358efu,5,{0x5b,0x5e,0x5f,0x5d,0xc3},(void*)cursor_hook_45},
 {0x83411bau,8,{0x83,0xc4,0x08,0x25,0xff,0xff,0x00,0x00},(void*)cursor_hook_46},
 {0x864e85eu,6,{0x55,0x89,0xe5,0x8b,0x55,0x0c},(void*)cursor_hook_47},
 {0x864e870u,7,{0x8b,0x12,0x8d,0x04,0x82,0x5d,0xc3},(void*)cursor_hook_48},
};
#define CUR_SITES (sizeof(cursor_sites)/sizeof(cursor_sites[0]))
static unsigned char cursor_patches[CUR_SITES][13];

static void cursor_ledger(FILE *f,const char *event) {
 fprintf(f,"{\"event\":\"%s\",\"context\":",event);cursor_context_json(f);
 fprintf(f,",\"presented_frame\":%lu,\"buffered_records\":%u,\"unfinished_calls\":%u,\"pressure_drains\":%lu,\"counts_consistent\":%s,\"log_write_error\":%s,\"refusal_counts\":{",
 cursor_presented,cursor_count,cursor_depth,cursor_pressure_drains,cursor_bool(cursor_records==cursor_logged+cursor_count),cursor_bool(cursor_log&&ferror(cursor_log)));
 for(unsigned i=0;i<8;i++)fprintf(f,"%s\"%s\":%lu",i?",":"",cursor_issue_names[i],cursor_issues[i]);
 fputs("},\"unfinished_call_kinds\":[",f);
 for(unsigned i=0;i<cursor_depth;i++)fprintf(f,"%s\"%s\"",i?",":"",cursor_functions[cursor_pending[i].kind].name);
 fputs("]}\n",f);
}
static void cursor_install_refuse(const char *reason) {
 cursor_disabled=1;cursor_refusals++;
 fprintf(stderr,"[cursor-trace] REFUSED: %s\n",reason);
 if(cursor_log){fprintf(cursor_log,"{\"event\":\"installation_refused\",\"reason\":\"%s\"}\n",reason);cursor_ledger(cursor_log,"trace_end");fclose(cursor_log);cursor_log=NULL;}
 _exit(2);
}
__attribute__((constructor)) static void install_cursor_trace(void) {
 const char *enabled=getenv("SACRED_ROUTE_CURSOR_TRACE");
 cursor_requested=enabled&&!strcmp(enabled,"1");if(!cursor_requested)return;
 const char *dir=getenv("SACRED_ROUTE_DIR");if(!dir||!*dir)cursor_install_refuse("owned route directory required");
 long page=sysconf(_SC_PAGESIZE);if(page<=0||(page&(page-1)))cursor_install_refuse("invalid page size");
 uintptr_t pages[CUR_SITES];unsigned page_count=0;unsigned char current[13];
 /* Validate EVERY span before writable code mappings or any code mutation. */
 for(unsigned i=0;i<CUR_SITES;i++) {
  const struct cursor_site *s=&cursor_sites[i];
  if(!read_exact(s->address,current,s->length)||memcmp(current,s->signature,s->length))cursor_install_refuse("own-image source instruction signature mismatch");
  uintptr_t start=s->address&~((uintptr_t)page-1);
  if(((s->address+s->length-1)&~((uintptr_t)page-1))!=start)cursor_install_refuse("source hook spans pages");
  unsigned j=0;while(j<page_count&&pages[j]!=start)j++;if(j==page_count)pages[page_count++]=start;
 }
 cursor_events=mmap(NULL,sizeof(*cursor_events)*CUR_CAP,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(cursor_events==MAP_FAILED){cursor_events=NULL;cursor_install_refuse("bounded event storage mapping");}
 char path[PATH_MAX];int n=snprintf(path,sizeof(path),"%s/cursor-trace.jsonl",dir);
 if(n<0||(size_t)n>=sizeof(path))cursor_install_refuse("log path overflow");
 cursor_log=native_trace_open_exclusive(path);if(!cursor_log)cursor_install_refuse("exclusive owned log required");
 if(setvbuf(cursor_log,cursor_log_buffer,_IOFBF,sizeof(cursor_log_buffer)))cursor_install_refuse("preallocated trace stream buffer");
 for(unsigned i=0;i<page_count;i++)if(mprotect((void*)pages[i],(size_t)page,PROT_READ|PROT_WRITE))cursor_install_refuse("temporary writable source page");
 for(unsigned i=0;i<CUR_SITES;i++) {
  const struct cursor_site *s=&cursor_sites[i];unsigned char *patch=cursor_patches[i];
  correction_jump(s->address,s->hook,patch);memset(patch+5,0x90,s->length-5);
  memcpy((void*)s->address,patch,s->length);
 }
 for(unsigned i=0;i<page_count;i++) {
  __builtin___clear_cache((char*)pages[i],(char*)(pages[i]+page));
  if(mprotect((void*)pages[i],(size_t)page,PROT_READ|PROT_EXEC))cursor_install_refuse("restore executable source page");
 }
 cursor_thread=(pid_t)syscall(SYS_gettid);cursor_installed=1;
 fputs("{\"event\":\"trace_installed\",\"context\":",cursor_log);cursor_context_json(cursor_log);
 fputs(",\"sites\":[",cursor_log);for(unsigned i=0;i<CUR_SITES;i++)fprintf(cursor_log,"%s%u",i?",":"",(unsigned)cursor_sites[i].address);
 fputs("],\"byte_provenance\":\"native_cursor_trace.sites.json\",\"protocol\":\"native_cursor_trace.protocol.json\",\"hook_transparency\":\"PUSHFD/PUSHAD/CLD/aligned_FXSAVE/normalized_observer_FP/FXRSTOR/original_DF_and_errno\"}\n",cursor_log);fflush(cursor_log);
}
__attribute__((destructor)) static void cursor_trace_end(void) {
 if(!cursor_log)return;
 cursor_drain();cursor_ledger(cursor_log,"trace_end");fclose(cursor_log);cursor_log=NULL;
 if(cursor_events){munmap(cursor_events,sizeof(*cursor_events)*CUR_CAP);cursor_events=NULL;}
}
#undef CUR_SITES
#undef CUR_HOOK
#undef CUR_RESTORE
#undef CUR_SAVE
#undef CUR_STR
#undef CUR_STR_
#undef CUR_TEXT
#undef CUR_DEPTH
#undef CUR_CAP
