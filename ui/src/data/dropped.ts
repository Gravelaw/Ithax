/**
 * What the Data screen takes of a drop (issue 715): one file of a type the service reads. The
 * file picker offers only those; a drop can hold anything, so it is answered in words before
 * anything is sent.
 */
import { counted } from "../components/counts";

/** The names' endings the service imports (spec 3 `POST .../data`). */
export const FILE_TYPES: readonly string[] = [".csv", ".xlsx", ".parquet"];

/** Why these dropped files, or folders, are not imported; `null` when they are. */
export function dropRefusal(
  files: readonly Pick<File, "name">[],
  folders: readonly string[] = [],
): string | null {
  const [folder] = folders;
  if (folder !== undefined) {
    return `Nothing was imported: ${folder} is a folder. Drop one file at a time.`;
  }
  const [file, second] = files;
  if (file === undefined) return null;
  if (second !== undefined) {
    return `Nothing was imported: ${counted(files.length)} files were dropped. Drop one file at a time.`;
  }
  const name = file.name.toLowerCase();
  if (FILE_TYPES.some((type) => name.endsWith(type))) return null;
  return `${file.name} was not imported: it is not a CSV, Excel (.xlsx) or Parquet file.`;
}
