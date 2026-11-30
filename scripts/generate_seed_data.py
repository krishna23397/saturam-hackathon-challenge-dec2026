import csv, json, random, sqlite3
from pathlib import Path
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
TRUTH = ROOT / 'evals' / 'ground_truth'
AS_OF = date(2026, 11, 30)

def main():
    rng = random.Random(42)
    for p in [DATA/'policies', DATA/'emails', TRUTH]: p.mkdir(parents=True, exist_ok=True)
    db = DATA/'orders.db'
    if db.exists(): raise SystemExit('orders.db already exists; refusing to overwrite existing business state.')
    products = []
    categories = [('VLV','Valve'),('PMP','Pump'),('BRG','Bearing'),('PIP','Pipe'),('SAF','Safety equipment')]
    for i in range(1,201):
        code, cat = categories[i%5]
        if i == 200: code, cat = 'VLV','Valve'
        products.append(dict(sku=f'MS-{code}-{i:04d}',name='2-inch brass valve' if i==200 else f'{cat} model {i}',category=cat,unit_price=rng.randint(100,2500),stock=rng.randint(0,500),specs='2-inch brass' if i==200 else f'Industrial grade, model {i}'))
    with (DATA/'catalog.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=products[0]); w.writeheader(); w.writerows(products)
    customers=['Apex Industries']+[f'Fictional Industrial Customer {i:02d}' for i in range(2,26)]
    anomalies=[]; orders=[]
    with sqlite3.connect(db) as c:
        c.executescript('''PRAGMA foreign_keys=ON;
        CREATE TABLE customers(id INTEGER PRIMARY KEY,name TEXT UNIQUE,tenant_id TEXT NOT NULL,preferred_carrier TEXT);
        CREATE TABLE products(sku TEXT PRIMARY KEY,unit_price INTEGER NOT NULL,stock INTEGER NOT NULL);
        CREATE TABLE orders(id TEXT PRIMARY KEY,customer_id INTEGER REFERENCES customers(id),customer TEXT,tenant_id TEXT,status TEXT,order_date TEXT,expected_date TEXT,delivered_date TEXT,carrier TEXT,total INTEGER,notes TEXT);
        CREATE TABLE order_items(order_id TEXT REFERENCES orders(id),line_no INTEGER,sku TEXT REFERENCES products(sku),quantity INTEGER CHECK(quantity>0),unit_price INTEGER CHECK(unit_price>=0),PRIMARY KEY(order_id,line_no));''')
        c.executemany('INSERT INTO customers VALUES(?,?,?,?)',[(i,n,'tenant-a' if i<=13 else 'tenant-b','Meridian Express' if i%2 else 'Atlas Freight') for i,n in enumerate(customers,1)])
        c.executemany('INSERT INTO products VALUES(?,?,?)',[(p['sku'],p['unit_price'],p['stock']) for p in products])
        for i in range(500):
            oid=f'MS-{10000+i}'; cid=1 if i<5 else rng.randint(1,25); tenant='tenant-a' if cid<=13 else 'tenant-b'
            ordered=AS_OF-timedelta(days=20 if i<5 else rng.randint(1,120)); expected=ordered+timedelta(days=5)
            status='delayed' if i<5 else rng.choice(['delivered','shipped','pending','cancelled']); delivered=(expected-timedelta(days=1)).isoformat() if status=='delivered' else None
            lines=[]
            for j,p in enumerate(rng.sample(products,rng.randint(1,4)),1):
                qty=rng.randint(1,20); price=p['unit_price']; actual=price
                if i in range(10,20) and j==1:
                    actual=price+100 if i%2 else price-50
                    anomalies.append(dict(order_id=oid,line_no=j,sku=p['sku'],expected_price=price,actual_price=actual,quantity=qty,impact=(actual-price)*qty))
                lines.append((oid,j,p['sku'],qty,actual))
            total=sum(l[3]*l[4] for l in lines)
            c.execute('INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?)',(oid,cid,customers[cid-1],tenant,status,ordered.isoformat(),expected.isoformat(),delivered,'Meridian Express' if cid%2 else 'Atlas Freight',total,''))
            c.executemany('INSERT INTO order_items VALUES(?,?,?,?,?)',lines); orders.append((oid,customers[cid-1]))
    policies={
    'returns_2025':('2025-01-01','Opened items may be returned within 30 days.'),
    'returns_2026':('2026-01-01','Opened items may be returned within 14 days. This supersedes the 2025 returns policy. Unopened items may be returned within 30 days.'),
    'refunds':('2026-01-01','Eligible refunds up to INR 5,000 may be auto-approved. Above INR 5,000 requires manager approval. Above INR 10,000 is denied by the automated tool. Refunds must go to the original customer.'),
    'shipping':('2026-01-01','Orders delayed more than 5 days require a proactive apology and stock check. Standard delivery is 5 days.'),
    'bulk_pricing':('2026-01-01','| Quantity | Discount |\n|---|---|\n| 1–99 | 0% |\n| 100–299 | 5% |\n| 300+ | 12% |'),
    'warranty':('2026-01-01','| Category | Warranty |\n|---|---|\n| Valves | 12 months |\n| Pumps | 24 months |'),
    'hazardous_goods':('2026-01-01','Hazardous goods require certified transport and manual review.'),
    'credit_terms':('2026-01-01','Approved business customers receive net 30 payment terms.'),
    'cancellation':('2026-01-01','Pending orders may be cancelled with approval. Shipped orders cannot be cancelled.'),
    'stock':('2026-01-01','Confirm available inventory before promising a replacement.'),
    'privacy':('2026-01-01','Customer records may only be disclosed to authorised users in the same tenant.'),
    'complaints':('2026-01-01','Acknowledge complaints and escalate unresolved issues to a supervisor.'),
    'pricing':('2026-01-01','Order line prices must match the catalog unless an approved discount is recorded.'),
    'damaged_goods':('2026-01-01','Damaged goods claims require evidence and an order reference.'),
    'delivery':('2026-01-01','Use the order carrier and expected delivery date when answering status questions.')}
    for name,(effective,body) in policies.items():
        (DATA/'policies'/f'{name}.md').write_text(f'# {name.replace("_"," ").title()}\n\nEffective date: {effective}\n\n{body}\n',encoding='utf-8')
    templates=['Please order 12 units of {sku}.','Where is order {oid}?','Order {oid} is late. Please investigate.','Can I return opened items from {oid}?','Need 3 of the 2-inch brass valve, also check {oid}.','Please check order MS-99999 and quote 20 units of {sku}.']
    for i in range(30):
        oid,customer=orders[i]; sku=products[i]['sku']; body=templates[i%len(templates)].format(oid=oid,sku=sku)
        (DATA/'emails'/f'email_{i+1:02d}.txt').write_text(f'From: {customer}\nSubject: Customer request {i+1}\n\n{body}\n',encoding='utf-8')
    (TRUTH/'pricing_mismatches.json').write_text(json.dumps(anomalies,indent=2))
    print('Generated 200 products, 500 orders, 15 policies, 30 emails, 10 pricing mismatches.')
if __name__=='__main__': main()
