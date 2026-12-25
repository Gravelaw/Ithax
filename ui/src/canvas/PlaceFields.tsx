/** The fields for a place and a size, which say in numbers what a drag does. */
import type { Box } from "./graph/box";
import { CommitInput } from "./SettingFields";

function Pair<Name extends string>({
  words,
  names,
  fieldOf,
  numberOf,
  readOnly,
  onCommit,
}: {
  words: string;
  names: readonly Name[];
  fieldOf: (name: Name) => string;
  numberOf: (name: Name) => number | undefined;
  readOnly: boolean;
  onCommit: (name: Name, text: string) => void;
}) {
  return (
    <fieldset className="group">
      <legend className="field-label">{words}</legend>
      <div className="panel-pair">
        {names.map((name) => (
          <div className="panel-field" key={name}>
            <label htmlFor={fieldOf(name)} className="field-label">
              {name}
            </label>
            <CommitInput
              id={fieldOf(name)}
              value={String(numberOf(name) ?? "")}
              readOnly={readOnly}
              onCommit={(text) => onCommit(name, text)}
            />
          </div>
        ))}
      </div>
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
  onCommit: (axis: "x" | "y", text: string) => void;
}) {
  return (
    <Pair
      words={words}
      names={["x", "y"]}
      fieldOf={(axis) => (nth === 0 ? `block-${axis}` : `block-${axis}-${nth}`)}
      numberOf={(axis) => at?.[axis]}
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
  onCommit: (side: "width" | "height", text: string) => void;
}) {
  return (
    <Pair
      words="Size"
      names={["width", "height"]}
      fieldOf={(side) => `block-${side}`}
      numberOf={(side) => box?.[side]}
      {...rest}
    />
  );
}
