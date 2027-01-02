/**
 * The comparison behind the review of an outside change (spec 3 "Canvas behaviour",
 * External edits; `docs/design/canvas-interactions.md` "Reviewing an outside change"):
 * the baseline against the model shown, item by item by stable id.
 */

import { describe, expect, it } from "vitest";
import renameCases from "../../../tests/fixtures/rename_cases.json";
import type { Edit, Model, Rename } from "../api/types";
import componentTypes from "../test/component-types.json";
import { coffeeShop } from "../test/fakeModel";
import {
  absorb,
  adopt,
  adoptRename,
  type Change,
  changeKind,
  changesBetween,
  describeChange,
  fieldChanges,
  fieldName,
  putItem,
  type RenameTypes,
  renameBackEdits,
  renamedItem,
  renamedModel,
  restore,
  reviewChanges,
  sameValue,
} from "./review";
import { composedRenames } from "./told";

function edited(change: (model: Model) => void, from: Model = coffeeShop()): Model {
  const copy = structuredClone(from);
  change(copy);
  return copy;
}

/** The process types `GET /v1/schema` serves, which the review reads a rename from. */
const TYPES: RenameTypes = componentTypes;

/** `tests/fixtures/rename_cases.json`: the service's renames, with the types they read. */
interface RenameCase {
  name: string;
  old: string;
  new: string;
  before: Model;
  after: Model;
}
const CASES = renameCases.cases as unknown as RenameCase[];
const PARAMETERS = renameCases.parameters as unknown as RenameCase[];
/** A rename and other changes to what it renamed, in one write. */
interface EditedCase {
  name: string;
  renames: Rename[];
  before: Model;
  after: Model;
  reject: Edit[];
}
const EDITED = renameCases.edited as unknown as EditedCase[];
const CASE_TYPES = renameCases.types as unknown as RenameTypes;

const till = (model: Model) => model.components?.find((item) => item.id === "till");

/** Every change restored one by one: the baseline back, item by item. */
function rejectedAll(model: Model, changes: Change[]): Model {
  return changes.reduce(restore, model);
}

describe("sameValue", () => {
  it("ignores key order but not list order, and tells absent from null", () => {
    expect(sameValue({ a: 1, b: [1, 2] }, { b: [1, 2], a: 1 })).toBe(true);
    expect(sameValue([1, 2], [2, 1])).toBe(false);
    expect(sameValue({ a: undefined }, {})).toBe(false);
    expect(sameValue(undefined, null)).toBe(false);
    expect(sameValue(1, "1")).toBe(false);
  });

  it("counts the order in which an assign block calculates, which its results follow", () => {
    const block = (set: Record<string, string>) => ({ id: "m", type: "assign", params: { set } });
    const [was, now] = [block({ a: "b + 1", b: "2" }), block({ b: "2", a: "b + 1" })];
    expect(sameValue(was, now)).toBe(false);
    expect(sameValue({ ...was, type: "x" }, { ...now, type: "x" })).toBe(true);
    expect(fieldChanges(was, now)).toEqual([
      { path: "/params/set", before: was.params.set, after: now.params.set },
    ]);
    const rows = [{ b: "2" }, { b: "3", a: "b + 1" }, { b: "2", a: "b + 1", c: "1" }];
    for (const set of [...rows, { a: "b + 1" }])
      expect(fieldChanges(was, block(set as Record<string, string>))).toEqual([
        { path: "/params/set", before: was.params.set, after: set },
      ]);
    expect(
      fieldChanges(was, block({ a: "b + 1", b: "3", c: "1" })).map(({ path }) => path),
    ).toEqual(["/params/set/b", "/params/set/c"]);
    expect(fieldChanges(was, { ...was, params: {} }).map(({ path }) => path)).toEqual([
      "/params/set",
    ]);
    const [change] = changesBetween({ components: [was] }, { components: [now] });
    if (change === undefined) throw new Error("no change");
    const back = restore({ components: [now] }, change) as { components: (typeof was)[] };
    expect(Object.keys(back.components[0]?.params.set ?? {})).toEqual(["a", "b"]);
  });
});

