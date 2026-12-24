.\run.ps1 -Product hospital -Web
.\run.ps1 -Product generp -Web
.\run.ps1 -Product lodge -Web
.\run.ps1 -Product kramcop -Web
.\run.ps1 -Product contract_farming -Web


.\scripts\build_hospital_web_exe.ps1
.\scripts\build_generp_web_exe.ps1
.\scripts\build_lodge_web_exe.ps1
.\scripts\build_kramcop_web_exe.ps1
.\scripts\build_contract_farming_web_exe.ps1


## PostgreSQL connection, backup, and restore

The local API reads `DATABASE_URL` from `apps/api/.env` (ignored by Git). The local database is `erp_platform` on `127.0.0.1:5432`. Keep real connection credentials in `.env`, never in this README.

Connection URL format (replace placeholders only in the environment file):

```text
postgresql+asyncpg://<DB_USER>:<URL_ENCODED_PASSWORD>@<DB_HOST>:5432/erp_platform
```

The Hostinger endpoint configured by the Agraz deployment scripts is `88.222.242.192` (SSH account `root`). Do not assume PostgreSQL is publicly reachable at that IP; use loopback when the application runs on the VPS, or a secured SSH tunnel for local access. Create a database role and credential separately before configuring an application URL.

Use the reusable PowerShell script from the repository root:

```powershell
.\scripts\Backup-Restore-ERPDatabase.ps1 -Mode Backup
.\scripts\Backup-Restore-ERPDatabase.ps1 -Mode Restore -BackupFile "D:\backups\erp_platform_<timestamp>.dump"
```

Backup reads the local `DATABASE_URL` and writes a validated custom-format dump under `D:\backups`. Restore requires the configured SSH key and refuses to overwrite an existing VPS database; it creates and restores only when `erp_platform` is absent. If a restore fails after database creation, inspect the new database before deciding whether to remove it.

<!-- when creating new feature/product refer this -->
Work on [PRODUCT / FEATURE / PAGE].

Before changing code, inspect the existing shared core and the relevant product patterns. Reuse the established shared components and conventions; don’t duplicate core functionality or assume a feature is globally applied just because a shared implementation exists.

Use shared core features where applicable: user management, shortcuts, menu management, printer master, printer design, UI styling, and report grids. Keep fonts, colors, controls, and grid sizing consistent with the shared design system. For reports, use the shared grid with 10 rows by default, pagination, column sorting and filtering, and the supported column resizing/reordering and grid resizing.

Preserve existing behavior, data handling, permissions, and product-specific workflows. Don’t replace editable transaction tables with report grids. For new products or features, follow the repository’s standard structure and naming.

First identify what already uses the shared core and what this task needs. Then implement only the requested scope, update related tests/docs, and run the relevant checks. Report exactly what changed, what you verified, and any remaining gaps. Don’t claim project-wide consistency unless you checked every relevant page.


Yes—there’s a shared grid foundation in ErpDataGrid.tsx and shared styling in erp-design-system.css, but not every report uses them yet.

Prompt: “Audit every product and report page. List which grids already use the shared system and which don’t. Then migrate the remaining report grids without changing transaction/editor tables. Verify default 10-row pagination, sorting, filtering, resizing, and printing page by page. Don’t claim completion until every report is checked.”



To create shortcut in chrome

Right-click the desktop → New → Shortcut.
Location: http://192.168.1.55:8030
"C:\Users\ADMIN\AppData\Local\Google\Chrome\Application\chrome.exe" http://192.168.1.55:8030


# ERP Platform

From the repo root (`erp_hub`). Password for every product is `admin123`.

