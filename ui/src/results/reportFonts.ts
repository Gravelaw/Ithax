/** The interface's body font for the PDF, in the fixed weights a PDF can hold: a variable font
 * draws only its lightest there. The files are the build's own, read when a report is made. */

import latinRegular from "@fontsource/atkinson-hyperlegible-next/files/atkinson-hyperlegible-next-latin-400-normal.woff?url";
import latinBold from "@fontsource/atkinson-hyperlegible-next/files/atkinson-hyperlegible-next-latin-700-normal.woff?url";
import extRegular from "@fontsource/atkinson-hyperlegible-next/files/atkinson-hyperlegible-next-latin-ext-400-normal.woff?url";
import extBold from "@fontsource/atkinson-hyperlegible-next/files/atkinson-hyperlegible-next-latin-ext-700-normal.woff?url";
import { type Faces, readWoff } from "./pdfFont";

export async function reportFaces(): Promise<Faces> {
  const read = async (address: string, name: string) => {
    const answer = await fetch(address);
    if (!answer.ok) throw new Error(`The font file ${address} was not read.`);
    return readWoff(new Uint8Array(await answer.arrayBuffer()), name);
  };
  const [regular, regularMore, bold, boldMore] = await Promise.all([
    read(latinRegular, "AtkinsonHyperlegibleNext-Regular"),
    read(extRegular, "AtkinsonHyperlegibleNext-RegularExt"),
    read(latinBold, "AtkinsonHyperlegibleNext-Bold"),
    read(extBold, "AtkinsonHyperlegibleNext-BoldExt"),
  ]);
  return { regular: [regular, regularMore], bold: [bold, boldMore] };
}