describe("changesBetween compares item by item", () => {
  it("finds nothing between equal models, whatever the key or list order", () => {
    const after = edited((model) => {
      model.components?.reverse();
      model.connections?.reverse();
    });
    expect(changesBetween(coffeeShop(), after)).toEqual([]);
  });

  it("marks components, connections, parameters and experiments added, changed or removed", () => {
    const after = edited((model) => {
      const found = till(model);
      if (found) found.params.capacity = 2;
      model.components?.push({ id: "queue_1", type: "queue", params: {} });
      model.components = model.components?.filter((item) => item.id !== "exit");
      model.connections = [{ from: "arrivals.out", to: "queue_1.in" }];
      model.parameters = { staff: { value: 2, type: "integer" } };
      model.experiments?.push({ id: "long", length: "40 h" });
    });
    // In the order of the model's keys (parameters come first), then of the items.
    expect(changesBetween(coffeeShop(), after).map((item) => [item.key, changeKind(item)])).toEqual(
      [
        ["map:parameters:staff", "added"],
        ["map:parameters:tills", "removed"],
        ["list:components:till", "changed"],
        ["list:components:queue_1", "added"],
        ["list:components:exit", "removed"],
        ["list:connections:arrivals.out", "changed"],
        ["list:connections:till.out", "removed"],
        ["list:experiments:long", "added"],
      ],
    );
  });

  it("takes any other top-level key, and a list without distinct ids, as one item", () => {
    const after = edited((model) => {
      model.meta = { name: "Cafe" };
      model.components?.push({ id: "till", type: "server", params: {} });
    });
    expect(changesBetween(coffeeShop(), after).map((item) => item.key)).toEqual([
      "top:meta",
      "top:components",
    ]);
  });

  it("takes a rename as a removal and an addition", () => {
    const after = edited((model) => {
      const found = till(model);
      if (found) found.id = "counter";
    });
    expect(changesBetween(coffeeShop(), after).map((item) => [item.key, changeKind(item)])).toEqual(
      [
        ["list:components:counter", "added"],
        ["list:components:till", "removed"],
      ],
    );
  });

  it("compares an optimization model's variables, constraints and objective", () => {
    const before: Model = {
      format_version: "0.1",
      meta: { name: "Mix" },
      domain: "optimization",
      variables: [{ id: "chairs", type: "continuous", lower: 0 }],
      objective: { sense: "maximize", linear: { chairs: 45 } },
      constraints: [{ id: "wood", linear: { chairs: 5 }, op: "<=", rhs: 400 }],
    };
    const after = edited((model) => {
      (model.variables as unknown[]).push({ id: "tables", type: "continuous" });
      (model.objective as { linear: Record<string, number> }).linear.tables = 80;
      model.constraints = [];
    }, before);
    expect(changesBetween(before, after).map((item) => item.key)).toEqual([
      "list:variables:tables",
      "top:objective",
      "list:constraints:wood",
    ]);
  });
});

