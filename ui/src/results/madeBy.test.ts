import { describe, expect, it } from "vitest";
import type { MadeBy } from "../api/types";
import { otherBuildText, unlikeBuildsText } from "./madeBy";

const made = (change: Partial<MadeBy> = {}) => ({
  made_by: { product_version: "0.2.0a3", code_sha256: "a", this_build: true, ...change },
});
const older = made({ product_version: "0.2.0a2", code_sha256: null, this_build: false });

describe("a run that another build made (issue 1137)", () => {
  it("says so with the version it records", () => {
    expect(otherBuildText(older)).toContain("Another build of Ithax (0.2.0a2) made this run");
    const bare = made({ product_version: null, this_build: false });
    expect(otherBuildText(bare)).toContain("Another build of Ithax made this run");
  });

  it("is not told of a run of this build, or by a service that does not say", () => {
    expect(otherBuildText(made())).toBeNull();
    expect(otherBuildText({})).toBeNull();
  });

  it("is told of two runs unless one build made both", () => {
    const another = made({ code_sha256: "b", this_build: false });
    expect(unlikeBuildsText(made(), made())).toBeNull();
    expect(unlikeBuildsText(another, another)).toBeNull();
    expect(unlikeBuildsText(made(), {})).toBeNull();
    for (const two of [another, older]) expect(unlikeBuildsText(made(), two)).not.toBeNull();
    expect(unlikeBuildsText(older, older)).not.toBeNull();
  });
});
