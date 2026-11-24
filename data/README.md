# SILSO daily total sunspot number, version 2.0

**Attribution:** Source: WDC-SILSO, Royal Observatory of Belgium, Brussels. DOI: https://doi.org/10.24414/qnza-ac80.

**License:** [Creative Commons Attribution–NonCommercial 4.0 International](https://creativecommons.org/licenses/by-nc/4.0/). The raw snapshot is redistributed unchanged with attribution for this class project. Derived monthly values, forecasts, and figures are transformations described in the notebook. Nothing implies endorsement by SILSO. Keep the attribution and applicable noncommercial terms with redistributed data and derived material.

## Exact snapshot used

- File: `raw/SN_d_tot_V2.0.csv`
- Coverage: 1818-01-01 through 2026-10-31.
- Rows: 76,275 daily observations, eight columns, no header.
- Separator: semicolon.
- SHA-256: `28525cc0adeb43200dc8b5fd858d184cd56f669834a3701b6c34b588ae12fe51`
- Provenance: supplied by the student in the Final project folder. Original download timestamp unknown. Documentation checked on 2026-11-24. No live data download was substituted for the supplied snapshot.

## Access instructions

1. Open [SILSO's data page](https://www.sidc.be/SILSO/datafiles).
2. Under **Total sunspot number**, choose the **CSV** link beside **Daily total sunspot number**.
3. The direct download is [SN_d_tot_V2.0.csv](https://www.sidc.be/SILSO/DATA/SN_d_tot_V2.0.csv).
4. Save the file without adding headers or changing separators. The [daily-file documentation](https://www.sidc.be/SILSO/infosndtot) explains all fields.

The live file changes as months are added and historical data are revised. Downloading it now does not guarantee the historical bytes or original publication vintage. Use the included snapshot for exact reproduction. The notebook checks its checksum and rejects replacements by default. A new snapshot requires a documented new analysis, a new checksum, and a deliberate evaluation design; do not silently replace the data.

## Columns, in order

| Field | Meaning |
|---|---|
| Year | Gregorian year |
| Month | Gregorian month |
| Day | Day of month |
| Decimal year | Fractional-year date |
| Sunspot number | Daily international total sunspot-number index |
| Standard deviation | Dispersion of contributing station values |
| Number of observations | Observations contributing to the daily estimate |
| Definitive/provisional flag | 1 = definitive; 0 = provisional |

Missing numeric values are encoded as −1. Genuine zero activity is valid. Provisional values may be revised. The station dispersion is not a forecast-error standard deviation. Only dated sunspot history is used to construct predictive features; station counts and quality flags are excluded.

The analysis converts missing sentinels to missing values and averages daily sunspot numbers only for complete calendar months. Predictive summaries use full trailing daily windows, never future or centered windows. Raw data remain untouched.