describe("Reject and Accept move one item", () => {
  it("compares a chain's models one by one, and its links as one item", () => {
    const chain = {
      domain: "chain",
      models: [{ id: "training", experiment: "base" }, { id: "shop" }],
      links: [{ unit: "min" }],
    };
    const after = {
      ...chain,
      models: [{ id: "training", experiment: "long" }, { id: "shop" }],
      links: [{ unit: "h" }],
    };
    const changes = changesBetween(chain, after);
    expect(changes.map((item) => describeChange(item, "chain"))).toEqual([
      "Changed: model training (experiment: base → long)",
      'Changed: link (value: [{"unit":"min"}] → [{"unit":"h"}])',
    ]);
    expect(restore(after, changes[0] as Change)).toEqual({ ...after, models: chain.models });
  });

  it("restores a changed, an added and a removed component, and a removed connection", () => {
    const before = coffeeShop();
    const after = edited((model) => {
      const found = till(model);
      if (found) found.params.capacity = 2;
      model.components?.push({ id: "queue_1", type: "queue", params: {} });
      model.components = model.components?.filter((item) => item.id !== "arrivals");
      model.connections = model.connections?.filter((item) => item.from !== "arrivals.out");
    });
    const changes = changesBetween(before, after);
    // A removed item goes back to its place in its list.
    expect(rejectedAll(after, changes).components).toEqual(before.components);
    expect(changesBetween(before, rejectedAll(after, changes))).toEqual([]);
    const tillBack = restore(after, changes[0] as Change);
    expect(till(tillBack)?.params.capacity).toEqual({ $param: "tills" });
    expect(tillBack.components?.some((item) => item.id === "queue_1")).toBe(true);
  });

  it("restores a parameter, a top-level key and a removed top-level key", () => {
    const before = coffeeShop();
    const after = edited((model) => {
      delete model.parameters;
      model.meta = { name: "Cafe" };
      delete model.run;
    });
    expect(rejectedAll(after, changesBetween(before, after))).toEqual(before);
  });

  it("accepts by taking the item as shown into the baseline", () => {
    const before = coffeeShop();
    const after = edited((model) => {
      const found = till(model);
      if (found) found.params.capacity = 2;
      model.meta = { name: "Cafe" };
    });
    const [meta, tillChange] = changesBetween(before, after);
    const baseline = adopt(before, tillChange as Change);
    expect(changesBetween(baseline, after).map((item) => item.key)).toEqual([meta?.key]);
  });

  it("folds the user's own write into the baseline, so it is never marked", () => {
    const baseline = coffeeShop();
    const shown = edited((model) => {
      model.meta = { name: "Cafe" };
    });
    const mine = edited((model) => {
      const found = till(model);
      if (found) found.label = "Till";
      model.components?.push({ id: "queue_9", type: "queue", params: {} });
    }, shown);
    const folded = absorb(baseline, shown, mine);
    expect(changesBetween(folded, mine).map((item) => item.key)).toEqual(["top:meta"]);
  });
});

describe("names a model holds that Object.prototype also has (review of PR #46)", () => {
  const names = ["constructor", "__proto__", "toString", "hasOwnProperty"];

  it("marks parameters with those names added, and rejects and accepts them", () => {
    const before = coffeeShop();
    const after = structuredClone(before);
    after.parameters = JSON.parse(
      `{${names.map((name) => `"${name}": {"value": 1, "type": "integer"}`).join(",")}}`,
    );
    const changes = changesBetween(before, after);
    expect(changes.map((item) => [item.key, changeKind(item)])).toEqual([
      ...names.map((name) => [`map:parameters:${name}`, "added"]),
      ["map:parameters:tills", "removed"],
    ]);
    // Each can be rejected (structuredClone of a baseline that is not a function).
    const back = rejectedAll(after, changes);
    expect(changesBetween(before, back)).toEqual([]);
    expect(Object.getPrototypeOf(back.parameters)).toBe(Object.prototype);
    // And accepted, one by one.
    const baseline = changes.reduce(adopt, before);
    expect(changesBetween(baseline, after)).toEqual([]);
    expect(Object.keys(baseline.parameters ?? {}).sort()).toEqual([...names].sort());
  });

  it("compares coefficients with those names inside an item", () => {
    const before = JSON.parse(
      `{"domain": "optimization", "objective": {"sense": "maximize", "linear": {}}}`,
    ) as Model;
    const after = JSON.parse(
      `{"domain": "optimization", "objective": {"sense": "maximize", "linear": {"constructor": 2, "__proto__": 3}}}`,
    ) as Model;
    const [goal] = changesBetween(before, after);
    expect(fieldChanges(goal?.before, goal?.after)).toEqual([
      { path: "/linear/constructor", before: undefined, after: 2 },
      { path: "/linear/__proto__", before: undefined, after: 3 },
    ]);
    expect(restore(after, goal as Change)).toEqual(before);
  });

  it("puts an item with such a name as an own property", () => {
    const model = putItem(
      coffeeShop(),
      { kind: "map", key: "parameters", id: "__proto__" },
      {
        value: 1,
        type: "integer",
      },
    );
    expect(Object.hasOwn(model.parameters ?? {}, "__proto__")).toBe(true);
    expect(JSON.stringify(model.parameters)).toContain('"__proto__"');
  });
});

