/** The fields for a place and a size, which say in numbers what a drag does. */

import { useId, useState } from "react";
import type { Box } from "./graph/box";
import { readNumber } from "./model";
import { CommitInput } from "./SettingFields";
import type { FieldName } from "./waiting";

function Pair<Name extends string>({
  words,
  names,
  fieldOf,
  numberOf,
  readOnly,
  isRight,
  need,
  keeps,
  onCommit,
}: {
  words: string;
  names: readonly Name[];
  fieldOf: (name: Name) => string;
  numberOf: (name: Name) => number | undefined;
  readOnly: boolean;
  /** Whether a number can be one of these. */
  isRight: (value: number) => boolean;
  /** What to type, told when something else was. */
  need: string;
  /** The field of one of them, in a notice. */
  keeps: (name: Name) => FieldName;
  onCommit: (name: Name, text: string) => boolean;
}) {
  const id = useId();
  const [wrong, setWrong] = useState<{ name: Name; shown: string } | null>(null);
  // The words are of what was typed: they go once the place changes or something else is typed.
  const shown = names.map(numberOf).join();
  if (wrong !== null && wrong.shown !== shown) setWrong(null);
  const wrongName = wrong?.shown === shown ? wrong.name : null;
  /** Text that is no such number is not sent: the box shows what is saved, and why. */
  const commit = (name: Name, text: string) => {
    const value = readNumber(text);
    const isFit = typeof value === "number" && isRight(value);
    setWrong(isFit ? null : { name, shown });
    return isFit && onCommit(name, text);
  };
  return (
    <fieldset
      className="group"
      onInput={() => setWrong(null)}
      onKeyDown={({ key }) => {
        if (key === "Escape") setWrong(null);
      }}
    >
      <legend className="field-label">{words}</legend>
      <div className="panel-pair">
        {names.map((name) => (
          <div className="panel-field" key={name}>
            <label htmlFor={fieldOf(name)} className="field-label">
              {name}
            </label>
            <CommitInput
              id={fieldOf(name)}
              keeps={keeps(name)}
              value={String(numberOf(name) ?? "")}
              readOnly={readOnly}
              {...(wrongName === name ? { invalid: true, describedBy: id } : {})}
              onCommit={(text) => commit(name, text)}
            />
          </div>
        ))}
      </div>
      {wrongName === null ? null : (
        <p className="field-issue error" id={id} role="alert">
          {need}
        </p>
      )}
    </fieldset>
  );
}

export function PlaceFields({
  words,
  at,
  nth,
  ...rest
}: {
  words: string;
  at: Box | undefined;
  /** Which of the item's places it is. */
  nth: number;
  readOnly: boolean;
  keeps: (axis: "x" | "y") => FieldName;
  onCommit: (axis: "x" | "y", text: string) => boolean;
}) {
  return (
    <Pair
      words={words}
      names={["x", "y"]}
      fieldOf={(axis) => (nth === 0 ? `block-${axis}` : `block-${axis}-${nth}`)}
      numberOf={(axis) => at?.[axis]}
      isRight={() => true}
      need="Type a number: the place stays as it was."
      {...rest}
    />
  );
}

export function SizeFields({
  box,
  ...rest
}: {
  box: Box | undefined;
  readOnly: boolean;
  keeps: (side: "width" | "height") => FieldName;
  onCommit: (side: "width" | "height", text: string) => boolean;
}) {
  return (
    <Pair
      words="Size"
      names={["width", "height"]}
      fieldOf={(side) => `block-${side}`}
      numberOf={(side) => box?.[side]}
      isRight={(value) => value > 0}
      need="Type a number above 0: the size stays as it was."
      {...rest}
    />
  );
}
