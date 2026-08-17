from __future__ import annotations
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_AVAILABLE = True
except Exception:
    DND_FILES = None
    TkinterDnD = None
    DND_AVAILABLE = False
import sqlite3, json, hashlib, tempfile, shutil, datetime as dt, urllib.parse, csv, html, threading, os, re

VERSION = "0.5.1"
CHROMIUM_EPOCH = dt.datetime(1601,1,1,tzinfo=dt.timezone.utc)

ARTIFACT_NAMES = {
    "History": "History",
    "Bookmarks": "Bookmarks",
    "Cookies": "Cookies",
    "Web Data": "Web Data",
    "Login Data": "Login Data",
    "Preferences": "Preferences",
    "Secure Preferences": "Secure Preferences",
    "Favicons": "Favicons",
    "Top Sites": "Top Sites",
    "Network Action Predictor": "Network Action Predictor",
}

def sha256_file(path, chunk=1024*1024):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for b in iter(lambda:f.read(chunk),b""):
            h.update(b)
    return h.hexdigest()

def chromium_ts(v):
    if not v:
        return ""
    try:
        return (CHROMIUM_EPOCH+dt.timedelta(microseconds=int(v))).isoformat().replace("+00:00","Z")
    except Exception:
        return ""

def unix_ts(v):
    if v in (None, "", 0, "0"):
        return ""
    try:
        return dt.datetime.fromtimestamp(float(v), tz=dt.timezone.utc).isoformat().replace("+00:00","Z")
    except Exception:
        return ""

def domain(url):
    try:
        return urllib.parse.urlparse(url).hostname or ""
    except Exception:
        return ""

def search_term(url):
    try:
        q=urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        for k in ("q","query","p","text","search_query"):
            if q.get(k):
                return q[k][0].strip()
    except Exception:
        pass
    return ""

def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00","Z")

def parse_search_query(text):
    """Split an examiner query into terms. Quoted phrases are preserved; commas/semicolons also separate terms."""
    import re
    if not text:
        return []
    parts=re.findall(r'"([^"]+)"|([^,;\s]+)', text)
    out=[]
    for quoted,bare in parts:
        term=(quoted or bare).strip().lower()
        if term and term not in out:
            out.append(term)
    return out

def record_matches_terms(record, terms, match_all=False):
    if not terms:
        return True
    hay=json.dumps(record,ensure_ascii=False,default=str).lower()
    checks=[t in hay for t in terms]
    return all(checks) if match_all else any(checks)

def looks_profile(p:Path):
    if not p.is_dir():
        return False
    try:
        names={x.name for x in p.iterdir()}
    except Exception:
        return False
    return bool(names & {"History","Bookmarks","Cookies","Web Data","Preferences","Login Data"})

def discover_profiles(root:Path):
    root=root.resolve()
    if looks_profile(root):
        return [root]
    out=[]
    try:
        children=list(root.iterdir())
    except Exception:
        return out

    for c in children:
        if c.is_dir() and (c.name=="Default" or c.name.startswith("Profile ")) and looks_profile(c):
            out.append(c)

    if not out:
        for c in children:
            if not c.is_dir():
                continue
            if looks_profile(c):
                out.append(c)
            else:
                try:
                    for s in c.iterdir():
                        if s.is_dir() and looks_profile(s):
                            out.append(s)
                except Exception:
                    pass
    return sorted(dict.fromkeys(out), key=lambda x:str(x).lower())

def known_browser_roots():
    """Return existing Chromium browser roots for the currently logged-in Windows user."""
    roots=[]
    local = Path(os.environ.get("LOCALAPPDATA","")) if os.environ.get("LOCALAPPDATA") else None
    roaming = Path(os.environ.get("APPDATA","")) if os.environ.get("APPDATA") else None

    candidates=[]
    if local:
        candidates += [
            ("Google Chrome", local/"Google"/"Chrome"/"User Data"),
            ("Microsoft Edge", local/"Microsoft"/"Edge"/"User Data"),
            ("Brave", local/"BraveSoftware"/"Brave-Browser"/"User Data"),
            ("Chromium", local/"Chromium"/"User Data"),
            ("Vivaldi", local/"Vivaldi"/"User Data"),
        ]
    if roaming:
        candidates += [
            ("Opera", roaming/"Opera Software"/"Opera Stable"),
            ("Opera GX", roaming/"Opera Software"/"Opera GX Stable"),
        ]
    for browser,p in candidates:
        try:
            if p.exists() and p.is_dir():
                roots.append((browser,p))
        except Exception:
            pass
    return roots

def find_artifacts(profile:Path):
    """Return relevant Chromium artefact files/folders for a profile."""
    items=[]
    candidates = [
        ("History", profile/"History"),
        ("Bookmarks", profile/"Bookmarks"),
        ("Cookies", profile/"Network"/"Cookies"),
        ("Cookies", profile/"Cookies"),
        ("Web Data", profile/"Web Data"),
        ("Login Data", profile/"Login Data"),
        ("Preferences", profile/"Preferences"),
        ("Secure Preferences", profile/"Secure Preferences"),
        ("Favicons", profile/"Favicons"),
        ("Top Sites", profile/"Top Sites"),
        ("Sessions", profile/"Sessions"),
        ("Extensions", profile/"Extensions"),
        ("Local Storage", profile/"Local Storage"),
        ("IndexedDB", profile/"IndexedDB"),
        ("Cache", profile/"Cache"),
        ("Code Cache", profile/"Code Cache"),
    ]
    seen=set()
    for label,p in candidates:
        try:
            if p.exists():
                key=str(p.resolve())
                if key not in seen:
                    seen.add(key)
                    items.append((label,p))
        except Exception:
            pass
    return items

def copy_evidence(src:Path,tmp:Path,label:str,manifest:list):
    if not src.exists() or not src.is_file():
        return None
    dst=tmp/f"{len(manifest):03d}_{src.name}"
    digest=sha256_file(src)
    shutil.copy2(src,dst)
    manifest.append({
        "artefact":label,"source_path":str(src),"working_copy":str(dst),
        "source_sha256":digest,"size":src.stat().st_size,
        "acquired_utc":dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00","Z")
    })
    return dst

def ro_conn(path:Path):
    conn=sqlite3.connect(f"file:{path.as_posix()}?immutable=1",uri=True)
    conn.row_factory=sqlite3.Row
    return conn

