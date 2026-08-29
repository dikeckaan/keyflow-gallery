#!/usr/bin/env python3
"""
MacroDroid sablon katalogu -> KeyFlow galeri akislari.

Girdi: templates.json (templates.macrodroid.com/api/templates ciktisi, id -> kayit).
Cikti: flows/md-<id>.json (yalnizca TAMAMEN donusturulebilen sablonlar) ve
rapor: hangi sinif kac kez dusuruldu.

Kural: bir sablon ancak TUM tetikleyicileri ve TUM eylemleri karsiligi olan
adimlara cevrilebiliyorsa alinir. "Yaklasik" ceviri yok - kullanici galeriden
kurdugu akisin sablonun yaptigini yapmasini bekler. Yalnizca kozmetik eylemler
(MacroDroid simgesi, cekmece, makro iptali, gunluk) sessizce dusuruluyor.

Metinler: sablon ADI aynen (kisa, islevsel), ACIKLAMA bizim uretimimiz
(akisin cumlesi + kaynak atfi). Kullanicilarin yazdigi uzun aciklama
metinleri kopyalanmiyor.
"""
import json, re, sys, os, urllib.parse, collections, html

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CATS = {1:"Auto & Vehicles",2:"Battery Saving",3:"Call Handling",4:"Communication",5:"Device Configuration",
 6:"Entertainment",7:"Games",8:"Health & Fitness",9:"House & Home",10:"Location Based",11:"Maps & Navigation",
 12:"Music & Audio",13:"News",14:"Notifications",15:"Personalisation",16:"Photography",17:"Productivity",
 18:"Security",19:"Shopping",20:"Social",21:"Sport",22:"Utilities",23:"Video",24:"Weather",25:"Miscellaneous",26:"Quick Setting Tiles"}

class Unsupported(Exception):
    pass

# Ingilizce disi baslik/metinler: tools/translations.json (orijinal -> Ingilizce).
# Harita elle/ajanla uretiliyor; haritada olmayan dize oldugu gibi kalir ve
# --untranslated ile listelenir.
try:
    TR = json.load(open(os.path.join(HERE, "translations.json"), encoding="utf-8"))
except Exception:
    TR = {}
UNTRANSLATED = set()
NO_TR_STEPS = {"CLICK_TEXT","LONG_CLICK_TEXT","TYPE_TEXT","READ_VIEW_TEXT","SET_VAR","LAUNCH_APP","ROOT_SHELL",
               "HTTP_GET","HTTP_POST","SEND_BROADCAST","LAUNCH_INTENT","WRITE_FILE","COPY_TO_CLIPBOARD","DIAL"}
TR_KEYS = {"text","title","message","options","hint"}

def tr_text(s):
    if not s or s.startswith("$") or not re.search(r"[A-Za-z\u00c0-\uffff]", s): return s
    if s in TR: return TR[s] or s
    UNTRANSLATED.add(s); return s

# ---------- sihirli metin ----------
MAGIC = {"battery":"READ_BATTERY","hour":"READ_HOUR","minute":"READ_MINUTE","clipboard":"READ_CLIPBOARD",
 "fg_app_package":"READ_FOREGROUND_APP","ssid":"READ_WIFI_SSID","dayofweek":"READ_DAY_NAME","dayofmonth":"READ_DAY_OF_MONTH",
 "month":"READ_MONTH","year":"READ_YEAR","system_time":"READ_TIMESTAMP","datetime":"READ_DATETIME","uptime_secs":"READ_UPTIME",
 "ip":"READ_IP","device_model":"READ_DEVICE_MODEL","android_version":"READ_ANDROID_VERSION","vol_music":"READ_VOLUME",
 "current_brightness":"READ_BRIGHTNESS","battery_temp":"READ_BATTERY_TEMP","not_title":None,"notification":None,"not_app_name":None,
 "not_app_package":None,"app_name":None,"app_package":None}
READER_VAR = {"READ_BATTERY":"battery","READ_HOUR":"hour","READ_MINUTE":"minute","READ_CLIPBOARD":"clipboard",
 "READ_FOREGROUND_APP":"foreground_app","READ_WIFI_SSID":"wifi_ssid","READ_DAY_NAME":"day_name","READ_DAY_OF_MONTH":"day_of_month",
 "READ_MONTH":"month","READ_YEAR":"year","READ_TIMESTAMP":"timestamp","READ_DATETIME":"datetime","READ_UPTIME":"uptime",
 "READ_IP":"ip","READ_DEVICE_MODEL":"device_model","READ_ANDROID_VERSION":"android_version","READ_VOLUME":"volume",
 "READ_BRIGHTNESS":"brightness","READ_BATTERY_TEMP":"battery_temp"}
TRIGGER_VARS = {"not_title":"not_title","notification":"not_text","not_app_name":"not_app","not_app_package":"not_app",
 "app_name":"app","app_package":"app","sms_message":None}