describe("words", () => {
  it("lists a changed component's fields, old and new", () => {
    const before = till(coffeeShop());
    const after = structuredClone(before);
    if (after) {
      after.params.capacity = 2;
      after.label = "Till";
    }
    expect(fieldChanges(before, after)).toEqual([
      { path: "/params/capacity", before: { $param: "tills" }, after: 2 },
      { path: "/label", before: undefined, after: "Till" },
    ]);
  });

  it("names each change in the model's words", () => {
    const after = edited((model) => {
      const found = till(model);
      if (found) found.params.capacity = 2;
      model.components?.push({ id: "queue_1", type: "queue", params: {} });
    });
    expect(
      changesBetween(coffeeShop(), after).map((item) => describeChange(item, "process")),
    ).toEqual(["Changed: block till (capacity: tills → 2)", "Added: block queue_1"]);
    const plan: Model = { domain: "optimization", variables: [], constraints: [] };
    const more = edited((model) => {
      (model.variables as unknown[]).push({ id: "chairs", type: "continuous" });
      (model.constraints as unknown[]).push({ id: "wood", linear: {}, op: "<=", rhs: 0 });
      model.objective = { sense: "minimize", linear: {} };
    }, plan);
    expect(changesBetween(plan, more).map((item) => describeChange(item, "optimization"))).toEqual([
      "Added: decision chairs",
      "Added: limit wood",
      "Added: the goal",
    ]);
    expect(describeChange(changesBetween(plan, more)[0] as Change, "constructor")).toBe(
      "Added: variables chairs",
    );
  });
});

/** `till` renamed to `counter` as the service's rename_component does: its id and every
 * reference (the connections' ends, a metric). */
function renamedTill(from: Model = coffeeShop()): Model {
  return edited((model) => {
    const found = till(model);
    if (found) found.id = "counter";
    for (const connection of model.connections ?? []) {
      connection.from = connection.from.replace(/^till\./, "counter.");
      connection.to = connection.to.replace(/^till\./, "counter.");
    }
  }, from);
}

const TILL = { kind: "component", from: "till", to: "counter" } as const;

