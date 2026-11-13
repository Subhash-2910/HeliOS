/** Risk ramp bands (§6.1): gold below 0.30, ember below 0.70, danger above. */

export const RISK_THRESHOLDS = { mid: 0.3, high: 0.7 } as const;

export type RiskBand = "low" | "mid" | "high";

export const RISK_BANDS: readonly RiskBand[] = ["low", "mid", "high"];

export function riskBand(score: number): RiskBand {
  if (score >= RISK_THRESHOLDS.high) return "high";
  if (score >= RISK_THRESHOLDS.mid) return "mid";
  return "low";
}

export const RISK_BAND_LABEL: Record<RiskBand, string> = {
  low: "low",
  mid: "review",
  high: "high",
};

/** CSS colour for a band, from the tokens. */
export const RISK_BAND_VAR: Record<RiskBand, string> = {
  low: "var(--risk-low)",
  mid: "var(--risk-mid)",
  high: "var(--risk-high)",
};
