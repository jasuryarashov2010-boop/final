def tier_for(points):
    if points>=5000:return 'VIP'
    if points>=2500:return 'GOLD'
    if points>=1000:return 'SILVER'
    return 'BRONZE'

def cashback_percent_for(tier,base):
    return min(10,max(0,base + {'BRONZE':0,'SILVER':1,'GOLD':2,'VIP':3}.get(tier,0)))

def points_for_purchase(amount):
    try: return max(0,int(amount)//1000)
    except Exception: return 0
