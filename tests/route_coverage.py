from pathlib import Path
import ast, re
ROOT=Path(__file__).resolve().parents[1]
admin=(ROOT/'app/handlers/admin.py').read_text(encoding='utf-8')
kb=(ROOT/'app/keyboards.py').read_text(encoding='utf-8')
# exact/startswith decorator coverage
route_literals=[]
for node in ast.walk(ast.parse(admin)):
    if isinstance(node,ast.AsyncFunctionDef):
        for dec in node.decorator_list:
            if isinstance(dec,ast.Call) and dec.args:
                text=ast.get_source_segment(admin,dec)
                if text and 'F.data' in text:
                    m=re.search(r"F\.data\s*==\s*'([^']+)'",text)
                    if m: route_literals.append(('eq',m.group(1),node.name))
                    m=re.search(r"F\.data\.startswith\('([^']+)'\)",text)
                    if m: route_literals.append(('prefix',m.group(1),node.name))
# pull literal callbacks from admin menu mappings
callbacks=[]
for m in re.finditer(r"'([a-z]+)':\[([^\]]*)\]",kb):
    if m.group(1) in {'commerce','users','marketing','system'}:
        pass
# explicit required callbacks
required=['a:dash','a:orders','a:payments','a:stars','a:starsadd','a:starsdel','a:gifts','a:giftadd','a:giftdel','a:price','a:promo','a:promoadd','a:cashback','a:loyalty','a:limits','a:crm','a:userprofile','a:credit','a:debit','a:block','a:unblock','a:trust','a:untrust','a:pendingorders','a:claim','a:complete','a:refund','a:note','a:history','a:broadcast','a:contest','a:contestadd','a:contestedit','a:contestpause','a:contestresume','a:contestfinish','a:contestdelete','a:channels','a:chadd','a:chedit','a:chdelete','a:promolist','a:referral','a:leaderboard','a:announce','a:finance','a:analytics','a:risk','a:support','a:maintenance','a:services','a:card','a:paygroup','a:roles','a:audit','a:cache','a:health','a:dbstats','a:security','a:settings']
# map a:contestdelete and other aliases to actual prefix routes
aliases={'a:contestdelete':'a:cd:','a:contestedit':'a:cedit:','a:chedit':'a:chedit','a:chdelete':'a:chdelete'}
for cb in required:
    found=any(kind=='eq' and val==cb for kind,val,_ in route_literals) or any(kind=='prefix' and cb.startswith(val) for kind,val,_ in route_literals)
    if not found and cb in aliases:
        target=aliases[cb]
        found=any(kind=='eq' and val==target for kind,val,_ in route_literals) or any(kind=='prefix' and (cb.startswith(val) or target.startswith(val)) for kind,val,_ in route_literals)
    if not found:
        print('MISSING_CALLBACK',cb); raise SystemExit(1)
print('Admin required callback coverage: OK')
