/** Files of the kinds a user has, made for a test. */
import { execFileSync } from "node:child_process";
import { python } from "./service";

/** The bytes `script` writes to `out`, a `BytesIO`: a file made by the Python the service runs on. */
export function made(script: string[]): Buffer {
  const whole = [
    "import base64, io, sys",
    "out = io.BytesIO()",
    ...script,
    "sys.stdout.write(base64.b64encode(out.getvalue()).decode())",
  ].join("\n");
  return Buffer.from(execFileSync(python(), ["-c", whole], { encoding: "utf8" }), "base64");
}