def has_table(conn,name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None

def cols(conn,name):
    try:
        return {r["name"] for r in conn.execute(f"PRAGMA table_info({name})")}
    except Exception:
        return set()

def parse_history(path):
    out={"history":[],"downloads":[],"searches":[]}
    c=ro_conn(path)
    try:
        if has_table(c,"urls") and has_table(c,"visits"):
            q="""SELECT v.id visit_id,u.url,u.title,u.visit_count,u.typed_count,
                 v.visit_time,v.from_visit,v.transition
                 FROM visits v JOIN urls u ON u.id=v.url ORDER BY v.visit_time"""
            seen_search=set()
            for r in c.execute(q):
                url=r["url"] or ""
                item={"timestamp":chromium_ts(r["visit_time"]),"url":url,"domain":domain(url),
                      "title":r["title"] or "","visit_count":r["visit_count"],"typed_count":r["typed_count"],
                      "from_visit":r["from_visit"],"transition":r["transition"],"source":"History"}
                out["history"].append(item)
                term=search_term(url)
                if term:
                    key=(item["timestamp"],term,url,"url_parameter")
                    if key not in seen_search:
                        seen_search.add(key)
                        out["searches"].append({"timestamp":item["timestamp"],"term":term,"normalized_term":"",
                                                "url":url,"domain":domain(url),
                                                "extraction_method":"URL query parameter",
                                                "source":"Inferred from History URL"})

            # Chromium stores typed search terms explicitly in keyword_search_terms on many versions.
            if has_table(c,"keyword_search_terms"):
                kcols=cols(c,"keyword_search_terms")
                ucols=cols(c,"urls")
                if "url_id" in kcols and "term" in kcols and "id" in ucols:
                    norm_expr="kst.normalized_term" if "normalized_term" in kcols else "''"
                    ts_expr="u.last_visit_time" if "last_visit_time" in ucols else "0"
                    sq=f"""SELECT kst.term AS term, {norm_expr} AS normalized_term,
                           u.url AS url, {ts_expr} AS event_time
                           FROM keyword_search_terms kst
                           JOIN urls u ON u.id=kst.url_id
                           ORDER BY event_time"""
                    for r in c.execute(sq):
                        term=str(r["term"] or "").strip()
                        if not term:
                            continue
                        url=str(r["url"] or "")
                        ts=chromium_ts(r["event_time"])
                        key=(ts,term,url,"keyword_search_terms")
                        if key in seen_search:
                            continue
                        seen_search.add(key)
                        out["searches"].append({"timestamp":ts,"term":term,
                                                "normalized_term":str(r["normalized_term"] or ""),
                                                "url":url,"domain":domain(url),
                                                "extraction_method":"Chromium keyword_search_terms",
                                                "source":"History/keyword_search_terms"})

        if has_table(c,"downloads"):
            available=cols(c,"downloads")
            wanted=["id","current_path","target_path","start_time","end_time","received_bytes","total_bytes",
                    "state","danger_type","interrupt_reason","opened","referrer","tab_url","mime_type"]
            present=[x for x in wanted if x in available]
            if present:
                order=" ORDER BY start_time" if "start_time" in present else ""
                for r in c.execute("SELECT "+",".join(present)+" FROM downloads"+order):
                    d=dict(r)
                    out["downloads"].append({
                        "timestamp":chromium_ts(d.get("start_time")),"end_timestamp":chromium_ts(d.get("end_time")),
                        "current_path":str(d.get("current_path") or ""),"target_path":str(d.get("target_path") or ""),
                        "received_bytes":d.get("received_bytes",""),"total_bytes":d.get("total_bytes",""),
                        "state":d.get("state",""),"danger_type":d.get("danger_type",""),
                        "interrupt_reason":d.get("interrupt_reason",""),"opened":d.get("opened",""),
                        "referrer":str(d.get("referrer") or ""),"tab_url":str(d.get("tab_url") or ""),
                        "mime_type":str(d.get("mime_type") or ""),"source":"History/downloads"})

            # Chromium may store the original/final download URLs in downloads_url_chains
            # rather than directly in downloads. Attach the chain to each download by id.
            if has_table(c,"downloads_url_chains") and out["downloads"]:
                chain_cols=cols(c,"downloads_url_chains")
                if "id" in chain_cols and "url" in chain_cols:
                    order_col="chain_index" if "chain_index" in chain_cols else "id"
                    chains={}
                    for rr in c.execute(f"SELECT id,url,{order_col} AS ord FROM downloads_url_chains ORDER BY id,ord"):
                        chains.setdefault(rr["id"],[]).append(str(rr["url"] or ""))
                    # Match database row order to the selected download ids when available.
                    ids=[]
                    if "id" in present:
                        ids=[r["id"] for r in c.execute("SELECT id FROM downloads" + order)]
                    for idx,item in enumerate(out["downloads"]):
                        did=ids[idx] if idx < len(ids) else None
                        urls=chains.get(did,[])
                        item["url_chain"]=" -> ".join(urls)
                        item["download_url"]=urls[-1] if urls else (item.get("tab_url") or item.get("referrer") or "")
                        item["download_domain"]=domain(item["download_url"])
    finally:
        c.close()
    out["searches"]=sorted(out["searches"], key=lambda x:(x.get("timestamp","") or "", x.get("term","").lower()))
    return out

def parse_bookmarks(path):
    out=[]
    try:
        data=json.loads(path.read_text(encoding="utf-8",errors="replace"))
    except Exception:
        return out
    def walk(n,folder=""):
        if isinstance(n,dict):
            if n.get("type")=="url":
                out.append({"timestamp":chromium_ts(n.get("date_added")),"name":str(n.get("name") or ""),
                            "url":str(n.get("url") or ""),"folder":folder,"source":"Bookmarks"})
            elif n.get("type")=="folder":
                nf=f"{folder}/{n.get('name','')}".strip("/")
                for x in n.get("children",[]): walk(x,nf)
            else:
                for v in n.values():
                    if isinstance(v,(dict,list)): walk(v,folder)
        elif isinstance(n,list):
            for x in n: walk(x,folder)
    walk(data.get("roots",{}))
    return out

def parse_cookies(path):
    out=[]; c=ro_conn(path)
    try:
        if not has_table(c,"cookies"): return out
        available=cols(c,"cookies")
        wanted=["host_key","name","path","creation_utc","expires_utc","last_access_utc",
                "is_secure","is_httponly","samesite","source_scheme","source_port"]
        present=[x for x in wanted if x in available]
        if not present: return out
        order=" ORDER BY creation_utc" if "creation_utc" in present else ""
        for r in c.execute("SELECT "+",".join(present)+" FROM cookies"+order):
            d=dict(r)
            out.append({"timestamp":chromium_ts(d.get("creation_utc")),"host":str(d.get("host_key") or ""),
                        "name":str(d.get("name") or ""),"path":str(d.get("path") or ""),
                        "expires":chromium_ts(d.get("expires_utc")),"last_access":chromium_ts(d.get("last_access_utc")),
                        "secure":d.get("is_secure",""),"httponly":d.get("is_httponly",""),
                        "samesite":d.get("samesite",""),"source_scheme":d.get("source_scheme",""),
                        "source_port":d.get("source_port",""),"source":"Cookies metadata"})
    finally:
        c.close()
    return out


def parse_favicons(path):
    """Parse Chromium Favicons database metadata and retain image blobs for optional export."""
    out=[]
    c=ro_conn(path)
    try:
        if not (has_table(c,"icon_mapping") and has_table(c,"favicons")):
            return out
        bmp_exists=has_table(c,"favicon_bitmaps")
        if bmp_exists:
            q="""SELECT im.page_url, f.url AS favicon_url, f.icon_type,
                        fb.id AS bitmap_id, fb.last_updated, fb.last_requested,
                        fb.width, fb.height, fb.image_data
                 FROM icon_mapping im
                 JOIN favicons f ON f.id=im.icon_id
                 LEFT JOIN favicon_bitmaps fb ON fb.icon_id=f.id
                 ORDER BY im.page_url, fb.width DESC, fb.height DESC"""
        else:
            q="""SELECT im.page_url, f.url AS favicon_url, f.icon_type,
                        NULL AS bitmap_id, 0 AS last_updated, 0 AS last_requested,
                        0 AS width, 0 AS height, NULL AS image_data
                 FROM icon_mapping im
                 JOIN favicons f ON f.id=im.icon_id
                 ORDER BY im.page_url"""
        for r in c.execute(q):
            blob=r["image_data"]
            out.append({
                "timestamp":chromium_ts(r["last_updated"]),
                "last_requested":chromium_ts(r["last_requested"]),
                "page_url":str(r["page_url"] or ""),
                "domain":domain(str(r["page_url"] or "")),
                "favicon_url":str(r["favicon_url"] or ""),
                "icon_type":r["icon_type"],
                "width":r["width"] or 0,
                "height":r["height"] or 0,
                "bitmap_id":r["bitmap_id"] if r["bitmap_id"] is not None else "",
                "image_bytes":bytes(blob) if blob is not None else b"",
                "source":"Favicons"
            })
    finally:
        c.close()
    return out

def parse_top_sites(path):
    out=[]
    c=ro_conn(path)
    try:
        if not has_table(c,"top_sites"):
            return out
        available=cols(c,"top_sites")
        wanted=["url","url_rank","title","redirects"]
        present=[x for x in wanted if x in available]
        if not present:
            return out
        order=" ORDER BY url_rank" if "url_rank" in present else ""
        for r in c.execute("SELECT "+",".join(present)+" FROM top_sites"+order):
            d=dict(r)
            url=str(d.get("url") or "")
            out.append({
                "rank":d.get("url_rank",""),
                "url":url,
                "domain":domain(url),
                "title":str(d.get("title") or ""),
                "redirects":str(d.get("redirects") or ""),
                "source":"Top Sites"
            })
    finally:
        c.close()
    return out

def parse_web_data(path):
    """Parse non-secret Web Data artefacts. Passwords/payment card numbers are not decrypted."""
    out={"autofill":[]}
    c=ro_conn(path)
    try:
        if has_table(c,"autofill"):
            available=cols(c,"autofill")
            wanted=["name","value","value_lower","date_created","date_last_used","count"]
            present=[x for x in wanted if x in available]
            if present:
                order=" ORDER BY date_last_used" if "date_last_used" in present else ""
                for r in c.execute("SELECT "+",".join(present)+" FROM autofill"+order):
                    d=dict(r)
                    out["autofill"].append({
                        "timestamp":unix_ts(d.get("date_last_used") or d.get("date_created")),
                        "date_created":unix_ts(d.get("date_created")),
                        "date_last_used":unix_ts(d.get("date_last_used")),
                        "field_name":str(d.get("name") or ""),
                        "value":str(d.get("value") or ""),
                        "count":d.get("count",""),
                        "source":"Web Data/autofill"
                    })
    finally:
        c.close()
    return out

def parse_login_metadata(path):
    """Parse saved-login metadata only. Never decrypt or expose password_value."""
    out=[]
    c=ro_conn(path)
    try:
        if not has_table(c,"logins"):
            return out
        available=cols(c,"logins")
        wanted=["origin_url","action_url","username_value","signon_realm","date_created",
                "date_last_used","times_used","display_name","icon_url","federation_url",
                "blacklisted_by_user","scheme"]
        present=[x for x in wanted if x in available]
        if not present:
            return out
        order=" ORDER BY date_created" if "date_created" in present else ""
        for r in c.execute("SELECT "+",".join(present)+" FROM logins"+order):
            d=dict(r)
            # Modern Chromium dates are base::Time microseconds since 1601.
            out.append({
                "timestamp":chromium_ts(d.get("date_last_used") or d.get("date_created")),
                "date_created":chromium_ts(d.get("date_created")),
                "date_last_used":chromium_ts(d.get("date_last_used")),
                "origin_url":str(d.get("origin_url") or ""),
                "domain":domain(str(d.get("origin_url") or "")),
                "action_url":str(d.get("action_url") or ""),
                "username_value":str(d.get("username_value") or ""),
                "signon_realm":str(d.get("signon_realm") or ""),
                "times_used":d.get("times_used",""),
                "display_name":str(d.get("display_name") or ""),
                "icon_url":str(d.get("icon_url") or ""),
                "federation_url":str(d.get("federation_url") or ""),
                "blacklisted_by_user":d.get("blacklisted_by_user",""),
                "scheme":d.get("scheme",""),
                "source":"Login Data metadata (password excluded)"
            })
    finally:
        c.close()
    return out

def parse_preferences(path):
    out=[]
    try:
        d=json.loads(path.read_text(encoding="utf-8",errors="replace"))
    except Exception:
        return out
    profile=d.get("profile",{}) if isinstance(d,dict) else {}
    selected={
        "profile_name":profile.get("name","") if isinstance(profile,dict) else "",
        "exit_type":profile.get("exit_type","") if isinstance(profile,dict) else "",
        "exited_cleanly":profile.get("exited_cleanly","") if isinstance(profile,dict) else "",
        "default_content_setting_values":d.get("profile",{}).get("default_content_setting_values",{}) if isinstance(d.get("profile",{}),dict) else {},
        "download_default_directory":d.get("download",{}).get("default_directory","") if isinstance(d.get("download",{}),dict) else "",
        "homepage":d.get("homepage","") if isinstance(d,dict) else "",
        "homepage_is_newtabpage":d.get("homepage_is_newtabpage","") if isinstance(d,dict) else "",
        "source":"Preferences"
    }
    out.append(selected)
    return out

def inventory_session_files(profile):
    out=[]
    root=profile/"Sessions"
    if not root.is_dir():
        return out
    for p in sorted(root.iterdir()):
        if p.is_file():
            try:
                out.append({
                    "file_name":p.name,
                    "size":p.stat().st_size,
                    "modified_utc":dt.datetime.fromtimestamp(p.stat().st_mtime, tz=dt.timezone.utc).isoformat().replace("+00:00","Z"),
                    "sha256":sha256_file(p),
                    "source":str(p),
                    "note":"Session file inventoried and hashed; SNSS semantic parsing is not implemented in v0.5.0."
                })
            except Exception:
                pass
    return out


def parse_extensions(profile):
    out=[]; root=profile/"Extensions"
    if not root.is_dir(): return out
    for eid in root.iterdir():
        if not eid.is_dir(): continue
        versions=sorted([x for x in eid.iterdir() if x.is_dir()],reverse=True)
        if not versions: continue
        mf=versions[0]/"manifest.json"
        if not mf.exists(): continue
        try: d=json.loads(mf.read_text(encoding="utf-8",errors="replace"))
        except Exception: continue
        perms=d.get("permissions",[]); hosts=d.get("host_permissions",[])
        out.append({"extension_id":eid.name,"name":str(d.get("name","")),"version":str(d.get("version","")),
                    "description":str(d.get("description","")),
                    "permissions":", ".join(map(str,perms)) if isinstance(perms,list) else str(perms),
                    "host_permissions":", ".join(map(str,hosts)) if isinstance(hosts,list) else str(hosts),
                    "manifest_version":d.get("manifest_version",""),"source":str(mf)})
    return out

def base_result(profile):
    return {"tool":"ChronoTrace","version":VERSION,"profile":str(profile),
            "analysis_started_utc":utc_now(),"analysis_completed_utc":"",
            "manifest":[],"history":[],"downloads":[],"searches":[],"bookmarks":[],
            "cookies":[],"extensions":[],"favicons":[],"top_sites":[],"autofill":[],
            "login_metadata":[],"preferences":[],"sessions":[],"timeline":[],"errors":[]}

def build_timeline(result):
    tl=[]
    for r in result["history"]:
        tl.append({"timestamp":r["timestamp"],"type":"History","summary":(r["title"]+" | "+r["url"]).strip(" |"),"detail":r})
    for r in result["downloads"]:
        tl.append({"timestamp":r["timestamp"],"type":"Download","summary":r.get("target_path") or r.get("current_path") or r.get("download_url") or r.get("tab_url",""),"detail":r})
    for r in result["searches"]:
        tl.append({"timestamp":r["timestamp"],"type":"Search","summary":r["term"],"detail":r})
    for r in result["bookmarks"]:
        tl.append({"timestamp":r["timestamp"],"type":"Bookmark","summary":(r["name"]+" | "+r["url"]).strip(" |"),"detail":r})
    for r in result["cookies"]:
        tl.append({"timestamp":r["timestamp"],"type":"Cookie","summary":(r["host"]+" | "+r["name"]).strip(" |"),"detail":r})
    for r in result.get("favicons",[]):
        if r.get("timestamp"):
            tl.append({"timestamp":r["timestamp"],"type":"Favicon","summary":(r.get("domain","")+" | "+r.get("favicon_url","")).strip(" |"),"detail":{k:v for k,v in r.items() if k!="image_bytes"}})
    for r in result.get("autofill",[]):
        if r.get("timestamp"):
            tl.append({"timestamp":r["timestamp"],"type":"Autofill","summary":(r.get("field_name","")+" | "+r.get("value","")).strip(" |"),"detail":r})
    for r in result.get("login_metadata",[]):
        if r.get("timestamp"):
            tl.append({"timestamp":r["timestamp"],"type":"Login Metadata","summary":(r.get("domain","")+" | "+r.get("username_value","")).strip(" |"),"detail":r})
    result["timeline"]=sorted(tl,key=lambda x:x.get("timestamp","") or "")
    result["analysis_completed_utc"]=utc_now()
    return result

def examine_profile(profile:Path, log=lambda x:None):
    result=base_result(profile.resolve())
    tmp=Path(tempfile.mkdtemp(prefix="chronotrace_"))
    try:
        for label,src in find_artifacts(profile):
            if not src.is_file():
                continue
            try:
                log(f"Hashing and copying {label}...")
                w=copy_evidence(src,tmp,label,result["manifest"])
                if not w:
                    continue
                if label=="History":
                    p=parse_history(w)
                    result["history"]=p["history"]
                    result["downloads"]=p["downloads"]
                    result["searches"]=p["searches"]
                elif label=="Bookmarks":
                    result["bookmarks"]=parse_bookmarks(w)
                elif label=="Cookies":
                    result["cookies"]=parse_cookies(w)
                elif label=="Favicons":
                    result["favicons"]=parse_favicons(w)
                elif label=="Top Sites":
                    result["top_sites"]=parse_top_sites(w)
                elif label=="Web Data":
                    result["autofill"]=parse_web_data(w).get("autofill",[])
                elif label=="Login Data":
                    result["login_metadata"]=parse_login_metadata(w)
                elif label=="Preferences":
                    result["preferences"]=parse_preferences(w)
            except Exception as e:
                result["errors"].append(f"{label} parser: {e}")
        try:
            result["extensions"]=parse_extensions(profile)
        except Exception as e:
            result["errors"].append("Extensions parser: "+str(e))
        try:
            result["sessions"]=inventory_session_files(profile)
        except Exception as e:
            result["errors"].append("Sessions inventory: "+str(e))
        return build_timeline(result)
    finally:
        shutil.rmtree(tmp,ignore_errors=True)

def examine_selected(path:Path, profile:Path|None=None, log=lambda x:None):
    """Examine a selected profile folder or an individual supported artefact."""
    if path.is_dir() and looks_profile(path):
        return examine_profile(path,log)

    if path.is_dir():
        # Non-profile folder: create inventory-style result; parse Extensions if chosen.
        result=base_result(profile or path)
        if path.name=="Extensions":
            try: result["extensions"]=parse_extensions(profile or path.parent)
            except Exception as e: result["errors"].append("Extensions parser: "+str(e))
        else:
            result["errors"].append(f"Selected folder '{path.name}' is visible for examiner review but has no deep parser in v{VERSION}.")
        return build_timeline(result)

    result=base_result(profile or path.parent)
    tmp=Path(tempfile.mkdtemp(prefix="chronotrace_"))
    try:
        label=path.name
        w=copy_evidence(path,tmp,label,result["manifest"])
        if not w:
            result["errors"].append("Could not create working copy.")
            return result
        try:
            if path.name=="History":
                p=parse_history(w); result["history"]=p["history"]; result["downloads"]=p["downloads"]; result["searches"]=p["searches"]
            elif path.name=="Bookmarks":
                result["bookmarks"]=parse_bookmarks(w)
            elif path.name=="Cookies":
                result["cookies"]=parse_cookies(w)
            elif path.parent.name=="Network" and path.name=="Cookies":
                result["cookies"]=parse_cookies(w)
            elif path.name=="Favicons":
                result["favicons"]=parse_favicons(w)
            elif path.name=="Top Sites":
                result["top_sites"]=parse_top_sites(w)
            elif path.name=="Web Data":
                result["autofill"]=parse_web_data(w).get("autofill",[])
            elif path.name=="Login Data":
                result["login_metadata"]=parse_login_metadata(w)
            elif path.name=="Preferences":
                result["preferences"]=parse_preferences(w)
            else:
                result["errors"].append(f"'{path.name}' was hashed and preserved in the manifest, but no structured parser is implemented for it in v{VERSION}.")
        except Exception as e:
            result["errors"].append(f"{path.name} parser: {e}")
        return build_timeline(result)
    finally:
        shutil.rmtree(tmp,ignore_errors=True)

def _json_safe_result(result):
    safe=json.loads(json.dumps(result,ensure_ascii=False,default=lambda o:"<binary omitted>" if isinstance(o,(bytes,bytearray)) else str(o)))
    for r in safe.get("favicons",[]):
        if "image_bytes" in r:
            r["image_bytes"]="[binary image omitted from JSON]"
    return safe

def export_json(result,path):
    Path(path).write_text(json.dumps(_json_safe_result(result),ensure_ascii=False,indent=2),encoding="utf-8")

def export_csv(result,folder):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    for key in ("timeline","history","downloads","searches","bookmarks","cookies","favicons","top_sites","autofill","login_metadata","preferences","sessions","extensions","manifest"):
        rows=result.get(key,[])
        if not rows: continue
        if key=="timeline":
            flat=[]
            for r in rows:
                d=dict(r); detail=d.pop("detail",{})
                for k,v in detail.items(): d.setdefault("detail_"+k,v)
                flat.append(d)
            rows=flat
        fields=sorted({k for r in rows for k in r})
        with (folder/f"{key}.csv").open("w",newline="",encoding="utf-8-sig") as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def export_html(result,path, examiner_query="", match_all=False):
    esc=lambda x:html.escape("" if x is None else str(x))
    generated=utc_now()
    counts={k:len(result.get(k,[])) for k in ("history","downloads","searches","bookmarks","cookies","favicons","top_sites","autofill","login_metadata","sessions","extensions","timeline")}

    def table_for(rows, columns=None, max_rows=None):
        rows=list(rows or [])
        if max_rows is not None:
            rows=rows[:max_rows]
        if not rows:
            return "<p><i>No records.</i></p>"
        if columns is None:
            columns=[]
            for r in rows:
                for k in r.keys():
                    if k not in columns and k != "detail": columns.append(k)
        head="".join(f"<th>{esc(c.replace('_',' ').title())}</th>" for c in columns)
        body=[]
        for r in rows:
            cells=[]
            for c in columns:
                v=r.get(c,"")
                if isinstance(v,(dict,list)):
                    v=json.dumps(v,ensure_ascii=False,default=str)
                cells.append(f"<td>{esc(v)}</td>")
            body.append("<tr>"+"".join(cells)+"</tr>")
        return f"<div class='tablewrap'><table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"

    terms=parse_search_query(examiner_query)
    matched=[r for r in result.get("timeline",[]) if record_matches_terms(r,terms,match_all)] if terms else []
    query_note=(f"<p><b>Examiner search query:</b> {esc(examiner_query)} &nbsp; "
                f"<b>Mode:</b> {'ALL terms' if match_all else 'ANY term'} &nbsp; "
                f"<b>Matched timeline records:</b> {len(matched)}</p>") if terms else "<p><b>Examiner search query:</b> None applied at export.</p>"

    mani=table_for(result.get("manifest",[]),["artefact","source_path","source_sha256","size","acquired_utc"])
    cards="".join(f"<div class='card'><b>{esc(k.title())}</b><span>{v}</span></div>" for k,v in counts.items())

    timeline_rows=[]
    for r in result.get("timeline",[]):
        timeline_rows.append({"timestamp":r.get("timestamp",""),"type":r.get("type",""),"summary":r.get("summary",""),
                              "detail":json.dumps(r.get("detail",{}),ensure_ascii=False,default=str)})

    sections=[
        ("Extracted Search Terms", result.get("searches",[]), ["timestamp","term","normalized_term","domain","url","extraction_method","source"]),
        ("Timeline", timeline_rows, ["timestamp","type","summary","detail"]),
        ("History", result.get("history",[]), ["timestamp","domain","title","url","visit_count","typed_count","from_visit","transition","source"]),
        ("Downloads", result.get("downloads",[]), None),
        ("Bookmarks", result.get("bookmarks",[]), None),
        ("Cookies Metadata", result.get("cookies",[]), None),
        ("Favicons", [{k:v for k,v in r.items() if k!="image_bytes"} for r in result.get("favicons",[])], ["timestamp","last_requested","page_url","domain","favicon_url","icon_type","width","height","bitmap_id","source"]),
        ("Top Sites", result.get("top_sites",[]), ["rank","domain","title","url","redirects","source"]),
        ("Autofill History", result.get("autofill",[]), ["timestamp","date_created","date_last_used","field_name","value","count","source"]),
        ("Saved Login Metadata", result.get("login_metadata",[]), ["timestamp","date_created","date_last_used","domain","origin_url","username_value","signon_realm","times_used","display_name","source"]),
        ("Preferences Summary", result.get("preferences",[]), None),
        ("Session Files Inventory", result.get("sessions",[]), None),
        ("Extensions", result.get("extensions",[]), None),
    ]
    sec_html=""
    if terms:
        mrows=[]
        for r in matched:
            mrows.append({"timestamp":r.get("timestamp",""),"type":r.get("type",""),"summary":r.get("summary",""),
                          "detail":json.dumps(r.get("detail",{}),ensure_ascii=False,default=str)})
        sec_html += "<h2 id='examiner-search'>Examiner Search Results</h2>" + table_for(mrows,["timestamp","type","summary","detail"])
    for title,rows,columns in sections:
        anchor=title.lower().replace(" ","-")
        sec_html += f"<h2 id='{anchor}'>{esc(title)} <small>({len(rows)})</small></h2>" + table_for(rows,columns)

    errs="".join(f"<li>{esc(e)}</li>" for e in result.get("errors",[])) or "<li>None</li>"
    toc="".join(f"<a href='#{t.lower().replace(' ','-')}'>{esc(t)}</a>" for t,_,_ in sections)
    s=f"""<!doctype html><html><head><meta charset='utf-8'><title>ChronoTrace Full Forensic Report</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:28px;color:#1f2937;background:#fff}}
h1,h2{{color:#0b2d5c}} h1{{margin-bottom:4px}} h2{{margin-top:30px;border-bottom:2px solid #c58a00;padding-bottom:5px}}
.meta{{line-height:1.6}} .note{{background:#fff8e1;padding:12px;border-left:4px solid #c58a00;margin:14px 0}}
.cards{{display:flex;flex-wrap:wrap;gap:8px}} .card{{border:1px solid #ddd;border-radius:8px;padding:10px 14px;background:#f8fafc;min-width:115px}} .card span{{display:block;font-size:20px;margin-top:4px}}
nav{{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}} nav a{{color:#0b2d5c;text-decoration:none;border:1px solid #ccd6e0;border-radius:5px;padding:5px 8px}}
.tablewrap{{overflow-x:auto;max-height:none}} table{{border-collapse:collapse;width:100%;margin-bottom:12px}} th,td{{border:1px solid #ddd;padding:6px;text-align:left;font-size:12px;vertical-align:top;word-break:break-word}} th{{background:#0b2d5c;color:white;position:sticky;top:0}} code{{font-size:11px;word-break:break-all}} small{{font-weight:normal;color:#6b7280}}
@media print{{body{{margin:12mm}} nav{{display:none}} th{{position:static}} .tablewrap{{overflow:visible}}}}
</style></head><body>
<h1>ChronoTrace Full Forensic Report</h1>
<div class='meta'><b>Source:</b> {esc(result.get('profile',''))}<br>
<b>Tool version:</b> {esc(result.get('version',VERSION))}<br>
<b>Analysis started (UTC):</b> {esc(result.get('analysis_started_utc',''))}<br>
<b>Analysis completed (UTC):</b> {esc(result.get('analysis_completed_utc',''))}<br>
<b>Report generated (UTC):</b> {esc(generated)}</div>
<div class='note'>ChronoTrace reports evidence observations and timestamps as stored/derived from Chromium artefacts. These records do not, by themselves, establish user identity, intent, or physical possession of the device.</div>
<h2>Report Summary</h2><div class='cards'>{cards}</div>
{query_note}
<nav>{toc}</nav>
<h2>Evidence Manifest</h2>{mani}
{sec_html}
<h2>Parser / Inventory Notes</h2><ul>{errs}</ul>
</body></html>"""
    Path(path).write_text(s,encoding="utf-8")


def export_evidence_bundle(result, folder, examiner_query="", match_all=False):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    export_json(result, folder/"chronotrace_results.json")
    export_csv(result, folder/"csv")
    export_html(result, folder/"chronotrace_report.html", examiner_query, match_all)

    icons=folder/"favicons"
    icons.mkdir(exist_ok=True)
    index=[]
    used=set()
    for i,r in enumerate(result.get("favicons",[]),1):
        blob=r.get("image_bytes") or b""
        if not blob:
            continue
        base=re.sub(r"[^A-Za-z0-9._-]+","_",r.get("domain") or f"favicon_{i}").strip("._") or f"favicon_{i}"
        name=f"{i:04d}_{base}_{r.get('width',0)}x{r.get('height',0)}.png"
        while name.lower() in used:
            name=f"{i:04d}_{base}_{r.get('width',0)}x{r.get('height',0)}_{len(used)}.png"
        used.add(name.lower())
        (icons/name).write_bytes(blob)
        index.append({"file":name,"page_url":r.get("page_url",""),"favicon_url":r.get("favicon_url",""),
                      "width":r.get("width",0),"height":r.get("height",0)})
    if index:
        (icons/"index.json").write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding="utf-8")

    # Hash generated outputs for continuity.
    release_manifest=[]
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.name!="bundle_sha256.json":
            release_manifest.append({"file":str(p.relative_to(folder)),"sha256":sha256_file(p),"size":p.stat().st_size})
    (folder/"bundle_sha256.json").write_text(json.dumps(release_manifest,ensure_ascii=False,indent=2),encoding="utf-8")

