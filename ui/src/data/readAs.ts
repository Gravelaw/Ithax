/**
 * How a CSV is read (spec 3 "Endpoints", the data notes; issue 260): the encodings and
 * delimiters `POST .../data` takes, in plain words for the Data screen's "Read as" choice.
 * A byte order mark decides the encoding whatever is chosen; without a choice the service
 * reads UTF-8 and finds the delimiter, and its answer says which it used.
 */

/** The encodings, as the service names them, with their names in words. */
export const ENCODINGS: readonly (readonly [string, string])[] = [
  ["utf-8", "UTF-8"],
  ["utf-16-le", "UTF-16, little-endian"],
  ["utf-16-be", "UTF-16, big-endian"],
  ["windows-1252", "Windows-1252 (Excel on Windows, Western Europe)"],
  ["iso-8859-1", "ISO-8859-1 (Latin-1)"],
  ["iso-8859-15", "ISO-8859-15 (Latin-9, with €)"],
  ["shift_jis", "Shift JIS (Japanese)"],
  ["gb18030", "GB 18030 (Chinese)"],
];

/** The delimiters, with their names in words. */
export const DELIMITERS: readonly (readonly [string, string])[] = [
  [",", "Comma"],
  [";", "Semicolon"],
  ["\t", "Tab"],
  ["|", "Vertical bar"],
];
