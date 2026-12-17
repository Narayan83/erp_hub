import sys
sys.path.insert(0, '.')
sys.path.insert(0, 'core')
sys.path.insert(0, 'apps/api')

from sqlalchemy import create_engine, text
engine = create_engine('postgresql+psycopg2://postgres:postpass@127.0.0.1:5432/erp_platform')
with engine.connect() as conn:
    # Add columns to hospital.pharmacy_code_masters
    print("Adding address column to hospital.pharmacy_code_masters...")
    conn.execute(text("ALTER TABLE hospital.pharmacy_code_masters ADD COLUMN IF NOT EXISTS address TEXT"))
    
    # Add columns to hospital.pharmacy_items
    print("Adding company_id, hsn_code, tax_rate columns to hospital.pharmacy_items...")
    conn.execute(text("ALTER TABLE hospital.pharmacy_items ADD COLUMN IF NOT EXISTS company_id UUID"))
    conn.execute(text("ALTER TABLE hospital.pharmacy_items ADD COLUMN IF NOT EXISTS hsn_code VARCHAR(20)"))
    conn.execute(text("ALTER TABLE hospital.pharmacy_items ADD COLUMN IF NOT EXISTS tax_rate NUMERIC(6,2)"))
    
    # Add foreign key constraints
    print("Adding foreign key constraints...")
    try:
        conn.execute(text("""
            ALTER TABLE hospital.pharmacy_items 
            ADD CONSTRAINT fk_pharmacy_items_company_id 
            FOREIGN KEY (company_id) REFERENCES hospital.pharmacy_code_masters(id)
        """))
        print("  Added fk_pharmacy_items_company_id")
    except Exception as e:
        print(f"  FK company_id already exists or error: {e}")
    
    conn.commit()
    print("Done!")
    
    # Verify
    result = conn.execute(text("SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = 'hospital' AND table_name = 'pharmacy_items' ORDER BY ordinal_position")).fetchall()
    print('\nhospital.pharmacy_items columns:')
    for row in result:
        print('  ' + row[0] + ': ' + row[1])
    
    result = conn.execute(text("SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = 'hospital' AND table_name = 'pharmacy_code_masters' ORDER BY ordinal_position")).fetchall()
    print('\nhospital.pharmacy_code_masters columns:')
    for row in result:
        print('  ' + row[0] + ': ' + row[1])