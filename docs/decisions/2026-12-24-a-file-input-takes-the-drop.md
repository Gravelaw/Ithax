# A file input takes a dropped file

## Status

Reading (reversible), 2026-12-24, M23i, #715.

## Context

#715 and `2026-12-23-interface-feel.md` expected a drop to reach the page in the Linux shell once
Tauri's own drop handler is off. Tried with a real drop (X11's drag and drop protocol) on the
built shell, WebKitGTK 2.52.6 on Ubuntu 24.04, it does not: the page's `drop` event has neither
the type `Files` nor any file. WebKit turned that off for every engine but Apple's
(`allowsFileAccess` in `Source/WebCore/dom/DataTransfer.h`, <https://webkit.org/b/271957>). A
file input still takes the file.

## Decision

- **An unseen file input covers the drop area** while a file is held over it, and takes the
  drop as the browser's own action; its `change` event then gives the files. It is one way for
  every engine, in place of a `drop` listener for some and an input for others.
- **`disable_drag_drop_handler()` is still needed:** with the handler on, the input gets nothing
  either.
- **A dragged address shows the cover too.** In WebKitGTK a dragged file looks like one. Letting
  an address go there does nothing in a browser, and the shell refuses to leave its page.
- **One file, by its name's ending.** The picker offers only the three kinds, so a drop is
  checked the same way before anything is sent. The service checks again.

## Consequences

`ui/src/app/fileDrop.ts` holds the way for the next drop area, and its guard for files dropped
elsewhere (#710) leaves a file input alone. `tests/desktop/test_shell.py` drops a file on the
built shell with `tests/desktop/xdnd.py`; it fails with Tauri's handler on.

## Dependencies added

None. `xdnd.py` calls libX11, which GTK brings, through `ctypes`.