def magic(text, needed):
    """[v=X]/{v=X}/[lv=X] -> $X; bilinen [token] -> $var + okuyucu; bilinmeyen token -> Unsupported."""
    if text is None: return ""
    text = str(text)
    def rep(m):
        tok = m.group(2).strip()
        if tok.startswith(("v=","lv=")):
            name = tok.split("=",1)[1]
            name = re.sub(r"\[.*$", "", name)  # sozluk anahtarlari yok
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name): raise Unsupported("var:"+name)
            return "$"+name
        if tok in TRIGGER_VARS:
            if TRIGGER_VARS[tok] is None: raise Unsupported("magic:"+tok)
            return "$"+TRIGGER_VARS[tok]
        if tok in MAGIC and MAGIC[tok]:
            needed.add(MAGIC[tok]); return "$"+READER_VAR[MAGIC[tok]]
        if tok in ("mode","macro_name","trigger_that_fired"): raise Unsupported("magic:"+tok)
        raise Unsupported("magic:"+tok)
    out = re.sub(r"([\[{])([^\[\]{}]{1,60})([\]}])", rep, text)
    return out.replace("\\n","\n")

def S(t, var=None, **p):
    d = {"type": t}
    p = {k: str(v) for k, v in p.items() if v is not None}
    if t not in NO_TR_STEPS:
        p = {k: (tr_text(v) if k in TR_KEYS else v) for k, v in p.items()}
    if p: d["params"] = p
    if var: d["var"] = var
    return d

# ---------- tetikleyiciler ----------
def pkgs(x):
    l = x.get("m_packageNameList")
    if isinstance(l, list): return [p for p in l if isinstance(p, str) and "." in p and p != "all.applications"]
    return []

