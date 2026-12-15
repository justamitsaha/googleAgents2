# Stock vs Demand Diagnosis Thresholds
- **STOCK_PROBLEM**: All top-5 declining SKUs have `on_hand <= 15` or `OUT_OF_STOCK` / `CRITICAL_LOW`.
- **DEMAND_PROBLEM**: All top-5 declining SKUs have `HEALTHY` inventory above reorder point.
- **MIXED_PROBLEM**: Combination of stockouts and healthy-stock declines.