class App(TkinterDnD.Tk if DND_AVAILABLE else tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"ChronoTrace {VERSION} — Chromium Forensic Examiner")
        self.geometry("1380x820")
        self.minsize(1080,680)
        self.result=None
        self.item_paths={}
        self.item_profiles={}
        self.option_add("*Font",("Segoe UI",9))
        self.build()

    def build(self):
        top=ttk.Frame(self,padding=10); top.pack(fill="x")
        ttk.Label(top,text="ChronoTrace",font=("Segoe UI Semibold",18)).grid(row=0,column=0,sticky="w")
        ttk.Label(top,text="Chromium Browser Forensic Examiner • History • Search • Favicons • Web Data • Login Metadata • Reporting").grid(row=1,column=0,sticky="w")

        controls=ttk.Frame(self,padding=(10,0,10,6)); controls.pack(fill="x")
        ttk.Button(controls,text="Scan This Computer (Auto Detect)…",command=self.auto_locate).pack(side="left")
        ttk.Button(controls,text="Add / Upload Folder…",command=self.add_folder).pack(side="left",padx=5)
        ttk.Button(controls,text="Add / Upload Files…",command=self.add_files).pack(side="left")
        ttk.Button(controls,text="Examine Selected",command=self.examine_selected_item).pack(side="left",padx=(12,0))
        ttk.Button(controls,text="Clear Inventory",command=self.clear_inventory).pack(side="left",padx=5)

        # split pane
        pane=ttk.Panedwindow(self,orient="horizontal"); pane.pack(fill="both",expand=True,padx=10,pady=(0,8))
        left=ttk.Frame(pane); right=ttk.Frame(pane)
        pane.add(left,weight=1); pane.add(right,weight=3)

        invbox=ttk.LabelFrame(left,text="Evidence Inventory",padding=6); invbox.pack(fill="both",expand=True)
        self.inventory=ttk.Treeview(invbox,columns=("type","path"),show="tree headings",selectmode="browse")
        self.inventory.heading("#0",text="Browser / Profile / Artefact")
        self.inventory.heading("type",text="Type")
        self.inventory.heading("path",text="Path")
        self.inventory.column("#0",width=220,anchor="w")
        self.inventory.column("type",width=90,anchor="w")
        self.inventory.column("path",width=420,anchor="w")
        sy=ttk.Scrollbar(invbox,orient="vertical",command=self.inventory.yview)
        sx=ttk.Scrollbar(invbox,orient="horizontal",command=self.inventory.xview)
        self.inventory.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        self.inventory.grid(row=0,column=0,sticky="nsew"); sy.grid(row=0,column=1,sticky="ns"); sx.grid(row=1,column=0,sticky="ew")
        invbox.rowconfigure(0,weight=1); invbox.columnconfigure(0,weight=1)
        self.inventory.bind("<Double-1>",lambda e:self.examine_selected_item())

        drop_text = "Drag & drop evidence folders/files here" if DND_AVAILABLE else "Drag & drop support unavailable — use Add / Upload Folder or Files"
        self.drop_zone=ttk.Label(left,text=drop_text,anchor="center",padding=12,relief="ridge")
        self.drop_zone.pack(fill="x",pady=(6,0))
        if DND_AVAILABLE:
            for widget in (self.drop_zone,self.inventory):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>",self.on_drop)

        tools=ttk.Frame(right,padding=(0,0,0,6)); tools.pack(fill="x")
        ttk.Label(tools,text="Search evidence:").pack(side="left")
        self.filter=tk.StringVar()
        e=ttk.Entry(tools,textvariable=self.filter,width=34); e.pack(side="left",padx=6)
        e.bind("<KeyRelease>",lambda _ : self.refresh_timeline())
        self.match_all=tk.BooleanVar(value=False)
        ttk.Checkbutton(tools,text="Match all terms",variable=self.match_all,command=self.refresh_timeline).pack(side="left")
        ttk.Button(tools,text="Export JSON",command=self.save_json).pack(side="right",padx=3)
        ttk.Button(tools,text="Export CSV",command=self.save_csv).pack(side="right",padx=3)
        ttk.Button(tools,text="Export Evidence Bundle",command=self.save_bundle).pack(side="right",padx=3)
        ttk.Button(tools,text="Export Full Report",command=self.save_html).pack(side="right",padx=3)

        self.nb=ttk.Notebook(right); self.nb.pack(fill="both",expand=True)
        self.frames={}; self.trees={}
        for name in ("Overview","Timeline","History","Downloads","Searches","Bookmarks","Cookies","Favicons","Top Sites","Autofill","Login Metadata","Sessions","Extensions","Manifest"):
            f=ttk.Frame(self.nb); self.nb.add(f,text=name); self.frames[name]=f
        self.over=tk.Text(self.frames["Overview"],wrap="word",state="disabled"); self.over.pack(fill="both",expand=True)
        specs={"Timeline":["timestamp","type","summary"],"History":["timestamp","domain","title","url"],
               "Downloads":["timestamp","end_timestamp","target_path","download_domain","download_url","received_bytes","total_bytes","state","mime_type"],"Searches":["timestamp","term","normalized_term","domain","extraction_method","url"],
               "Bookmarks":["timestamp","name","folder","url"],"Cookies":["timestamp","host","name","last_access"],
               "Favicons":["timestamp","domain","page_url","favicon_url","width","height"],
               "Top Sites":["rank","domain","title","url"],
               "Autofill":["timestamp","field_name","value","count"],
               "Login Metadata":["timestamp","domain","username_value","origin_url","times_used"],
               "Sessions":["file_name","size","modified_utc","sha256"],
               "Extensions":["extension_id","name","version","permissions"],"Manifest":["artefact","source_path","source_sha256","size"]}
        for name,columns in specs.items():
            f=self.frames[name]; t=ttk.Treeview(f,columns=columns,show="headings")
            for c in columns:
                t.heading(c,text=c.replace("_"," ").title())
                t.column(c,width=360 if c in ("url","summary","source_path","source_sha256") else 160,anchor="w")
            sy=ttk.Scrollbar(f,orient="vertical",command=t.yview); sx=ttk.Scrollbar(f,orient="horizontal",command=t.xview)
            t.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
            t.grid(row=0,column=0,sticky="nsew"); sy.grid(row=0,column=1,sticky="ns"); sx.grid(row=1,column=0,sticky="ew")
            f.rowconfigure(0,weight=1); f.columnconfigure(0,weight=1); self.trees[name]=t

        self.status=tk.StringVar(value="Ready. No computer scan runs automatically. Choose Scan This Computer, add a folder, add files, or drag and drop evidence.")
        ttk.Label(self,textvariable=self.status,relief="sunken",anchor="w").pack(fill="x")

    def insert_inventory_profile(self,browser,profile,parent=""):
        root_label = browser if parent=="" else profile.name
        if parent=="":
            bid=self.inventory.insert("", "end", text=browser, values=("Browser",str(profile.parent)))
            pid=self.inventory.insert(bid,"end",text=profile.name,values=("Profile",str(profile)),open=True)
        else:
            pid=self.inventory.insert(parent,"end",text=profile.name,values=("Profile",str(profile)),open=True)
        self.item_paths[pid]=profile
        self.item_profiles[pid]=profile
        for label,path in find_artifacts(profile):
            iid=self.inventory.insert(pid,"end",text=label,values=("Folder" if path.is_dir() else "File",str(path)))
            self.item_paths[iid]=path
            self.item_profiles[iid]=profile
        return pid

    def auto_locate(self):
        ok=messagebox.askyesno(
            "ChronoTrace — Scan This Computer",
            "ChronoTrace will scan common Chromium browser data locations for the currently signed-in Windows user.\n\n"
            "This scan only starts because you selected Auto Detect. It does not run automatically at startup.\n\n"
            "Continue with this computer scan?"
        )
        if not ok:
            self.status.set("Auto Detect cancelled. No computer locations were scanned.")
            return
        self.status.set("Auto-detecting Chromium browser evidence on this computer…")
        found=0
        for browser,root in known_browser_roots():
            profiles=discover_profiles(root)
            if not profiles and looks_profile(root):
                profiles=[root]
            if not profiles:
                continue
            bid=self.inventory.insert("","end",text=browser,values=("Browser Root",str(root)),open=True)
            self.item_paths[bid]=root
            for p in profiles:
                self.insert_inventory_profile(browser,p,bid)
                found+=1
        self.status.set(f"Auto Locate complete: {found} profile(s) found. Select a profile or artefact and click Examine Selected.")

    def add_folder(self):
        p=filedialog.askdirectory(title="Select browser User Data, profile, mounted evidence, or copied folder")
        if not p: return
        root=Path(p)
        profiles=discover_profiles(root)
        group=self.inventory.insert("","end",text=root.name or str(root),values=("Added Folder",str(root)),open=True)
        self.item_paths[group]=root
        if looks_profile(root) and root not in profiles:
            profiles=[root]+profiles
        if profiles:
            for pr in profiles:
                self.insert_inventory_profile("Evidence",pr,group)
            self.status.set(f"Added folder and discovered {len(profiles)} profile(s).")
        else:
            iid=self.inventory.insert(group,"end",text=root.name,values=("Folder",str(root)))
            self.item_paths[iid]=root
            self.item_profiles[iid]=root
            self.status.set("Folder added. No Chromium profile markers found.")

    def add_path(self, raw_path):
        path=Path(raw_path)
        if not path.exists():
            return False
        if path.is_dir():
            root=path
            profiles=discover_profiles(root)
            group=self.inventory.insert("","end",text=root.name or str(root),values=("Added Folder",str(root)),open=True)
            self.item_paths[group]=root
            if looks_profile(root) and root not in profiles:
                profiles=[root]+profiles
            if profiles:
                for pr in profiles:
                    self.insert_inventory_profile("Evidence",pr,group)
            else:
                iid=self.inventory.insert(group,"end",text=root.name,values=("Folder",str(root)))
                self.item_paths[iid]=root
                self.item_profiles[iid]=root
            return True
        iid=self.inventory.insert("","end",text=path.name,values=("Evidence File",str(path)))
        self.item_paths[iid]=path
        self.item_profiles[iid]=path.parent
        return True

    def add_files(self):
        paths=filedialog.askopenfilenames(
            title="Select one or more browser / forensic evidence files",
            filetypes=[("All evidence files","*.*"),("SQLite / browser files","History Cookies *.db *.sqlite *.sqlite3"),("JSON files","*.json")]
        )
        if not paths:
            return
        added=sum(1 for p in paths if self.add_path(p))
        self.status.set(f"Added {added} evidence file(s). Select an item and click Examine Selected.")

    def add_file(self):
        # Backward-compatible alias used by older integrations.
        self.add_files()

    def on_drop(self,event):
        if not DND_AVAILABLE:
            return
        try:
            paths=list(self.tk.splitlist(event.data))
        except Exception:
            paths=[event.data]
        added=0
        folders=0
        files=0
        for raw in paths:
            raw=raw.strip().strip('{}')
            p=Path(raw)
            if self.add_path(raw):
                added+=1
                folders+=int(p.is_dir())
                files+=int(p.is_file())
        self.status.set(f"Drag & drop: added {added} item(s) — {folders} folder(s), {files} file(s).")

    def examine_selected_item(self):
        sel=self.inventory.selection()
        if not sel:
            return messagebox.showinfo("ChronoTrace","Select a profile, file or folder in the Evidence Inventory.")
        iid=sel[0]
        path=self.item_paths.get(iid)
        if not path:
            return messagebox.showinfo("ChronoTrace","Select an examinable profile, file or folder.")
        profile=self.item_profiles.get(iid)
        self.status.set(f"Examining: {path}")
        threading.Thread(target=self._worker,args=(path,profile),daemon=True).start()

    def _worker(self,path,profile):
        try:
            if path.is_dir() and looks_profile(path):
                r=examine_profile(path,lambda m:self.after(0,self.status.set,m))
            else:
                r=examine_selected(path,profile,lambda m:self.after(0,self.status.set,m))
            self.after(0,self.load,r)
        except Exception as e:
            self.after(0,messagebox.showerror,"ChronoTrace",f"Examination failed:\n{e}")

    def fill(self,name,rows):
        t=self.trees[name]
        for x in t.get_children(): t.delete(x)
        cs=t["columns"]
        for r in rows: t.insert("","end",values=[r.get(c,"") for c in cs])

    def load(self,r):
        self.result=r
        counts={k:len(r.get(k,[])) for k in ("history","downloads","searches","bookmarks","cookies","favicons","top_sites","autofill","login_metadata","sessions","extensions","timeline")}
        text=[f"ChronoTrace {VERSION}","",f"Source: {r['profile']}","","Artefact counts:"]+[f"  {k.title()}: {v}" for k,v in counts.items()]
        text+=["","Forensic note:","ChronoTrace hashes supported source files before parsing and works from temporary copies. Parsed records do not by themselves prove a person's intent or physical use of the device."]
        if r["errors"]: text+=["","Parser / inventory notes:"]+[f"  - {e}" for e in r["errors"]]
        self.over.configure(state="normal"); self.over.delete("1.0","end"); self.over.insert("1.0","\n".join(text)); self.over.configure(state="disabled")
        self.refresh_timeline()
        for tab,key in [("History","history"),("Downloads","downloads"),("Searches","searches"),("Bookmarks","bookmarks"),
                        ("Cookies","cookies"),("Favicons","favicons"),("Top Sites","top_sites"),("Autofill","autofill"),
                        ("Login Metadata","login_metadata"),("Sessions","sessions"),("Extensions","extensions"),("Manifest","manifest")]:
            rows=r[key]
            if key=="favicons":
                rows=[{k:v for k,v in x.items() if k!="image_bytes"} for x in rows]
            self.fill(tab,rows)
        self.status.set(f"Examination complete: {len(r['timeline'])} timeline record(s).")

    def refresh_timeline(self):
        if not self.result: return
        terms=parse_search_query(self.filter.get())
        rows=self.result["timeline"]
        if terms:
            rows=[r for r in rows if record_matches_terms(r,terms,self.match_all.get())]
        self.fill("Timeline",rows)
        if terms:
            self.status.set(f"Evidence search: {len(rows)} timeline match(es) for {len(terms)} term(s).")

    def save_json(self):
        if not self.result: return
        p=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON","*.json")])
        if p: export_json(self.result,p); self.status.set("JSON exported.")

    def save_csv(self):
        if not self.result: return
        p=filedialog.askdirectory(title="Choose CSV export folder")
        if p: export_csv(self.result,p); self.status.set("CSV files exported.")

    def save_html(self):
        if not self.result: return
        p=filedialog.asksaveasfilename(defaultextension=".html",filetypes=[("HTML forensic report","*.html")])
        if p:
            export_html(self.result,p,self.filter.get(),self.match_all.get())
            self.status.set("Full forensic HTML report exported with UTC analysis/report timestamps and detailed artefact tables.")

    def save_bundle(self):
        if not self.result:
            return messagebox.showinfo("ChronoTrace","Run an examination first.")
        p=filedialog.askdirectory(title="Choose folder for the ChronoTrace Evidence Bundle")
        if p:
            try:
                export_evidence_bundle(self.result,p,self.filter.get(),self.match_all.get())
                self.status.set("Evidence Bundle exported: report, JSON, CSV, favicon images and SHA-256 output manifest.")
                messagebox.showinfo("ChronoTrace","Evidence Bundle created successfully.")
            except Exception as e:
                messagebox.showerror("ChronoTrace",f"Evidence Bundle export failed:\\n{e}")

    def clear_inventory(self):
        for x in self.inventory.get_children():
            self.inventory.delete(x)
        self.item_paths.clear(); self.item_profiles.clear()
        self.status.set("Evidence Inventory cleared.")

if __name__=="__main__":
    App().mainloop()