describe("a rename is one change (issue 263, M9-44)", () => {
  it("renames only what the service's rename changes: ids, named settings, ends and metrics", () => {
    const server = {
      id: "till",
      type: "server",
      label: "till",
      params: { pool: "till", capacity: 1 },
    };
    const components = { kind: "list", key: "components", id: "till" } as const;
    expect(renamedItem(components, server, TILL, TYPES)).toEqual({
      id: "counter",
      type: "server",
      label: "till",
      params: { pool: "counter", capacity: 1 },
    });
    const connection = { from: "till.out", to: "tills.in" };
    const ends = { kind: "list", key: "connections", id: "till.out" } as const;
    expect(renamedItem(ends, connection, TILL, TYPES)).toEqual({
      from: "counter.out",
      to: "tills.in",
    });
    // A type the schema does not describe names nothing.
    const unknown = { id: "x", type: "gadget", params: { pool: "till" } };
    expect(renamedItem({ kind: "list", key: "components", id: "x" }, unknown, TILL, TYPES)).toEqual(
      unknown,
    );
  });

  // The service and the review read one fixture (owner-delegated decision on issue 498).
  it.each(CASES.map((item) => [item.name, item] as const))(
    "sees the service's rename as one change: %s",
    (_name, item) => {
      const changes = reviewChanges(item.before, item.after, CASE_TYPES);
      expect(changes).toHaveLength(1);
      const [only] = changes;
      expect(only?.renamed).toEqual({ kind: "component", from: item.old, to: item.new });
      expect(restore(item.after, only as Change)).toEqual(item.before);
    },
  );

  it.each(PARAMETERS.map((item) => [item.name, item] as const))(
    "sees the service's rename of a parameter as one change: %s",
    (_name, item) => {
      const [only, ...others] = reviewChanges(item.before, item.after, CASE_TYPES);
      expect(others).toEqual([]);
      const renamed = { kind: "parameter", from: item.old, to: item.new } as const;
      expect(only?.renamed).toEqual(renamed);
      expect(renameBackEdits(only as Change)).toEqual([
        { edit: "rename_parameter", id: item.new, new_id: item.old },
      ]);
      // Accepted, it is taken into whatever else names it, as the service took it.
      expect(renamedModel(item.before, renamed, CASE_TYPES)).toEqual(item.after);
      expect(describeChange(only as Change, item.before.domain)).toMatch(
        new RegExp(`^Renamed: parameter ${item.old} → ${item.new} \\(\\d reference`),
      );
    },
  );

  it.each(EDITED.map((item) => [item.name, item] as const))(
    "sees a rename told of, with what else its write changed (issue 507): %s",
    (_name, item) => {
      const [only, ...others] = reviewChanges(item.before, item.after, CASE_TYPES, item.renames);
      expect(others).toEqual([]);
      expect(only?.renamed).toEqual(item.renames[0]);
      // The service's own test makes the model before of these edits.
      expect(renameBackEdits(only as Change)).toEqual(item.reject);
      expect(changesBetween(adopt(item.before, only as Change), item.after)).toEqual([]);
      // Not told, it is a removal and an addition.
      const untold = reviewChanges(item.before, item.after, CASE_TYPES);
      expect(untold.some((change) => change.renamed)).toBe(false);
    },
  );

  it("says what else changed, with a rename", () => {
    const text = ({ before, after, renames }: EditedCase) =>
      describeChange(reviewChanges(before, after, CASE_TYPES, renames)[0] as Change, "process");
    expect(EDITED.map(text)).toEqual([
      "Renamed: block till → counter (label: Till → Counter; capacity: 1 → 2; mean of service: 1.5 min → 2 min; 3 more; 5 references)",
      "Renamed: parameter tills → counters (value: 1 → 2; max: 3 → (none); 1 reference)",
    ]);
  });

  it("composes the renames of several writes", () => {
    const [ab, bc, ca] = ["ab", "bc", "ca"].map((to) => {
      return { kind: "component", from: to[0] ?? "", to: to[1] ?? "" } as const;
    }) as [Rename, Rename, Rename];
    expect(composedRenames([ab], [bc])).toEqual([{ kind: "component", from: "a", to: "c" }]);
    expect(composedRenames([], [ab, bc, ca])).toEqual([]);
    // b was removed before c took its name (review).
    expect(composedRenames([ab], [{ kind: "component", from: "c", to: "b" }])).toEqual([
      { kind: "component", from: "c", to: "b" },
    ]);
    expect(composedRenames([ab], [{ ...bc, kind: "parameter" }])).toHaveLength(2);
  });

  it("groups the block's removal and addition with the references the rename changed", () => {
    const after = renamedTill();
    const changes = reviewChanges(coffeeShop(), after, TYPES);
    expect(changes).toHaveLength(1);
    const [item] = changes;
    expect(item?.renamed).toEqual(TILL);
    expect(item?.key).toBe("rename:components:till");
    expect(changeKind(item as Change)).toBe("changed");
    // The block's two halves and the three connection changes.
    expect(item?.parts?.map((part) => part.key)).toEqual([
      "list:components:counter",
      "list:components:till",
      "list:connections:arrivals.out",
      "list:connections:counter.out",
      "list:connections:till.out",
    ]);
    expect(describeChange(item as Change, "process")).toBe(
      "Renamed: block till → counter (2 references)",
    );
  });

  it("takes in a block that refers to the renamed one, such as a failure's target", () => {
    const withFailure = edited((model) => {
      model.components?.push({
        id: "breakdown",
        type: "failure",
        params: { target: "till", time_to_failure: "8 h", time_to_repair: "10 min" },
      });
    });
    const after = edited((model) => {
      const failure = model.components?.find((entry) => entry.id === "breakdown");
      if (failure) failure.params.target = "counter";
    }, renamedTill(withFailure));
    const [item, ...rest] = reviewChanges(withFailure, after, TYPES);
    expect(rest).toEqual([]);
    expect(item?.parts?.map((part) => part.key)).toContain("list:components:breakdown");
    expect(describeChange(item as Change, "process")).toBe(
      "Renamed: block till → counter (3 references)",
    );
    expect(restore(after, item as Change)).toEqual(withFailure);
  });

  it("rejects and accepts a rename as one change", () => {
    const after = renamedTill();
    const [item] = reviewChanges(coffeeShop(), after, TYPES);
    expect(restore(after, item as Change)).toEqual(coffeeShop());
    // Accepted: the baseline holds the rename, so nothing is marked (list order is no change).
    expect(changesBetween(adopt(coffeeShop(), item as Change), after)).toEqual([]);
  });

  it("leaves other changes beside the rename as they are", () => {
    const after = edited((model) => {
      const arrivals = model.components?.find((entry) => entry.id === "arrivals");
      if (arrivals) arrivals.params.interarrival = { dist: "exponential", mean: "9 min" };
    }, renamedTill());
    const keys = reviewChanges(coffeeShop(), after, TYPES).map((item) => item.key);
    expect(keys).toEqual(["list:components:arrivals", "rename:components:till"]);
  });

  it("does not group a block renamed and changed, or one of two blocks alike", () => {
    const changed = edited((model) => {
      const found = model.components?.find((entry) => entry.id === "counter");
      if (found) found.params.capacity = 9;
    }, renamedTill());
    expect(reviewChanges(coffeeShop(), changed, TYPES).some((item) => item.renamed)).toBe(false);
    const twins = edited((model) => {
      model.components = [
        { id: "a", type: "sink", params: {} },
        { id: "b", type: "sink", params: {} },
      ];
      model.connections = [];
    });
    const swapped = edited((model) => {
      model.components = [
        { id: "c", type: "sink", params: {} },
        { id: "d", type: "sink", params: {} },
      ];
    }, twins);
    expect(reviewChanges(twins, swapped, TYPES).some((item) => item.renamed)).toBe(false);
  });
});

