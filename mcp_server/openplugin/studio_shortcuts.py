"""Read-only default shortcut discovery; never send keys or authorize edits."""
import json,re,unicodedata,ast
from pathlib import Path
DATA=Path(__file__).with_suffix(".json")
def norm(x):
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",x).casefold())
def words(x):return re.sub(r"[_\-\s]+","",norm(x))
def lookup(root,app="both",query="",context="",limit=30,offset=0):
    if not all(isinstance(x,str) for x in (app,query,context)) or len(query)>160 or len(context)>60:
        raise ValueError("Invalid shortcut query")
    if type(limit) is not int or not 1<=limit<=200 or type(offset) is not int or not 0<=offset<=10000:
        raise ValueError("limit 1..200, offset 0..10000")
    app={"iclone":"iclone8","iclone8":"iclone8","cc5":"cc5","cc":"cc5","both":"both"}.get(words(app))
    if not app:raise ValueError("app: iclone8, cc5, both")
    root=Path(root);data=json.loads(DATA.read_text(encoding="utf-8"))
    rows=[]
    for apps,ctx,table in data["groups"]:
        for a in ("iclone8","cc5") if apps=="both" else (apps,):
            if app not in ("both",a):continue
            for line in table.splitlines():
                op,key,risk=line.split("|")
                source=data["sources"]["c" if a=="cc5" else "t" if ctx in ("timeline","timeline_clip","viseme") else "i"]
                rows.append(dict(app=a,context=ctx,id=op,default_keys=key,risk=risk,source=source))
    contexts=sorted({r["context"] for r in rows})
    if context and context not in contexts:raise ValueError("Unknown context; choose a listed context")
    candidates=[r for r in rows if not context or r["context"]==context]
    q=words(query);k=norm(query)
    def terms(r):
        return [r["id"],*data["aliases"].get(r["id"],[])]
    matches=candidates if not query.strip() else [r for r in candidates if k==norm(r["default_keys"]) or q and q in [words(x) for x in terms(r)]]
    match_type="list" if not query.strip() else "exact"
    if not matches and len(q)>=3 and not any(c in query for c in "+[]"):
        matches=[r for r in candidates if any(q in words(x) for x in terms(r))]
        match_type="search"
    out=[]
    for r in matches[offset:offset+limit]:
        op=r["id"];a=r["app"]
        route="Check existing native owner and actual tool schema first."
        if a=="iclone8":
            route={"duplicate_object":"Documented UI duplicate; no typed actor duplicate in current scene_command. Do not bypass blocked native operation or reclassify blocked production as manual.",
              "import_file":"Existing central prepare_cast / prepare_project for exact canonical target; actual format and identity must match. Generic Import is not a scoped motion-loader.",
              "merge_project":"Existing central open_location_merge for exact planned location.",
              "save_project":"Existing central save_progress; canonical identity required.",
              "save_as":"Distinct user-approved destination required; verify actual saved file/title. Never overwrite originals.",
              "copy_keys_clips":"Selected timeline keys or clips only; not an actor copy. Verify exact track/frame.",
              "paste_keys_clips":"Verify destination track/frame and existing key/clip conflicts.",
              "show_sound_track":"Existing central inspect_sound; display is not audio QA.",
              "lips_editor":"Existing central prepare_lipsync from planned speech; opening panel is not QA."}.get(op,route)
        else:
            route={"increase_subdivision":"Changes selected mesh subdivision; not actor duplication.",
              "import_file":"Current Ai-cc5 Preview / native Bridge for exact asset and actor.",
              "open_project":"Existing cc5_gui.ps1 open; refuses unsaved project.",
              "save_project":"Existing cc5_gui.ps1 save or native owner; verify current path.",
              "save_as":"Existing cc5_gui.ps1 saveas only for approved destination; review backup behavior."}.get(op,route)
        out.append({**r,"route_hint":route,"live_mapping_verified":False,"ready_to_send":False})
    bridge=root/"mcp_server/openplugin/story_command_bridge.py"
    supported=[]
    # Read only syntax, not native runtime or execution.
    if bridge.is_file():
        t=ast.parse(bridge.read_text(encoding="utf-8-sig"))
        f=next((n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=="validate_edits"),None)
        if f:
            known=("camera_create","camera_set_keys","pose_set_keys","pose_adjust_keys","accupose_prepare","actor_duplicate","actor_import","motion_import")
            supported=[x for x in known if any(isinstance(n,ast.Constant) and n.value==x for n in ast.walk(f))]
    note="Documented defaults only; actual custom mappings/focus not verified. Lookup never sends a key."
    if not matches:note+=" No match in this curated catalogue. Inspect documented native capability; do not guess."
    if app in ("cc5","both") and q in [words(x) for x in ["duplicate","duplicate_object","copy actor",*data["aliases"]["duplicate_object"]]]:
        note+=" CC5 Ctrl+Shift+D increases subdivision, not actor duplication."
    return dict(ok=True,app=app,query=query,context=context,revision=data["revision"],catalog_count=len(rows),contexts=contexts,
      match_count=len(matches),returned=len(out),offset=offset,truncated=offset+len(out)<len(matches),match_type=match_type,
      ambiguous=app=="both" or len(matches)>1 or match_type=="search",matches=out,note=note,
      existing_owners={"iclone8":"central_work_standard / scene_command","cc5":"Ai-cc5 Preview / CC5 Bridge / documented cc5_gui.ps1"},
      preflight=["Verify app/version, actual project, focus, selection, frame, active hotkey preset, no modal or conflicting writer.",
      "Preserve native access, central identity, review and ownership gates. Never substitute a shortcut for a rejected operation.",
      "For edits/files confirm authorized exact target. For toggles inspect current state. Verify result, not key delivery."],
      typed_edit_source_literals=supported,live_capabilities_verified=False,
      blocked_project_rule="Noncanonical test project is not the registered part. Do not rename/fake identity or overwrite canonical files. Resume only after authorized separate target is actually saved and established through supported workflow. Supported explicit owner edits are not a fallback for a rejected automated production action.",
      key_sent=False,scene_changed=False,dispatch_authorized=False,qa_pass=False)
