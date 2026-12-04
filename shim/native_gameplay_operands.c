/* Include-only additions to the existing gameplay observer. All reads are copied
 * at an original entered owner/point; no native calls or persistent live pointers. */
static void gameplay_hex(FILE *,const void *,size_t);
static struct gameplay_pending *gameplay_extra_active(unsigned kind) {
    for(unsigned i=gameplay_depth;i;i--) {
        struct gameplay_pending *p=&gameplay_pending[i-1];
        if(p->logged&&p->kind==kind)return p;
    }
    return NULL;
}
static int gameplay_extra_save_active(void) {
    return gameplay_extra_active(GP_SAVE_WRITER)||gameplay_extra_active(GP_SAVE_READER);
}
static int gameplay_extra_menu_active(void) {
    return gameplay_extra_active(GP_SAVE_MENU_NORMAL)||gameplay_extra_active(GP_SAVE_MENU_DELETING)||
        gameplay_extra_active(GP_SAVE_MENU_CLEAR);
}
static int gameplay_extra_select(unsigned kind,const uint32_t *v) {
    if(kind==GP_DEFAULT_RESET) {
        uint32_t identity[2];
        if(gameplay_extra_active(GP_SAVE_READER))return 1;
        if(!read_exact(v[0]+12,identity,sizeof(identity)))return 1;
        return identity[0]==1&&identity[1]==1;
    }
    if(kind>GP_DEFAULT_RESET)return 0;
    if(kind==GP_SAVE_WRITER||kind==GP_SAVE_READER||kind==GP_SAVE_LOAD_WRAPPER||
       kind==GP_SAVE_MENU_NORMAL||kind==GP_SAVE_MENU_DELETING||kind==GP_SAVE_MENU_CLEAR)return 1;
    if(kind>=GP_SAVE_MENU_RESIZE&&kind<=GP_SAVE_MENU_BASE_DESTRUCT)return gameplay_extra_menu_active();
    if(kind>=GP_SAVE_OBJECT_READER&&kind<=GP_SAVE_SECTION_INFLATE)return gameplay_extra_save_active();
    if(kind>=GP_REWARD_CREATURE_ROW&&kind<=GP_REWARD_POPULATION)
        return gameplay_extra_active(GP_REWARD_AMOUNT)!=NULL;
    if(kind==GP_ITEM_REMAP)return gameplay_extra_active(GP_GENERATED_ITEM)||
        gameplay_extra_active(GP_PICKUP)||gameplay_extra_active(GP_EQUIP);
    if(kind>=GP_ITEM_PICKER&&kind<=GP_GENERATED_FINALIZE)return gameplay_extra_active(GP_GENERATED_ITEM)!=NULL;
    (void)v;return 0;
}
static struct gameplay_operand *gameplay_operand_copy(struct gameplay_event *e,const char *name,
    uint32_t address,unsigned length) {
    if(e->operand_count==GP_OPERAND_CAP){e->issues|=4;return NULL;}
    struct gameplay_operand *o=&e->operand[e->operand_count++];
    o->name=name;o->address=address;o->length=length;o->available=0;
    if(length>GP_OPERAND_BYTES){e->issues|=4;return o;}
    if(length&&(!address||address>UINT32_MAX-(length-1))){e->issues|=1;return o;}
    o->available=!length||gameplay_read(address,o->bytes,length,e);return o;
}
static void gameplay_operand_name(struct gameplay_event *e,const char *name,uint32_t address) {
    if(e->operand_count==GP_OPERAND_CAP){e->issues|=4;return;}
    struct gameplay_operand *o=&e->operand[e->operand_count++];
    o->name=name;o->address=address;o->length=0;o->available=0;
    for(unsigned i=0;i<GP_OPERAND_BYTES;i++) {
        if(!address||address>UINT32_MAX-i||!gameplay_read(address+i,o->bytes+i,1,e))return;
        if(!o->bytes[i]){o->length=i+1;o->available=1;return;}
    }
    e->issues|=4;
}
static void gameplay_operand_context(struct gameplay_event *e,uint32_t actor,const char *name) {
    uint32_t pair[2],ref=0,joined=0;
    if(!actor||!gameplay_read(actor+12,&ref,4,e))return;
    if(!gameplay_resolve(ref,&joined)||joined!=actor){e->issues|=8;return;}
    if(!gameplay_read(actor+1260,pair,8,e))return;
    /* Prefix only through the largest selected source index60. Raw count/pointer
     * remain in the joined actor prefix; short-count source writes are NOT simulated. */
    gameplay_operand_copy(e,name,pair[1],pair[0]<61?pair[0]:61);
}
static void gameplay_operand_stream(struct gameplay_event *e,uint32_t stream,int header) {
    struct gameplay_operand *o=gameplay_operand_copy(e,"memory_stream24",stream,24);
    if(!header||!o||!o->available)return;
    uint32_t length=u32(o->bytes,4),capacity=u32(o->bytes,8),buffer=u32(o->bytes,16);
    if(length>capacity){e->issues|=8;return;}
    if(length<256||!buffer)return;
    struct gameplay_operand *h=gameplay_operand_copy(e,"save_header256",buffer,256);
    if(!h||!h->available)return;
    uint32_t count=u32(h->bytes,4);
    if(count>64){e->issues|=4;return;}
    if(length<256+count*12||buffer>UINT32_MAX-256){e->issues|=8;return;}
    gameplay_operand_copy(e,"save_index12",buffer+256,count*12);
}
static void gameplay_operand_reader_section(struct gameplay_event *e) {
    struct gameplay_pending *root=gameplay_extra_active(GP_SAVE_READER);
    uint32_t header=0,index=0,selected=0;
    if(!root)return;
    if(!gameplay_read(root->frame-0x344,&header,4,e)||
       !gameplay_read(root->frame-0x350,&index,4,e)||
       !gameplay_read(root->frame-0x358,&selected,4,e))return;
    struct gameplay_operand *h=gameplay_operand_copy(e,"accepted_reader_header256",header,256);
    if(!h||!h->available)return;
    uint32_t count=u32(h->bytes,4);
    if(count>64||selected>=count||index>UINT32_MAX-selected*12){e->issues|=8;return;}
    gameplay_operand_copy(e,"selected_reader_section_index12",index+selected*12,12);
}
static void gameplay_operand_menu(struct gameplay_event *e,uint32_t owner,int entries) {
    struct gameplay_operand *o=gameplay_operand_copy(e,"menu_vector308_member320",owner+308,16);
    if(!entries||!o||!o->available)return;
    uint32_t begin=u32(o->bytes,0),end=u32(o->bytes,4),capacity=u32(o->bytes,8);
    if(begin>end||end>capacity||(!begin&&(end||capacity))||(end-begin)%784){e->issues|=8;return;}
    unsigned count=(end-begin)/784;
    if(count>GP_OPERAND_BYTES/4||e->operand_count==GP_OPERAND_CAP){e->issues|=4;return;}
    struct gameplay_operand *rows=&e->operand[e->operand_count++];
    rows->name="menu_entry_firstptrs_stride784";rows->address=begin;
    rows->length=count*4;rows->available=1;
    for(unsigned i=0;i<count;i++)
        if(!gameplay_read(begin+i*784,rows->bytes+i*4,4,e))rows->available=0;
}
/* These are actual source-frame inputs, never native getters or repaired state.
 * Empty vectors are meaningful at the original direct-load branch. */
