/**
 * The PDF report's fonts for the tests, read from the package's files on disk (the page
 * fetches the same files from the bundle; issue 270).
 */
import { type Fetch, loadReportFonts, type ReportFonts } from "../results/font";
import { fromDisk } from "./fontFiles";

export function reportFonts(): Promise<ReportFonts> {
  return loadReportFonts(fromDisk satisfies Fetch);
}
