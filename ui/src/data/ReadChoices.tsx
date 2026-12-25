/**
 * How a picked file is read, as choices to read it again (issue 260): a CSV's encoding and
 * delimiter, a workbook's worksheet. The Data screen and a calculator filled from a file
 * (issue 951) use them.
 */
import { type ChangeEvent, type Ref, useId } from "react";
import type { ApiResult } from "../api/client";
import type { ReadAs } from "../api/types";
import { lock } from "../canvas/busy";
import { DELIMITERS, ENCODINGS } from "./readAs";

/** Whether a picked file is a CSV, which can be read with an encoding and a delimiter. */
export function isCsv(name: string): boolean {
  return name.toLowerCase().endsWith(".csv");
}

/** Whether a picked file is a workbook, which can be read from another worksheet. */
export function isWorkbook(name: string): boolean {
  return name.toLowerCase().endsWith(".xlsx");
}

/** The largest data file the service takes (spec 3; `MAX_FILE_BYTES` in `data_files.py`). */
const MAX_FILE_BYTES = 64 * 2 ** 20;

/**
 * Whether the refused import of `picked` can be read again another way: a file of at most
 * `MAX_FILE_BYTES` that is a CSV whose content was refused (E189 at /file), or a workbook
 * whose refusal names its worksheets (E189 at /file for a workbook of more than one, E184
 * at /sheet for a worksheet it lacks; spec 3). A refused name, project, request or size is
 * not about how the bytes are read, so no other choice changes it. The one rule for the
 * offer (reviews of pull request 488).
 */
export function readsAnotherWay(result: ApiResult<unknown>, picked: File): boolean {
  if (picked.size > MAX_FILE_BYTES || result.kind !== "refused") return false;
  if (isWorkbook(picked.name)) return (result.sheets?.length ?? 0) > 0;
  return (
    isCsv(picked.name) &&
    result.error.code === "E189" &&
    result.issues.some((item) => item.path === "/file")
  );
}

/**
 * Which worksheet of a workbook is read (issue 260), from `sheets`; choosing another reads
 * the file again. A worksheet sent that the workbook lacks shows as no choice.
 */
export function SheetChoice({
  legend,
  hint,
  selectRef,
  sheets,
  value,
  busy,
  onChange,
}: {
  legend: string;
  hint: string;
  selectRef?: Ref<HTMLSelectElement>;
  sheets: readonly string[];
  value: string | undefined;
  busy: boolean;
  onChange: (change: ReadAs) => void;
}) {
  const id = useId();
  const known = value !== undefined && sheets.includes(value);
  return (
    <fieldset className="read-as">
      <legend className="heading">{legend}</legend>
      <div className="panel-field">
        <label htmlFor={`${id}-sheet`} className="field-label">
          Worksheet
        </label>
        <select
          ref={selectRef}
          id={`${id}-sheet`}
          value={known ? value : ""}
          {...lock(false, busy)}
          onChange={(event) => {
            if (!busy && event.target.value !== "") onChange({ sheet: event.target.value });
          }}
        >
          {known ? null : <option value="">Choose a worksheet</option>}
          {sheets.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </div>
      <p className="hint">{hint}</p>
    </fieldset>
  );
}

/**
 * How a CSV is read (issue 260): its encoding and its delimiter, each as the service read
 * it, or "Found by the service" before any is chosen. Choosing one reads the file again.
 * A wrong single-byte encoding gives wrong letters, not an error, so the choice sits beside
 * the preview, where they show.
 */
export function ReadAsChoice({
  legend,
  hint,
  encodingRef,
  value,
  busy,
  onChange,
}: {
  legend: string;
  hint: string;
  encodingRef?: Ref<HTMLSelectElement>;
  value: ReadAs;
  busy: boolean;
  onChange: (change: ReadAs) => void;
}) {
  const id = useId();
  const choose = (kind: keyof ReadAs) => (event: ChangeEvent<HTMLSelectElement>) => {
    if (!busy && event.target.value !== "") onChange({ [kind]: event.target.value });
  };
  return (
    <fieldset className="read-as">
      <legend className="heading">{legend}</legend>
      <div className="panel-field">
        <label htmlFor={`${id}-encoding`} className="field-label">
          Encoding
        </label>
        <select
          ref={encodingRef}
          id={`${id}-encoding`}
          value={value.encoding ?? ""}
          {...lock(false, busy)}
          onChange={choose("encoding")}
        >
          {value.encoding === undefined ? <option value="">Found by the service</option> : null}
          {ENCODINGS.map(([code, words]) => (
            <option key={code} value={code}>
              {words}
            </option>
          ))}
        </select>
      </div>
      <div className="panel-field">
        <label htmlFor={`${id}-delimiter`} className="field-label">
          Delimiter
        </label>
        <select
          id={`${id}-delimiter`}
          value={value.delimiter ?? ""}
          {...lock(false, busy)}
          onChange={choose("delimiter")}
        >
          {value.delimiter === undefined ? <option value="">Found by the service</option> : null}
          {DELIMITERS.map(([code, words]) => (
            <option key={code} value={code}>
              {words}
            </option>
          ))}
        </select>
      </div>
      <p className="hint">{hint}</p>
    </fieldset>
  );
}