static int gameplay_persistence_vector(uint32_t address,struct vector *v) {
    return read_exact(address,v,sizeof(*v))&&v->begin<=v->end&&v->end<=v->capacity&&
        (v->begin||(!v->end&&!v->capacity))&&(v->end-v->begin)%80==0&&
        (v->end-v->begin)/80<=65536;
}
static int gameplay_persistence_point(unsigned kind,const uint32_t *r,struct gameplay_pending *p) {
    if(kind==GP_DEFAULT_SLOT_STORE) {
        struct gameplay_pending *owner=gameplay_extra_active(GP_DEFAULT_RESET);
        if(!owner||owner->frame!=r[2]||r[5]!=owner->args[0]||
           r[4]!=(owner->args[1]&65535)||r[4]>=19)return 0;
        p->parent_call_id=owner->call_id;p->caller=owner->caller;
        p->args[0]=r[5];p->args[1]=r[4];p->args[2]=r[7];
        p->args[3]=r[5]+420+r[4]*4;p->args[4]=owner->frame;
        return 1;
    }
    if(kind<GP_DIALOGUE_COUNTS||kind>GP_DIALOGUE_COPY_COMMIT)return 0;
    struct gameplay_pending *owner=gameplay_extra_active(GP_SAVE_SCRIPT_SECTION);
    uint32_t original_root=0;
    if(!owner||owner->frame!=r[2]||(owner->args[2]&255)||
       !read_exact(r[2]-0x348,&original_root,4)||original_root!=owner->args[0])return 0;
    p->parent_call_id=owner->call_id;p->caller=owner->caller;
    p->args[0]=original_root;p->args[7]=r[2];p->args[8]=r[8];
    if(kind<=GP_DIALOGUE_REMAP)return 1;
    struct vector old,current;
    if(!gameplay_persistence_vector(original_root+30044,&current)||
       !gameplay_persistence_vector(r[2]-0x88,&old))return 0;
    if(kind==GP_DIALOGUE_COPY_PREPARE) {
        uint32_t ref=0,actor=0;
        if(owner->persistence_copy[0]||r[1]>=(old.end-old.begin)/80||
           r[4]>=(current.end-current.begin)/80||
           !read_exact(r[2]-0x450,&ref,4)||!gameplay_resolve(ref,&actor))return 0;
        uint32_t selected[7]={original_root,r[1],r[4],ref,old.begin,current.begin,actor};
        memcpy(owner->persistence_copy,selected,sizeof(selected));
    } else if(!owner->persistence_copy[0])return 0;
    memcpy(p->args,owner->persistence_copy,sizeof(owner->persistence_copy));
    if(kind==GP_DIALOGUE_COPY_COMMIT) {
        uint32_t ref=0,actor=0;
        owner->persistence_copy[0]=0;
        if(p->args[0]!=original_root||p->args[4]!=old.begin||p->args[5]!=current.begin||
           p->args[1]>=(old.end-old.begin)/80||p->args[2]>=(current.end-current.begin)/80||
           !read_exact(r[2]-0x450,&ref,4)||ref!=p->args[3]||
           !gameplay_resolve(ref,&actor)||actor!=p->args[6])return 0;
    }
    return 1;
}
static void gameplay_persistence_observe(struct gameplay_event *e,struct gameplay_pending *p,int exiting) {
    const uint32_t *v=p->args;
    if(e->kind==GP_DEFAULT_RESET||e->kind==GP_DEFAULT_SLOT_STORE) {
        uint32_t slot=v[1]&65535,manager=0;
        if(slot>=19||v[0]>UINT32_MAX-496){e->issues|=8;return;}
        gameplay_operand_copy(e,"default_actor_header58",v[0],58);
        gameplay_operand_copy(e,"default_worn_slots76",v[0]+420,76);
        gameplay_operand_copy(e,"default_selected_slot4",v[0]+420+slot*4,4);
        if(!gameplay_read(0x08b89240,&manager,4,e)||!manager)return;
        gameplay_operand_copy(e,"default_manager_prefix16",manager,16);
        uint32_t ref=0,item=0;
        if(e->kind==GP_DEFAULT_SLOT_STORE)ref=v[2];
        else if(exiting)gameplay_read(v[0]+420+slot*4,&ref,4,e);
        if(ref) {
            if(!gameplay_resolve(ref,&item)){e->issues|=8;return;}
            gameplay_operand_copy(e,"default_created_item_header58",item,58);
            gameplay_operand_copy(e,"default_created_inline130",item+280,130);
        }
        return;
    }
    gameplay_operand_copy(e,"dialogue_current_vector12",v[0]+30044,12);
    gameplay_operand_copy(e,"dialogue_saved_count4",p->frame-0x254,4);
    gameplay_operand_copy(e,"dialogue_original_root4",p->frame-0x348,4);
    if(e->kind==GP_DIALOGUE_COPY_PREPARE||e->kind==GP_DIALOGUE_COPY_COMMIT) {
        gameplay_operand_copy(e,"dialogue_old_vector12",p->frame-0x88,12);
        gameplay_operand_copy(e,"dialogue_old_row80",v[4]+v[1]*80,80);
        gameplay_operand_copy(e,"dialogue_new_row80",v[5]+v[2]*80,80);
        gameplay_operand_copy(e,"dialogue_actor_header58",v[6],58);
        gameplay_operand_copy(e,"dialogue_actor_binding4",v[6]+581,4);
    }
}

