# Shared-engine notebook

`Interbank_Intercompany_Workflow.ipynb` is an explanatory walkthrough of the same Python engine used by FastAPI. The canonical matching implementation is now `backend/app/engine/`, rather than duplicated notebook functions. `workflow_cells.py` configures inputs and calls that engine.

From the repository root:

```powershell
./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r notebooks/requirements.txt
./.venv/Scripts/python.exe notebooks/build_notebook.py
./.venv/Scripts/python.exe notebooks/finish_suggestions.py
```

Edit company/folder/date settings in `workflow_cells.py`, then rebuild before execution. `execute_notebook.py` checks both driver and shared-engine hashes before running all cells. `audit_pipeline.py` verifies the saved notebook, current input hashes, every candidate, accepted counterpart reuse, and the original real-data baseline when that local artifact is present.

The notebook retains explanations, coverage tables, a result preview, shared-engine regression checks and two plain Excel sheets. It writes a fresh run folder under `excel_pilot/output/notebook_runs/`; an executed notebook and HTML preview are under `excel_pilot/output/notebook/`. `finish_suggestions.py` refreshes `NGASW_Review_With_Suggestions.xlsx` after auditing.

Description bank references constrain both sides. Exact opposite cents and inclusive +/-2 days are mandatory. Historical miscoding is flagged separately; score is not an acceptance gate. Uncertain valid counterparts are suggestions. Known-account/missing-entry rows keep unknown date/description/amount blank. Unclassifiable transfers remain in `result.unclassified` and the run artifact. No posting approvals occur.

Earlier `*_source.py` files remain historical authoring artifacts and are not imported by the notebook or API. Do not copy their definitions back into the active engine. API runs consume uploaded batches exclusively and do not read these local default folders.
