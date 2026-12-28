/** What is said of a run that another build of Ithax made (spec 3 "Results"; issue 1137). */
import type { SummaryBody } from "../api/types";

type Made = Pick<SummaryBody, "made_by">;

/** "Another build of Ithax (0.2.0a2) made this run, ...", or `null` for a run of this build. */
export function otherBuildText({ made_by: made }: Made): string | null {
  if (made === undefined || made.this_build) return null;
  const version = made.product_version === null ? "" : ` (${made.product_version})`;
  return `Another build of Ithax${version} made this run, and builds can count differently. Run it again for the numbers of this one.`;
}

/** What to say of two runs side by side that were not made by one build. */
export function unlikeBuildsText(one: Made, two: Made): string | null {
  const [first, second] = [one.made_by, two.made_by];
  if (first === undefined || second === undefined) return null;
  if (first.this_build && second.this_build) return null;
  // Two runs that record no code may be of two builds as well.
  if (first.code_sha256 !== null && first.code_sha256 === second.code_sha256) return null;
  return "The runs are not known to be of one build of Ithax, and builds can count differently, so a difference may not come from the models. Run both again in this one to be sure.";
}