describe("a changed field's name (issue 264)", () => {
  it("is in words, a block's setting without params, a user's key as written", () => {
    const till = { id: "till", params: { service: { mean: "1 min" }, parts: { "2": 1 } } };
    expect(fieldName("/params/service/mean", till)).toBe("mean of service");
    expect(fieldName("/params/parts/2", till)).toBe("2 of parts");
    const goal = { sense: "minimize", linear: { wood_a: 3 } };
    expect(fieldName("/linear/wood_a", goal)).toBe("wood_a of linear");
    expect(fieldName("", goal)).toBe("value");
  });
});

// What `adoptRename` does to the baseline's other items must be exactly the service's
// `rename_component` (review r641a): from each case's model before, with a rename mark
// holding only the block's own rename, it gives the model the service wrote, item for item.
// Ends, metrics, settings that name the block and expressions, those that do not parse
// left as written, all follow the fixture.
describe("adoptRename follows the service's rename (tests/fixtures/rename_cases.json)", () => {
  it.each(CASES.map((item) => [item.name, item] as const))("%s", (_name, item) => {
    const old = item.before.components?.find((component) => component.id === item.old);
    const made = item.after.components?.find((component) => component.id === item.new);
    const ref = (id: string) => ({ kind: "list", key: "components", id }) as const;
    const mark: Change = {
      key: `rename:components:${item.old}`,
      ref: ref(item.old),
      before: old,
      after: made,
      renamed: { kind: "component", from: item.old, to: item.new },
      parts: [
        { key: `list:components:${item.old}`, ref: ref(item.old), before: old, after: undefined },
        { key: `list:components:${item.new}`, ref: ref(item.new), before: undefined, after: made },
      ],
    };
    const adopted = adoptRename(item.before, mark, CASE_TYPES);
    expect(changesBetween(adopted, item.after)).toEqual([]);
  });
});
