/**
 * The order of a screen's requests, in one place (issue 589; AGENTS.md "Interface"). A screen
 * sends two kinds: an action changes something, a read asks for what is shown. The rules:
 *
 * - One action at a time. One asked for while another awaits its answer is not taken: it was
 *   computed from what the first is changing.
 * - A read is sent once no action awaits its answer, so it is never overtaken by one.
 * - The answer of a read is applied only while it is still true: one that a newer read or an
 *   action overtook is set aside, and the newest read is asked for again after the action.
 *
 * So whatever the order in which the answers come, what is shown at the end is the answer to the
 * newest read, asked for after the last action. The session of the open model keeps its writes
 * and its validation in this order, and `useRequestOrder` gives it to a screen.
 */

/** Sends the read, and hands on its answer while `current` says that none overtook it. */
type Read = (current: () => boolean) => void;

export class RequestOrder {
  /** Whether an action awaits its answer. */
  acting = false;
  /** The newest read, until its answer is applied. */
  private wanted: Read | null = null;
  /** The sending whose answer is waited for, 0 for none. A read asked for again is another
   * sending, so the answer to the first does not count for it. */
  private asked = 0;
  private sent = 0;

  /** An action starts; `false`, and nothing changes, while another awaits its answer. */
  begin(): boolean {
    if (this.acting) return false;
    this.acting = true;
    // The action may change what the read under way answers.
    this.asked = 0;
    return true;
  }

  /** The action was answered: the newest read not yet answered goes now. */
  end(): void {
    this.acting = false;
    this.next();
  }

  /** Asks for what is shown, in place of any read before it. */
  read<T>(request: () => Promise<T>, apply: (answer: T) => void): void {
    const read: Read = (current) => {
      // One that failed without an answer gives its place up, so that a later one is sent.
      const settled = (then: () => void) => {
        if (!current()) return;
        this.drop();
        then();
      };
      request().then(
        (answer) => settled(() => apply(answer)),
        (error: unknown) => settled(() => console.error(error)),
      );
    };
    this.wanted = read;
    this.asked = 0;
    this.next();
  }

  /** Nothing is read any more: the answer under way is set aside and not asked for again. */
  drop(): void {
    this.wanted = null;
    this.asked = 0;
  }

  private next(): void {
    if (this.acting || this.wanted === null || this.asked !== 0) return;
    this.sent += 1;
    const sending = this.sent;
    this.asked = sending;
    this.wanted(() => this.asked === sending);
  }
}
