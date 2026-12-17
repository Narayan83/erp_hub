@echo off
cd /d E:\fullstack\others\erp_hub\apps\api
set ERP_PRODUCT=lodge
set DATABASE_URL=postgresql+asyncpg://postgres:postpass@127.0.0.1:5432/lodge
python -m uvicorn app.main:app --host 0.0.0.0 --port 8031