static int gameplay_extra_point(unsigned kind,const uint32_t *r,struct gameplay_pending *p) {
    if(kind==GP_RECOVERY_DISPATCH) {
        /* Always retain the entered original point, including unreadable input.
         * Observe copies its frame once; no extra native getter or filtering. */
        p->args[6]=r[2];p->args[8]=r[8];
        return 1;
    }
    if(kind>=GP_DEFAULT_RESET)return gameplay_persistence_point(kind,r,p);
    if(kind>=GP_SAVE_HOST_OPEN_0) {
        struct gameplay_pending *owner=gameplay_extra_active(GP_SAVE_STREAM_FILE_OPEN);
        uint32_t caller_frame=0;
        if(!owner)owner=gameplay_extra_active(GP_SAVE_STREAM_FILE_READ);
        if(!owner||!read_exact(r[2],&caller_frame,4)||caller_frame!=owner->frame)return 0;
        p->parent_call_id=owner->call_id;p->args[0]=r[7];p->args[3]=r[3]+4;
        if(!read_exact(r[3]+4,p->args+1,8)){gameplay_bad(1);return 0;}
        return 1;
    }
    unsigned owner_kind=kind==GP_TOT1_AUX_INCREMENT?GP_TOT1_INCREMENT:
        kind==GP_OPTIONAL_POTION_DECISION?GP_CREATURE_RECEIVE:
        kind==GP_SAVE_OBJECT_REGISTER?GP_SAVE_OBJECT_READER:
        kind==GP_SAVE_FILE_CLOSE_RESULT?GP_SAVE_STREAM_FILE_CLOSE:
        kind>=GP_SAVE_MENU_CHILD_DELETING_0?GP_SAVE_MENU_DELETING:
        kind>=GP_SAVE_MENU_CHILD_NORMAL_0?GP_SAVE_MENU_NORMAL:
        (kind==GP_REWARD_CREATURE_ROW||kind==GP_REWARD_POPULATION)?GP_REWARD_AMOUNT:GP_DAMAGE;
    struct gameplay_pending *owner=gameplay_extra_active(owner_kind);
    if(!owner||owner->frame!=r[2])return 0;
    p->parent_call_id=owner->call_id;p->generator_call_id=owner->generator_call_id;
    if(kind==GP_TOT1_AUX_INCREMENT&&r[5]<=149&&r[7]<=UINT32_MAX-30556-r[5]*4)
        owner->aux_cell_address=r[7]+30556+r[5]*4;
    /* Source-point words are explicit registers, not fabricated cdecl arguments:
     * EAX, EDX, EDI. Owner source frame is recorded separately. */
    p->args[0]=r[7];p->args[1]=r[5];p->args[2]=r[0];p->args[3]=r[4];return 1;
}
static void gameplay_extra_observe(struct gameplay_event *e,struct gameplay_pending *p,int exiting,
    uint32_t *a,uint32_t *b) {
    const uint32_t *v=p->args;
    if(e->kind>=GP_DAMAGE_PREHIT){*a=0;*b=0;}
    if(e->kind==GP_RECOVERY_DISPATCH) {
        struct gameplay_operand *frame=gameplay_operand_copy(e,"recovery_dispatch_frame32",p->frame,32);
        if(!frame||!frame->available){e->issues|=8;return;}
        memcpy(e->args,frame->bytes+8,24);
        e->caller=u32(frame->bytes,4);e->args[7]=e->caller;e->args[9]=1;
        struct gameplay_operand *actor=gameplay_operand_copy(e,"recovery_dispatch_actor180",e->args[0],180);
        if(!actor||!actor->available)return;
        uint32_t manager=0;
        if(!gameplay_read(0x08b89240,&manager,4,e)||!manager){e->issues|=8;return;}
        struct gameplay_operand *prefix=gameplay_operand_copy(e,"recovery_dispatch_manager16",manager,16);
        if(!prefix||!prefix->available)return;
        uint32_t begin=u32(prefix->bytes,4),end=u32(prefix->bytes,8),capacity=u32(prefix->bytes,12);
        uint32_t ref=u32(actor->bytes,12);
        if(!begin||begin>end||end>capacity||(end-begin)%4||!ref||ref>=(end-begin)/4) {
            e->issues|=8;return;
        }
        struct gameplay_operand *slot=gameplay_operand_copy(e,"recovery_dispatch_manager_slot4",begin+ref*4,4);
        if(!slot||!slot->available||u32(slot->bytes,0)!=e->args[0])e->issues|=8;
        return;
    }
    if(e->kind>=GP_DEFAULT_RESET){gameplay_persistence_observe(e,p,exiting);return;}
    if(e->kind>=GP_SAVE_HOST_OPEN_0) {
        gameplay_operand_name(e,"actual_save_host_path",v[1]);
        gameplay_operand_name(e,"actual_save_host_mode",v[2]);
        return;
    }
    if(e->kind>=GP_SAVE_MENU_CHILD_NORMAL_0) {
        uint32_t vtable=0;
        struct gameplay_operand *receiver=gameplay_operand_copy(e,"menu_child_receiver_vtable",v[3],4);
        if(receiver&&receiver->available) {
            vtable=u32(receiver->bytes,0);
            gameplay_operand_copy(e,"menu_child_destructor_target",vtable,4);
        }
        return;
    }
    switch(e->kind) {
    case GP_DAMAGE:
        /* args[2] is a caller-owned uint32 output cell, not an object pointer. */
        if(v[2])gameplay_operand_copy(e,"selected_weapon_out_u32",v[2],4);
        gameplay_operand_copy(e,"network94fe644",0x094fe644,1);
        gameplay_operand_copy(e,"difficulty8906cd0",0x08906cd0,4);
        gameplay_operand_copy(e,"distance_balance8b89d00",0x08b89d00,12);
        gameplay_operand_copy(e,"tail_balance8b8a6d8",0x08b8a6d8,20);
        if(*a)gameplay_operand_context(e,*a,"victim_context_prefix61");
        if(*b)gameplay_operand_context(e,*b,"attacker_context_prefix61");
        gameplay_operand_copy(e,"context_shared8838e40",0x08838e40,1);break;
    case GP_HP_CACHE_TICK:
        gameplay_operand_copy(e,"hero_hp_factor8b89bc4",0x08b89bc4,4);break;
    case GP_REWARD_AMOUNT:
        gameplay_operand_copy(e,"reward_balance8b89b90",0x08b89b90,56);
        gameplay_operand_copy(e,"reward_caps8b89dac",0x08b89dac,60);
        gameplay_operand_copy(e,"reward_network_factor8b8a684",0x08b8a684,4);
        gameplay_operand_copy(e,"network94fe644",0x094fe644,1);
        gameplay_operand_copy(e,"difficulty8906cd0",0x08906cd0,4);break;
    case GP_COMBAT_QUERY: {
        if(*a)gameplay_operand_context(e,*a,"query_actor_context_prefix61");
        struct gameplay_pending *owner=gameplay_extra_active(v[1]==868?GP_CREATURE_RECEIVE:GP_DAMAGE);
        if(owner&&(v[1]==841||v[1]==842)) {
            gameplay_operand_copy(e,"damage_prehit_live_local348",owner->frame-0x348,4);
            gameplay_operand_copy(e,"damage_weapon_attacker_factor250",owner->frame-0x250,12);
            gameplay_operand_copy(e,"damage_channels244",owner->frame-0x244,16);
            gameplay_operand_copy(e,"damage_tail_balance8b8a6d8",0x08b8a6d8,20);
        }
        if(owner&&v[1]==868) {
            gameplay_operand_copy(e,"lethal_quality_count570",owner->frame-0x570,8);
            gameplay_operand_copy(e,"lethal_drop_balance8b8a608",0x08b8a608,128);
            gameplay_operand_copy(e,"drop_level_gate8b89dcc",0x08b89dcc,4);
        }break; }
    case GP_DAMAGE_PREHIT: {
        /* EDX is the prehit live value about to be stored at EBP-348;
         * EDI is the source computed damage before HP mutation/tail. */
        struct gameplay_pending *owner=gameplay_extra_active(GP_DAMAGE);
        uint32_t weapon=0,ref=0,joined=0;
        gameplay_operand_copy(e,"damage_weapon_attacker_factor250",p->frame-0x250,12);
        gameplay_operand_copy(e,"damage_channels244",p->frame-0x244,16);
        if(owner) {
            gameplay_read(owner->args[0]+4,a,4,e);
            if(owner->args[2])gameplay_operand_copy(e,"selected_weapon_out_u32",owner->args[2],4);
        }
        gameplay_read(p->frame-0x24c,b,4,e);
        if(*a)gameplay_operand_context(e,*a,"victim_context_prefix61");
        if(*b)gameplay_operand_context(e,*b,"attacker_context_prefix61");
        if(gameplay_read(p->frame-0x250,&weapon,4,e)&&weapon) {
            if(gameplay_read(weapon+12,&ref,4,e)&&gameplay_resolve(ref,&joined)&&joined==weapon)
                gameplay_operand_copy(e,"selected_weapon_identity24",weapon,24);
            else e->issues|=8;
        }break; }
    case GP_DAMAGE_HIT_ROLL_A:case GP_DAMAGE_HIT_ROLL_B:
        gameplay_operand_copy(e,"tohit_threshold_local1f0",p->frame-0x1f0,4);break;
    case GP_TOT1_AUX_INCREMENT:
        if(v[1]>149||v[0]>UINT32_MAX-30556-v[1]*4){e->issues|=8;break;}
        gameplay_operand_copy(e,"incvar_aux_cell_before",v[0]+30556+v[1]*4,4);break;
    case GP_ITEM_REALIZE:*a=v[0];break;
    case GP_ITEM_REALIZE_ALT:
        *a=v[6];if(v[4])gameplay_operand_copy(e,"realizer_descriptor130",v[4],130);break;
    case GP_ITEM_REMAP:*a=v[0];break;
    case GP_GENERATED_FINALIZE:
        *a=v[0];gameplay_operand_copy(e,"finalized_inline130",v[0]+280,130);break;
    case GP_REWARD_CREATURE_ROW:
        if(v[0])gameplay_operand_copy(e,"selected_creature_coefficients12",v[0],12);
        break;
    case GP_REWARD_LEVEL_TRANSFORM:
        gameplay_operand_copy(e,"reward_level_transform8b8a5d8",0x08b8a5d8,48);
        gameplay_operand_copy(e,"difficulty8906cd0",0x08906cd0,4);break;
    case GP_REWARD_LEVEL_SCALE:
        gameplay_operand_copy(e,"reward_level_scale8b89dc8",0x08b89dc8,12);break;
    case GP_SAVE_WRITER:case GP_SAVE_READER:
        if(!exiting)gameplay_operand_name(e,"owned_save_path",v[1]);
        break;
    case GP_SAVE_PREFLUSH:case GP_SAVE_OBJECT_READER:case GP_SAVE_INVENTORY_SECTION:
    case GP_SAVE_SCRIPT_SECTION:
        gameplay_operand_stream(e,v[1],0);
        if(!exiting)gameplay_operand_reader_section(e);
        if(e->kind==GP_SAVE_SCRIPT_SECTION)gameplay_callbacks_read(e,v[0]);
        if(e->kind==GP_SAVE_OBJECT_READER)gameplay_operand_copy(e,"object_manager_prefix16",v[0],16);
        break;
    case GP_SAVE_STREAM_FILE_READ:
        if(!exiting)gameplay_operand_name(e,"owned_save_path",v[1]);
        gameplay_operand_stream(e,v[0],exiting);break;
    case GP_SAVE_STREAM_FILE_OPEN:
        if(!exiting)gameplay_operand_name(e,"owned_save_path",v[1]);
        gameplay_operand_copy(e,"file_stream8",v[0],8);break;
    case GP_SAVE_STREAM_FILE_WRITE:
        gameplay_operand_copy(e,"file_stream8",v[0],8);
        if(!exiting) {
            /* Exact bytes being offered to the original write. Header/index only;
             * produced file, write/close result and persistence remain host evidence. */
            if(v[2]>=256) {
                struct gameplay_operand *h=gameplay_operand_copy(e,"save_header256",v[1],256);
                if(h&&h->available) {
                    uint32_t count=u32(h->bytes,4);
                    if(count>64)e->issues|=4;
                    else if(v[2]<256+count*12||v[1]>UINT32_MAX-256)e->issues|=8;
                    else gameplay_operand_copy(e,"save_index12",v[1]+256,count*12);
                }
            }else e->issues|=8;
        }break;
    case GP_SAVE_STREAM_FILE_CLOSE:
        gameplay_operand_copy(e,"file_stream8",v[0],8);break;
    case GP_SAVE_STREAM_RELEASE:case GP_SAVE_STREAM_DESTRUCT:
        /* The stream object is live at both boundaries, its released buffer is not. */
        gameplay_operand_stream(e,v[0],0);break;
    case GP_SAVE_SECTION_INFLATE:
        gameplay_operand_stream(e,v[0],0);
        if(!exiting)gameplay_operand_copy(e,"selected_section_index12",v[1],12);
        break;
    case GP_SAVE_MENU_NORMAL:case GP_SAVE_MENU_DELETING:
        /* Deleting owner return is post-delete: never read receiver or its members. */
        if(!exiting)gameplay_operand_menu(e,v[0],0);
        break;
    case GP_SAVE_MENU_CLEAR:
        gameplay_operand_menu(e,v[0],!exiting);break;
    case GP_SAVE_MENU_RESIZE:case GP_SAVE_MENU_VECTOR_DESTRUCT:
        gameplay_operand_copy(e,"menu_vector12",v[0],12);break;
    case GP_SAVE_MENU_BUTTON_DESTRUCT:case GP_SAVE_MENU_SCROLL_DESTRUCT:
    case GP_SAVE_MENU_BASE_DESTRUCT:
        /* Child/base calls carry exact receiver and parent chronology only. No
         * private child layout or return-time freed-child traversal. */
        break;
    case GP_SAVE_OBJECT_REGISTER:
        /* After the original slot store: EAX=slot base, EDX=manager,
         * EDI=serialized slot index, EBX=actual reconstructed object. */
        if(v[2]>=65536||v[0]>UINT32_MAX-v[2]*4){e->issues|=8;break;}
        gameplay_operand_copy(e,"registered_lookup_slot",v[0]+v[2]*4,4);
        gameplay_operand_copy(e,"registered_object_header58",v[3],58);
        gameplay_operand_copy(e,"registered_manager_prefix16",v[1],16);
        break;
    case GP_OPTIONAL_POTION_DECISION:
        gameplay_operand_copy(e,"optional_potion_roll588",p->frame-0x588,4);
        gameplay_operand_copy(e,"lethal_quality_count570",p->frame-0x570,8);break;
    default:break;
    }
}
static void gameplay_remap_join(struct gameplay_event *e,struct gameplay_pending *p,int exiting) {
    if(!exiting||e->kind!=GP_ITEM_REMAP)return;
    struct gameplay_object *o=&e->object[0];
    if(!p->object_available[0]||!o->available||o->address!=p->object_address[0]||
       o->ref!=p->object_ref[0]||o->generation!=p->object_generation[0]||o->length!=484||
       u32(o->raw,280)!=o->type)return;
    if(o->type==p->object_type[0])return;
    p->remap_call_id[0]=e->call_id;p->remap_type[0]=o->type;
    for(unsigned i=0;i<gameplay_depth;i++)for(unsigned j=0;j<2;j++) {
        struct gameplay_pending *owner=&gameplay_pending[i];
        uint32_t previous=owner->remap_call_id[j]?owner->remap_type[j]:owner->object_type[j];
        if(owner->logged&&owner->object_available[j]&&owner->object_address[j]==o->address&&
           owner->object_ref[j]==o->ref&&owner->object_generation[j]==o->generation&&previous==p->object_type[0]) {
            owner->remap_call_id[j]=e->call_id;owner->remap_type[j]=o->type;
        }
    }
}
static void gameplay_extra_after(struct gameplay_event *e,struct gameplay_pending *p,unsigned phase) {
    if(phase==1&&e->kind==GP_TOT1_INCREMENT&&p->aux_cell_address)
        gameplay_operand_copy(e,"incvar_aux_cell_after",p->aux_cell_address,4);
    if(phase==1&&e->kind==GP_SAVE_SCRIPT_SECTION&&p->persistence_copy[0])
        e->issues|=8;
}
static void gameplay_operand_json(FILE *f,const struct gameplay_event *e) {
    fputs(",\"source_operands\":[",f);
    for(unsigned i=0;i<e->operand_count;i++) {
        const struct gameplay_operand *o=&e->operand[i];
        fprintf(f,"%s{\"name\":\"%s\",\"address\":%u,\"length\":%u,\"available\":%s,\"hex\":",
            i?",":"",o->name,o->address,o->length,o->available?"true":"false");
        if(o->available)gameplay_hex(f,o->bytes,o->length);else fputs("null",f);
        fputc('}',f);
    }
    fputs("]}",f);
}