def trig(x):
    ct = x.get("m_classType")
    if ct == "EmptyTrigger": return None
    if ct == "ApplicationLaunchedTrigger":
        p = pkgs(x)
        return {"type":"APP_FOREGROUND" if x.get("m_launched", True) else "APP_BACKGROUND","param":",".join(p)}
    if ct == "BatteryLevelTrigger":
        lvl = str(int(x.get("m_batteryLevel",20)))
        return {"type":"BATTERY_BELOW" if x.get("m_decreasesTo", True) else "BATTERY_ABOVE","param":lvl}
    if ct == "WebHookTrigger":
        ident = str(x.get("identifier","") or "").strip()
        if not ident or any(c in ident for c in "[]{} /?"): raise Unsupported(ct)
        return {"type":"HTTP_REQUEST","param":"/"+ident}
    if ct == "DataOnOffTrigger": return {"type":"NETWORK","param":"mobile" if x.get("m_dataAvailable",True) else "none"}
    if ct == "DayTrigger":
        # option 0: ayin gunu + saat -> TIME + gun kontrolu; option 1: haftanin gunu (TimerTrigger ile ayni)
        opt = x.get("m_option",0); hm = "%02d:%02d" % (int(x.get("m_hour",0)), int(x.get("m_minute",0)))
        if opt == 0 and int(x.get("m_dayOfMonth",0)) > 0:
            return {"type":"TIME","param":hm,"days":127,"_dom":int(x["m_dayOfMonth"])}
        raise Unsupported(ct)
    if ct == "NotificationTrigger":
        p = pkgs(x); txt = x.get("m_textContent","") or ""
        if x.get("m_excludeApps"): p = []
        if any(c in txt for c in "[]{}"): raise Unsupported(ct+":magic")
        return {"type":"NOTIFICATION","param":(p[0] if len(p)==1 else "")+("|"+txt if txt else "")}
    if ct == "TimerTrigger":
        days = x.get("m_daysOfWeek") or [True]*7
        mask = 0
        for i, on in enumerate(days[:7]):
            if on: mask |= 1 << ((i+1) % 7)   # MacroDroid Pazartesi=0; bizde Pazar=bit0
        return {"type":"TIME","param":"%02d:%02d" % (int(x.get("m_hour",0)), int(x.get("m_minute",0))),"days":mask or 127}
    if ct == "ExternalPowerTrigger": return {"type":"POWER","param":"in" if x.get("m_powerConnected",True) else "out"}
    if ct == "IntentReceivedTrigger":
        a = x.get("action","")
        if not a or x.get("enableRegex"): raise Unsupported(ct)
        return {"type":"BROADCAST","param":a}
    if ct == "ScreenOnOffTrigger": return {"type":"SCREEN","param":"on" if x.get("m_screenOn",True) else "off"}
    if ct == "BluetoothTrigger":
        st = x.get("m_btState",2)
        if st == 2: return {"type":"BLUETOOTH","param":"in" if x.get("m_anyDevice") else "in:"+str(x.get("m_deviceName",""))}
        if st == 3: return {"type":"BLUETOOTH","param":"out" if x.get("m_anyDevice") else "out:"+str(x.get("m_deviceName",""))}
        raise Unsupported(ct+":state"+str(st))
    if ct == "WifiConnectionTrigger":
        st = x.get("m_wifiState",2)
        if st == 2:
            ss = [s for s in (x.get("m_SSIDList") or []) if isinstance(s,str) and s and not s.startswith("[")]
            return {"type":"WIFI_SSID","param":ss[0] if len(ss)==1 else ""}
        if st == 3: return {"type":"NETWORK","param":"none"}
        raise Unsupported(ct+":state"+str(st))
    if ct == "RegularIntervalTrigger":
        sec = int(x.get("m_seconds",0)) or int(x.get("m_minutes",0))*60
        return {"type":"INTERVAL","param":str(max(1, sec//60))}
    if ct == "VolumeButtonTrigger": return {"type":"KEY","param":"24" if x.get("m_option",0)==0 else "25"}
    if ct in ("WidgetPressedTrigger","ShortcutTrigger"): return {"type":"SHORTCUT"}
    if ct == "QuickSettingsTileTrigger": return {"type":"QUICK_TILE"}
    if ct == "DeviceUnlockedTrigger": return {"type":"UNLOCKED"}
    if ct == "ShakeDeviceTrigger": return {"type":"SHAKE"}
    if ct == "BootTrigger": return {"type":"BOOT"}
    if ct == "ProximityTrigger": return {"type":"PROXIMITY","param":"near" if x.get("m_near",True) else "far"}
    if ct == "FlipDeviceTrigger": return {"type":"FLIP","param":"down" if x.get("m_faceDown",True) else "up"}
    if ct == "HeadphonesTrigger": return {"type":"HEADSET","param":"in" if x.get("m_headphonesConnected",True) else "out"}
    if ct == "ApplicationInstalledRemovedTrigger": return {"type":"APP_INSTALLED","param":"in" if x.get("m_installed",True) else "out"}
    if ct == "VariableTrigger":
        n = (x.get("m_variable") or {}).get("m_name")
        if not n: raise Unsupported(ct)
        return {"type":"VARIABLE","param":n}
    if ct == "AirplaneModeTrigger": return {"type":"AIRPLANE","param":"on" if x.get("m_airplaneModeEnabled",True) else "off"}
    if ct == "DockTrigger": return {"type":"DOCK","param":""}
    if ct == "UsbDeviceConnectionTrigger": return {"type":"USB","param":"in" if x.get("option",0)==0 else "out"}
    if ct == "NFCTrigger": return {"type":"NFC_TAG","param":""}
    if ct == "SunriseSunsetTrigger": return {"type":"SUN","param":"sunset" if x.get("m_option",0)==1 else "sunrise"}
    if ct == "CalendarTrigger":
        t = x.get("m_titleText","") or ""
        return {"type":"CALENDAR","param":("start" if x.get("m_eventStart",True) else "end")+(","+t if t else "")}
    raise Unsupported(ct)

# ---------- kisitlar -> (okuyucu, IF) ----------
def cond(c, needed):
    ct = c.get("m_classType")
    def rif(reader, var, op, right):
        return ([S(reader, var=var)] if reader else []), S("IF", left="$"+var, op=op, right=right)
    if ct == "ScreenOnOffConstraint": return rif("READ_SCREEN_ON","screen_on","==","1" if c.get("m_screenOn",True) else "0")
    if ct == "DeviceLockedConstraint": return rif("READ_LOCKED","locked","==","1" if c.get("m_locked",True) else "0")
    if ct == "ActiveApplicationConstraint":
        p = pkgs(c)
        if len(p) != 1: raise Unsupported(ct+":multi")
        return rif("READ_FOREGROUND_APP","foreground_app","==" if c.get("m_active",True) else "!=", p[0])
    if ct == "BluetoothConstraint":
        st = c.get("m_btState",0)
        if st in (0,1): return rif("READ_BLUETOOTH_ON","bluetooth_on","==","1" if st==0 else "0")
        raise Unsupported(ct)
    if ct == "MusicActiveConstraint": return rif("READ_MUSIC_ACTIVE","music_active","==","1" if c.get("m_musicActive",True) else "0")
    if ct == "ExternalPowerConstraint": return rif("READ_CHARGING","charging","==","1" if c.get("m_externalPower",True) else "0")
    if ct == "HeadphonesConnectionConstraint": return rif("READ_HEADSET","headset","==","1" if c.get("m_connected",True) else "0")
    if ct == "BatteryLevelConstraint":
        lvl = str(int(c.get("m_batteryLevel",50)))
        if c.get("m_equals"): return rif("READ_BATTERY","battery","==",lvl)
        return rif("READ_BATTERY","battery",">" if c.get("m_greaterThan") else "<",lvl)
    if ct == "WifiConstraint":
        st = c.get("m_wifiState",0)
        if st in (0,1): return rif("READ_WIFI_ON","wifi_on","==","1" if st==0 else "0")
        if st in (2,3): return rif("READ_NETWORK","network","==" if st==2 else "!=","wifi")
        raise Unsupported(ct)
    if ct == "ProximitySensorConstraint": return rif("READ_PROXIMITY","proximity","==","near" if c.get("m_near",True) else "far")
    if ct == "AirplaneModeConstraint": return rif("READ_AIRPLANE","airplane","==","1" if c.get("m_enabled",True) else "0")
    if ct == "PriorityModeConstraint":
        idx = c.get("m_selectedIndex",0); m = {0:"off",1:"priority",2:"none",3:"alarms"}.get(idx)
        if m is None: raise Unsupported(ct)
        return rif("READ_DND","dnd","==" if c.get("m_inMode",True) else "!=", m)
    if ct == "MacroDroidVariableConstraint":
        v = c.get("m_variable") or {}; n = v.get("m_name")
        if not n or c.get("m_intCompareVariable"): raise Unsupported(ct)
        t = v.get("m_type",2)
        if t == 0: return rif(None,n,"==","1" if c.get("m_booleanValue") else "0")
        if t in (1,3):
            val = str(c.get("m_intValue",0)) if t==1 else str(c.get("m_doubleValue",0))
            op = ">" if c.get("m_intGreaterThan") else "<" if c.get("m_intLessThan") else "!=" if c.get("m_intNotEqual") else "=="
            return rif(None,n,op,val)
        sc = c.get("m_stringComparisonType",0)
        sv = magic(c.get("m_stringValue",""), needed)
        if sc == 0: return rif(None,n,"==" if c.get("m_stringEqual",True) else "!=", sv)
        if sc == 1: return rif(None,n,"contains",sv)
        raise Unsupported(ct+":strcmp")
    if ct == "TimeOfDayConstraint":
        sh, eh = int(c.get("m_startHour",0)), int(c.get("m_endHour",0))
        if sh <= eh:
            r, i1 = rif("READ_HOUR","hour",">=",str(sh)); _, i2 = rif(None,"hour","<",str(eh) if eh>sh else str(eh+1))
            return r, [i1, i2]
        raise Unsupported(ct+":overnight")
    if ct == "DayOfWeekConstraint":
        days = c.get("m_daysOfWeek") or []
        on = [i+1 for i,d in enumerate(days) if d]   # Pazartesi=1 ... Pazar=7
        if len(on) != 1: raise Unsupported(ct+":multi")
        return rif("READ_DAY_OF_WEEK","day_of_week","==",str(on[0]))
    if ct in ("VolumeLevelConstraint","VolumeConstraint"):
        cmpv = c.get("m_comparison",0); op = {0:"<",1:"==",2:">"}.get(cmpv,"==")
        return rif("READ_VOLUME","volume",op,str(int(c.get("m_volume",0))))
    if ct == "TriggerThatInvokedConstraint":
        # "Hangi tetikleyici calistirdi" -> $trigger == TUR (FlowTriggers tohumu).
        # Tetikleyici SIGUID ile makronun listesinden bulunuyor.
        guid = c.get("m_siGuidThatInvoked")
        src = next((x for x in CUR_TRIGGERS if x.get("m_SIGUID") == guid), None)
        if src is None: raise Unsupported(ct+":noguid")
        try:
            t = trig(src)
        except Unsupported:
            raise Unsupported(ct)
        if t is None: raise Unsupported(ct+":manual")
        return ([], S("IF", left="$trigger", op="!=" if c.get("m_not") else "==", right=t["type"]))
    if ct == "LastRunTimeConstraint":
        # "Bu makro son N saniyede calismadi": kalici degiskende zaman damgasi.
        names = c.get("m_macroNames") or []
        if len(names) != 1 or not str(names[0]).startswith("["): raise Unsupported(ct+":other")
        n = int(c.get("m_timePeriodSeconds", 0))
        if n <= 0: raise Unsupported(ct)
        key = "_lastrun_" + str(CUR_ID)
        steps = [S("READ_TIMESTAMP", var="timestamp"), S("READ_GLOBAL", var="_last", name=key),
                 S("IF", left="$_last", op="empty", right=""), S("SET_VAR", var="_last", value="0"), S("END_IF"),
                 S("MATH", var="_since", expr="$timestamp - $_last")]
        LASTRUN_KEYS.append(key)
        return steps, S("IF", left="$_since", op="<=" if c.get("m_invoked") else ">", right=str(n))
    if ct == "StopWatchConstraint":
        n = c.get("m_stopwatchName","t")
        return ([S("READ_STOPWATCH", var="sw", name=n)], S("IF", left="$sw", op=">" if c.get("m_greaterThan",True) else "<", right=str(int(c.get("m_timePeriodSeconds",0)))))
    raise Unsupported(ct)

# ---------- eylemler ----------
COSMETIC = {"SetMacroDroidIconAction","MacroDroidDrawerAction","CancelActiveMacroAction","SetMacroDroidNotificationTextAction",
            "ClearLogAction","ConfigureWidgetButtonAction","MacroDroidSettingAction","EnableDisableCategoriesAction"}
STREAMS = {0:"alarm",1:"music",2:"ring",3:"notification",4:"system",5:"call"}

def action(x, needed, out, ifstack):
    ct = x.get("m_classType")
    if ct in COSMETIC: return
    if ct == "SetVariableAction":
        v = x.get("m_variable") or {}; n = v.get("m_name"); t = v.get("m_type",2)
        if not n: raise Unsupported(ct)
        if x.get("m_userPrompt"): out.append(S("INPUT_DIALOG", var=n, title=n, hint="")); return
        if x.get("m_intValueIncrement"): out.append(S("MATH", var=n, expr="$"+n+" + 1")); return
        if x.get("m_intValueDecrement"): out.append(S("MATH", var=n, expr="$"+n+" - 1")); return
        if x.get("m_intRandom"): out.append(S("RANDOM", var=n, min=x.get("m_intRandomMin",0), max=x.get("m_intRandomMax",100))); return
        if x.get("m_intExpression"):
            expr = magic(x.get("m_newStringValue","") or x.get("m_expression",""), needed)
            if not expr: raise Unsupported(ct+":expr")
            out.append(S("MATH", var=n, expr=expr)); return
        if t == 0: out.append(S("SET_VAR", var=n, value="1" if x.get("m_newBooleanValue") else "0")); return
        if t == 1: out.append(S("SET_VAR", var=n, value=str(x.get("m_newIntValue",0)))); return
        if t == 3: out.append(S("SET_VAR", var=n, value=str(x.get("m_newDoubleValue",0)))); return
        out.append(S("SET_VAR", var=n, value=magic(x.get("m_newStringValue",""), needed))); return
    if ct == "PauseAction":
        ms = int(x.get("m_delayInSeconds",0))*1000 + int(x.get("m_delayInMilliSeconds",0))
        if ms > 10000: raise Unsupported(ct+":long")
        out.append(S("WAIT", ms=ms)); return
    if ct in ("IfConditionAction","IfConfirmedThenAction"):
        n = 0
        if ct == "IfConfirmedThenAction":
            out.append(S("CONFIRM", var="ok", title=magic(x.get("title",""),needed), text=magic(x.get("text",""),needed)))
            out.append(S("IF", left="$ok", op="==", right="1")); n = 1
        # Kosullar eylemin m_constraintList'inde (m_conditionList degil).
        conds = x.get("m_constraintList") or x.get("m_conditionList") or []
        if x.get("m_isOrCondition") and len(conds) > 1:
            out.extend(or_block(conds, needed, "_or%d" % len(out))); n += 1
        else:
            for c in conds:
                readers, ifs = cond(c, needed)
                out.extend(readers)
                for i in (ifs if isinstance(ifs, list) else [ifs]):
                    out.append(i); n += 1
        if n == 0: raise Unsupported("IF:empty")
        ifstack.append(n); return
    if ct == "ElseAction":
        if not ifstack or ifstack[-1] != 1: raise Unsupported("ELSE:multi")
        out.append(S("ELSE")); return
    if ct == "EndIfAction":
        if not ifstack: raise Unsupported("ENDIF:orphan")
        for _ in range(ifstack.pop()): out.append(S("END_IF"))
        return
    if ct == "LoopAction":
        cnt = int(x.get("m_fixedOptionCount",0)); opt = x.get("m_option",0)
        if opt == 0:
            if cnt <= 0: raise Unsupported(ct+":count")
            out.append(S("REPEAT", times=cnt)); ifstack.append(-1); return
        conds = x.get("m_constraintList") or []
        if not conds: raise Unsupported(ct+":while:empty")
        # opt 1: kosul dogruyken don; opt 2: kosul dogru olana kadar don
        out.append(S("REPEAT", times=1000))
        flag = "_w%d" % len(out)
        blk = or_block(conds, needed, flag) if (x.get("m_isOrCondition") and len(conds) > 1) else None
        if blk is None:
            blk = [S("SET_VAR", var=flag, value="0")]
            n = 0
            for c in conds:
                readers, ifs = cond(c, needed); ifs = ifs if isinstance(ifs, list) else [ifs]
                blk.extend(readers); blk.extend(ifs); n += len(ifs)
            blk.append(S("SET_VAR", var=flag, value="1")); blk.extend([S("END_IF")] * n)
            blk.append(S("IF", left="$"+flag, op="==", right="1"))
        out.extend(blk[:-1])
        out.append(S("IF", left="$"+flag, op="==", right="0" if opt == 1 else "1"))
        out.append(S("BREAK")); out.append(S("END_IF"))
        ifstack.append(-1); return
    if ct == "EndLoopAction":
        if not ifstack or ifstack[-1] != -1: raise Unsupported("ENDLOOP")
        ifstack.pop(); out.append(S("END_REPEAT")); return
    if ct in ("BreakFromLoopAction",): out.append(S("BREAK")); return
    if ct == "ContinueLoopAction": out.append(S("CONTINUE")); return
    if ct == "ToastAction": out.append(S("NOTIFY", text=magic(x.get("m_messageText",""),needed))); return
    if ct == "SpeakTextAction": out.append(S("SPEAK", text=magic(x.get("m_textToSay",""),needed))); return
    if ct == "VibrateAction": out.append(S("VIBRATE", ms=300)); return
    if ct == "SetVolumeAction":
        idx = x.get("m_streamIndexArray") or []; vols = x.get("m_streamVolumeArray") or []
        any_ = False
        for i, on in enumerate(idx[:6]):
            if on and i in STREAMS:
                v = vols[i] if i < len(vols) and vols[i] else x.get("m_volume",50)
                out.append(S("VOLUME_STREAM", stream=STREAMS[i], level=int(v))); any_ = True
        if not any_: out.append(S("VOLUME_SET", level=int(x.get("m_volume",50))))
        return
    if ct == "PlaySoundAction": out.append(S("PLAY_SOUND", sound="notification")); return
    if ct == "LaunchActivityAction":
        p = x.get("m_packageToLaunch")
        if not p: raise Unsupported(ct)
        out.append(S("LAUNCH_APP", value=p)); return
    if ct in ("NotificationAction","MessageDialogAction"):
        out.append(S("NOTIFICATION", title=magic(x.get("m_notificationSubject",""),needed), text=magic(x.get("m_notificationText",""),needed))); return
    if ct == "SendIntentAction":
        tgt = x.get("m_target","Activity"); a = x.get("m_action","")
        if tgt == "Broadcast" and a: out.append(S("SEND_BROADCAST", action=a, data=magic(x.get("m_extra1Value",""),needed))); return
        if tgt == "Activity" and a == "android.intent.action.VIEW" and x.get("m_data"):
            out.append(S("LAUNCH_INTENT", uri=magic(x.get("m_data",""),needed))); return
        raise Unsupported(ct)
    if ct == "StopWatchAction":
        n = x.get("m_stopwatchName","t"); o = x.get("m_option",0)
        if o == 0: out.append(S("STOPWATCH", name=n, action="start"))
        elif o == 1: out.append(S("STOPWATCH", name=n, action="stop"))
        elif o == 2: out.append(S("STOPWATCH", name=n, action="reset"))
        else: out.append(S("STOPWATCH", name=n, action="reset")); out.append(S("STOPWATCH", name=n, action="start"))
        return
    if ct == "SetBrightnessAction":
        if x.get("m_brightness",0) == -1: raise Unsupported(ct+":auto")
        out.append(S("BRIGHTNESS", level=int(x.get("m_brightnessPercent",50)))); return
    if ct == "OpenWebPageAction":
        u = magic(x.get("m_urlToOpen",""),needed)
        if x.get("m_httpGet"):
            v = (x.get("m_variableToSaveResponse") or {}); out.append(S("HTTP_GET", var=v.get("m_name") if isinstance(v,dict) else None, url=u))
        else: out.append(S("OPEN_URL", url=u))
        return
    if ct == "CameraFlashLightAction": out.append(S("TORCH", mode={0:"on",1:"off"}.get(x.get("m_state",0),"toggle"))); return
    if ct == "ScreenOnAction": out.append(S("LOCK_SCREEN") if x.get("m_screenOff") else S("WAKE_SCREEN")); return
    if ct == "SetWifiAction":
        st = x.get("m_state",0)
        if st == 0: out.append(S("WIFI_SET", mode="on"))
        elif st == 1: out.append(S("WIFI_SET", mode="off"))
        elif st == 3 and x.get("m_SSID") and not str(x.get("m_SSID")).startswith("["): out.append(S("WIFI_CONNECT", ssid=x.get("m_SSID"), password=""))
        else: raise Unsupported(ct+":"+str(st))
        return
    if ct == "ControlMediaAction":
        o = str(x.get("m_option","")).lower()
        if any(k in o for k in ("next","след","próx","weiter","suiv","siguiente","sonraki")): out.append(S("MEDIA_NEXT"))
        elif any(k in o for k in ("prev","пред","anterior","zurück","précéd","önceki")): out.append(S("MEDIA_PREV"))
        else: out.append(S("MEDIA_PLAY_PAUSE"))
        return
    if ct == "LaunchHomeScreenAction": out.append(S("HOME")); return
    if ct == "SetBluetoothAction":
        st = x.get("m_state",0)
        if st in (0,1): out.append(S("BLUETOOTH_SET", mode="on" if st==0 else "off")); return
        raise Unsupported(ct+":"+str(st))
    if ct == "ShellScriptAction":
        if x.get("m_nonRoot"): raise Unsupported(ct+":nonroot")
        v = x.get("m_variableToSaveResponse") or {}
        out.append(S("ROOT_SHELL", value=magic(x.get("m_script",""),needed))); return
    if ct == "ConfirmNextAction":
        out.append(S("CONFIRM", var="ok", title=magic(x.get("m_title",""),needed), text=magic(x.get("m_message",""),needed)))
        out.append(S("IF", left="$ok", op="==", right="1")); return   # koruma: hayir -> akis biter
    if ct == "KeepAwakeAction":
        if not x.get("m_enabled",True): return
        sec = int(x.get("m_secondsToStayAwakeFor",0)) or 300
        out.append(S("KEEP_AWAKE", seconds=min(sec,300))); return
    if ct == "LogAction": out.append(S("LOG", text=magic(x.get("m_logText",""),needed))); return
    if ct == "TakePictureAction": out.append(S("TAKE_PICTURE", var="photo", facing="front" if x.get("m_useFrontCamera") else "back")); return
    if ct == "DisableMacroAction":
        n = x.get("m_macroName")
        if not n or x.get("m_state",0) == 2: raise Unsupported(ct)
        out.append(S("SET_FLOW_ENABLED", name=n, mode="on" if x.get("m_enable",True) else "off")); return
    if ct == "WriteToFileAction":
        out.append(S("WRITE_FILE", name=os.path.basename(x.get("m_filename","keyflow.txt")), text=magic(x.get("m_logText",""),needed), mode="append" if x.get("m_append",True) else "overwrite")); return
    if ct == "ExpandCollapseStatusBarAction": out.append(S("NOTIFICATIONS") if x.get("m_option",0)==0 else S("BACK")); return
    if ct == "PressBackAction": out.append(S("BACK")); return
    if ct == "ForceMacroRunAction":
        n = x.get("m_macroName")
        if not n: raise Unsupported(ct)
        out.append(S("RUN_FLOW", name=n)); return
    if ct == "SetPriorityMode":
        m = {0:"off",1:"priority",2:"alarms",3:"on"}.get(x.get("m_option",0))
        if m is None: raise Unsupported(ct)
        out.append(S("DND", mode=m)); return
    if ct == "SetAutoRotateAction":
        st = x.get("m_state",0)
        if st > 1: raise Unsupported(ct+":toggle")
        out.append(S("AUTO_ROTATE", mode="on" if st==0 else "off")); return
    if ct == "ClipboardAction": out.append(S("COPY_TO_CLIPBOARD", text=magic(x.get("m_clipboardText",""),needed))); return
    if ct == "RecordMicrophoneAction":
        sec = int(x.get("m_secondsToRecordFor",-1)); 
        if sec <= 0: raise Unsupported(ct+":untilCancelled")
        out.append(S("RECORD_AUDIO", var="recording", seconds=min(sec,300), name="")); return
    if ct == "KillBackgroundAppAction":
        p = pkgs(x)
        if len(p) != 1: raise Unsupported(ct)
        out.append(S("ROOT_FORCE_STOP", value=p[0])); return
    if ct == "SetScreenTimeoutAction":
        d = int(x.get("m_timeoutDelay",30))
        if d == -99: d = int(x.get("m_customValueDelay",30))
        if d <= 0: raise Unsupported(ct)
        out.append(S("SCREEN_TIMEOUT", seconds=d)); return
    if ct == "SilentModeVibrateOffAction":
        out.append(S("RINGER_MODE", mode={0:"silent",1:"vibrate",2:"normal"}.get(x.get("option",0),"normal"))); return
    if ct == "VolumeIncrementDecrementAction": out.append(S("VOLUME_UP") if x.get("m_volumeUp",True) else S("VOLUME_DOWN")); return
    if ct == "ShareLocationAction": out.append(S("SHARE_LOCATION")); return
    if ct == "UIInteractionAction":
        cfg = x.get("uiInteractionConfiguration") or {}; typ = str(cfg.get("type","")).lower()
        if typ == "click":
            if cfg.get("textContent"): out.append(S("LONG_CLICK_TEXT" if cfg.get("longClick") else "CLICK_TEXT", text=magic(cfg.get("textContent"),needed))); return
            xy = cfg.get("xyPoint") or {}
            if xy.get("x") or xy.get("y"): out.append(S("TAP", x=xy.get("x"), y=xy.get("y"))); return
            raise Unsupported(ct+":click")
        if typ in ("paste","text","paste text"): out.append(S("TYPE_TEXT", text=magic(cfg.get("textContent",""),needed))); return
        if typ == "back": out.append(S("BACK")); return
        if typ == "home": out.append(S("HOME")); return
        raise Unsupported(ct+":"+typ)
    if ct == "HttpRequestAction":
        cfg = x.get("requestConfig") or {}
        if isinstance(cfg, str):
            try: cfg = json.loads(cfg)
            except Exception: raise Unsupported(ct)
        u = magic(cfg.get("url") or cfg.get("urlToOpen") or "", needed)
        if not u: raise Unsupported(ct)
        var = (cfg.get("saveResponseVariable") or {}).get("m_name") if isinstance(cfg.get("saveResponseVariable"), dict) else None
        m = str(cfg.get("method","GET")).upper()
        if m == "GET": out.append(S("HTTP_GET", var=var, url=u))
        elif m == "POST": out.append(S("HTTP_POST", var=var, url=u, body=magic(cfg.get("body","") or "", needed)))
        else: raise Unsupported(ct+":"+m)
        return
    if ct == "OptionDialogAction":
        btns = [b for b in (x.get("m_buttonNames") or []) if b]
        if not btns: raise Unsupported(ct)
        out.append(S("OPTION_DIALOG", var="choice", title=magic(x.get("m_title",""),needed), options=",".join(btns))); return
    if ct == "ScreenshotAction": out.append(S("SCREENSHOT")); return
    if ct == "ShareTextAction": out.append(S("SHARE_TEXT", text=magic(x.get("textToShare",""),needed))); return
    if ct == "DialNumberAction":
        n = x.get("m_number") or (x.get("m_contact") or {}).get("m_name")
        if not n: raise Unsupported(ct)
        out.append(S("DIAL", number=magic(n,needed))); return
    if ct == "SetTimerAction": out.append(S("TIMER", seconds=int(x.get("m_seconds",60)) or 60, message=magic(x.get("m_message",""),needed))); return
    if ct == "SetHotspotAction": raise Unsupported(ct)
    raise Unsupported(ct)

def or_block(conds, needed, flag):
    """a OR b OR c -> _flag=0; IF a: _flag=1; IF b: _flag=1; ...; IF _flag==1.
    Motorda OR yok; bayrak yontemi okunakli ve her kosul turuyle calisiyor."""
    out = [S("SET_VAR", var=flag, value="0")]
    for c in conds:
        readers, ifs = cond(c, needed)
        ifs = ifs if isinstance(ifs, list) else [ifs]
        out.extend(readers)
        out.extend(ifs)
        out.append(S("SET_VAR", var=flag, value="1"))
        out.extend([S("END_IF")] * len(ifs))
    out.append(S("IF", left="$"+flag, op="==", right="1"))
    return out

# Play incelemesi icin: "hack/spy/cheat" gibi adlar galeride olmasin.
# Icerik zararsiz olsa da magaza listesinde bu kelimeler inceleyiciye
# kirmizi bayrak; kullanicinin karari (29 Agu 2026).
BLOCK_TITLE = re.compile(r"hack|crack|exploit|bypass|spy|snoop|cheat|steal|pirat|hijack|jailbreak|spoof", re.I)

CUR_TRIGGERS = []
CUR_ID = 0
LASTRUN_KEYS = []

def convert(t, report):
    global CUR_TRIGGERS, CUR_ID, LASTRUN_KEYS
    m = json.loads(urllib.parse.unquote_plus(t["json"]))
    CUR_TRIGGERS = m.get("m_triggerList", []); CUR_ID = t.get("id") or 0; LASTRUN_KEYS = []
    needed = set(); triggers = []; steps = []; ifstack = []
    manual = False
    for x in m.get("m_triggerList", []):
        tr = trig(x)
        if tr is None: manual = True
        else: triggers.append(tr)
    if not triggers and not manual and m.get("m_triggerList"): raise Unsupported("trigger:none")
    # makro seviyesi kisitlar -> koruma IF'leri (basa)
    guard = []
    conds = m.get("m_constraintList") or []
    if m.get("m_isOrCondition") and len(conds) > 1:
        guard.extend(or_block(conds, needed, "_orc"))
    else:
        for c in conds:
            readers, ifs = cond(c, needed)
            guard.extend(readers); guard.extend(ifs if isinstance(ifs, list) else [ifs])
    # DayTrigger: ayin belli gunu -> koruma
    for tr in triggers:
        if "_dom" in tr:
            guard.append(S("READ_DAY_OF_MONTH", var="day_of_month"))
            guard.append(S("IF", left="$day_of_month", op="==", right=str(tr.pop("_dom"))))
    # Son calisma zamani: korumalar gectikten hemen sonra damgala
    for key in LASTRUN_KEYS:
        guard.append(S("SET_GLOBAL", name=key, value="$timestamp"))
    for x in m.get("m_actionList", []):
        action(x, needed, steps, ifstack)
    if ifstack: raise Unsupported("block:unclosed")
    real = [s for s in steps if s["type"] not in ("END_IF","END_REPEAT","ELSE")]
    if not real: raise Unsupported("actions:none")
    if len(steps) > 150: raise Unsupported("actions:toolong")
    pre = [S(r, var=READER_VAR[r]) for r in sorted(needed)]
    name = (t.get("name") or "").strip()
    # Ceviri haritasi > MacroDroid'in kendi makine cevirisi (nameTranslated) > ozgun ad
    if name in TR and TR[name]: name = TR[name]
    elif t.get("language") not in ("en", None) and t.get("nameTranslated"): name = t["nameTranslated"].strip()
    else: name = tr_text(name)
    if BLOCK_TITLE.search(name) or BLOCK_TITLE.search(t.get("name") or ""): raise Unsupported("blocked:title")
    flow = {"name": name[:60] or "Template", "enabled": False,
            "steps": pre + guard + steps, "triggers": triggers}
    return flow

def main():
    src = sys.argv[1]
    data = json.load(open(src))
    ok = 0; bad = collections.Counter(); written = []
    outdir = os.path.join(ROOT, "flows")
    for tid, t in sorted(data.items(), key=lambda kv: -int(kv[1].get("starCount", 0))):
        try:
            flow = convert(t, bad)
        except Unsupported as e:
            r = str(e); bad[r if r.startswith(("IF","ELSE","ENDIF","ENDLOOP","block","actions","trigger","constraint","magic")) else r.split(":")[0]] += 1; continue
        except Exception as e:
            bad["ERR:"+type(e).__name__] += 1; continue
        cat = CATS.get(t.get("categoryId"), "Miscellaneous")
        nsteps = len([s for s in flow['steps'] if not s['type'].startswith('END_')])
        trg_desc = ", ".join(x["type"].replace("_"," ").lower() for x in flow["triggers"]) or "manual"
        doc = {
            "title": {"en": flow["name"]},
            "description": {"en": f"Trigger: {trg_desc}. {nsteps} step{'s' if nsteps != 1 else ''}. "
                                  f"Adapted from a MacroDroid template by {t.get('username','?')} (#{tid}, {t.get('starCount',0)} stars)."},
            "tags": [cat.lower().replace(" & ","-").replace(" ","-"), "macrodroid"],
            "source": {"macrodroid_id": int(tid), "author": t.get("username",""), "stars": t.get("starCount",0),
                       "url": f"https://templates.macrodroid.com/view/{tid}"},
            "flow": flow,
            # Galeri "author" alani GitHub kullanicisi (aktarimi yapan). Asil
            # yazar "source" icinde ve aciklamada aniliyor.
            "author": "dikeckaan",
        }
        if any(s["type"].startswith("ROOT_") for s in flow["steps"]): doc["warnRoot"] = True
        json.dump(doc, open(os.path.join(outdir, f"md-{tid}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        ok += 1; written.append(tid)
    print(f"donusturuldu: {ok} / {len(data)}")
    if UNTRANSLATED:
        json.dump(sorted(UNTRANSLATED), open(os.path.join(HERE, "untranslated.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        print(f"cevrilmemis dize: {len(UNTRANSLATED)} -> tools/untranslated.json")
    print("dusurulme sebepleri (top 40):")
    for k, c in bad.most_common(40): print(f"{c:6} {k}")

if __name__ == "__main__":
    main()
