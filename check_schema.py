import sys
sys.path.insert(0, '.')
sys.path.insert(0, 'core')
sys.path.insert(0, 'apps/api')

from sqlalchemy import create_engine, text
engine = create_engine('postgresql+psycopg2://postgres:postpass@127.0.0.1:5432/erp_platform')
with engine.connect() as conn:
    result = conn.execute(text("SELECT schema_name FROM information_schema.schemata")).fetchall()
    print('Schemas:')
    for row in result:
        print('  ' + row[0])
    
    print()
    result = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'hospital' ORDER BY table_name")).fetchall()
    print('Tables in hospital schema:')
    for row in result:
        print('  ' + row[0])
    
    print()
    result = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name")).fetchall()
    print('Tables in public schema:')
    for row in result:
        print('  ' + row[0])
    
    print()
    # Check columns in hospital.pharmacy_items
    result = conn.execute(text("SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = 'hospital' AND table_name = 'pharmacy_items' ORDER BY ordinal_position")).fetchall()
    print('hospital.pharmacy_items columns:')
    for row in result:
        print('  ' + row[0] + ': ' + row[1])
    
    print()
    # Check columns in public.pharmacy_items
    result = conn.execute(text("SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'pharmacy_items' ORDER BY ordinal_position")).fetchall()
    print('public.pharmacy_items columns:')
    for row in result:
        print('  ' + row[0] + ': ' + row[1])