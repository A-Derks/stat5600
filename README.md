# STAT 5600 Final Project: Sunspot forecasting

An analysis of whether recent sunspot history predicts the next calendar month's mean daily total sunspot number. The application forecasts November 2026 using observations dated through October 31, 2026.

## Repository structure

- `sunspot_forecasting.ipynb`: main project notebook
- `data/raw/SN_d_tot_V2.0.csv`: SILSO raw dataset
- `outputs/`: generated figures, score tables, forecasts, and analysis settings

The helper functions are defined inside the notebook; no `src` folder is required.

## Install requirements

```bash
python -m pip install -r requirements.txt
```



## Rerun and output files

Open the notebook with the repository root as the working folder, restart the Python kernel,
and run all cells in order. The setup creates `outputs/` if it is missing. Repeated runs
overwrite every CSV, JSON, and PNG that the notebook generates, using the same filenames.
Unrelated files and artifacts from older notebook versions are left in place.
