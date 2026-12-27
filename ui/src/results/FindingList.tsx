/** Findings as Results lists them: the rule in plain words, the option where there are several,
 * and the text (issues 94, 595). */
import type { Finding, Summary } from "../api/types";
import { findingText, ruleName } from "./report";
import { scenariosOf } from "./summary";

export function FindingList({
  labelledBy,
  shown,
  summary,
  findings,
}: {
  labelledBy: string;
  shown: readonly Finding[];
  summary: Summary;
  /** All of the run's, of which one may say what another need not. */
  findings: readonly Finding[];
}) {
  if (shown.length === 0) return null;
  const hasOptions = scenariosOf(summary).length > 1;
  return (
    <ul className="findings" aria-labelledby={labelledBy}>
      {shown.map((finding, index) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: findings are in the rules' order
        <li key={index} className={`finding finding-${finding.severity}`}>
          <span className="finding-rule">{ruleName(finding.rule)}</span>
          {hasOptions && finding.scenario !== null ? (
            <span className="finding-option">Option {finding.scenario}</span>
          ) : null}
          <span>{findingText(finding, findings)}</span>
        </li>
      ))}
    </ul>
  );
}
