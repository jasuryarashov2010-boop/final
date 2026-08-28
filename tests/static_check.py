from pathlib import Path
import ast
ROOT=Path(__file__).resolve().parents[1]
errors=[]
for p in ROOT.rglob('*.py'):
    if '__pycache__' in p.parts: continue
    try: ast.parse(p.read_text(encoding='utf-8'), filename=str(p))
    except Exception as e: errors.append(f'AST ERROR {p}: {e}')
kb_ast=ast.parse((ROOT/'app/keyboards.py').read_text(encoding='utf-8'))
admin_menus=None
for n in kb_ast.body:
    if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ADMIN_MENUS' for t in n.targets):
        admin_menus=ast.literal_eval(n.value)
if not isinstance(admin_menus,dict): errors.append('ADMIN_MENUS missing')
else:
    for section,items in admin_menus.items():
        if len(items)!=15: errors.append(f'{section} menu has {len(items)} items')
admin_ast=ast.parse((ROOT/'app/handlers/admin.py').read_text(encoding='utf-8'))
exact=set(); prefixes=set()
for n in ast.walk(admin_ast):
    if isinstance(n,ast.AsyncFunctionDef):
        for d in n.decorator_list:
            if isinstance(d,ast.Call) and d.func is not None:
                text=ast.get_source_segment((ROOT/'app/handlers/admin.py').read_text(encoding='utf-8'),d) or ''
                for c in ast.walk(d):
                    if isinstance(c,ast.Compare) and len(c.ops)==1 and isinstance(c.ops[0],ast.Eq) and isinstance(c.left,ast.Attribute) and c.left.attr=='data' and isinstance(c.comparators[0],ast.Constant) and isinstance(c.comparators[0].value,str): exact.add(c.comparators[0].value)
                    if isinstance(c,ast.Call) and isinstance(c.func,ast.Attribute) and c.func.attr=='startswith' and isinstance(c.args[0],ast.Constant) and isinstance(c.args[0].value,str): prefixes.add(c.args[0].value)
required=[]
# read callback arrays from the keyboard source AST
for n in ast.walk(kb_ast):
    if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='callbacks' for t in n.targets):
        pass
# static literal check from source string for the 60 menu callbacks
kbsrc=(ROOT/'app/keyboards.py').read_text(encoding='utf-8')
import re
callbacks={m.group(1) for m in re.finditer(r"\['([^']+)'(?:,'[^']+')*\]",kbsrc)}
# Explicit list mirrors the intended 4x15 contract and is kept in the test.
menu=['a:dash','a:orders','a:payments','a:stars','a:starsadd','a:starsdel','a:gifts','a:giftadd','a:giftdel','a:price','a:promo','a:promoadd','a:cashback','a:loyalty','a:limits','a:crm','a:userprofile','a:credit','a:debit','a:block','a:unblock','a:trust','a:untrust','a:pendingorders','a:claim','a:complete','a:refund','a:note','a:history','a:broadcast','a:contest','a:contestadd','a:contestedit','a:contestpause','a:contestresume','a:contestfinish','a:contestdelete','a:channels','a:chadd','a:chedit','a:chdelete','a:promolist','a:referral','a:leaderboard','a:announce','a:finance','a:analytics','a:risk','a:support','a:maintenance','a:services','a:card','a:paygroup','a:roles','a:audit','a:cache','a:health','a:dbstats','a:security','a:settings']
for cb in menu:
    if cb not in exact:
        errors.append(f'MENU CALLBACK HAS NO EXACT HANDLER: {cb}')
# Forbidden legacy controls
for p in [ROOT/'app/handlers/user.py',ROOT/'app/handlers/admin.py',ROOT/'app/keyboards.py']:
    src=p.read_text(encoding='utf-8')
    for bad in ('states.admin','START_ANIMATION_FILE_ID','STARS_ANIMATION_FILE_ID','GIFT_ANIMATION_FILE_ID','SUCCESS_ANIMATION_FILE_ID','LOG_CHAT_ID','PUBLIC_FEED_CHAT_ID'):
        if bad in src: errors.append(f'forbidden legacy token {bad} in {p}')
if errors:
    print('\n'.join(errors)); raise SystemExit(1)
print('V43 static/architecture audit: OK')
