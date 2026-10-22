# Interbank and intercompany notebook

Open **Interbank_Intercompany_Workflow.ipynb** in a Jupyter-compatible editor using the project `.venv` kernel. The notebook contains the full loader, validation, matching, decision application and Excel exporter; it does not call the older scripts.

From Windows CMD in the project root:

```cmd
.venv\Scripts\python.exe -m pip install -r notebooks\requirements.txt
.venv\Scripts\python.exe -m ipykernel install --user --name qbo-intercompany --display-name "QBO Intercompany"
```

Edit **Parameters**, then Restart Kernel → Run All. Defaults process NGASW first against the supplied four-company raw exports. Directories or individual CSV/XLSX/XLS files can be configured. Explicit account/type/currency overrides are supported. Only raw inputs belong in these paths.

Output is placed in a fresh `excel_pilot/output/notebook_runs/run_...` directory. Review Decision dropdowns in Excel, save a separate copy, set `REVIEWED_DECISIONS_FILE`, and rerun. Excel is a snapshot and does not recalculate the notebook workflow while being edited. No decisions are approved automatically, and no QBO actions occur.

The clean notebook has no real-data outputs. An executed copy and HTML preview are delivered under `excel_pilot/output/notebook/`, which is excluded from source control. These files contain actual run results and should stay local.

`workflow_cells.py` and `build_notebook.py` are authoring sources. They are not runtime dependencies of the delivered notebook. To regenerate its clean source, run `.venv\Scripts\python.exe notebooks\build_notebook.py`.
