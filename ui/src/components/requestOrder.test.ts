/**
 * The order of a screen's requests (issue 589), which replaces the tests each screen had of "a
 * slower request answers after a newer action".
 */
import { describe, expect, it, vi } from "vitest";
import { RequestOrder } from "./requestOrder";

/** Requests answered by hand, in the order the test says. */
function requests() {
  const open: { name: string; answer: (value: string) => void; fail: () => void }[] = [];
  const sent: string[] = [];
  return {
    sent,
    open,
    ask: (name: string) => () => {
      sent.push(name);
      return new Promise<string>((resolve, reject) => {
        open.push({ name, answer: resolve, fail: () => reject(new Error(name)) });
      });
    },
  };
}
const settle = () => new Promise<void>((resolve) => setTimeout(resolve));

describe("the order of a screen's requests", () => {
  it("applies a read's answer once", async () => {
    const order = new RequestOrder();
    const { ask, open, sent } = requests();
    const shown: string[] = [];
    order.read(ask("a"), (answer) => shown.push(answer));
    open[0]?.answer("a1");
    await settle();
    order.begin();
    order.end();
    expect(shown).toEqual(["a1"]);
    expect(sent).toEqual(["a"]);
  });

  it("sets aside a slower read that a newer one overtook", async () => {
    const order = new RequestOrder();
    const { ask, open } = requests();
    const shown: string[] = [];
    order.read(ask("old"), (answer) => shown.push(answer));
    order.read(ask("new"), (answer) => shown.push(answer));
    open[1]?.answer("new");
    await settle();
    open[0]?.answer("old");
    await settle();
    expect(shown).toEqual(["new"]);
  });

  it("takes one action at a time", () => {
    const order = new RequestOrder();
    expect(order.begin()).toBe(true);
    expect(order.begin()).toBe(false);
    order.end();
    expect(order.begin()).toBe(true);
  });

  it("sets aside a read that an action overtook, and asks again once it is answered", async () => {
    const order = new RequestOrder();
    const { ask, open, sent } = requests();
    const shown: string[] = [];
    order.read(ask("list"), (answer) => shown.push(answer));
    order.begin();
    open[0]?.answer("before");
    await settle();
    expect(shown).toEqual([]);
    order.end();
    expect(sent).toEqual(["list", "list"]);
    open[1]?.answer("after");
    await settle();
    expect(shown).toEqual(["after"]);
  });

  it("sends no read while an action awaits its answer, and only the newest after it", async () => {
    const order = new RequestOrder();
    const { ask, sent } = requests();
    order.begin();
    order.read(ask("first"), () => undefined);
    order.read(ask("second"), () => undefined);
    expect(sent).toEqual([]);
    order.end();
    expect(sent).toEqual(["second"]);
  });

  it("asks no more, and applies nothing, once dropped", async () => {
    const order = new RequestOrder();
    const { ask, open, sent } = requests();
    const apply = vi.fn();
    order.read(ask("list"), apply);
    order.drop();
    open[0]?.answer("late");
    await settle();
    order.begin();
    order.end();
    expect(apply).not.toHaveBeenCalled();
    expect(sent).toEqual(["list"]);
  });

  it("goes on after a read that threw, which it tells", async () => {
    const told = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const order = new RequestOrder();
    const { ask, open } = requests();
    const shown: string[] = [];
    order.read(ask("a"), (answer) => shown.push(answer));
    open[0]?.fail();
    await settle();
    expect(told).toHaveBeenCalledTimes(1);
    order.read(ask("b"), (answer) => shown.push(answer));
    open[1]?.answer("b");
    await settle();
    expect(shown).toEqual(["b"]);
    told.mockRestore();
  });

  it("does not take the late answer of a read's first sending for that of its second", async () => {
    const order = new RequestOrder();
    const { ask, open } = requests();
    const shown: string[] = [];
    order.read(ask("list"), (answer) => shown.push(answer));
    order.begin();
    order.end();
    open[0]?.answer("before");
    await settle();
    expect(shown).toEqual([]);
    open[1]?.answer("after");
    await settle();
    expect(shown).toEqual(["after"]);
  });

  // Whatever the order of events, what is shown at the end is what the service holds, since the
  // newest read was asked for after the last action.
  it("shows what the service holds in the end, in 500 random orders", async () => {
    let seed = 589;
    const next = (count: number) => {
      seed = (seed * 48271) % 2147483647;
      return seed % count;
    };
    for (let round = 0; round < 500; round += 1) {
      const order = new RequestOrder();
      const service = { value: 0 };
      let shown = -1;
      const waiting: (() => void)[] = [];
      let finish: (() => void) | null = null;
      const read = () =>
        order.read(
          () => {
            // The service reads its value at some moment before it answers.
            const held = service.value;
            return new Promise<number>((resolve) => waiting.push(() => resolve(held)));
          },
          (answer) => {
            shown = answer;
          },
        );
      read();
      for (let step = 0; step < 12; step += 1) {
        const what = next(4);
        if (what === 0) read();
        else if (what === 1 && order.begin()) {
          finish = () => {
            service.value += 1;
            // The service tells of the change, as its data event does, before its answer or after.
            const before = next(2) === 0;
            if (before) read();
            order.end();
            if (!before) read();
          };
        } else if (what === 2 && finish !== null) {
          finish();
          finish = null;
        } else waiting.splice(next(Math.max(1, waiting.length)), 1)[0]?.();
        await Promise.resolve();
      }
      finish?.();
      while (waiting.length > 0) {
        waiting.splice(next(waiting.length), 1)[0]?.();
        await settle();
      }
      expect(shown).toBe(service.value);
    }
  });
});
