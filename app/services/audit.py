from app.db import AuditLog
async def write(s,actor,action,target=None,details=None): s.add(AuditLog(actor_id=actor,action=action,target=target,details=details))
