/** `useFileDraft`: a file's draft lives until that file is listed anew by another action. */
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useFileDraft } from "./fileDraft";

describe("useFileDraft", () => {
  it("keeps a draft until its file is listed anew, and drops it on demand", () => {
    const { result } = renderHook(() => useFileDraft<number>());
    act(() => result.current.keep("a.csv", 1));
    expect(result.current.draft).toEqual({ file: "a.csv", value: 1 });
    // Another file's listing leaves it.
    act(() => result.current.listed("b.csv"));
    expect(result.current.draft?.value).toBe(1);
    act(() => result.current.listed("a.csv"));
    expect(result.current.draft).toBeNull();
    act(() => result.current.keep("b.csv", 2));
    act(() => result.current.drop());
    expect(result.current.draft).toBeNull();
  });

  it("keeps a draft through a new listing only while the listing bears it out", () => {
    const { result } = renderHook(() => useFileDraft<number>());
    act(() => result.current.keep("a.csv", 1));
    act(() => result.current.relisted((file, value) => file === "a.csv" && value === 1));
    expect(result.current.draft?.value).toBe(1);
    act(() => result.current.relisted(() => false));
    expect(result.current.draft).toBeNull();
  });
});
