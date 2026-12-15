# Absolute vs Relative Comparisons & Agreement Metrics

## 1. Absolute Ratings vs Relative Comparisons (SxS)
| Dimension | Absolute Ratings | Relative Comparisons (SxS) |
|---|---|---|
| Quality signal | Measures true standalone quality | Preference only (winner can still be wrong/unsafe; ties give no insight) |
| Cognitive load & agreement | Higher cognitive load; lower agreement without tight rubrics | Low cognitive load; higher inter-rater agreement |
| Reusability & version scope | Reusable long-term; works on single initial build | Transient & version-coupled; needs >= 2 builds |

## 2. Inter-Annotator Agreement & Autorater Calibration
- **Percent agreement** misleads on skewed labels because it ignores chance agreement.
- **Cohen's Kappa ($\kappa$)**: Chance-corrected agreement for two raters: $\kappa = (p_o - p_e) / (1 - p_e)$.
- **Krippendorff's Alpha ($\alpha$)**: Gold-standard metric supporting 3+ raters, missing labels, and categorical or interval scales.
- **Dual role of human data**: **(1)** Production launch validation gateway and **(2)** ongoing calibration/auditing of AI **autoraters** to prevent judge drift.
